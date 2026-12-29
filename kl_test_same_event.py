#!/usr/bin/env python3
"""制作済みの回と同じ事件のゲート（kl_news_scan.same_event_episode）の試験。読むだけで、保存・課金はしない。"""
import sys

import kl_news_scan as k

CASES = [
    ("kl071（仕事中に「結婚式」を企画したAIたち）と同一の事件・レポートを扱った重複候補", "kl071"),
    ("kl033 と全く同一の発表であり完全重複。", "kl033"),
    ("kl053（人型ロボ6台）と同一事象・同一ニュースの重複ネタ", "kl053"),
    ("kl055 とテーマおよび現場（羽田空港）が完全に重複している。", ""),
    ("kl047 と同じ発表の続報で、出荷後の結果を扱う", ""),
    ("kl022 と似ているが、同じ論文ではない", ""),
    ("kl023 と病気は同じだが、全く新しい機序。", ""),
    ("他媒体と同一の発表", ""),
    ("", ""),
]
ng = 0
for note, want in CASES:
    got = k.same_event_episode({"deja_vu_note": note})
    ok = got == want
    ng += not ok
    print("OK" if ok else "NG", repr(note[:40]), "→", repr(got))
items = k.load_candidates()["items"]
used = k.used_source_urls(items)
print("\n実データで該当する候補:")
for c in items:
    if k.same_event_episode(c):
        print(f"  {c['id']} {c.get('status')} {c['title'][:40]} | {k.gate_reasons(c, used)}")
sys.exit(1 if ng else 0)
