"""
kl_upload_guard.py — kl_sns_up.py のアップロード前ガード（2026-11-29、案件A）

1) 承認の再検証: アップロード直前に、承認トークンが「対象回・対象動画」と一致することを検証する。
   - 対象回: トークンの episode が --episode と一致
   - 動画の指紋: 本編・Shorts・サムネイルの sha256 と、タイトル/概要/タグの sha256 が一致
   - 有効期限: expires_at（既定 24 時間）を過ぎたら無効
   - 1回限り: 完了で consumed になる。途中失敗（in_progress）の再実行だけは同じトークンで再開できる
2) 二重アップロード防止:
   - 同じ回の同時実行は排他ロック（O_EXCL）で拒否
   - 本編のアップロード直後に動画IDをエピソードJSONへ先書きし、再実行では上がった分を飛ばす
     （Shorts 失敗後の再実行で本編が重複しない）

トークンの発行（セッションで、Muse の event=user_approval（upload=yes）を取り込んだ後に実行）:
  python3 kl_upload_guard.py issue --episode kl060 --case kl060 --re <needs_decision の ts> [--hours 24]
状態の確認:
  python3 kl_upload_guard.py status --episode kl060
自己テスト（ダミーファイルで検証。実アップロードなし）:
  python3 kl_upload_guard.py selftest

トークンは .upload_approvals/（git 管理外）に置く。発行は人が承認を取り込んだ後のセッションだけで行う
（このスクリプトは無人実行の拒否対象に入れること）。
"""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
BASE_DIR = Path(__file__).parent
APPROVAL_DIR = BASE_DIR / ".upload_approvals"
DEFAULT_HOURS = 24
FMT = "%Y-%m-%dT%H:%M:%S%z"


class GuardError(Exception):
    pass


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def compute_fingerprint(main_video: Path, shorts_video: Path, thumbnail: Path,
                        title: str, description: str, tags: list, shorts_meta: str = "") -> dict:
    meta = json.dumps({"title": title, "description": description, "tags": tags,
                       "shorts_meta": shorts_meta},
                      ensure_ascii=False, sort_keys=True)
    return {
        "main": _sha256_file(main_video),
        "shorts": _sha256_file(shorts_video),
        "thumbnail": _sha256_file(thumbnail) if thumbnail.exists() else None,
        "metadata": _sha256_text(meta),
    }


def token_path(episode_id: str, base: Path = None) -> Path:
    return (base or APPROVAL_DIR) / f"{episode_id}.json"


def _now() -> datetime:
    return datetime.now(JST)


def _load(path: Path) -> dict:
    if not path.exists():
        raise GuardError(f"承認トークンがありません: {path}（なるさんの承認＝Muse の user_approval, upload=yes を"
                         "取り込んだ後に限り、セッションで kl_upload_guard.py issue を実行する。承認なしで自分で発行しない）")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        raise GuardError(f"承認トークンを読めません: {e}")


def _save(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def issue(episode_id: str, case: str, re_ref: str, fingerprint: dict,
          hours: float = DEFAULT_HOURS, base: Path = None, publish_mode: str = "auto") -> Path:
    """publish_mode: "auto"（最短空き枠）/ "now"（即時公開）/ "YYYY-MM-DD HH:MM"（JST の日時指定）"""
    if case != episode_id:
        raise GuardError(f"case({case}) と episode({episode_id}) が一致しません")
    if publish_mode not in ("auto", "now"):
        try:
            datetime.strptime(publish_mode, "%Y-%m-%d %H:%M")
        except ValueError:
            raise GuardError(f"publish_mode の書式が不正です: {publish_mode!r}（auto / now / 'YYYY-MM-DD HH:MM'）")
    p0 = token_path(episode_id, base)
    if p0.exists():
        old = _load(p0)
        if old.get("state") == "in_progress":
            raise GuardError("途中失敗（in_progress）の承認トークンがあります。上書きできません"
                             "（本編の有無を Studio で確認し、人が削除してから発行する）")
    now = _now()
    data = {
        "episode": episode_id, "case": case, "re": str(re_ref),
        "publish_mode": publish_mode,
        "issued_at": now.strftime(FMT),
        "expires_at": (now + timedelta(hours=hours)).strftime(FMT),
        "fingerprint": fingerprint,
        "state": "issued",  # issued -> in_progress -> consumed
    }
    p = token_path(episode_id, base)
    _save(p, data)
    return p


def verify(episode_id: str, fingerprint: dict, base: Path = None, now: datetime = None,
           publish_mode: str = None) -> dict:
    """検証して、使ってよいトークン(dict)を返す。だめなら GuardError。"""
    p = token_path(episode_id, base)
    tok = _load(p)
    if publish_mode is not None and tok.get("publish_mode") != publish_mode:
        raise GuardError(f"承認時の公開方法（{tok.get('publish_mode')}）と実行の指定（{publish_mode}）が一致しません")
    if tok.get("episode") != episode_id or tok.get("case") != episode_id:
        raise GuardError(f"承認の対象回が一致しません（トークン: {tok.get('episode')}, 実行: {episode_id}）")
    if tok.get("state") == "consumed":
        raise GuardError("この承認は使用済みです（1回限り）。再アップロードは新しい承認が必要です")
    try:
        exp = datetime.strptime(tok["expires_at"], FMT)
    except (KeyError, ValueError):
        raise GuardError("承認トークンの有効期限が読めません")
    if (now or _now()) > exp:
        raise GuardError(f"承認の有効期限が切れています（{tok['expires_at']}）")
    saved = tok.get("fingerprint") or {}
    for k in ("main", "shorts", "thumbnail", "metadata"):
        if saved.get(k) != fingerprint.get(k):
            raise GuardError(f"承認後に対象が変わっています（{k} の指紋が不一致）。承認し直してください")
    return tok


def mark(episode_id: str, state: str, base: Path = None):
    p = token_path(episode_id, base)
    tok = _load(p)
    tok["state"] = state
    tok[f"{state}_at"] = _now().strftime(FMT)
    _save(p, tok)


PROGRESS_KEYS = ("main_started_at", "main_id", "shorts_started_at", "shorts_id")


def record(episode_id: str, key: str, value, base: Path = None):
    """重複防止の記録をトークン側にも書く（エピソードJSONが巻き戻っても検知できるように）。"""
    p = token_path(episode_id, base)
    tok = _load(p)
    tok.setdefault("progress", {})[key] = value
    _save(p, tok)


def compare_progress(ep: dict, tok: dict):
    """トークン側の記録がエピソードJSONに無い／食い違う場合は拒否（JSON の巻き戻し対策）。"""
    up = ep.get("upload_state") or {}
    for k, v in (tok.get("progress") or {}).items():
        if up.get(k) != v:
            raise GuardError(f"アップロードの記録がトークンとエピソードJSONで食い違います（{k}）。"
                             "JSON が巻き戻された可能性があります。YouTube Studio で本編・Shorts の有無を確認し、"
                             "人が記録を直してください")


class RunLock:
    """同じ回の同時実行を拒否する排他ロック。"""

    def __init__(self, episode_id: str, base: Path = None):
        self.path = (base or APPROVAL_DIR) / f"{episode_id}.lock"

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise GuardError(f"同じ回のアップロードが実行中、または異常終了のロックが残っています: {self.path}"
                             "（実行中でないことを確認してから、人が削除する）")
        os.write(fd, f"pid={os.getpid()} at={_now().strftime(FMT)}\n".encode())
        os.close(fd)
        return self

    def __exit__(self, *a):
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


def upload_progress(ep: dict) -> dict:
    """エピソードJSONから、上がった分を返す（先書きされた動画ID）。"""
    up = ep.get("upload_state") or {}
    return {
        "main_id": up.get("main_id"),
        "thumbnail_done": bool(up.get("thumbnail_done")),
        "shorts_id": up.get("shorts_id"),
    }


def check_not_already_done(ep: dict, base_token_state: str = None):
    """本編・Shorts とも完了済みなら拒否する。"""
    pr = upload_progress(ep)
    up = ep.get("upload_state") or {}
    if pr["main_id"] and pr["shorts_id"]:
        raise GuardError(f"すでにアップロード済みです（本編 {pr['main_id']} / Shorts {pr['shorts_id']}）")
    if (ep.get("youtube_url") or ep.get("shorts_url")) and not pr["main_id"]:
        raise GuardError("エピソードJSONに youtube_url / shorts_url が記録済みです（二重アップロード防止。"
                         "差し替えは人が JSON を確認して行う）")
    # 送信を始めたが動画IDを記録できていない（応答受信前の失敗など）→ Studio で人が確認するまで進めない
    if up.get("main_started_at") and not pr["main_id"]:
        raise GuardError("本編の送信を開始した記録があるのに動画IDがありません。YouTube Studio で本編が上がっていないか"
                         "確認し、上がっていれば upload_state.main_id を記入、無ければ main_started_at を削除してください")
    if up.get("shorts_started_at") and not pr["shorts_id"]:
        raise GuardError("Shorts の送信を開始した記録があるのに動画IDがありません。YouTube Studio で確認し、"
                         "上がっていれば upload_state.shorts_id を記入、無ければ shorts_started_at を削除してください")


def _selftest():
    import shutil
    tmp = Path(tempfile.mkdtemp(prefix="kl_guard_test_"))
    try:
        m, s, t = tmp / "m.mp4", tmp / "s.mp4", tmp / "t.png"
        m.write_bytes(b"main"); s.write_bytes(b"shorts"); t.write_bytes(b"thumb")
        fp = compute_fingerprint(m, s, t, "T", "D", ["a"])
        base = tmp / "appr"

        def expect_fail(label, fn):
            try:
                fn()
            except GuardError as e:
                print(f"  ok  {label}: 拒否（{e}）")
                return
            raise AssertionError(f"拒否されるべき: {label}")

        expect_fail("トークンなし", lambda: verify("kl900", fp, base))
        issue("kl900", "kl900", "123.456", fp, base=base)
        verify("kl900", fp, base); print("  ok  正常な検証")
        expect_fail("別の回", lambda: verify("kl901", fp, base))
        expect_fail("case 不一致の発行", lambda: issue("kl900", "kl901", "x", fp, base=base))
        m.write_bytes(b"main-changed")
        expect_fail("動画が変わった", lambda: verify("kl900", compute_fingerprint(m, s, t, "T", "D", ["a"]), base))
        m.write_bytes(b"main")
        expect_fail("概要欄が変わった", lambda: verify("kl900", compute_fingerprint(m, s, t, "T", "D2", ["a"]), base))
        expect_fail("期限切れ", lambda: verify("kl900", fp, base, now=_now() + timedelta(hours=25)))
        mark("kl900", "in_progress", base)
        verify("kl900", fp, base); print("  ok  途中失敗(in_progress)の再開は許可")
        mark("kl900", "consumed", base)
        expect_fail("使用済み(1回限り)", lambda: verify("kl900", fp, base))
        with RunLock("kl900", base):
            expect_fail("同時実行", lambda: RunLock("kl900", base).__enter__())
        with RunLock("kl900", base):
            pass
        print("  ok  ロック解放後は再取得できる")
        expect_fail("完了済みの再実行", lambda: check_not_already_done(
            {"upload_state": {"main_id": "a", "shorts_id": "b"}}))
        check_not_already_done({"upload_state": {"main_id": "a"}})
        print("  ok  本編のみ完了なら再開可（Shorts だけ上げる）")
        expect_fail("開始済みでIDなし(本編)", lambda: check_not_already_done(
            {"upload_state": {"main_started_at": "x"}}))
        expect_fail("開始済みでIDなし(Shorts)", lambda: check_not_already_done(
            {"upload_state": {"main_id": "a", "shorts_started_at": "x"}}))
        expect_fail("youtube_url のみ記録済み", lambda: check_not_already_done({"youtube_url": "u"}))
        base2 = tmp / "appr2"
        issue("kl910", "kl910", "1", fp, base=base2, publish_mode="now")
        expect_fail("公開方法の不一致", lambda: verify("kl910", fp, base2, publish_mode="auto"))
        verify("kl910", fp, base2, publish_mode="now"); print("  ok  公開方法が一致")
        mark("kl910", "in_progress", base2)
        expect_fail("in_progress の上書き発行", lambda: issue("kl910", "kl910", "2", fp, base=base2))
        expect_fail("Shorts メタデータ変更", lambda: verify(
            "kl910", compute_fingerprint(m, s, t, "T", "D", ["a"], "changed"), base2))
        base3 = tmp / "appr3"
        issue("kl920", "kl920", "1", fp, base=base3)
        record("kl920", "main_id", "abc", base3)
        tok3 = verify("kl920", fp, base3)
        compare_progress({"upload_state": {"main_id": "abc"}}, tok3)
        print("  ok  トークンとJSONの記録が一致")
        expect_fail("JSON 巻き戻し", lambda: compare_progress({"upload_state": {}}, tok3))
        print("selftest: 全て合格")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cli():
    ap = argparse.ArgumentParser(description="アップロード承認トークンの発行・確認")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("issue")
    pi.add_argument("--episode", required=True)
    pi.add_argument("--case", required=True)
    pi.add_argument("--re", dest="re_ref", required=True, help="承認が指す needs_decision の ts または step")
    pi.add_argument("--hours", type=float, default=DEFAULT_HOURS)
    pi.add_argument("--publish-mode", default="auto",
                    help='公開方法: "auto"（最短空き枠）/ "now"（即時公開）/ "YYYY-MM-DD HH:MM"（JST）。kl_sns_up.py の実行指定と一致が必要')
    ps = sub.add_parser("status")
    ps.add_argument("--episode", required=True)
    sub.add_parser("selftest")
    a = ap.parse_args()

    if a.cmd == "selftest":
        _selftest(); return
    if a.cmd == "status":
        try:
            print(json.dumps(_load(token_path(a.episode)), ensure_ascii=False, indent=2))
        except GuardError as e:
            print(f"❌ {e}"); sys.exit(1)
        return
    # issue: 指紋は kl_sns_up と同じ入力から計算する
    from kl_sns_up import load_targets
    try:
        t = load_targets(a.episode)
        for k in ("main_video", "shorts_video"):
            if not t[k].exists():
                raise GuardError(f"動画が見つかりません: {t[k]}")
        check_not_already_done(t["ep"])
        fp = compute_fingerprint(t["main_video"], t["shorts_video"], t["thumbnail_file"],
                                 t["title"], t["description"], t["tags"], t["shorts_meta"])
        p = issue(a.episode, a.case, a.re_ref, fp, hours=a.hours, publish_mode=a.publish_mode)
    except (GuardError, SystemExit) as e:
        print(f"❌ 発行できません: {e}"); sys.exit(1)
    print(f"✓ 承認トークンを発行しました: {p}（有効 {a.hours} 時間・1回限り）")


if __name__ == "__main__":
    cli()
