#!/usr/bin/env python3
"""シリーズ候補の優先枠（handoff 2026-11-09-011）の試験。ファイルは書かない。
  python3 kl_test_series_priority.py
"""
import copy
import kl_news_scan as k

ok = True


def check(name, cond):
    global ok
    print(("OK  " if cond else "NG  ") + name)
    ok = ok and cond


# シリーズの「次の回」は制作が進むと変わるので、試験に固定の番号を書かず、シリーズの定義から読む（2026-11-24）
NEXT_NO = {x["series_id"]: x.get("next_episode_no") for x in k._series_list()}
HUM_NO, AUTO_NO = NEXT_NO["humanoid_watch"], NEXT_NO["autonomy_logistics_watch"]


base = {"genre": "humanoid", "title": "", "summary": "", "series_fit": 4}
t = lambda **kw: dict(base, **kw)

check("1X NEO 価格 → 該当", bool(k.series_candidate_info(t(title="1X NEOの価格が発表、月499ドル"))))
check("ウォッチ対象でない → 非該当", k.series_candidate_info(t(title="新興企業のヒューマノイドが出荷開始")) is None)
check("節目なし → 非該当", k.series_candidate_info(t(title="Tesla Optimusの開発者インタビュー")) is None)
check("ジャンル違い → 非該当", k.series_candidate_info(t(genre="ai", title="1X NEO price")) is None)
check("series_fit 2 → 非該当", k.series_candidate_info(t(title="1X NEO price", series_fit=2)) is None)
si = k.series_candidate_info(t(title="Figure 03 begins shipping to homes"))
check(f"Figure 03 出荷 → 第{HUM_NO}回候補", bool(si) and si["no"] == HUM_NO and si["name"] == "人型ロボ定点観測")

# best3: 優先枠は ok（入口条件を通った面白さ順）からだけ選ぶ
def row(i, genre, interest, lane="本命", title="x", **kw):
    c = {"id": i, "genre": genre, "title": title, "summary": "", "series_fit": 4, "audience_fit": 4, "promise": 4,
         "primary_verified": True, "status": "available", "buzz_measured": 3, "surprise_line": "s"}
    c.update(kw)
    return {"c": c, "fresh": 3, "gate": [], "lane": lane, "core": 30, "core_est": 30, "tb": 0, "interest": interest,
            "old": 0, "series": i}


rows = [row("a", "ai", 15, title="AI A"), row("b", "medical", 14, title="Med B"),
        row("c", "food_health", 13, title="Food C"),
        row("h", "humanoid", 9, title="1X NEO 出荷開始、価格は2万ドル")]
picks, _ = k.best3(copy.deepcopy(rows))
ids = [p["c"]["id"] for p in picks]
check("優先枠: 面白さが低くても入る（3件のうち1件）", "h" in ids and len(ids) == 3)

rows_gate = copy.deepcopy(rows)
rows_gate[-1]["lane"] = "注目度低"          # 入口条件（本命）を通らない
picks, _ = k.best3(rows_gate)
check("入口条件を通らないシリーズ候補は入らない", "h" not in [p["c"]["id"] for p in picks])

rows_prom = copy.deepcopy(rows)
rows_prom[-1]["c"]["promise"] = 2           # 手応え不足
picks, _ = k.best3(rows_prom)
check("手応え不足のシリーズ候補は入らない", "h" not in [p["c"]["id"] for p in picks])

picks, _ = k.best3(copy.deepcopy(rows))
lines = [ln for p in picks for ln in k._slot_lines(p) if "シリーズ候補" in ln]
check(f"表示: シリーズ名と第{HUM_NO}回候補", len(lines) == 1 and "人型ロボ定点観測" in lines[0] and f"第{HUM_NO}回候補" in lines[0])
print(lines)

# 管理担当の指摘 B: 日本語表記
check("「1X社」「NEOが」に一致", bool(k.series_candidate_info(t(title="1X社の家庭用ロボNEOが出荷開始"))))
check("「Figure社」に一致", bool(k.series_candidate_info(t(title="Figure社が価格を発表、2万ドル"))))
check("「Figure」だけの一般語は不一致", k.series_candidate_info(t(title="Figure out the price"))is None)
# 指摘 C: 価格語は広すぎない
check("「1兆円」だけでは価格改定にならない", k.series_candidate_info(t(title="Tesla Optimus 時価総額1兆円の話")) is None)
for ttl in ("Figure社が6億7500万ドルを調達", "Figure AI raises $1 billion", "Unitree、59億ドル規模のIPO", "Figure AI raises $1.5B"):
    check(f"資金調達は価格改定にならない: {ttl}", k.series_candidate_info(t(title=ttl)) is None)
check("「2万ドル」は価格", bool(k.series_candidate_info(t(title="1X NEO、2万ドルで予約開始"))))
check("「$20,000」は価格", bool(k.series_candidate_info(t(title="1X NEO now $20,000"))))

# 指摘 A: 優先枠が humanoid を使っても、新規優先枠は次の新規候補を試す（誤った「新規候補なし」を出さない）
import datetime as _dt
now = _dt.datetime.now().isoformat()
rowsA = [row("h", "humanoid", 9, title="1X NEO 出荷開始、価格は2万ドル"),
         row("n1", "humanoid", 15, title="別の人型ロボ", first_seen_at=now, topic_first_date=_dt.date.today().isoformat()),
         row("n2", "medical", 8, title="新規の医療", first_seen_at=now, topic_first_date=_dt.date.today().isoformat()),
         row("x", "ai", 14, title="AI X"), row("y", "food_health", 13, title="Food Y")]
picks, _ = k.best3(copy.deepcopy(rowsA))
ids = [p["c"]["id"] for p in picks]
print(ids, "new_note=", repr(k.new_note(picks)))
check("優先枠＋新規優先枠が両立（新規候補なしと出ない）", "h" in ids and k.new_note(picks) == "")

# handoff 2026-11-09-012: 定点観測シリーズ全般（AI科学者・自動運転物流）
def info(**kw):
    return k.series_candidate_info(dict(base, **kw))


si = info(genre="ai", title="Anthropic、数理物理の未解決問題をClaudeが解いた論文を発表", series_fit=1)
check("AI科学者: 未解決問題×新規性 → 該当（series_fit は足切りに使わない）", bool(si) and si["series_id"] == "ai_scientist_watch" and si["no"] == 1)
check("AI科学者: 医療ジャンルのAI創薬 → 該当", bool(info(genre="medical", title="AI創薬の自律実験が査読誌Natureに掲載")))
check("AI科学者: 一般のAIモデル発表 → 非該当", info(genre="ai", title="OpenAIが新モデルを発表、価格は半額") is None)
check("AI科学者: ジャンル違い（food_health）→ 非該当", info(genre="food_health", title="AI創薬が査読誌に掲載") is None)
si = info(genre="life_tech", title="Waymoが東京で完全無人の運行エリアを拡大", series_fit=1)
check("自動運転: Waymo × エリア拡大 → 該当", bool(si) and si["series_id"] == "autonomy_logistics_watch")
check("自動運転: ドローン配送 × 規制 → 該当", bool(info(genre="life_tech", title="ドローン配送のレベル4飛行で法改正")))
check("自動運転: 事故（逆向きの節目）→ 該当", bool(info(genre="life_tech", title="ロボタクシーの事故でサービス停止")))
check("自動運転: 無関係なライフテック → 非該当", info(genre="life_tech", title="新型スマート家電が発売") is None)
_orig_today = k._today
check("パーソナルAI: 試行開始前（12/28）は無効", info(genre="ai", title="Siriが日本語に対応") is None)
k._today = lambda: "2026-12-29"
try:
    si = info(genre="ai", title="Siriが日本語に対応")
    check("パーソナルAI: Siri × 日本語に対応 → 該当（開始日から）", bool(si) and si["series_id"] == "personal_ai_watch")
    si = info(genre="ai", title="日本のユーザーがChatGPTを使ってみた")
    check("パーソナルAI: ChatGPT × 日本の利用記録 → 該当", bool(si) and si["series_id"] == "personal_ai_watch")
    check("パーソナルAI: 知られていない製品（新興のAIアシスタント）→ 非該当", info(genre="ai", title="新興企業のAIアシスタントが日本語に対応") is None)
    check("パーソナルAI: 「シリーズ」は Siri でない", info(genre="ai", title="GPT-5シリーズに日本語対応の新機能") is None)
    check("パーソナルAI: 使い方記事（神ワザ）→ 非該当", info(genre="ai", title="Gemini 4 Neonが優秀すぎる 表の分析も任せる神ワザ4選") is None)
    check("パーソナルAI: Muse（AIエージェント）は一般語で当たらない", info(genre="ai", title="「Muse」日本で提供開始 MetaのAIエージェント") is None)
    check("パーソナルAI: ジャンル違い（life_tech）→ 非該当", info(genre="life_tech", title="Siriが日本語に対応") is None)
    # 案件 2026-12-09-013: 能動型エージェントは観測のみ（固有名＋能動語）、大手名＋能動語は優先枠に使える
    def obs(**kw):
        return k.series_observe_info(dict(base, genre="ai", **kw))
    check("観測: Muse 単独の記事 → 非該当", obs(title="Meta、Museを日本で提供開始") is None and info(genre="ai", title="Meta、Museを日本で提供開始") is None)
    check("観測: Duet 単独の記事 → 非該当", obs(title="Duetが新機能を追加") is None)
    o = obs(title="Muse、頼まれる前に先回りして動くエージェントに")
    check("観測: 固有名＋能動語 → 該当（観測のみ）", bool(o) and o["observe_only"] is True)
    check("観測: Duet × proactive → 該当（観測のみ）", bool(obs(title="Duet goes proactive with scheduled tasks")))
    check("観測: 一般語の dots・duet（小文字）＋能動語 → 非該当", obs(title="connect the dots: proactive agents") is None and obs(title="a duet, 先回りして歌う") is None)
    check("観測: 境界つき（Museum・Dotson）→ 非該当", obs(title="Museum proactive guide") is None and obs(title="Dotson proactive") is None)
    check("観測のみは series_candidate_info に出ない（優先枠・札・スレート本数・並び順に効かない）",
          info(genre="ai", title="Muse、頼まれる前に先回りして動く") is None)
    rowsO = [row("o", "ai", 9, title="Muse、頼まれる前に先回りして動くエージェント"), row("m", "medical", 14, title="Med B"),
             row("f", "food_health", 15, title="Food A")]
    check("観測のみの一致は優先枠に入らない（ベスト3の並び・札に効かない）", not any(k.series_candidate_info(r["c"]) for r in rowsO))
    check("大手名＋能動語（ChatGPT × プロアクティブ）→ 該当（優先枠に使える）",
          bool(info(genre="ai", title="ChatGPTがプロアクティブに先回りして動く")) and "能動的に動く範囲の拡大" in info(genre="ai", title="ChatGPTがプロアクティブに先回りして動く")["milestones"])
    check("大手名＋能動語（Gemini × proactive）→ 該当", bool(info(genre="ai", title="Gemini now proactive")))
    check("大手名＋常時稼働 → 該当", bool(info(genre="ai", title="ChatGPTが常時稼働のエージェントに")))
    check("大手名なし・能動語だけ → 非該当", info(genre="ai", title="先回りして動くAIが登場") is None)
    k._today = lambda: "2027-02-16"
    check("パーソナルAI: 試行終了後（2/16）は無効", info(genre="ai", title="Siriが日本語に対応") is None)
finally:
    k._today = _orig_today
for ttl, g in [("OpenAI、自律的に作業するエージェントを研究プレビューで公開", "ai"),
               ("自動運転レベル2の新型車、全国で発売開始", "life_tech"),
               ("米国でロボット実証実験を開始、規制当局が承認", "life_tech"),
               ("Agility Digit、倉庫でロボット導入を拡大", "humanoid"),
               ("新規ユーザーの課題を解決するAIアシスタントが自動化機能を追加", "ai"),
               ("コンビニの無人化を進める", "life_tech"),
               ("OpenAI、大学と共同研究で科学教育を支援", "ai"),
               ("Waymoが緊急停止機能を改良", "life_tech"),
               ("Tesla FSDの新機能を公開、サービス開始", "life_tech"),
               ("Waymoが新サービスを開始、地域の都市で人気", "life_tech"),
               ("AI企業の論文が掲載されたと発表、新規顧客を開拓", "ai")]:
    check(f"広すぎる語で誤検出しない: {ttl}", info(genre=g, title=ttl) is None or g == "humanoid" and info(genre=g, title=ttl)["series_id"] == "humanoid_watch")
check("人型ロボは従来どおり humanoid_watch", k.series_candidate_info(t(title="1X NEO price"))["series_id"] == "humanoid_watch")
rowsS = [row("a", "food_health", 15, title="Food A"), row("b", "medical", 14, title="Med B"),
         row("s", "life_tech", 9, title="Waymoが運行エリアを拡大、完全無人へ")]
picks, _ = k.best3(copy.deepcopy(rowsS))
check("優先枠: 自動運転シリーズ候補も入る", "s" in [p["c"]["id"] for p in picks])
lines = [ln for p in picks for ln in k._slot_lines(p) if "シリーズ候補" in ln]
check(f"表示: 自動運転・物流無人化の定点観測 第{AUTO_NO}回候補", len(lines) == 1 and f"自動運転・物流無人化の定点観測 第{AUTO_NO}回候補" in lines[0])

# ---- 話題の初出の判定（handoff 2026-12-07-003）: 一般的な固有名詞（企業名・モデル名）の一致だけで同一話題にしない ----
import datetime as _dt
_today = _dt.date.today()
_d = lambda n: (_today - _dt.timedelta(days=n)).isoformat()
haiku = {"id": "hk", "title": "ロボットを操るClaude Haiku、幼児に包丁を渡す 100回中30回", "published": _d(2), "announced_on": _d(3),
         "jp_title_anchor": ["Anthropic", "Claude"], "summary": ""}
riemann = {"id": "rm", "title": "Anthropicの数学者、『Claude』と共同で『リーマン予想』を証明したと主張", "published": _d(62),
           "announced_on": _d(62), "jp_title_anchor": ["リーマン予想", "Anthropic"], "summary": ""}
haiku["jp_title_anchor"] = ["Claude Haiku", "Anthropic"]
haiku["title"] = "Anthropic、ロボットを操るClaude Haikuが幼児に包丁を渡す 100回中30回"
# 固有語が一般語だけの候補（旧ロジックでは Anthropic・Claude を含む見出しすべてとつながった）
haiku_g = dict(haiku, id="hk_g", jp_title_anchor=["Anthropic", "Claude"])
check("一般語だけの固有語は空（つながらない）", k._topic_anchors(haiku_g) == [])
check("混在する固有語は元の語を全部要求する（緩めない）", len(k._topic_anchors(dict(haiku, jp_title_anchor=["Claude", "リーマン予想"]))) == 2)
_mit = {"id": "mit1", "title": "「もう研究に意味はないのか」数学の若手研究者たちが抱く絶望", "published": _d(40), "announced_on": _d(40),
        "jp_title_anchor": ["MIT", "数学"], "summary": ""}
_mx = {"id": "mx1", "title": "OpenAI、行列乗算の理論的限界「2.25」を証明したと発表、数学の難問に決着か", "published": _d(13), "announced_on": _d(13),
       "jp_title_anchor": ["行列乗算", "OpenAI"], "summary": ""}
check("混在する固有語は MIT など組織名も含めて全部要求する", len(k._topic_anchors(_mit)) == 2)
_gm = k.topic_groups([_mit, _mx])
check("初出: ['MIT','数学'] の候補が「数学」だけ共通の別発表とつながらない", _gm["mit1"] != _gm["mx1"])
_mx2 = copy.deepcopy(_mx)
k.refresh_topic_ages([copy.deepcopy(_mit), _mx2], pool=[])
check("初出: 行列乗算の初出は自分の発表日", k.topic_age_days(_mx2) <= 14)
_gg = k.topic_groups([haiku_g, dict(riemann, id="rm_g", jp_title_anchor=["Anthropic", "Claude"])])
check("初出: 一般語だけの固有語（実データの再現）で別の発表がつながらない", _gg["hk_g"] != _gg["rm_g"])
check("初出: 別の発表（Anthropic・Claude だけ共通）は同じ話題にしない",
      k.topic_groups([haiku, riemann])["hk"] != k.topic_groups([haiku, riemann])["rm"])
# 旧ロジックの再現: 両方の見出しに Anthropic・Claude が入る（候補の固有語が「すべて」含まれる）と同じ話題にされていた
haiku_en = dict(haiku, id="hk_en", title="Anthropic study: Claude Haiku hands a knife to a toddler in 30 of 100 robot trials")
riemann_en = dict(riemann, id="rm_en", title="Anthropic mathematician claims Claude proved the Riemann hypothesis")
g_en = k.topic_groups([haiku_en, riemann_en])
check("初出: 英語見出しでも Anthropic・Claude の一致だけでは同じ話題にしない（旧ロジックの再現）", g_en["hk_en"] != g_en["rm_en"])
hk2, rm2 =copy.deepcopy(haiku), copy.deepcopy(riemann)
k.refresh_topic_ages([hk2, rm2], pool=[])
check("初出: Haiku包丁の初出は自分の発表日（10/6相当の古い日付にならない）", k.topic_age_days(hk2) <= 3)
hk3 = dict(copy.deepcopy(haiku), topic_pool_first={"date": _d(8), "title": "AIが『P対NP問題』を解決か", "id": "zz", "source": "x"})
k.refresh_topic_ages([hk3], pool=[])
check("初出: 保存済みの無関係な topic_pool_first（汚染）は引き継がない", k.topic_age_days(hk3) <= 3 and "topic_pool_first" not in hk3)
check("初出: 根拠として同じ話題の候補一覧が残る", hk2.get("topic_first_group") == ["hk"] and bool(hk2.get("topic_first_source")))
check("旬切れ(無料判定): Haiku包丁は 古い別発表と同一視されず落ちない", "hk" not in k.stale_by_known_topic([haiku], [riemann]))
check("一般語フィルタ: anthropic/claude/openai は一般語", all(k._is_generic_topic_word(w) for w in ("Anthropic", "Claude", "OpenAI")))
check("一般語フィルタ: 版まで含む語は一般語でない", not k._is_generic_topic_word("claude haiku 5.5"))
# 正しく旬切れになるケース: 同じ発表の後追い記事
orig = {"id": "o1", "title": "OpenAI GPT-6.1 launches with 2M context window and agent mode", "published": _d(40),
        "announced_on": _d(40), "jp_title_anchor": ["OpenAI"], "summary": ""}
follow = {"id": "f1", "title": "OpenAI GPT-6.1 launches with 2M context window and agent mode, report says", "published": _d(1),
          "summary": ""}
res = k.stale_by_known_topic([follow], [orig])
check("旬切れ(無料判定): 同一発表の後追い記事は旬切れ", "f1" in res)
check("旬切れの根拠が残る: 同一と判定した候補ID・初出日", "f1" in res and "o1" in res["f1"] and _d(40) in res["f1"])
fl = [dict(orig), dict(follow, jp_title_anchor=["GPT-6.1"])]
fl[0]["jp_title_anchor"] = ["GPT-6.1"]
k.refresh_topic_ages(fl, pool=[])
check("初出: 同一発表の後追い記事の初出は元の発表日", fl[1].get("topic_first_date") == _d(40) and sorted(fl[1].get("topic_first_group") or []) == ["f1", "o1"])

# ---- 実データの再グループ化（メモリ上だけ。保存しない。報告用の出力） ----
try:
    _real = copy.deepcopy([c for c in k.load_candidates()["items"] if c.get("status") in ("available", "shelved", "used", "merged")])
    _before = {c["id"]: (c.get("topic_first_date"), c.get("topic_series")) for c in _real}
    k.refresh_topic_ages(_real, pool=k._load_pool_items())
    _hk = [c for c in _real if c["id"] == "2611f28c8f"]
    if _hk:
        print("実データ: Haiku包丁 初出", _hk[0].get("topic_first_date"), "根拠", _hk[0].get("topic_first_source"), "group", _hk[0].get("topic_first_group"))
        print("実データ: 保存済みの旧初出", _before["2611f28c8f"])
        check("実データ: Haiku包丁の初出は12/4前後（11/29の汚染を引き継がない）", (_hk[0].get("topic_first_date") or "") >= "2026-12-01")
    _sz = {}
    for c in _real:
        _sz.setdefault(c.get("topic_series"), []).append(c["id"])
    print("実データ: 最大グループ件数", max(len(v) for v in _sz.values()), "／旧", max(
        list({s: sum(1 for b in _before.values() if b[1] == s) for s in {b[1] for b in _before.values()}}.values())))
    _old15 = [i for i, b in _before.items() if b[1] == "2611f28c8f"]
    print("実データ: 旧15件グループの再分割", sorted({len([i for i in _old15 if next(c for c in _real if c['id'] == i).get('topic_series') == s]) for s in {next(c for c in _real if c['id'] == i).get('topic_series') for i in _old15}}, reverse=True))
    for _i in ("5271b38e27", "5fcd3c3214"):
        _c = [c for c in _real if c["id"] == _i]
        if _c:
            print("実データ:", _i, "保存済み初出", _before[_i][0], "→ 再計算", _c[0].get("topic_first_date"), "group", _c[0].get("topic_first_group"))
    _big = max(_sz.values(), key=len)
    for c in _real:
        if c["id"] in _big:
            print("  最大グループ:", c["id"], c.get("announced_on") or c.get("published"), c.get("jp_title_anchor"), c["title"][:50])
except Exception as e:  # noqa: BLE001
    print("実データの確認は省略:", type(e).__name__, e)

raise SystemExit(0 if ok else 1)
