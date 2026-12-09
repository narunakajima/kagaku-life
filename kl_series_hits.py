#!/usr/bin/env python3
"""news_candidates.json に series_candidate_info を当てた該当件数（読み取りのみ。ファイルは書かない）。
  python3 kl_series_hits.py
"""
import json
import sys
from collections import Counter
import kl_news_scan as k

if len(sys.argv) > 1:      # 試行期間の系列を確かめる用: python3 kl_series_hits.py 2026-12-29
    k._today = lambda: sys.argv[1]

d = json.load(open(k.BASE_DIR / "news_candidates.json", encoding="utf-8"))
cands = d if isinstance(d, list) else d.get("items", [])
cnt = Counter()
for c in cands:
    if not isinstance(c, dict):
        continue
    si = k.series_candidate_info(c)
    if si:
        cnt[si["series_id"]] += 1
        print(si["series_id"], "|", c.get("genre"), "|", c.get("title", "")[:60], "|", "・".join(si["milestones"]))
    ob = k.series_observe_info(c)
    if ob:
        cnt["observe:" + ob["series_id"]] += 1
        print("OBSERVE", ob["series_id"], "|", c.get("genre"), "|", c.get("title", "")[:60], "|", ob["target"])
print("候補総数", len(cands), dict(cnt))
