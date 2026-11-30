#!/usr/bin/env python3
"""kl_qa_gate.py — QA の合否を共通の形で返し、同じ工程で不合格が上限回続いたら止める（案件D、2026-11-29）。

背景: QA ごとに合否の出し方が違い（❌で exit 1／警告のまま exit 0／JSON だけ書いて exit 0）、TTS は読みの不一致が
上限を超えても続行し、台本の直しには上限が無かった（kl052 で13周）。異常終了にならない失敗（TTS の行失敗・画像QAの
不合格・ファクトチェックの判定不能）も「不合格」として拾い、案件Cの失敗報告（kl_report.record_failure）と状態記録につなぐ。

共通の判定（verdict）: {"stage","case","status": "pass"|"fail"|"halt","fails":[...],"warns":[...],
                        "consecutive_fails":n,"limit":L,"at":時刻}
  fails … 不合格の理由（1つでもあれば不合格）。warns … 通すが記録する注意（合否に影響しない）。
  状態は team/qa_state.json（KL_QA_STATE_PATH で差し替え可）に 案件→工程 ごとに残す。同じ工程の合格で連続回数は0に戻る。

終了コード（工程スクリプトの呼び元・手順書が見る）:
  0  合格（warns があっても 0）
  10 不合格（QA_FAIL_EXIT）: 直して再実行する。連続回数は上限未満。状態は state=failed を静かに記録（投稿しない）
  11 上限到達で停止（QA_HALT_EXIT）: #cc-reports に step_failed を1行投稿し、状態に failed を残す。
     自動の再実行・直しはもうしない。原因を見て人（ケビン）が判断し、続けるなら下の reset を実行する。

工程ごとの上限（連続の不合格の回数。環境変数 KL_QA_LIMIT_<STAGE> で上書き。既定はケビンが決めた値）:
  script_check 10 / fact_check 3 / tts 3 / image_qa 3

使い方:
  from kl_qa_gate import gate; gate("tts", case, fails=[...], warns=[...])   # 合格なら戻る。不合格なら SystemExit(10/11)
  python3 kl_qa_gate.py show [--case kl060]
  python3 kl_qa_gate.py reset --case kl060 [--stage tts] --reason "…" [--by ケビン]   # 停止の解除（連続回数・免除を消し、理由を履歴に）。編集長が実行を決める
  python3 kl_qa_gate.py accept --case kl060 --stage fact_check --item "資料[3]" --by ケビン --reason "…"
      # 誤検知の項目を免除（fails の先頭が item と一致するものを注意に回す）。編集長の判断のときだけ。reset まで有効
  preflight(stage, case): 停止中の工程は、課金のある処理の前に終了コード11で止める（TTS・画像・ファクトチェックの入口）
  投稿は上限に達した回の1回だけ。以後の不合格は終了コード11と静かな記録のみ。
  python3 kl_qa_gate.py selftest                            # ダミーでの自己テスト（実制作の状態には触らない）
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import kl_report
from kl_report import QA_FAIL_EXIT, QA_HALT_EXIT

ROOT = Path(__file__).resolve().parent
DEFAULT_LIMITS = {"script_check": 10, "fact_check": 3, "tts": 3, "image_qa": 3}


def state_path():
    return Path(os.environ.get("KL_QA_STATE_PATH") or ROOT / "team" / "qa_state.json")


def limit_for(stage):
    v = os.environ.get("KL_QA_LIMIT_" + stage.upper())
    if v and v.isdigit() and int(v) >= 1:
        return int(v)
    return DEFAULT_LIMITS.get(stage, 3)


def _load():
    try:
        return json.loads(state_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(d):
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)


def evaluate(stage, case, fails=(), warns=()):
    """判定して状態に記録し、verdict を返す（終了はしない）。失敗の報告・状態記録もここで行う。"""
    case = case or "-"
    fails = [str(x) for x in fails]
    warns = [str(x) for x in warns]
    st = _load()
    cur = st.setdefault(case, {}).setdefault(stage, {"consecutive_fails": 0})
    limit = limit_for(stage)
    v = {"stage": stage, "case": case, "fails": fails, "warns": warns, "limit": limit,
         "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    tag = f"qa:{stage}"
    # 編集長が免除した項目（accept）は不合格から外し、注意として残す（誤検知を通す道。決めるのは編集長）
    waived = cur.get("accepted") or []
    kept = []
    for f in fails:
        w = next((a for a in waived if f.startswith(a["item"])), None)
        if w:
            v_warn = f"免除済み（{w['by']}: {w['reason']}）{f}"
            warns.append(v_warn)
        else:
            kept.append(f)
    fails = kept
    v["fails"], v["warns"] = fails, warns
    if not fails:
        cur["consecutive_fails"] = 0
        v.update(status="pass", consecutive_fails=0)
        _clear_failure(case, tag)
    else:
        cur["consecutive_fails"] = int(cur.get("consecutive_fails", 0)) + 1
        n = cur["consecutive_fails"]
        v.update(consecutive_fails=n)
        reason = f"{stage} 不合格{len(fails)}件（連続{n}/{limit}回）: " + " / ".join(fails)
        try:
            if n >= limit:
                v["status"] = "halt"
                # 投稿は上限に達した回（n == limit）だけ。以後は終了コード11と静かな記録のみ（連投しない）
                if n == limit:   # 上限を超えた後は記録も投稿も増やさない（終了コード11だけ）
                    kl_report.record_failure(case, f"QA停止: {stage}", "【上限到達】" + reason, tag, post=True)
            else:
                v["status"] = "fail"
                prev = kl_report.load().get("failure") or {}
                if not (prev.get("posted") and prev.get("script") not in (None, "", tag)):   # 別の投稿済み failure は上書きしない
                    kl_report.record_failure(case, f"QA不合格: {stage}", reason, tag, post=False, quiet=True)
        except Exception as exc:   # 報告・状態記録の失敗で終了コードを変えない（記録できなかった旨は標準エラーに出す）
            print(f"[QA {stage}] 失敗の記録に失敗: {type(exc).__name__}", file=sys.stderr)
            v.setdefault("status", "fail")
    cur["last"] = v
    _save(st)
    return v


def preflight(stage, case):
    """停止中（連続回数が上限以上）の工程は、課金のある処理を始める前に終了コード11で止める。解除は reset。"""
    case = case or "-"
    cur = (_load().get(case) or {}).get(stage) or {}
    if int(cur.get("consecutive_fails", 0)) >= limit_for(stage):
        print(f"[QA {stage}] {case} は上限に達して停止中のため始めません。編集長（kl-manager）が原因を見て、続けるなら "
              f"python3 kl_qa_gate.py reset --case {case} --stage {stage} --reason \"…\"", file=sys.stderr)
        sys.exit(QA_HALT_EXIT)


def accept(case, stage, item, by, reason):
    """誤検知の項目を免除する（編集長の判断で使う。理由が必須）。fails の先頭が item と一致する項目が対象。
    免除は案件×工程に残り、reset まで続く。台詞・prompt を変えた項目は、変えたあとに免除し直すこと。"""
    if not (item and by and reason):
        sys.exit("accept には --item --by --reason が全て必要です")
    st = _load()
    cur = st.setdefault(case or "-", {}).setdefault(stage, {"consecutive_fails": 0})
    cur.setdefault("accepted", []).append({"item": item, "by": by, "reason": reason,
                                           "at": time.strftime("%Y-%m-%d %H:%M:%S")})
    _save(st)
    print(f"免除を記録: {case} {stage} 「{item}」 by {by}")


def _clear_failure(case, tag):
    """同じ工程が合格したら、その工程が残した failed（同じ案件）だけを解除する。"""
    s = kl_report.load()
    f = s.get("failure") or {}
    if f.get("script") == tag and (f.get("case") or "-") == case:
        s.pop("failure", None)
        s["state"] = "ok"
        kl_report.save(s, touch=False)


def gate(stage, case, fails=(), warns=()):
    """evaluate して、合格なら verdict を返す。不合格なら要約を標準エラーに出して SystemExit(10 または 11)。"""
    v = evaluate(stage, case, fails, warns)
    if v["status"] == "pass":
        if v["warns"]:
            print(f"[QA {stage}] 合格（注意{len(v['warns'])}件を記録）", file=sys.stderr)
        return v
    mark = "停止" if v["status"] == "halt" else "不合格"
    print(f"\n[QA {stage}] {mark}: 連続{v['consecutive_fails']}/{v['limit']}回。" + (
        "上限に達したので工程を止めました（#cc-reports に報告済み）。原因を見て人が判断し、続けるなら "
        f"python3 kl_qa_gate.py reset --case {v['case']} --stage {stage} --reason \"…\"" if v["status"] == "halt"
        else "直して再実行してください。"), file=sys.stderr)
    for x in v["fails"]:
        print("  ✗ " + x, file=sys.stderr)
    sys.exit(QA_HALT_EXIT if v["status"] == "halt" else QA_FAIL_EXIT)


def _show(case=None):
    st = _load()
    print(json.dumps({case: st.get(case)} if case else st, ensure_ascii=False, indent=2))


def _reset(case, stage=None, reason="", by=""):
    """停止の解除。理由を履歴に残し、その工程が残した failed も解除する。免除（accepted）も消す。"""
    if not reason:
        sys.exit("reset には --reason（解除の理由）が必要です")
    st = _load()
    c = st.get(case) or {}
    for s in ([stage] if stage else list(c)):
        if s in c:
            c[s]["consecutive_fails"] = 0
            c[s].pop("accepted", None)
            rec = {"reason": reason, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
            if by:   # 誰の決定か（案件014 G1。省略可。既存の呼び出しは変わらない）
                rec["by"] = by
            c[s].setdefault("resets", []).append(rec)
            _clear_failure(case, f"qa:{s}")
    _save(st)
    print(f"連続回数を0に戻しました: {case} {stage or '(全工程)'}（理由: {reason}）")


def selftest():
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="klqa_"))
    os.environ["KL_QA_STATE_PATH"] = str(tmp / "qa.json")
    os.environ["KL_STATE_PATH"] = str(tmp / "session.json")
    os.environ["KL_REPORT_DRY"] = "1"
    kl_report.STATE = tmp / "session.json"
    bad = []

    def chk(name, cond):
        print(("OK  " if cond else "NG  ") + name)
        if not cond:
            bad.append(name)

    def code(fn):
        try:
            fn()
            return 0
        except SystemExit as e:
            return e.code

    # 1) 合格・warns は合否に影響しない
    chk("合格は戻る", code(lambda: gate("tts", "dummy1", [], ["w"])) == 0)
    # 2) 上限未満の不合格は10、上限で11（tts 上限3）
    chk("不合格1回目=10", code(lambda: gate("tts", "dummy1", ["行S01_L01 失敗"])) == QA_FAIL_EXIT)
    chk("不合格2回目=10", code(lambda: gate("tts", "dummy1", ["行S01_L01 失敗"])) == QA_FAIL_EXIT)
    chk("不合格3回目=11（停止）", code(lambda: gate("tts", "dummy1", ["行S01_L01 失敗"])) == QA_HALT_EXIT)
    chk("停止後も不合格が続けば11のまま", code(lambda: gate("tts", "dummy1", ["x"])) == QA_HALT_EXIT)
    s = kl_report.load()
    chk("状態に failed と理由が残る", s.get("state") == "failed" and "上限到達" in s["failure"]["reason"]
        and s["failure"]["script"] == "qa:tts")
    # 3) 合格で連続回数が戻り、その工程の failed が解除される
    chk("合格で戻る", code(lambda: gate("tts", "dummy1", [])) == 0)
    chk("合格で failed 解除", kl_report.load().get("state") == "ok" and "failure" not in kl_report.load())
    chk("合格後の不合格は1回目から", code(lambda: gate("tts", "dummy1", ["x"])) == QA_FAIL_EXIT)
    # 4) 工程・案件は独立
    chk("別工程は独立", _load()["dummy1"]["tts"]["consecutive_fails"] == 1
        and code(lambda: gate("image_qa", "dummy1", [])) == 0)
    chk("別案件は独立", code(lambda: gate("tts", "dummy2", ["x"])) == QA_FAIL_EXIT
        and _load()["dummy2"]["tts"]["consecutive_fails"] == 1)
    # 5) 上限の上書き（script_check 既定10 → 2）
    os.environ["KL_QA_LIMIT_SCRIPT_CHECK"] = "2"
    chk("上限の環境変数上書き", code(lambda: gate("script_check", "dummy3", ["a"])) == QA_FAIL_EXIT
        and code(lambda: gate("script_check", "dummy3", ["a"])) == QA_HALT_EXIT)
    del os.environ["KL_QA_LIMIT_SCRIPT_CHECK"]
    chk("既定の上限", [limit_for(k) for k in ("script_check", "fact_check", "tts", "image_qa")] == [10, 3, 3, 3])
    # 6) reset
    _reset("dummy3", "script_check", "selftest")
    chk("reset で0に（理由が履歴に残る）", _load()["dummy3"]["script_check"]["consecutive_fails"] == 0
        and _load()["dummy3"]["script_check"]["resets"][0]["reason"] == "selftest")
    _reset("dummy3", "script_check", "selftest-by", by="ケビン")
    chk("reset の --by が履歴に残る（省略時は by なし）", _load()["dummy3"]["script_check"]["resets"][-1].get("by") == "ケビン"
        and "by" not in _load()["dummy3"]["script_check"]["resets"][0])
    chk("reason なしの reset は拒否", code(lambda: _reset("dummy3", "script_check", "")) not in (0, None))
    # 6b) 停止後の投稿は1回だけ（n==limit のときだけ post）。出力を数える
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        for _ in range(5):                       # tts 上限3: 1,2=fail 3=halt(投稿) 4,5=halt(静か)
            code(lambda: gate("tts", "dummy6", ["x"]))
    chk("停止の投稿は1回だけ", buf.getvalue().count("[DRY]") == 1)
    chk("停止中は preflight が11で止める", code(lambda: preflight("tts", "dummy6")) == QA_HALT_EXIT)
    chk("停止していない工程の preflight は通る", code(lambda: preflight("image_qa", "dummy6")) == 0)
    _reset("dummy6", "tts", "selftest")
    chk("reset 後は preflight が通る", code(lambda: preflight("tts", "dummy6")) == 0)
    # 6c) 免除: 免除済みの項目は不合格から外れて注意になり、別の項目は不合格のまま
    accept("dummy7", "fact_check", "資料[3]", "ケビン", "画像資料の誤検知")
    chk("免除した項目だけなら合格", code(lambda: gate("fact_check", "dummy7", ["資料[3] high_risk: x"])) == 0
        and "免除済み" in _load()["dummy7"]["fact_check"]["last"]["warns"][0])
    chk("免除していない項目は不合格", code(lambda: gate("fact_check", "dummy7",
                                                   ["資料[3] high_risk: x", "資料[4] high_risk: y"])) == QA_FAIL_EXIT)
    # 6d) 別スクリプトの投稿済み failure は、静かな不合格で上書きしない
    kl_report.save({"state": "failed", "failure": {"script": "kl_tts_gen.py", "posted": True, "reason": "exit=1",
                                                   "case": "dummy8"}}, touch=False)
    code(lambda: gate("script_check", "dummy8", ["x"]))
    chk("投稿済みの別 failure を上書きしない", kl_report.load()["failure"]["script"] == "kl_tts_gen.py")
    # 6e) ダミー結果で各工程の判定関数を呼ぶ（fact_check・tts）
    import importlib
    try:
        fc = importlib.import_module("kl_fact_check")
        res = [{"reference_index": 0, "overall": "ok", "issues": []},
               {"reference_index": 1, "overall": "caution", "issues": ["a"]},
               {"reference_index": 2, "overall": "high_risk", "issues": ["数字が違う"]},
               {"reference_index": 3, "overall": "caution", "reasoning": "Gemini呼び出しが3回とも失敗: x"}]
        c = code(lambda: fc.gate_fact_check("dummy9", res, {"overall": "ok"}, ["査読"]))
        last = _load()["dummy9"]["fact_check"]["last"]
        chk("fact_check: high_risk と判定不能は不合格、caution・専門用語は注意",
            c == QA_FAIL_EXIT and len(last["fails"]) == 2 and len(last["warns"]) == 2)
        chk("fact_check: 全て ok/caution なら合格", code(lambda: fc.gate_fact_check(
            "dummy9", res[:2], {"overall": "caution", "reasoning": "x"}, [])) == 0)
    except Exception as e:   # noqa: BLE001（import できない環境では、判定関数の試験だけ飛ばす）
        print(f"SKIP fact_check の判定関数（import できない: {e}）")
    try:
        tg = importlib.import_module("kl_tts_gen")
        rl = {"S01_L01.wav": {"ok": False, "text": "t", "mismatches": [{"delta": 1, "number": True}]},
              "S01_L02.wav": {"ok": True}}
        chk("tts: 読みの不一致だけなら合格（注意に記録）", code(lambda: tg.gate_tts("dummy10", [], rl)) == 0
            and len(_load()["dummy10"]["tts"]["last"]["warns"]) == 1)
        chk("tts: 音声を作れなかった行は不合格", code(lambda: tg.gate_tts("dummy10", ["S02_L01.wav"], rl)) == QA_FAIL_EXIT)
    except Exception as e:   # noqa: BLE001
        print(f"SKIP tts の判定関数（import できない: {e}）")
    # 7) run_guarded は 10/11 を二重に報告しない（halt で記録済みの failure を上書きしない）
    kl_report.save({"state": "ok"}, touch=False)
    def stage_fail():
        gate("fact_check", "dummy4", ["high_risk 1件"])
    for _ in range(2):
        code(lambda: kl_report.run_guarded("x.py", stage_fail, case="dummy4"))
    f = kl_report.load().get("failure") or {}
    chk("run_guarded は10を上書きしない", f.get("script") == "qa:fact_check")
    code(lambda: kl_report.run_guarded("x.py", stage_fail, case="dummy4"))
    f = kl_report.load().get("failure") or {}
    chk("halt の記録は qa:fact_check のまま（exit=11 で上書きされない）",
        f.get("script") == "qa:fact_check" and "上限到達" in f.get("reason", ""))
    # 8) 通常の異常終了は従来どおり記録される
    def boom():
        sys.exit(1)
    code(lambda: kl_report.run_guarded("x.py", boom, case="dummy5"))
    chk("通常の exit=1 は従来どおり記録", (kl_report.load().get("failure") or {}).get("reason") == "exit=1")
    # 9) 実際の状態ファイルに触っていない
    chk("実状態に dummy が無い", "dummy1" not in json.loads(
        (ROOT / "team" / "qa_state.json").read_text()) if (ROOT / "team" / "qa_state.json").exists() else True)
    print("\n" + ("全て合格" if not bad else f"不合格 {len(bad)} 件: {bad}"))
    return 0 if not bad else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("show"); p.add_argument("--case")
    p = sub.add_parser("reset"); p.add_argument("--case", required=True); p.add_argument("--stage")
    p.add_argument("--reason", default=""); p.add_argument("--by", default="")
    p = sub.add_parser("accept")
    p.add_argument("--case", required=True); p.add_argument("--stage", required=True)
    p.add_argument("--item", default=""); p.add_argument("--by", default=""); p.add_argument("--reason", default="")
    sub.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd == "show":
        _show(a.case)
        return 0
    if a.cmd == "reset":
        _reset(a.case, a.stage, a.reason, a.by)
        return 0
    if a.cmd == "accept":
        accept(a.case, a.stage, a.item, a.by, a.reason)
        return 0
    return selftest()


if __name__ == "__main__":
    sys.exit(main())
