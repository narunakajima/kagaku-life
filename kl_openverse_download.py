#!/usr/bin/env python3
"""
kl_openverse_download.py — kagaku-life専用の Openverse BGM候補ダウンローダー（2026-12-16、案件 2026-12-16-003）

Freesound（kl_freesound_download.py）は現行のまま残し、併用する入手先として追加する。
当面の対象は Wikimedia Commons（source=wikimedia_audio）のみ。Jamendo は第2段階。

方針（案件 2026-12-16-003 のケビン案）:
- ライセンスは CC0 / CC BY のみ、かつ商用可（license=cc0,by & license_type=commercial。手元でも再確認）
- Openverse は出典元の申告どおりにライセンスを表示するだけで、検証はしない。
  → 採用した曲は、出典ページ（foreign_landing_url＝Wikimedia Commons のファイルページ）でライセンスを
    人が確認してから使う。確認できない曲は使わない。メタ情報に license_verified=false を書き、
    kl_bgm_library.py --add 後も source_url から確認できるようにする
- レート制限: 匿名は 20回/分・200回/日 として扱う（実測ヘッダは 100/分・1000/日だったが、公式の保守値に合わせる）。
  リクエスト間に 3.2 秒以上あける。429 が返ったら止まる。登録（OAuth2）は利用実態を見て判断する
- Openverse の音声は ogg が多い。QA・動画生成は mp3 前提なので、ダウンロード直後に
  ffmpeg で mp3 に自動変換し元ファイルを消す。失敗したときだけ警告が出るので、下記のコマンドで手で変換する。

使い方:
  # 候補だけ見る（ダウンロードしない）
  python3 kl_openverse_download.py "piano jazz" /tmp/x --role main --list 10

  # ダウンロード（役割ごとに1〜3クエリ。3つ渡すと intro/main/outro の順）
  python3 kl_openverse_download.py "upbeat" "lofi" "piano" "$HOME/Desktop/kagaku-life/BGM/" \
      --library "$HOME/kagaku-life/bgm_library.json" --count 2

  # ogg → mp3（採用が決まった曲だけ。ファイル名は BGM_candidate_NN_ov{8桁}_... の部分を残す）
  ffmpeg -i BGM_candidate_01_ov1a2b3c4d_xxx.ogg -codec:a libmp3lame -q:a 2 BGM_candidate_01_ov1a2b3c4d_xxx.mp3

オプション: --round n / --start-slot n / --library path / --role r / --min-duration s / --pages n /
            --list n / --count n / --no-exclude / --no-fallback（kl_freesound_download.py と同じ意味）

出力:
  BGM_candidate_{slot:02d}_ov{uuid先頭8桁}_{name}.{ext} を出力dirへ。
  /tmp/kl_bgm_credits/{stem}.meta.json と id_ov{8桁}.meta.json（CC BY は .credit.txt も）を書く。
  kl_bgm_library.py --add が拾う（source_id は "ov{8桁}"、source_url は Commons のファイルページ）。
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import kl_freesound_download as fs  # 重複除外・除外語・長さの下限の定義を共有（読み込むだけ。Freesound側は変更しない）

BASE_URL = "https://api.openverse.org/v1/audio/"
SOURCE = "wikimedia_audio"
SEEN_IDS_FILE = os.path.expanduser("~/.claude/scripts/.kl_openverse_seen_ids")
DAILY_FILE = os.path.expanduser("~/.claude/scripts/.kl_openverse_daily")
ALLOWED_FILETYPES = {"ogg", "oga", "ogx", "mp3", "wav", "flac"}  # ogx: Commons が Ogg 音声に付ける種別（中身は ogg/oga。2026-12-18 追加）。mid（MIDI）は音源でないので除外のまま
CREDITS_DIR = fs.CREDITS_DIR
USER_AGENT = "kagaku-life-bgm/1.0 (BGM candidate search)"

MAX_DURATION = 300
PAGE_SIZE = 20
DEFAULT_PAGES = 2
MIN_INTERVAL_SEC = 3.2        # 20回/分以内
DAILY_LIMIT = 200
CC0_PREFERENCE_WINDOW = 10
ALLOWED_LICENSES = {"cc0", "by"}
# category が入っている場合に落とすもの（Wikimedia の音声は category が null のことが多いので、null は通す）
REJECT_CATEGORIES = {"pronunciation", "sound_effect", "sound_effects", "audiobook", "podcast"}

_last_request = [0.0]
_request_count = [0]


def load_seen_ids() -> set:
    if not os.path.exists(SEEN_IDS_FILE):
        return set()
    with open(SEEN_IDS_FILE) as f:
        return set(line.strip() for line in f if line.strip())


def save_seen_ids(ids: set):
    os.makedirs(os.path.dirname(SEEN_IDS_FILE), exist_ok=True)
    with open(SEEN_IDS_FILE, "w") as f:
        f.write("\n".join(sorted(ids)))


def short_id(item: dict) -> str:
    return "ov" + re.sub(r"[^0-9a-f]", "", (item.get("id") or "").lower())[:8]


def license_kind(item: dict) -> str:
    lic = (item.get("license") or "").lower()
    if lic == "cc0":
        return "CC0"
    if lic == "by":
        return "CC BY"
    return "OTHER"


def license_label(item: dict) -> str:
    v = item.get("license_version") or ""
    return f"CC BY {v}".strip()


def duration_sec(item: dict) -> float:
    return float(item.get("duration") or 0) / 1000.0  # Openverse はミリ秒


def _throttle():
    wait = MIN_INTERVAL_SEC - (time.time() - _last_request[0])
    if wait > 0:
        time.sleep(wait)
    _last_request[0] = time.time()
    # 日次カウンタはファイルに持つ（実行をまたぐ）。形式: "YYYY-MM-DD 回数"
    today = time.strftime("%Y-%m-%d")
    n = 0
    try:
        d, c = open(DAILY_FILE).read().split()
        n = int(c) if d == today else 0
    except (OSError, ValueError):
        pass
    if n >= DAILY_LIMIT:
        sys.exit("Error: 匿名の日次上限（200回/日）に達したため中止します（明日やり直すか、OAuth2 登録を検討）")
    os.makedirs(os.path.dirname(DAILY_FILE), exist_ok=True)
    with open(DAILY_FILE, "w") as f:
        f.write(f"{today} {n + 1}")


def search(query: str, start_page: int, pages: int) -> tuple:
    """戻り値: (総ヒット数, 結果リスト)。長さは手元で絞る（API側の duration は粗いため）。"""
    total, results = None, []
    for p in range(start_page, start_page + pages):
        params = urllib.parse.urlencode({
            "q": query,
            "source": SOURCE,
            "license": "cc0,by",
            "license_type": "commercial",
            "page_size": PAGE_SIZE,
            "page": p,
        })
        _throttle()
        req = urllib.request.Request(f"{BASE_URL}?{params}", headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                sys.exit("Error: Openverse のレート制限（429）。しばらく待ってからやり直してください")
            if e.code in (400, 404):
                break  # ページ超過など
            raise
        if total is None:
            total = data.get("result_count", 0)
        page_results = data.get("results", [])
        results += page_results
        if not page_results or p >= data.get("page_count", p):
            break
    return total or 0, results


def choose(results, min_dur, seen_ids, lib_ids, lib_names, use_exclude):
    eligible = []
    skipped = {"既出": 0, "ライブラリ重複": 0, "環境音・声など": 0, "ライセンス": 0, "長さ": 0, "形式": 0}
    for s in results:
        sid = short_id(s)
        if sid in seen_ids:
            skipped["既出"] += 1
            continue
        nm = fs._normalize_name(s.get("title"))
        if sid in lib_ids or (nm and nm in lib_names):
            skipped["ライブラリ重複"] += 1
            continue
        if license_kind(s) == "OTHER":  # CC0 / CC BY 以外（by-sa・by-nc・pdm など）は使わない
            skipped["ライセンス"] += 1
            continue
        ft = (s.get("filetype") or os.path.splitext(s.get("url") or "")[1].lstrip(".")).lower()
        if not s.get("url") or ft not in ALLOWED_FILETYPES:
            skipped["形式"] += 1
            continue
        if license_kind(s) == "CC BY" and not (s.get("creator") or "").strip():
            skipped["ライセンス"] += 1  # 作者不明の CC BY はクレジットを書けない
            continue
        d = duration_sec(s)
        if d < min_dur or d > MAX_DURATION:
            skipped["長さ"] += 1
            continue
        if use_exclude:
            cat = (s.get("category") or "").lower()
            words = set(re.split(r"[^a-z0-9\-]+", (s.get("title") or "").lower()))
            words |= {(t.get("name") if isinstance(t, dict) else str(t)).lower() for t in s.get("tags") or []}
            genres = {str(g).lower() for g in s.get("genres") or []}
            if cat in REJECT_CATEGORIES or (words | genres) & fs.REJECT_WORDS:
                skipped["環境音・声など"] += 1
                continue
        eligible.append(s)
    return eligible, skipped


def pick(eligible):
    for s in eligible[:CC0_PREFERENCE_WINDOW]:
        if license_kind(s) == "CC0":
            return s
    return eligible[0] if eligible else None


def download(item: dict, output_dir: str, slot: int) -> str:
    ext = (item.get("filetype") or os.path.splitext(item["url"])[1].lstrip(".") or "ogg").lower()
    if ext == "ogx":
        ext = "ogg"
    safe = re.sub(r"[^\w\-]", "_", item.get("title") or "untitled")[:40]
    path = os.path.join(output_dir, f"BGM_candidate_{slot:02d}_{short_id(item)}_{safe}.{ext}")
    req = urllib.request.Request(item["url"], headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp, open(path, "wb") as f:
        f.write(resp.read())
    if ext != "mp3":
        # mp3 以外は、ボーカルQA（kl_bgm_qa.py は *.mp3 だけを見る）の前に mp3 へ変換する
        mp3 = os.path.splitext(path)[0] + ".mp3"
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vn", "-codec:a", "libmp3lame",
                            "-q:a", "2", mp3], capture_output=True)
        if r.returncode == 0 and os.path.exists(mp3):
            os.remove(path)
            return mp3
        print(f"    ⚠️  ffmpeg での mp3 変換に失敗: {path}（QA に通らないので手で変換してください）")
    return path


def write_sidecars(item: dict, filepath: str, role):
    os.makedirs(CREDITS_DIR, exist_ok=True)
    stem = os.path.splitext(os.path.basename(filepath))[0]
    kind = license_kind(item)
    meta = {
        "source": "openverse/wikimedia_audio",
        "source_id": short_id(item),
        "openverse_id": item.get("id"),
        "source_name": item.get("title"),
        "username": item.get("creator"),
        "license": kind,
        "license_url": item.get("license_url"),
        "license_verified": False,  # Openverse の申告のまま。出典ページで人が確認するまで False
        "duration": round(duration_sec(item), 2),
        "tags": [(t.get("name") if isinstance(t, dict) else str(t)) for t in item.get("tags") or []],
        "searched_role": role,
        "url": item.get("foreign_landing_url"),
        "file_url": item.get("url"),
    }
    credit_line = None
    if kind == "CC BY":
        credit_line = (f'🎵 Music: {item.get("title")} by {item.get("creator") or "unknown"} '
                       f'(Wikimedia Commons) — {license_label(item)}')
        meta["credit"] = credit_line
    for key in (stem, f"id_{short_id(item)}"):
        with open(os.path.join(CREDITS_DIR, f"{key}.meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        if credit_line:
            with open(os.path.join(CREDITS_DIR, f"{key}.credit.txt"), "w", encoding="utf-8") as f:
                f.write(credit_line)
    return credit_line


def parse_args(argv):
    with_value = {"--round", "--start-slot", "--library", "--role", "--min-duration", "--pages", "--list", "--count"}
    flags = {"--no-exclude", "--no-fallback"}
    opts = {k: False for k in flags}
    positional, i = [], 1
    while i < len(argv):
        a = argv[i]
        if a in with_value:
            if i + 1 >= len(argv):
                sys.exit(f"Error: {a} には値が必要です")
            opts[a] = argv[i + 1]
            i += 2
        elif a in flags:
            opts[a] = True
            i += 1
        elif a in ("-h", "--help"):
            print(__doc__)
            sys.exit(0)
        else:
            positional.append(a)
            i += 1
    if len(positional) < 2 or len(positional) > 4:
        sys.exit("Usage: kl_openverse_download.py <q1> [q2] [q3] <output_dir> [--role r] [--round n] "
                 "[--start-slot n] [--library path] [--min-duration s] [--pages n] [--list n] [--count n]")
    opts["queries"], opts["output_dir"] = positional[:-1], positional[-1]
    return opts


def main():
    o = parse_args(sys.argv)
    queries = o["queries"]
    role_opt = o.get("--role")
    if role_opt and role_opt not in fs.ROLE_MIN_DURATION:
        sys.exit(f"Error: --role は intro/main/outro のいずれか（指定: {role_opt}）")
    roles = [role_opt] * len(queries) if role_opt else \
        (fs.DEFAULT_ROLES_FOR_3 if len(queries) == 3 else [None] * len(queries))
    round_n = int(o.get("--round") or 0)
    start_slot = int(o.get("--start-slot") or 1)
    pages = int(o.get("--pages") or DEFAULT_PAGES)
    list_n = int(o["--list"]) if o.get("--list") else 0
    count = max(1, int(o.get("--count") or 1))
    use_exclude = not o["--no-exclude"]
    output_dir = o["output_dir"]

    seen_ids = load_seen_ids()
    lib_ids, lib_names = fs.load_library_fingerprints(os.path.expanduser(o.get("--library") or fs.DEFAULT_LIBRARY_JSON))
    print(f"Library fingerprints: {len(lib_ids)} ids, {len(lib_names)} names / ov既出: {len(seen_ids)}件")
    if not list_n:
        os.makedirs(output_dir, exist_ok=True)

    downloaded = []
    for i, query in enumerate(queries):
        slot, role = start_slot + i, roles[i]
        min_dur = float(o["--min-duration"]) if o.get("--min-duration") else \
            fs.ROLE_MIN_DURATION.get(role, fs.DEFAULT_MIN_DURATION)
        start_page = 1 + round_n * pages
        print(f"[{slot}] {role or '-'}: '{query}'（{min_dur:.0f}〜{MAX_DURATION}秒, source={SOURCE}, "
              f"page {start_page}〜{start_page + pages - 1}）")
        total, results = search(query, start_page, pages)
        eligible, skipped = choose(results, min_dur, seen_ids, lib_ids, lib_names, use_exclude)
        short_fallback = False
        if not eligible and min_dur > fs.DEFAULT_MIN_DURATION and not o["--no-fallback"]:
            print(f"    {min_dur:.0f}秒以上の候補なし（総ヒット{total}件）→ {fs.DEFAULT_MIN_DURATION}秒以上に緩めます（取得済みの結果から再選別）")
            eligible, skipped = choose(results, fs.DEFAULT_MIN_DURATION, seen_ids, lib_ids, lib_names, use_exclude)
            short_fallback = True
        n_cc0 = sum(license_kind(s) == "CC0" for s in eligible)
        print(f"    総ヒット {total}件 / 取得 {len(results)}件 → 候補 {len(eligible)}件（CC0 {n_cc0}）"
              f" / 除外 {', '.join(f'{k}{v}' for k, v in skipped.items() if v) or 'なし'}")

        if list_n:
            for s in eligible[:list_n]:
                print(f"      - [{license_kind(s)}] {(s.get('title') or '')[:50]} ({duration_sec(s):.0f}s) "
                      f"{short_id(s)} {s.get('foreign_landing_url')}")
            continue

        chosen = []
        for _ in range(count):
            c = pick([e for e in eligible if e not in chosen])
            if c:
                chosen.append(c)
        if not chosen:
            print(f"    No new results for '{query}'（--round を上げるか、語を変えてください）")
            continue
        for item in chosen:
            path = download(item, output_dir, slot)
            seen_ids.add(short_id(item))
            print(f"    {item.get('title')} ({duration_sec(item):.1f}s) [{license_kind(item)}]")
            if short_fallback or duration_sec(item) < min_dur:
                print(f"    ⚠️  短い曲（{min_dur:.0f}秒未満）。ループして使うので、つなぎ目を聴いて確認してください")
            print(f"    Saved: {os.path.basename(path)}")
            credit = write_sidecars(item, path, role)
            print(f"    ⚠️  ライセンスは Openverse の申告のまま（未検証）。採用前に出典ページで確認: {item.get('foreign_landing_url')}")
            if not path.lower().endswith(".mp3"):
                print("    ⚠️  mp3 ではありません。採用が決まったら ffmpeg で mp3 に変換してください（docs/bgm.md）")
            if credit:
                print("    ⚠️  CC BY — 概要欄へのクレジットが必要です:")
                print(f"    {credit}")
        downloaded.append(query)

    if list_n:
        return
    save_seen_ids(seen_ids)
    print(f"\n{len(downloaded)}/{len(queries)} queries downloaded to: {output_dir}")
    if len(downloaded) < len(queries):
        print("Warning: fewer tracks than expected. Try different queries or --round.")
        sys.exit(1)


if __name__ == "__main__":
    main()
