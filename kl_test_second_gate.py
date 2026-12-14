"""本命の2つ目の入口（2026-12-14）と、先例の確認の拡大（realized_minor）の試験。課金・通信なし。"""
import kl_news_scan as k

n_ng = 0


def ok(name, cond):
    global n_ng
    n_ng += not cond
    print(("OK  " if cond else "NG  ") + name)


def cand(**kw):
    c = {"id": "t", "title": "t", "wonder": 3, "buzz_measured": 4, "prior_art": {"version": k.PRIOR_ART_VERSION, "status": "not_realized"}}
    c.update(kw)
    return c


G = {"change": "a", "stake": "b", "fact": "c", "fact_url": "https://example.com", "by": "kl-planner"}
real_today = k._today
k._today = lambda: "2026-12-20"
ok("3条件の記録があれば本命", k.honmei_strong(cand(second_gate=G)))
ok("記録が無ければ本命にしない", not k.honmei_strong(cand()))
for key in G:
    ok(f"{key} が空なら本命にしない", not k.honmei_strong(cand(second_gate=dict(G, **{key: ""}))))
ok("注目度3では本命にしない", not k.honmei_strong(cand(second_gate=G, buzz_measured=3)))
ok("注目度が未計測なら本命にしない", not k.honmei_strong(cand(second_gate=G, buzz_measured=None)))
ok("驚き2では本命にしない", not k.honmei_strong(cand(second_gate=G, wonder=2)))
ok("先例が未確認なら本命にしない", not k.honmei_strong(cand(second_gate=G, prior_art=None)))
ok("広く知られた先例があれば本命にしない", not k.honmei_strong(cand(second_gate=G, prior_art={"version": k.PRIOR_ART_VERSION, "status": "realized"})))
ok("驚き4以上は従来どおり本命", k.honmei_strong(cand(wonder=4)))
k._today = lambda: "2027-02-16"
ok("期限後は働かない", not k.honmei_strong(cand(second_gate=G)))
k._today = real_today
minor = {"version": k.PRIOR_ART_VERSION, "status": "realized_minor", "new_point": "新しい点"}
ok("知られていない先例: 残す・驚き上限3", k.prior_art_ok(cand(wonder=5, prior_art=minor)) and k.wonder_eff(cand(wonder=5, prior_art=minor)) == 3)
ok("新しい点が空なら保留", not k.prior_art_ok(cand(prior_art=dict(minor, new_point=""))))
ok("古い版の実現済みはそのまま使う", k.prior_art_state(cand(prior_art={"version": "2026-11-11", "status": "realized"})) == "realized_excluded")
ok("古い版の該当なしは調べ直す", k.prior_art_state(cand(prior_art={"version": "2026-11-11", "status": "not_realized"})) == "unchecked")
raise SystemExit(1 if n_ng else 0)
