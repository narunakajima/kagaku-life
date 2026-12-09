#!/usr/bin/env python3
"""外部リサーチ用: 対象チャンネルの直近N本（既定50）と登録者数を YouTube Data API で取得して保存する（案件 2026-12-09-004）。

使うのは channels.list / playlistItems.list / videos.list だけ（各1ユニット。search.list は使わない＝100ユニットの呼び出しなし）。
キーは環境変数 YOUTUBE_API_KEY_KL（kl_news_scan.py と同じ）。無料枠は1日10,000ユニット。20チャンネル×50本で約 20+20+20 ユニット程度。
対象チャンネルと KL 自身のチャンネルIDは data/external_channels.json（セッション側で追加・変更する）。

  python3 kl_yt_external.py --dry-run            # 対象と見込みユニット数だけ表示（API を呼ばない）
  python3 kl_yt_external.py [--n 50] [--only 名前の一部] [--out data/external/yt_YYYY-MM-DD.json]

保存形式（data/external/yt_日付.json）:
  fetched_at, units_used, channels: [{id, name, layer, status, kl_closeness, is_kl, subscribers, subscribers_hidden, total_views, video_count,
     uploads_playlist, videos: [{id, title, published, views, likes, comments, duration_sec, is_short(<=180秒の推定), age_days}], error}]
人気順は使わず、投稿の新しい順に直近N本を取る（外れた回も残すため）。登録者数は取得日の値（subscribers_hidden=True なら非公開）。
Shorts 判定は長さ180秒以下の推定（API に直接の区別はない）。公開7日未満の動画は age_days で後から外す。
取得結果は取得時点の累積値で、古い動画ほど有利。広告配信の疑い（高評価率の極端な低さ）は likes/views で後から見る。
"""
import argparse
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "data" / "external_channels.json"
OUT_DIR = ROOT / "data" / "external"
API = "https://www.googleapis.com/youtube/v3/"
SHORT_MAX_SEC = 180


class ApiError(Exception):
    pass


class Client:
    def __init__(self, key: str):
        self.key = key
        self.units = 0

    def get(self, path: str, params: dict) -> dict:
        url = API + path + "?" + urllib.parse.urlencode(dict(params, key=self.key))
        self.units += 1                       # channels / playlistItems / videos はいずれも1ユニット
        try:
            return json.loads(urllib.request.urlopen(url, timeout=30).read())
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode("utf-8", "replace"))["error"].get("message", "")[:80]
            except Exception:  # noqa: BLE001
                msg = ""
            raise ApiError(f"HTTP {e.code} {msg}") from e
        except Exception as e:  # noqa: BLE001
            raise ApiError(f"{type(e).__name__}: {str(e)[:60]}") from e


def parse_duration(s: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def load_config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def targets(cfg: dict) -> list:
    out = [dict(c, is_kl=False) for c in cfg.get("channels", [])]
    if cfg.get("kl_channel_id") or cfg.get("kl_channel_handle"):
        out.append({"id": cfg.get("kl_channel_id", ""), "handle": cfg.get("kl_channel_handle", ""), "name": "くらしを変える科学（KL）",
                    "layer": "KL", "status": "active", "kl_closeness": "", "is_kl": True})
    return out


def fetch_channel(cl: Client, t: dict, n: int) -> dict:
    res = dict(t, subscribers=None, subscribers_hidden=None, total_views=None, video_count=None, uploads_playlist="", videos=[], error="")
    try:
        params = {"part": "snippet,statistics,contentDetails"}
        if t.get("id"):
            params["id"] = t["id"]
        else:
            params["forHandle"] = t["handle"]
        items = cl.get("channels", params).get("items", [])
        if not items:
            raise ApiError("チャンネルが見つからない（id / handle を確認）")
        ch = items[0]
        st = ch.get("statistics", {})
        res["id"] = ch["id"]
        res["title_on_youtube"] = ch.get("snippet", {}).get("title", "")
        res["subscribers_hidden"] = bool(st.get("hiddenSubscriberCount"))
        res["subscribers"] = None if res["subscribers_hidden"] else int(st.get("subscriberCount", 0))
        res["total_views"] = int(st.get("viewCount", 0))
        res["video_count"] = int(st.get("videoCount", 0))
        pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        res["uploads_playlist"] = pl
        ids, token = [], None
        while len(ids) < n:
            p = {"part": "contentDetails", "playlistId": pl, "maxResults": min(50, n - len(ids))}
            if token:
                p["pageToken"] = token
            r = cl.get("playlistItems", p)
            ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
            token = r.get("nextPageToken")
            if not token:
                break
        today = datetime.now(timezone.utc)
        for i in range(0, len(ids), 50):
            r = cl.get("videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(ids[i:i + 50])})
            for v in r.get("items", []):
                s, c = v.get("statistics", {}), v.get("contentDetails", {})
                pub = v["snippet"]["publishedAt"]
                dur = parse_duration(c.get("duration", ""))
                res["videos"].append({
                    "id": v["id"], "title": v["snippet"]["title"], "published": pub[:10], "views": int(s.get("viewCount", 0)),
                    "likes": int(s["likeCount"]) if "likeCount" in s else None,
                    "comments": int(s["commentCount"]) if "commentCount" in s else None,
                    "duration_sec": dur, "is_short": 0 < dur <= SHORT_MAX_SEC,
                    "age_days": (today - datetime.fromisoformat(pub.replace("Z", "+00:00"))).days})
        res["videos"].sort(key=lambda v: v["published"], reverse=True)
    except (ApiError, KeyError, ValueError, TypeError) as e:   # 応答の欠損でも他チャンネルの取得を続ける
        res["error"] = f"{type(e).__name__}: {e}"
    return res


def main():
    ap = argparse.ArgumentParser(description="外部チャンネルの直近N本と登録者数を取得（Data API、search.list なし）")
    ap.add_argument("--n", type=int, default=50, help="1チャンネルあたりの本数（既定50）")
    ap.add_argument("--only", help="名前に含まれる文字列で絞る")
    ap.add_argument("--dry-run", action="store_true", help="API を呼ばず、対象と見込みユニット数だけ表示")
    ap.add_argument("--out", help="保存先（既定 data/external/yt_日付.json）")
    a = ap.parse_args()
    ts = [t for t in targets(load_config()) if not a.only or a.only in t.get("name", "")]
    est = sum(1 + 2 * ((a.n + 49) // 50) for _ in ts)   # channels 1 + playlistItems のページ数 + videos のページ数
    print(f"対象 {len(ts)}チャンネル × 直近{a.n}本。見込み {est} ユニット（1日の無料枠 10,000）")
    if not ts:
        print("対象がありません（data/external_channels.json を確認）")
        return
    if a.dry_run:
        for t in ts:
            print(f"  [{t.get('layer')}/{t.get('status')}] {t.get('name')} {t.get('id') or t.get('handle')}")
        return
    key = os.environ.get("YOUTUBE_API_KEY_KL", "")
    if not key:
        raise SystemExit("YOUTUBE_API_KEY_KL が未設定です")
    cl = Client(key)
    chans = []
    for t in ts:
        r = fetch_channel(cl, t, a.n)
        chans.append(r)
        print(f"  {r['name']}: " + (f"エラー {r['error']}" if r["error"] else f"登録者 {r['subscribers']} 動画{len(r['videos'])}本"))
    out = Path(a.out) if a.out else OUT_DIR / f"yt_{date.today().isoformat()}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"fetched_at": datetime.now().replace(microsecond=0).isoformat(), "n": a.n, "units_used": cl.units,
                               "channels": chans}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"保存: {out}（{cl.units} ユニット使用）")


if __name__ == "__main__":
    main()
