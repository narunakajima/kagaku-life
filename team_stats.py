#!/usr/bin/env python3
"""チームの目標（視聴者の獲得・高評価の獲得）の月次評価用に、動画ごとの再生・高評価・コメント数を取る。

Reporting API の集計（kl_analytics_report.py）には高評価の数が無いため、
YouTube Data API（videos.list の statistics）で補う。認証はコメント返信用のスクリプトのものを流用する。
編集長（kl-manager）の月次評価（/kl-analytics の「チーム評価」）で使う。

  /usr/bin/python3 team_stats.py                       # 全動画（新しい順）
  /usr/bin/python3 team_stats.py --since 2026-10-01    # 公開日で絞る
  /usr/bin/python3 team_stats.py --json

数値は取得した時点の累計。公開からの日数（age_days）が違う動画どうしは、そのまま比べない。

コメント数（2026-12-10〜、11月評価の提案6）: statistics.commentCount はチャンネル自身の固定コメント・返信も数えるため、
11月は20件の大半が自分のコメントだった。commentThreads を全件読み、チャンネル自身（OWN_CHANNEL_ID）の投稿を除いた
視聴者のコメント数（返信を含む）を「コメント」に出す。自分の分は comments_own、statistics の値は comments_total に残す。
commentThreads が読めなかったときは、視聴者の数を出さず statistics の値を「(総数)」として出す。
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def kl_service():
    from kl_comment_reply import youtube
    return youtube()


def kl_episode_map() -> dict:
    """動画ID → (エピソード, 本編/Shorts)。"""
    out = {}
    for path in sorted((ROOT / "episodes").glob("kl*.json")):
        try:
            ep = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        for key, kind in (("youtube_url", "本編"), ("shorts_url", "Shorts")):
            m = re.search(r"(?:youtu\.be/|v=|shorts/)([\w-]{11})", ep.get(key) or "")
            if m:
                out[m.group(1)] = (path.stem, kind)
    return out


OWN_CHANNEL_ID = "UCj5pDosl_4FiaZ_NdNg7IcA"

# (表示名, 認証, 動画ID→エピソードの対応, チャンネルID)
CHANNELS = [
    ("幸せな未来のサイエンス", kl_service, kl_episode_map, OWN_CHANNEL_ID),
]


def comment_counts(yt, channel_id: str) -> dict:
    """動画ID → {"viewer": 視聴者のコメント数（返信を含む）, "own": チャンネル自身の数}。
    allThreadsRelatedToChannelId で全スレッドを読む。返信が切れているスレッドは comments.list で読み足す。"""
    out = {}

    def add(vid, sn):
        c = out.setdefault(vid, {"viewer": 0, "own": 0})
        own = (sn.get("authorChannelId") or {}).get("value") == channel_id
        c["own" if own else "viewer"] += 1

    token = None
    while True:
        r = yt.commentThreads().list(part="snippet,replies", allThreadsRelatedToChannelId=channel_id,
                                     maxResults=100, textFormat="plainText", pageToken=token).execute()
        for th in r.get("items", []):
            top = th["snippet"]["topLevelComment"]["snippet"]
            vid = th["snippet"].get("videoId") or top.get("videoId")
            if not vid:
                continue  # チャンネルへのコメント（動画に付いていない）
            add(vid, top)
            replies = th.get("replies", {}).get("comments", [])
            if th["snippet"].get("totalReplyCount", 0) > len(replies):
                replies, rt = [], None
                while True:
                    rr = yt.comments().list(part="snippet", parentId=th["id"], maxResults=100,
                                            textFormat="plainText", pageToken=rt).execute()
                    replies += rr.get("items", [])
                    rt = rr.get("nextPageToken")
                    if not rt:
                        break
            for x in replies:
                add(vid, x["snippet"])
        token = r.get("nextPageToken")
        if not token:
            return out


def uploads(yt) -> list:
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    playlist = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=50,
                                    pageToken=token).execute()
        ids += [it["contentDetails"]["videoId"] for it in r.get("items", [])]
        token = r.get("nextPageToken")
        if not token:
            return ids


def stats(yt, ids: list) -> list:
    rows = []
    for i in range(0, len(ids), 50):
        r = yt.videos().list(part="snippet,statistics,status", id=",".join(ids[i:i + 50])).execute()
        rows += r.get("items", [])
    return rows


def collect(since: str) -> list:
    now = datetime.now(timezone.utc)
    out = []
    for label, service, mapper, channel_id in CHANNELS:
        try:
            yt = service()
        except Exception as e:  # 認証できないチャンネルは飛ばし、理由を残す
            print(f"警告: {label} の認証に失敗したため飛ばします: {e}", file=sys.stderr)
            continue
        epmap = mapper()
        try:
            ccount = comment_counts(yt, channel_id)
        except Exception as e:  # noqa: BLE001  コメントが読めなくても再生・高評価は出す
            print(f"警告: {label} のコメントを読めなかったため、コメントは総数（自分の分を含む）で出します: {e}",
                  file=sys.stderr)
            ccount = None
        for v in stats(yt, uploads(yt)):
            sn, st = v["snippet"], v.get("statistics", {})
            published = v.get("status", {}).get("publishAt") or sn.get("publishedAt", "")
            if since and published[:10] < since:
                continue
            pub_dt = datetime.fromisoformat(published.replace("Z", "+00:00")) if published else now
            if pub_dt > now:
                continue  # 公開予約中
            views = int(st.get("viewCount", 0))
            likes = int(st.get("likeCount", 0))
            episode, kind = epmap.get(v["id"], ("", ""))
            out.append({
                "channel": label, "video_id": v["id"], "episode": episode, "kind": kind,
                "title": sn.get("title", ""), "published": published[:10],
                "published_at": published,  # 2026-11-16: 時刻まで（UTC, RFC3339）。公開日時の裏取り用
                "age_days": (now - pub_dt).days, "views": views, "likes": likes,
                "like_rate": round(likes / views, 4) if views else None,
                # comments = 視聴者のコメント（チャンネル自身を除く）。読めなかったときは None
                "comments": ccount.get(v["id"], {}).get("viewer", 0) if ccount is not None else None,
                "comments_own": ccount.get(v["id"], {}).get("own", 0) if ccount is not None else None,
                "comments_total": int(st.get("commentCount", 0)),
            })
    return sorted(out, key=lambda r: r["published"], reverse=True)


def main() -> None:
    p = argparse.ArgumentParser(description="動画ごとの再生・高評価・コメント数")
    p.add_argument("--since", default="", help="公開日 YYYY-MM-DD 以降に絞る")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    rows = collect(args.since)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    print("| チャンネル | 回 | 種類 | 公開日 | 日数 | 再生 | 高評価 | 高評価率 | コメント（視聴者） | 自分 | タイトル |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        rate = "-" if r["like_rate"] is None else f"{r['like_rate']:.1%}"
        cm = f"{r['comments_total']}(総数)" if r["comments"] is None else r["comments"]
        own = "-" if r["comments_own"] is None else r["comments_own"]
        print(f"| {r['channel']} | {r['episode'] or '-'} | {r['kind'] or '-'} | {r['published']} | {r['age_days']} | "
              f"{r['views']} | {r['likes']} | {rate} | {cm} | {own} | {r['title'][:40]} |")
    if rows and rows[0]["comments"] is not None:
        print(f"\nコメント: 視聴者 {sum(r['comments'] for r in rows)} 件（チャンネル自身の {sum(r['comments_own'] for r in rows)} 件を除く。"
              f"statistics の総数 {sum(r['comments_total'] for r in rows)} 件）")


if __name__ == "__main__":
    main()
