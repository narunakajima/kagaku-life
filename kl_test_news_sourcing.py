#!/usr/bin/env python3
"""ネタ探しの改善（2026-12-02、編集長の提案 案1＋案2）の試験。ネットワーク・Gemini は使わない（ファイルも書かない）。
  python3 kl_test_news_sourcing.py
"""
from datetime import datetime, timedelta

import kl_news_scan as k

ok = True


def check(name, cond):
    global ok
    print(("OK  " if cond else "NG  ") + name)
    ok = ok and cond


today = datetime.now().date()


def ago(n):
    return (today - timedelta(days=n)).isoformat()


# --- 公式・学術誌・プレスの取り置き ---
check("取り置き: 15件→5件、30件→10件、7件→2件", (k.official_reserve_n(15), k.official_reserve_n(30), k.official_reserve_n(7)) == (5, 10, 2))
media = [{"id": f"m{i}", "source_kind": "media"} for i in range(40)]
off = [{"id": f"o{i}", "source_kind": ["official", "journal", "press"][i % 3]} for i in range(15)]
cut = k.reserve_cut(media + off, 30)
check("reserve_cut: 報道が先に並んでいても30件中10件は公式・学術・プレス", len(cut) == 30 and sum(1 for p in cut if k.is_official_kind(p)) == 10)
check("reserve_cut: 残り20件は元の順（報道の先頭から）", [p["id"] for p in cut if not k.is_official_kind(p)] == [f"m{i}" for i in range(20)])
cut2 = k.reserve_cut(media + off[:2], 30)
check("reserve_cut: 公式が足りなければ残りの枠に回す（2件＋報道28件）", len(cut2) == 30 and sum(1 for p in cut2 if k.is_official_kind(p)) == 2)
check("reserve_cut: 候補が枠より少なければ全部", len(k.reserve_cut(media[:5] + off[:3], 30)) == 8)

# --- select_for_scoring の取り置き ---
todo = [{"id": f"g{i}", "title": f"ヒューマノイド 記事{i}", "summary": "", "source_kind": "media", "published": ago(1),
         "gnews_link": "x", "outlet": f"媒体{i}", "sources": [f"媒体{i}"]} for i in range(20)]
todo += [{"id": f"f{i}", "title": f"Humanoid robot paper {i}", "summary": "", "source_kind": "journal", "published": ago(2), "url": f"https://nature.com/{i}"}
         for i in range(6)]
sel = k.select_for_scoring(todo, [], 15, verbose=False, official_reserve=5)
check("select_for_scoring: 15件中5件が学術誌（取り置き）", len(sel) == 15 and sum(1 for p in sel if k.is_official_kind(p)) == 5)
sel0 = k.select_for_scoring(todo, [], 15, verbose=False)
check("select_for_scoring: 取り置きなし（従来）は日本語の報道が先", sum(1 for p in sel0 if k.is_official_kind(p)) == 0)

# --- 旬切れ（本文の日付） ---
p1 = {"id": "a", "title": "空きっ腹でも頭のキレは落ちなかった", "summary": "ザルツブルク大学らにより、2025年11月3日付で学術誌『Psychological Bulletin』に掲載されました。"}
d, snip = k.text_topic_date(p1)
check("本文の日付: 「2025年11月3日付で学術誌」を読む", d is not None and d.isoformat() == "2025-11-03")
p2 = {"id": "b", "title": "新製品", "summary": "2099年12月20日(日)から発売します。"}
check("本文の日付: 未来の日付は使わない", k.text_topic_date(p2)[0] is None)
p3 = {"id": "c", "title": "x", "summary": "11月30日に発表しました"}
check("本文の日付: 年の無い日付は使わない（誤って外さない）", k.text_topic_date(p3)[0] is None)
p4 = {"id": "d", "title": "x", "summary": "The study was published in Nature on March 5, 2025."}
check("本文の日付: 英語の published ... on Month D, YYYY", (k.text_topic_date(p4)[0] or "").__str__() == "2025-03-05")
fr = k.topic_stale_free([p1, p3], [])
check("topic_stale_free: 古い日付の記事だけ外す", list(fr) == ["a"] and fr["a"].startswith(k.TOPIC_STALE_REASON))

# --- 旬切れ（採点済みの同じ話題） ---
old_c = {"id": "old1", "title": "寝室の空気清浄機で血糖値が下がる 研究", "announced_on": ago(40), "published": ago(40), "status": "available"}
same = {"id": "p_same", "title": "寝室の空気清浄機で血糖値が下がる 研究", "summary": ""}
diff = {"id": "p_diff", "title": "ウェイモ 新しい都市で運行開始", "summary": ""}
dup = {"id": "p_dup", "title": "まったく別の見出し", "summary": "", "dup_ids": ["old1"]}
st = k.stale_by_known_topic([same, diff, dup], [old_c])
check("採点済みの同じ話題（見出しが同じ）で初出40日前 → 旬切れ", "p_same" in st)
check("dup_ids で同じ話題 → 旬切れ", "p_dup" in st)
check("別の話題は外さない", "p_diff" not in st)
fresh_c = dict(old_c, id="new1", announced_on=ago(3), published=ago(3))
check("同じ話題でも初出が新しければ外さない", not k.stale_by_known_topic([same], [fresh_c]))

# --- 予備採点の topic_date ---
j = {"life_relevance": 4, "work_relevance": 3, "audience_fit": 4}
check("予備採点: topic_date が空なら通す", k.prelim_decision(dict(j, topic_date=""))[0] is True)
check("予備採点: topic_date が10日前なら通す", k.prelim_decision(dict(j, topic_date=ago(10)))[0] is True)
r = k.prelim_decision(dict(j, topic_date=ago(30)))
check("予備採点: topic_date が30日前なら旬切れで落とす", r[0] is False and r[1].startswith(k.TOPIC_STALE_REASON))
check("予備採点: 読めない日付は通す", k.prelim_decision(dict(j, topic_date="不明"))[0] is True)
check("予備採点: 理由の集計キー", k._reason_key(r[1]) == k.TOPIC_STALE_REASON)

# --- 週次の件数 ---
k.WEEKLY_MODE = True
check("週次: 本採点の上限30・予備採点80件", k.full_score_max() == 30 and k.prelim_check_count(30) == 80)
k.WEEKLY_MODE = False
check("毎晩方式: 本採点の上限7・予備採点は --top のまま", k.full_score_max() == 7 and k.prelim_check_count(30) == 30)

# --- 記事の中のリンクの判定 ---
media_set = {"itmedia.co.jp", "nikkei.com"}
A = "www.itmedia.co.jp"


def sc(url, text="", ctx="", anchors=None, brands=None):
    return k.article_link_score(url, text, ctx, A, anchors or [], brands or [], media_set)


check("リンク: DOI は採用", sc("https://doi.org/10.1038/s41586-026-01234-5", "論文")[2])
check("リンク: 学術誌の論文ページは採用", sc("https://www.nature.com/articles/s41586-026-01234-5")[2])
check("リンク: 大学のプレスは採用", sc("https://www.osaka-u.ac.jp/ja/news/research/2026/12/01001", "研究成果")[2])
check("リンク: 発表元の名前のドメイン（waymo.com の記事）は採用", sc("https://waymo.com/blog/2026/11/new-city", "公式ブログ", brands=["waymo"])[2])
check("リンク: 発表元のトップページは採用しない", not sc("https://waymo.com/", "Waymo", brands=["waymo"])[2])
check("リンク: 同じサイトの中は採用しない", not sc("https://www.itmedia.co.jp/news/articles/2612/01/news001.html", "関連記事")[2])
check("リンク: 他の報道サイトは採用しない", not sc("https://www.nikkei.com/article/DGX123", "日経の記事", anchors=["ウェイモ"])[2])
check("リンク: PR配信は採用しない", not sc("https://prtimes.jp/main/html/rd/p/000000001.000001.html", "プレスリリース", anchors=["ウェイモ"])[2])
check("リンク: X（旧Twitter）は採用しない", not sc("https://x.com/someone/status/1", "投稿", brands=["someone"])[2])
check("リンク: 名前も学術の印も無い会社のページは、固有の語＋発表の語があるときだけ採用",
      sc("https://www.yaskawa.co.jp/newsrelease/2026/12345", "安川電機のニュースリリース", anchors=["安川電機"])[2]
      and not sc("https://www.yaskawa.co.jp/newsrelease/2026/12345", "こちら")[2])
check("リンク: 報道側のドメインでも発表元の名前と合えば採用（企業のニュースルームがGoogleニュースの媒体に出る）",
      k.article_link_score("https://blogs.nvidia.com/blog/2026/12/01/genesis/", "NVIDIA の公式ブログ", "", A, [], ["nvidia"], {"nvidia.com"})[2])
check("ブランド: 見出しと固有の語から英字の語", "waymo" in k.candidate_brands({"title": "Waymo halts service", "jp_title_anchor": ["ウェイモ", "Waymo"]}))

# --- 見つけた資料の足し方と確認の扱い ---
c = {"id": "z", "primary_sources": [{"kind": "official_page", "url": "https://example.com/guess", "what_it_states": "…"}]}
k.apply_found_sources(c, [{"kind": "paper", "url": "https://doi.org/10.1/abc", "found_by": "article-link"}])
check("足し方: 見つけた資料が先頭、採点のAIのURLは hint", c["primary_sources"][0]["found_by"] == "article-link"
      and c["primary_sources"][1].get("hint") is True and c["primary_sources"][1]["what_it_states"] == "…")
c2 = {"id": "y", "primary_sources": [{"kind": "official_page", "url": "https://waymo.com/blog/x"}]}
k.apply_found_sources(c2, [{"kind": "official_page", "url": "https://waymo.com/blog/x/", "found_by": "article-link"}])
check("足し方: 採点のAIと同じURLなら重ねず印だけ", len(c2["primary_sources"]) == 1 and c2["primary_sources"][0]["found_by"] == "article-link"
      and not c2["primary_sources"][0].get("hint"))
check("確認: 記事内リンクは開ければ固有の語が無くても確認済み", k.effective_ok({"ok": True, "anchor_hit": False, "found_by": "article-link"}) is True)
check("確認: トップへの転送は記事内リンクでも確認済みにしない", k.effective_ok({"ok": True, "redirected_to_top": True, "found_by": "article-link"}) is None)
check("確認: 採点のAIのURLは従来どおり（固有の語が無ければ要確認）", k.effective_ok({"ok": True, "anchor_hit": False}) is None)

# --- 週ごとの数字（ファイルは書かない） ---
mon = k._week_start(today)
items = [
    {"id": "s1", "title": "a", "scored_at": mon.isoformat(), "announced_on": mon.isoformat(), "published": mon.isoformat(),
     "status": "available", "verifiability": 5, "life_relevance": 5, "work_relevance": 3, "audience_fit": 4, "wonder": 4, "promise": 4,
     "primary_verified": True, "source_kind": "journal", "tangible": 3},
    {"id": "s2", "title": "b", "scored_at": mon.isoformat(), "announced_on": (mon - timedelta(days=30)).isoformat(),
     "published": mon.isoformat(), "status": "available", "verifiability": 5, "life_relevance": 5, "audience_fit": 4, "wonder": 5,
     "promise": 4, "source_kind": "media"},
    {"id": "s3", "title": "c", "scored_at": (mon - timedelta(days=7)).isoformat(), "status": "available"},
]
m = k.weekly_metrics(items, mon, pool_n=100)
check("週の数字: 今週の採点2件・旬切れ1件(50%)・ゲート通過1・本命1・確認済み50%・公式1",
      (m["scored"], m["stale_at_scoring"], m["stale_at_scoring_pct"], m["gate_pass"], m["honmei_wonder4"], m["primary_verified_pct"], m["scored_official"])
      == (2, 1, 50, 1, 1, 50, 1))
check("週の数字: 1行の表示", "本採点 2件" in k.weekly_metrics_line(m) and "驚き4以上の本命 1" in k.weekly_metrics_line(m))

print("\nALL OK" if ok else "\nFAILED")
raise SystemExit(0 if ok else 1)
