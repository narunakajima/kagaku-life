#!/usr/bin/env python3
"""kl_report.py — 工程の締め（Slack報告の文面づくり＋状態の記録＋チームログ）を1つの操作にする。

背景（2026-11-19、kl059）: 報告の漏れ・「次は〇〇」と書いて応答を終える停止・承認の結果ファイルの読み忘れが続いた。
決まりを文章で書くだけでは守られないため、(1) 報告の文面を毎回この形で作る、(2) 「何を報告したか・次に何をするか・
何を待っているか」を状態ファイルに残す、(3) 応答を終えるとき kl_stop_check.py（Stop フック）がその状態を確かめる、
という形にした（編集長ケビンの提案を、なるさんが2026-11-19に承認）。

Slack への投稿そのものは、セッションの Slack ツール（スレッドに返信できる）で行う。start/step/decision/done は
投稿しない（webhook はスレッドに返信できず、スレッドを分けてしまうため）。出力された1行を、そのまま投稿する。
例外は失敗報告（fail / run_guarded）だけ: 裏で走るスクリプトの失敗は会話が見ていないので、webhook でチャンネル直下に
1行投稿する（スレッドには入らない）。届かなかったときは failure.posted=false が残り、文面が標準エラーに出る。

使い方:
  python3 kl_report.py start  --case kl060
      制作の開始。状態を初期化する（thread_ts は --thread-ts で渡すと記録）。
  python3 kl_report.py step   --case kl060 --step "8 音声生成" --by ダニエル --next "STEP9 テロップ" \
        [--state ok] [--eta 20分] [--needs-user なし] [--ref パス] [--note "結果: …"] \
        [--waiting none|bg|agent|approval] [--log-agent kl-coordinator --log-result ok]
      step_done の1行を表示し、状態に「報告済み・次の工程・待ち」を記録する。--log-agent を付けると
      team_log.py add も同時に実行する（報告と記録を1つの操作に）。
      --waiting は、応答を終えたあと何を待つか。none（既定）は「次の工程を今すぐ実行する」の意味で、
      この状態で応答を終えようとすると Stop フックが止める。
  python3 kl_report.py decision --case kl060 --step "12 完成動画の確認" --needs-user "…" [--ref …] [--video]
      needs_decision の1行を表示し、状態を waiting=approval にする（承認待ちで止まってよい）。
      --video（完成動画の確認では必須、2026-12-25〜）: Drive の本編・Shorts が Desktop と同じかを確かめ、
      行の末尾に video_sha=<本編の SHA-256 の先頭16桁> を付ける。違う・無いときは何も出さずに終了コード2で止まる。
  python3 kl_report.py consumed --case kl060
      承認の結果ファイルを読んで取り込んだ印を付ける（Stop フックの「未読の承認あり」を解除）。
  python3 kl_report.py done   --case kl060
      案件の完成。状態を閉じる（以後 Stop フックは何も止めない）。
  python3 kl_report.py fail   --case kl060 --step "8 音声生成" --reason "TTS API が5回失敗" [--script kl_tts_gen.py] [--no-post]
      失敗の記録。状態に state=failed・理由・時刻を残し、#cc-reports へ event=step_failed の1行を投稿する
      （投稿と状態は同じ関数で同時に書くので食い違わない）。次の成功（step）か done で failed は解除される。
  python3 kl_report.py show
      現在の状態を表示する。

制作スクリプトの失敗の自動報告（2026-11-29、案件C）: 各スクリプトの末尾を
    import kl_report; kl_report.run_guarded("kl_tts_gen.py", main)
の形にすると、例外・非0終了のとき fail と同じ記録と1行報告が自動で行われる（元の例外・終了コードはそのまま返す）。
案件ID は argv の --episode/--case、無ければ状態の active_case。報告は best-effort（投稿に失敗しても本処理は止めない）。
環境変数 KL_REPORT_DRY=1 で投稿せず標準エラーに出すだけ、KL_STATE_PATH で状態ファイルを差し替える（自己テスト用）。
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parent
STATE = Path(os.environ.get("KL_STATE_PATH") or ROOT / "team" / "session_state.json")
QA_FAIL_EXIT = 10   # kl_qa_gate: QA不合格（直して再実行）。run_guarded は二重に報告しない
QA_HALT_EXIT = 11   # kl_qa_gate: 上限到達で停止（gate が報告済み）
SLACK_CONFIG = Path.home() / ".config" / "handoff-poller" / "slack.json"   # kl_related_auto.py と同じ設定


def load():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save(d, touch=True):
    """touch=False のときは updated_at を更新しない（失敗記録が Stop フックの「古い状態」判定を変えないため）。
    一時ファイルに書いて os.replace する（裏で走るスクリプトと同時に書いても書きかけを読ませない）。"""
    STATE.parent.mkdir(parents=True, exist_ok=True)
    if touch:
        d["updated_at"] = time.time()
    tmp = STATE.with_name(STATE.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)


def _sha256(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def video_fingerprint(case: str):
    """完成動画の確認依頼の前に、Drive の本編・Shorts が Desktop の最終版と同じかを確かめ、本編の video_sha を返す。
    (video_sha の先頭16桁, 問題のリスト)。2026-12-25、kl071 で作り直す前の動画が Drive に残ったまま確認を頼み、
    承認の video_sha が最終版と合わなかった（確認依頼に video_sha を書いていなかった）ため。
    Desktop に動画が無い（片付け済み）ときは Drive だけで計算する。"""
    from kl_paths import KL_DRIVE
    desk = Path.home() / "Desktop" / "kagaku-life" / "output"
    drive = Path(KL_DRIVE) / case.upper() / "output"
    problems, main_sha = [], ""
    for name in (f"{case}.mp4", f"{case}_shorts.mp4"):
        d, g = desk / name, drive / name
        if not g.exists():
            problems.append(f"Drive に {case.upper()}/output/{name} がありません")
            continue
        gs = _sha256(g)
        if d.exists() and _sha256(d) != gs:
            problems.append(f"{name}: Desktop と Drive の中身が違います（Drive は古い版の可能性。Desktop {_sha256(d)[:16]} / Drive {gs[:16]}）")
        if name == f"{case}.mp4":
            main_sha = gs[:16]
    return main_sha, problems


def line(case, event, step, by, state, nxt, eta, needs_user, ref):
    return (f"from=claude-code / project=KL / case={case} / event={event} / step={step} / by={by} / "
            f"state={state} / next={nxt} / eta={eta} / needs_user={needs_user} / ref={ref}")


def _post_cc_reports(text):
    """#cc-reports へ1行投稿（webhook。kl_related_auto.post と同じ設定）。KL_REPORT_DRY=1 なら投稿しない。"""
    if os.environ.get("KL_REPORT_DRY"):
        print("[DRY] " + text, file=sys.stderr)
        return True
    try:
        import urllib.request
        url = json.loads(SLACK_CONFIG.read_text(encoding="utf-8")).get("cc_reports_webhook_url", "")
        if not url:
            return False
        req = urllib.request.Request(url, data=json.dumps({"text": text}, ensure_ascii=False).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status == 200
    except Exception as exc:
        print(f"失敗報告の投稿に失敗: {type(exc).__name__}", file=sys.stderr)   # URL を含みうるので詳細は出さない
        return False


def record_failure(case, step, reason, script="", post=True, quiet=False):
    """失敗を状態（state=failed・理由・時刻）に記録し、同じ内容を1行で #cc-reports に投稿する。
    返り値: (1行の文面, 投稿できたか)。Stop フックの判定材料（active_case・waiting・pending_next・updated_at）は
    変えない。案件IDは failure.case にだけ書く。投稿結果は failure.posted に残し、投稿できなかったときは
    文面を標準エラーに出す（状態だけ failed で報告が無い、を防ぐ）。"""
    reason = " ".join(str(reason).split())[:200] or "不明"
    now = time.time()
    msg = line(case or "-", "step_failed", step, script or "-", "failed", "原因確認と再実行", "-", "要確認",
               "なし") + f" / reason={reason}"
    ok = _post_cc_reports(msg) if post else False
    if not ok and not quiet:
        print("▼ 失敗報告が #cc-reports に届いていない。この1行を投稿すること:\n" + msg, file=sys.stderr)
    s = load()
    s["state"] = "failed"
    s["failure"] = {"step": step, "reason": reason, "script": script, "at": now,
                    "at_text": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)), "case": case,
                    "posted": bool(ok)}
    save(s, touch=False)
    return msg, ok


def _clear_failure(s, case, step_state):
    """step の成功報告（--state ok）で、同じ案件の failed だけを解除する。別案件の失敗・ok 以外の報告では残す。"""
    f = s.get("failure") or {}
    if step_state != "ok" or (f.get("case") and f.get("case") != case):
        return
    s.pop("failure", None)
    s["state"] = "ok"


def _guess_case(argv):
    for i, a in enumerate(argv):
        for key in ("--episode", "--case"):
            if a == key and i + 1 < len(argv):
                return argv[i + 1]
            if a.startswith(key + "="):
                return a.split("=", 1)[1]
    return load().get("active_case") or ""


def run_guarded(script, fn, step=None, case=None):
    """fn() を実行し、例外・非0終了なら record_failure してから元の例外／終了コードをそのまま返す。"""
    try:
        return fn()
    except SystemExit as e:
        if e.code not in (None, 0, QA_FAIL_EXIT, QA_HALT_EXIT):   # 10/11 は kl_qa_gate が記録・報告済み
            try:
                record_failure(case or _guess_case(sys.argv), step or script, f"exit={e.code}", script)
            except Exception:
                pass
        raise
    except KeyboardInterrupt:
        raise
    except BaseException as e:
        try:
            record_failure(case or _guess_case(sys.argv), step or script, f"{type(e).__name__}: {e}", script)
        except Exception:
            pass
        raise


def main():
    ap =argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start"); p.add_argument("--case", required=True); p.add_argument("--thread-ts", default="")
    p = sub.add_parser("step")
    p.add_argument("--case", required=True); p.add_argument("--step", required=True)
    p.add_argument("--by", default="ダニエル"); p.add_argument("--next", dest="nxt", required=True)
    p.add_argument("--state", default="ok"); p.add_argument("--eta", default="-")
    p.add_argument("--needs-user", default="なし"); p.add_argument("--ref", default="なし")
    p.add_argument("--note", default="")
    p.add_argument("--waiting", choices=["none", "bg", "agent", "approval"], default="none")
    p.add_argument("--log-agent", default=""); p.add_argument("--log-result", default="ok")
    p = sub.add_parser("decision")
    p.add_argument("--case", required=True); p.add_argument("--step", required=True)
    p.add_argument("--by", default="ダニエル"); p.add_argument("--needs-user", required=True)
    p.add_argument("--ref", default="なし"); p.add_argument("--note", default="")
    p.add_argument("--video", action="store_true",
                   help="完成動画の確認依頼。Drive の本編・Shorts を Desktop と照合し、video_sha（本編の SHA-256 の先頭16桁）を付ける")
    p = sub.add_parser("consumed"); p.add_argument("--case", required=True)
    p = sub.add_parser("done"); p.add_argument("--case", required=True)
    p = sub.add_parser("fail")
    p.add_argument("--case", required=True); p.add_argument("--step", required=True)
    p.add_argument("--reason", required=True); p.add_argument("--script", default="")
    p.add_argument("--no-post", action="store_true")
    sub.add_parser("show")
    a = ap.parse_args()

    if a.cmd == "show":
        print(json.dumps(load(), ensure_ascii=False, indent=2))
        return 0

    s = load()
    if a.cmd == "start":
        s = {"active_case": a.case, "thread_ts": a.thread_ts, "waiting": "none", "pending_next": "",
             "last_step": "開始", "last_reported_at": time.time(), "approval_consumed_at": time.time()}
        save(s)
        print(f"状態を開始: {a.case}")
        return 0

    if s.get("active_case") not in (None, "", a.case) and a.cmd != "done":
        print(f"⚠ 状態の案件は {s.get('active_case')} です。{a.case} に切り替えます", file=sys.stderr)
    s["active_case"] = a.case

    if a.cmd == "fail":
        msg, ok = record_failure(a.case, a.step, a.reason, a.script, post=not a.no_post)
        print(msg)
        print("▼ #cc-reports へ投稿済み" if ok else "▼ 自動投稿なし（--no-post か投稿失敗）。上の1行を #cc-reports に投稿すること")
        return 0

    if a.cmd == "step":
        msg = line(a.case, "step_done", a.step, a.by, a.state, a.nxt, a.eta, a.needs_user, a.ref)
        if a.note:
            msg += "\n" + a.note
        s.update({"last_step": a.step, "last_reported_at": time.time(), "pending_next": a.nxt,
                  "waiting": a.waiting})
        _clear_failure(s, a.case, a.state)
        save(s)
        if a.log_agent:
            subprocess.run([sys.executable, str(ROOT / "team_log.py"), "add", "--agent", a.log_agent,
                            "--episode", a.case, "--step", a.step, "--result", a.log_result],
                           cwd=str(ROOT), check=False)
        print("▼ これを #cc-reports の案件スレッドに投稿し、あわせて #cc-inbox を読むこと")
        print(msg)
        if a.waiting == "none":
            print(f"▼ 次の工程「{a.nxt}」を、この応答の中で今すぐ実行すること（書いて終えない）")
        return 0

    if a.cmd == "decision":
        vsha = ""
        if a.video:
            vsha, problems = video_fingerprint(a.case)
            if problems:
                print("❌ 完成動画の確認依頼を作れません（投稿しないこと）:", file=sys.stderr)
                for x in problems:
                    print("  - " + x, file=sys.stderr)
                print(f"  → python3 kl_finalize.py --episode {a.case} で Drive を最終版にそろえてから、もう一度実行する",
                      file=sys.stderr)
                return 2
        msg = line(a.case, "needs_decision", a.step, a.by, "判断待ち", "ご回答後に反映", "-", a.needs_user, a.ref)
        if vsha:
            msg += f" / video_sha={vsha}"
            s["video_sha"] = vsha
        if a.note:
            msg += "\n" + a.note
        s.update({"last_step": a.step, "last_reported_at": time.time(), "pending_next": "承認待ち",
                  "waiting": "approval", "decision_posted_at": time.time()})
        save(s)
        print("▼ これを #cc-reports の案件スレッドに投稿 → 承認の監視（approval-watch.py）を起動 → その完了通知を待つ")
        print(msg)
        return 0

    if a.cmd == "consumed":
        s.update({"approval_consumed_at": time.time(), "waiting": "none"})
        save(s)
        print("承認を取り込み済みにしました（次の工程を実行すること）")
        return 0

    if a.cmd == "done":
        msg = line(a.case, "done", "完了", "ダニエル", "ok", "公開日に公開", "-", "なし", "なし")
        save({"active_case": "", "waiting": "none", "pending_next": "", "last_step": "完了", "state": "ok",
              "last_reported_at": time.time(), "approval_consumed_at": time.time()})
        print("▼ done を #cc-reports に投稿すること（本文に結果を書く）")
        print(msg)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
