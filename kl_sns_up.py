"""
kl_sns_up.py — くらしを変える科学 YouTubeアップロード

使い方:
  python3 kl_sns_up.py --episode kl001              # 毎日19:00 JST（1日1本）の最短空きスロットに自動予約
  python3 kl_sns_up.py --episode kl001 --now        # 即時公開
  python3 kl_sns_up.py --episode kl001 --publish-at "2026-06-06 19:00"  # 日時指定

【2026-11-29 案件A】実行前に承認トークン（.upload_approvals/{episode}.json）が必須。なるさんの承認
（Muse の user_approval, upload=yes）を取り込んだ後に、セッションで
  python3 kl_upload_guard.py issue --episode kl{NNN} --case kl{NNN} --re <ts> [--publish-mode now|auto|"YYYY-MM-DD HH:MM"]
を実行する。--publish-mode は本スクリプトの指定（--now / --publish-at / 省略=auto）と一致が必要。
先に `--dry-run` で検証だけ通せる。検証内容は kl_upload_guard.py の docstring を参照。

デフォルト動作（2026-08-27改訂、週1回→週3回に変更）:
  火・木・土 19:00 JST の3枠から、他エピソードの episodes/kl*.json の scheduled_at と
  重複しない最短の未来スロットを自動割り当てる（LWの水・金・日17:00と同じ「最短空きスロット」
  方式。KLは以前「1週間分をまとめて同じ土曜枠に公開」する方式だったが、週3回化に伴い
  1エピソード=1スロットの通常の割り当てに戻した）。

認証: ~/.claude/secrets/yt_client_secrets.json（lamp-whisper / samurai-chronicles と共用）
      トークンは ~/.claude/secrets/yt_token_kl.json に保存（kagaku-life専用）。

（sc_sns_up.py をベースにkagaku-life向けに移植。プレイリスト機能なし・字幕アップロードなし・
 サイト再ビルドなし（別タスクで追加予定）。2026-08-23）
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from git_push import push_with_retry

from kl_paths import KL_DRIVE
from typing import Optional
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

# kl001初回アップロード（2026-08-23）時に認証チャンネルとして確認済み: 幸せな未来のサイエンス
KAGAKU_LIFE_CHANNEL_ID: Optional[str] = "UCj5pDosl_4FiaZ_NdNg7IcA"

CHANNEL_HANDLE_URL = "https://www.youtube.com/@kagaku-life"

SECRETS_DIR = Path.home() / ".claude" / "secrets"
YT_CLIENT_SECRETS = SECRETS_DIR / "yt_client_secrets.json"
YT_TOKEN = SECRETS_DIR / "yt_token_kl.json"

BASE_DIR = Path(__file__).parent
GDRIVE_ROOT = KL_DRIVE


def get_youtube_client():
    creds = None
    if YT_TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(YT_TOKEN), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not YT_CLIENT_SECRETS.exists():
                print(f"❌ 認証ファイルが見つかりません: {YT_CLIENT_SECRETS}")
                sys.exit(1)
            flow = InstalledAppFlow.from_client_secrets_file(str(YT_CLIENT_SECRETS), SCOPES)
            creds = flow.run_local_server(port=8082, prompt="select_account consent")
        YT_TOKEN.parent.mkdir(parents=True, exist_ok=True)
        YT_TOKEN.write_text(creds.to_json())
    youtube = build("youtube", "v3", credentials=creds)

    # チャンネル確認（誤チャンネルアップロード防止）
    ch_resp = youtube.channels().list(part="snippet", mine=True).execute()
    ch_items = ch_resp.get("items", [])
    if ch_items:
        ch_id = ch_items[0]["id"]
        ch_name = ch_items[0]["snippet"]["title"]
        print(f"  認証チャンネル: {ch_name} ({ch_id})")
        if KAGAKU_LIFE_CHANNEL_ID is None:
            print(f"  ⚠️  KAGAKU_LIFE_CHANNEL_ID が未設定です。上記のIDを"
                  f"kl_sns_up.pyのKAGAKU_LIFE_CHANNEL_IDに書き込むと、"
                  f"以降このチェックで誤チャンネルアップロードを防げます。")
        elif ch_id != KAGAKU_LIFE_CHANNEL_ID:
            print(f"  ❌ エラー: 幸せな未来のサイエンスチャンネルではありません！")
            print(f"  rm ~/.claude/secrets/yt_token_kl.json で再認証してください。")
            YT_TOKEN.unlink(missing_ok=True)
            sys.exit(1)
    else:
        print("  警告: チャンネル情報を取得できませんでした。")

    return youtube


JST = ZoneInfo("Asia/Tokyo")
PUBLISH_HOUR_JST = 19  # 毎日 19:00 JST の枠（1日1本）
# 2026-10-05: 公開枠を「火・木・土」から「毎日1本」に変更（なるさんの指示。枠に溜まりすぎないよう制作側で調整する）
PUBLISH_WEEKDAYS = {1, 3, 5}  # 0=月 ... 6=日。火・木・土（2026-11-17、なるさんの決定。対外的には宣言しない）


def _used_publish_dates() -> set:
    """全エピソードJSON（episodes/kl*.json）の scheduled_at から、
    使用済みの公開日（YYYY-MM-DD、JST基準）の集合を返す。
    LWのdata/scheduled_uploads.jsonのような別トラッキングファイルは持たず、
    episode JSON自体を正とする（kl_finalize.py等と同じ「JSONが正」の方針）。
    """
    used = set()
    for path in (BASE_DIR / "episodes").glob("kl*.json"):
        try:
            ep = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        scheduled_at = ep.get("scheduled_at") or ""
        if scheduled_at:
            used.add(scheduled_at.split(" ")[0])
    return used


def find_next_publish_slot() -> str:
    """
    火・木・土 19:00 JST のうち、他エピソードと重複しない最短の未来スロットを
    返す（"YYYY-MM-DD HH:MM" JST 形式）。

    2026-08-27改訂: 週1回（土曜19:00にまとめて公開）から週3回（火・木・土19:00、
    1エピソード=1スロット）に変更したのに伴い、LWのsns_up.py assign_slot()と
    同じ「使用済み日付を避けて最短の空きスロットを探す」方式に戻した（週1回時代の
    「複数エピソードが同じ枠を共有してよい」という前提は週3回では不要になったため）。
    """
    used_dates = _used_publish_dates()
    now_jst = datetime.now(JST)
    candidate = now_jst.replace(hour=PUBLISH_HOUR_JST, minute=0, second=0, microsecond=0)

    for _ in range(365):
        if candidate.weekday() in PUBLISH_WEEKDAYS and candidate > now_jst:
            date_str = candidate.strftime("%Y-%m-%d")
            if date_str not in used_dates:
                return candidate.strftime("%Y-%m-%d %H:%M")
        candidate += timedelta(days=1)

    raise RuntimeError("空きスロットが見つかりません")


def parse_publish_at(publish_at_str: str) -> str:
    """
    公開日時文字列を RFC 3339（UTC）に変換して返す。
    入力例:
      "2026-06-06 19:00"    → JST として解釈
      "2026-06-06 19:00 JST"
      "2026-06-06 10:00 UTC"
    """
    s = publish_at_str.strip()

    if s.upper().endswith("UTC"):
        tz = timezone.utc
        s = s[:-3].strip()
    else:
        if s.upper().endswith("JST"):
            s = s[:-3].strip()
        tz = ZoneInfo("Asia/Tokyo")

    for fmt in ("%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M", "%Y-%m-%dT%H:%M"):
        try:
            dt_naive = datetime.strptime(s, fmt)
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"日時フォーマットが解析できません: {publish_at_str!r}\n"
                         "例: '2026-06-06 19:00' (JST) または '2026-06-06 10:00 UTC'")

    dt_aware = dt_naive.replace(tzinfo=tz)
    return dt_aware.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def upload_video(youtube, video_path: Path, title: str, description: str,
                 tags: list, publish_at: Optional[str] = None) -> str:
    # 2026-09-08追加（samurai-chroniclesのFable監査対応を移植）:
    # selfDeclaredMadeForKids・containsSyntheticMediaは従来チャンネル既定値に
    # 依存しており明示送信していなかった。KLは全編AI生成の画像・ナレーション・
    # 動画のため、YouTubeの合成/改変コンテンツ開示要件の対象になりうる。
    # containsSyntheticMediaはあくまで動画下部にラベルが付くだけで、概要欄本文に
    # 「AI」等の文言を書く義務は生じない。
    if publish_at:
        publish_at_rfc = parse_publish_at(publish_at)
        status_body = {
            "privacyStatus": "private", "publishAt": publish_at_rfc,
            "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
        }
        print(f"  アップロード中（予約公開: {publish_at}）: {video_path.name} ...")
    else:
        status_body = {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
        }
        print(f"  アップロード中: {video_path.name} ...")

    req = youtube.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags,
                "categoryId": "28",  # Science & Technology
                "defaultLanguage": "ja",
                "defaultAudioLanguage": "ja",
            },
            "status": status_body,
        },
        media_body=MediaFileUpload(str(video_path), chunksize=-1, resumable=True),
    )
    response = None
    while response is None:
        status, response = req.next_chunk()
        if status:
            print(f"  {int(status.progress() * 100)}%", end="\r")
    video_id = response["id"]
    if publish_at:
        print(f"  ✓ 完了（予約公開: {publish_at}）: https://youtu.be/{video_id}")
    else:
        print(f"  ✓ 完了（即時公開）: https://youtu.be/{video_id}")
    return video_id


def upload_thumbnail(youtube, video_id: str, thumbnail_path: Path):
    print(f"  サムネイルアップロード中: {thumbnail_path.name} ...")
    youtube.thumbnails().set(
        videoId=video_id,
        media_body=MediaFileUpload(str(thumbnail_path), mimetype="image/png"),
    ).execute()
    print(f"  ✓ サムネイル完了")


def shorts_music_credit(ep: dict) -> str:
    """Shorts で流す曲（本編の main の曲）のクレジット行。表示が条件でない曲（CC0等）は空文字を返す。

    2027-01-01: Shorts の概要欄に曲のクレジットが入っていなかったため追加（なるさんの承認）。
    ライブラリに無い曲・クレジット文の無い CC BY の曲は、黙って飛ばさず止める。
    """
    main_path = (ep.get("bgm_sources") or {}).get("main")
    if not main_path:
        return ""
    data = json.loads((BASE_DIR / "bgm_library.json").read_text(encoding="utf-8"))
    tracks = data if isinstance(data, list) else data.get("tracks", data.get("library"))
    if isinstance(tracks, dict):
        tracks = list(tracks.values())
    track = next((t for t in tracks if t.get("path") == main_path), None)
    if track is None:
        raise RuntimeError(f"Shorts の曲がライブラリに見つかりません（クレジットを確かめられない）: {main_path}")
    if "BY" not in (track.get("license") or "").upper():
        return ""
    credit = (track.get("credit") or "").strip()
    if not credit:
        raise RuntimeError(f"CC BY の曲なのにクレジット文がありません: {main_path}")
    return credit


def shorts_metadata(ep: dict, title: str, tags: list, main_id: str) -> tuple:
    """Shorts の (題名, 概要欄, タグ) を返す。

    2027-01-02: 本編と別の題材の Shorts（shorts[0].standalone: true）では、本編の題名・タグ・「本編はこちら」を使わず、
    shorts[0] の youtube_title / youtube_description / youtube_tags と sources（一次資料）で組む。
    題名・説明・タグ・一次資料が無ければ止める（本編の題名で出すと、中身と違う題名になるため）。
    """
    sh = (ep.get("shorts") or [{}])[0] or {}
    subscribe = f"毎週更新中！チャンネル登録はこちら:\n{CHANNEL_HANDLE_URL}"
    if sh.get("standalone"):
        missing = [k for k in ("youtube_title", "youtube_description", "youtube_tags", "sources") if not sh.get(k)]
        if missing:
            raise RuntimeError(f"別題材の Shorts（standalone）に必要な項目がありません: shorts[0].{' / '.join(missing)}")
        sources = "\n".join(f"・{x['title']}（{x.get('venue', '')}）\n{x['url']}" for x in sh["sources"])
        sh_title = f"{sh['youtube_title']} #Shorts"
        if len(sh_title) > 100:
            raise RuntimeError(f"Shorts の題名が100字を超えています（{len(sh_title)}字）: {sh_title}")
        description = f"{sh['youtube_description']}\n\n【一次資料】\n{sources}\n\n{subscribe}"
        sh_tags = list(sh["youtube_tags"])
    else:
        hook_lines = sh.get("hook_lines", [])
        hook_text = "\n".join(hook_lines) if hook_lines else ep.get("episode_title", "")
        sh_title = f"{title} #Shorts"
        description = f"{hook_text}\n\n▶ 本編はこちら: https://youtu.be/{main_id}\n\n{subscribe}"
        sh_tags = list(tags)
    # 2026-12-29: Shorts で使った写真などのクレジット（任意。エピソードJSONの shorts_credits に行のリストで書く）
    if ep.get("shorts_credits"):
        description += "\n\n【写真クレジット】\n" + "\n".join(ep["shorts_credits"])
    # 2027-01-01: 曲のクレジット（CC BY のときだけ）
    music_credit = shorts_music_credit(ep)
    if music_credit and music_credit not in description:
        description += "\n\n" + music_credit
    return sh_title, description, sh_tags + ["shorts"]


def _shorts_fingerprint_meta(ep: dict) -> str:
    """承認の指紋に含める Shorts の値（承認後に変えられない）。別題材の回は題名・説明・タグ・一次資料も含める。"""
    sh = (ep.get("shorts") or [{}])[0] or {}
    meta = [sh.get("hook_lines", []), ep.get("episode_title", ""),
            shorts_music_credit(ep)]  # 曲のクレジットが確かめられなければ、何も送る前にここで止まる
    if sh.get("standalone"):
        meta.append(shorts_metadata(ep, "", [], ""))  # 項目の不足も、何も送る前にここで止まる
    return json.dumps(meta, ensure_ascii=False)


def update_topics_queue_status(episode_id: str):
    """topics_queue.json の該当エントリの status を published に更新する。
    従来は kl-upload.md STEP5 として人間/エージェントが手動で行う手順
    だったが、samurai-chroniclesの監査で「手順書頼みの記録更新は
    実行し忘れても誰も気づかない」という教訓が出たため、
    youtube_url書き戻しと同じタイミングでコード側に移した（2026-09-08）。
    該当エントリが見つからない場合は警告のみ表示し、処理は継続する。
    """
    queue_json = BASE_DIR / "topics_queue.json"
    if not queue_json.exists():
        return
    with open(queue_json, encoding="utf-8") as f:
        data = json.load(f)
    for item in data.get("queue", []):
        if item.get("episode_id") == episode_id:
            item["status"] = "published"
            with open(queue_json, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"  ✓ topics_queue.json の {episode_id} を published に更新しました")
            return
    print(f"  ⚠️  topics_queue.json に {episode_id} のエントリが見つかりません（手動確認してください）")


def load_targets(episode_id: str) -> dict:
    """対象エピソードの動画・サムネイル・メタデータを返す（承認トークンの指紋計算にも使う）。"""
    ep_json = BASE_DIR / "episodes" / f"{episode_id}.json"
    if not ep_json.exists():
        print(f"❌ エピソードJSONが見つかりません: {ep_json}")
        sys.exit(1)
    with open(ep_json, encoding="utf-8") as f:
        ep = json.load(f)
    drive_ep_dir = GDRIVE_ROOT / episode_id.upper()
    return {
        "ep_json": ep_json, "ep": ep,
        "main_video": drive_ep_dir / "output" / f"{episode_id}.mp4",
        "shorts_video": drive_ep_dir / "output" / f"{episode_id}_shorts.mp4",
        "thumbnail_file": drive_ep_dir / "images" / "thumbnail.png",
        "title": ep["youtube_title"],
        "description": ep["youtube_description"],
        "tags": ep.get("youtube_tags", []),
        # Shorts の概要欄の元になる値も指紋に含める（承認後に変えられない）
        "shorts_meta": _shorts_fingerprint_meta(ep),
    }


def _save_ep(ep_json: Path, ep: dict):
    import os
    import tempfile
    fd, tmp = tempfile.mkstemp(dir=str(ep_json.parent), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(ep, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ep_json)  # アトミックに置換（重複防止の正本なので）


def run(episode_id: str, publish_at: Optional[str] = None, publish_now: bool = False,
        dry_run: bool = False):
    """2026-11-29（案件A）: 承認の再検証（kl_upload_guard.verify）と二重アップロード防止を追加。
    - 承認トークン（対象回・動画の指紋・有効期限・1回限り）を検証してからでないと、YouTube に触れない
    - 同じ回の同時実行は排他ロックで拒否
    - 本編の動画ID・サムネイル完了・Shorts の動画IDは、上がった直後に episodes/*.json の upload_state へ先書きし、
      再実行では上がった分を飛ばす（Shorts 失敗後の再実行で本編が重複しない）
    """
    import kl_upload_guard as guard

    # 公開方法（承認トークンの publish_mode と一致が必要）
    mode = "now" if publish_now else (publish_at or "auto")

    def check():
        """読み直して検証する。ロック内でも再実行する（A-4）。"""
        t = load_targets(episode_id)
        ep = t["ep"]
        for path, label in [(t["main_video"], "本編"), (t["shorts_video"], "Shorts")]:
            if not path.exists():
                print(f"❌ {label}動画が見つかりません: {path}")
                sys.exit(1)
        guard.check_not_already_done(ep)
        fp = guard.compute_fingerprint(t["main_video"], t["shorts_video"], t["thumbnail_file"],
                                       t["title"], t["description"], t["tags"], t["shorts_meta"])
        # 書式の誤りは何も送る前に弾く
        if publish_at and not publish_now:
            try:
                parse_publish_at(publish_at)
            except ValueError as e:
                raise guard.GuardError(str(e))
        tok = guard.verify(episode_id, fp, publish_mode=mode)
        guard.compare_progress(ep, tok)
        state = ep.get("upload_state") or {}
        if state.get("main_id") and state.get("publish_mode") not in (None, mode):
            raise guard.GuardError(f"再開時の公開方法が最初と違います（最初: {state.get('publish_mode')}, 今回: {mode}）")
        # 公開日時: 再開時は最初に決めた枠を使う
        if publish_now:
            at, label = None, "即時公開"
        elif publish_at:
            at, label = publish_at, f"予約公開: {publish_at} JST"
        else:
            at = state.get("publish_at") or find_next_publish_slot()
            label = f"予約公開: {at} JST（自動）"
        if at:  # 過去の公開日時は即時公開になりうるため拒否（A-7）
            at_dt = datetime.strptime(parse_publish_at(at), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if at_dt < datetime.now(timezone.utc) + timedelta(minutes=5):
                raise guard.GuardError(f"公開日時 {at} JST が過去、または5分以内です。承認し直して新しい枠で実行してください"
                                       "（auto の再開は upload_state.publish_at を人が消す）")
        return t, at, label

    try:
        t, at, label = check()
    except guard.GuardError as e:
        print(f"❌ アップロードを中止します: {e}")
        sys.exit(2)
    print(f"\n{'━'*60}")
    print(f"  {episode_id} — YouTube アップロード（{label}）")
    print(f"{'━'*60}\n")
    print("  ✓ 承認の再検証OK（対象回・動画の指紋・公開方法・有効期限・未使用）")
    if dry_run:
        print("  （--dry-run: ここで終了。YouTube には接続していません）")
        return

    lock = guard.RunLock(episode_id)
    try:
        lock.__enter__()
    except guard.GuardError as e:
        print(f"❌ アップロードを中止します: {e}")
        sys.exit(2)
    try:
        try:
            t, at, label = check()  # ロック内で読み直して再検証
        except guard.GuardError as e:
            print(f"❌ アップロードを中止します: {e}")
            sys.exit(2)
        _run_locked(guard, episode_id, t["ep_json"], t["ep"], t["main_video"], t["shorts_video"],
                    t["thumbnail_file"], t["title"], t["description"], t["tags"], at, label, mode)
    finally:
        lock.__exit__()


def _run_locked(guard, episode_id, ep_json, ep, main_video, shorts_video, thumbnail_file,
                title, description, tags, publish_at, publish_label, mode):
    # 承認を「使用中」にする（以後は再開以外では使えない。完了で consumed）
    guard.mark(episode_id, "in_progress")
    state = ep.setdefault("upload_state", {})
    state["publish_at"] = publish_at
    state["publish_mode"] = mode
    _save_ep(ep_json, ep)

    youtube = get_youtube_client()

    # 本編
    print("【本編】")
    if state.get("main_id"):
        main_id = state["main_id"]
        print(f"  ↷ 本編は上がっています（再開）: https://youtu.be/{main_id}")
    else:
        state["main_started_at"] = datetime.now(JST).isoformat()  # 送信開始を先に記録（A-1）
        _save_ep(ep_json, ep)
        guard.record(episode_id, "main_started_at", state["main_started_at"])  # トークン側にも（A-8）
        main_id = upload_video(youtube, main_video, title, description, tags, publish_at)
        state["main_id"] = main_id  # 先書き（直後に失敗しても本編は重複しない）
        _save_ep(ep_json, ep)
        guard.record(episode_id, "main_id", main_id)
    if state.get("thumbnail_done"):
        print("  ↷ サムネイルは設定済み（スキップ）")
    elif thumbnail_file.exists():
        try:
            upload_thumbnail(youtube, main_id, thumbnail_file)
            state["thumbnail_done"] = True
            _save_ep(ep_json, ep)
        except Exception as e:
            print(f"  ⚠️  サムネイルスキップ（YouTube Studioで手動設定してください）: {e}")
    else:
        print(f"  ⚠️  サムネイルなし（スキップ）: {thumbnail_file.name}")

    time.sleep(2)

    # Shorts
    print("\n【Shorts】")
    if state.get("shorts_id"):
        shorts_id = state["shorts_id"]
        print(f"  ↷ Shortsは上がっています（再開）: https://youtu.be/{shorts_id}")
    else:
        sh_title, sh_description, sh_tags = shorts_metadata(ep, title, tags, main_id)
        state["shorts_started_at"] = datetime.now(JST).isoformat()
        _save_ep(ep_json, ep)
        guard.record(episode_id, "shorts_started_at", state["shorts_started_at"])
        shorts_id = upload_video(youtube, shorts_video,
                                 sh_title, sh_description, sh_tags,
                                 publish_at)
        state["shorts_id"] = shorts_id
        _save_ep(ep_json, ep)
        guard.record(episode_id, "shorts_id", shorts_id)

    ep["youtube_url"] = f"https://youtu.be/{main_id}"
    ep["shorts_url"] = f"https://youtu.be/{shorts_id}"
    # 2026-11-16: 即時公開（--now）でも公開日時を空にしない（月次集計 kl_analytics_report.py が
    # scheduled_at の日付で14日窓を決めるため、空だと集計から落ちる。kl044・kl046 の教訓）。
    # 即時公開は、アップロード完了時刻（JST）を公開日時として残す。
    ep["scheduled_at"] = publish_at if publish_at else datetime.now(JST).strftime("%Y-%m-%d %H:%M")
    # 2026-11-12: 関連動画設定（Muse が Studio で実施）用に、動画ID・公開日時・関連付けを必ず記録する
    ep["related_plan"] = {
        "main_video_id": main_id,
        "shorts": [{"video_id": shorts_id, "related_main_video_id": main_id}],
        "publish_at": ep["scheduled_at"],  # JST "YYYY-MM-DD HH:MM"（即時公開はアップロード完了時刻）
    }
    _save_ep(ep_json, ep)
    guard.mark(episode_id, "consumed")  # 1回限り: ここで承認を使い切る
    print(f"  ✓ {episode_id}.json に youtube_url / shorts_url / scheduled_at / related_plan を保存しました")

    update_topics_queue_status(episode_id)

    # 2026-10-06: 本編を該当ジャンルの再生リストに入れる（genre は topics_queue.json。無ければスキップして警告）
    try:
        from kl_playlists import add_episode_to_playlist
        add_episode_to_playlist(youtube, episode_id)
    except Exception as e:  # 再生リストの失敗でアップロード自体は止めない
        print(f"  ⚠️  再生リストへの追加に失敗（後で python3 kl_playlists.py --episode {episode_id}）: {e}")

    print(f"\n{'━'*60}")
    print(f"  ✓ アップロード完了（{publish_label}）")
    print(f"  本編:   https://youtu.be/{main_id}")
    print(f"  Shorts: https://youtu.be/{shorts_id}")
    print(f"{'━'*60}\n")

    print(f"{'━'*60}")
    print(f"  残りの変更をコミット")
    print(f"{'━'*60}")
    commit_remaining_changes(episode_id)


def commit_remaining_changes(episode_id: str):
    """
    アップロード完了は制作フローの区切りとなるため、episodes/kl{NNN}.json の書き戻し分を
    自動でコミット・プッシュする。差分がなければ何もしない。
    """
    status = subprocess.run(
        ["git", "-C", str(BASE_DIR), "status", "--porcelain"],
        capture_output=True, text=True,
    )
    if not status.stdout.strip():
        return

    # 個別パスで add（承認トークン .upload_approvals/ は含めない）
    subprocess.run(["git", "-C", str(BASE_DIR), "add", "--",
                    f"episodes/{episode_id}.json", "topics_queue.json"],
                   capture_output=True, text=True)
    result = subprocess.run(
        ["git", "-C", str(BASE_DIR), "commit", "-m",
         f"data: {episode_id} YouTubeアップロード完了 → youtube_url/shorts_url/scheduled_at更新"],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"  警告: git commit 失敗: {result.stderr.strip()}")
        return

    ok, err = push_with_retry(BASE_DIR)
    if ok:
        print(f"  ✓ 残りの変更を git push しました")
    else:
        print(f"  警告: git push 失敗（コミット済み・未送信）: {err}")


def cli():
    parser = argparse.ArgumentParser(description="くらしを変える科学 YouTubeアップロード")
    parser.add_argument("--episode", required=True, help="エピソードID（例: kl001）")
    parser.add_argument("--publish-at", metavar="DATETIME",
                        help="予約公開日時（JST）例: '2026-06-06 19:00' / 省略時は毎日19:00 JST（1日1本）の最短空きスロットに自動予約")
    parser.add_argument("--now", action="store_true",
                        help="即時公開（19:00 JST自動予約をスキップ）")
    parser.add_argument("--dry-run", action="store_true",
                        help="承認の再検証までで終了（YouTube には接続しない）。試験用")
    args = parser.parse_args()

    run(args.episode, publish_at=args.publish_at, publish_now=args.now, dry_run=args.dry_run)


if __name__ == "__main__":
    cli()
