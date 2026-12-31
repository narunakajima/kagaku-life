"""エマの「見たい」による本命の入口と、英語の検索語（海外の報道数の不具合の直し）の試験（2026-12-31）。課金・通信・書き込みなし。"""
import kl_news_scan as k

n_ng = 0


def ok(name, cond):
    global n_ng
    n_ng += not cond
    print(("OK  " if cond else "NG  ") + name)


def cand(**kw):
    c = {"id": "t", "title": "t", "wonder": 3, "buzz_measured": 3, "prior_art": {"version": k.PRIOR_ART_VERSION, "status": "not_realized"}, "emma_gate": W}
    c.update(kw)
    return c


W = {"verdict": "見たい", "known": "いいえ", "reason": "r"}
k._today = lambda: "2027-01-05"
ok("見たい・知らなかった → 本命", k.honmei_strong(cand()))
ok("記録が無ければ本命にしない", not k.honmei_strong(cand(emma_gate=None)))
ok("見たくない → 本命にしない", not k.honmei_strong(cand(emma_gate=dict(W, verdict="見たくない"))))
ok("もう知ってる → 本命にしない", not k.honmei_strong(cand(emma_gate=dict(W, known="はい"))))
ok("驚き2では本命にしない", not k.honmei_strong(cand(wonder=2)))
ok("注目度2・未計測では本命にしない", not k.honmei_strong(cand(buzz_measured=2)) and not k.honmei_strong(cand(buzz_measured=None)))
ok("先例が未確認・実現済みなら本命にしない", not k.honmei_strong(cand(prior_art=None))
   and not k.honmei_strong(cand(prior_art={"version": k.PRIOR_ART_VERSION, "status": "realized"})))
ok("驚き4以上は、エマの記録に関係なく従来どおり本命", k.honmei_strong(cand(wonder=4, emma_gate=dict(W, verdict="見たくない"))))
ok("下書きに判定待ちが出る", any("エマの判定待ち" in x for x in k.prior_art_lines(cand(emma_gate=None))))
k._today = lambda: "2027-02-15"
ok("期限の当日は働く", k.honmei_strong(cand()))
k._today = lambda: "2027-02-16"
ok("期限後は働かない", not k.honmei_strong(cand()) and not any("エマ" in x for x in k.prior_art_lines(cand())))

ok("日本語だけの検索語は、英語の検索語が要る", k.needs_en_query({"jp_news_query": "AI 医療アドバイス"}))
ok("英語の固有名があれば要らない（従来どおり）", not k.needs_en_query({"jp_news_query": "Plaud One"}))
ok("一度付けたら繰り返さない", not k.needs_en_query({"jp_news_query": "日本大学 角膜", "en_query_at": "2026-12-31"}))
ok("2語以上なら使える", k.valid_en_query("AI chatbots medical advice", ["chatbots", "medical"])[0] == "AI chatbots medical advice")
ok("広すぎる語は使わない", k.valid_en_query("AI", ["AI"]) == ("", []) and k.valid_en_query("health study", ["health"]) == ("", []))
ok("空・日本語は使わない", k.valid_en_query("", []) == ("", []) and k.valid_en_query("角膜 cornea", ["角膜"]) == ("", []))
ok("付けた語で海外を測る", k.foreign_query({"jp_news_query": "AI 医療アドバイス", "en_news_query": "AI chatbots medical advice",
                                  "en_title_anchor": ["chatbots", "medical"]}) == ("AI chatbots medical advice", ["chatbots", "medical"]))
raise SystemExit(1 if n_ng else 0)
