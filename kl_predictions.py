#!/usr/bin/env python3
"""選定の予測の記録と検証（案件 2026-12-09-004、編集長ケビンの総合判断＋事前記録＋事後検証）。

記録の置き場: data/selection_predictions.jsonl（1行1件、追記のみ。書き換えず、後から event を足す）。
コマンドは kl_slate.py の predict 系サブコマンド（predict / predict-link / predict-show / predict-selftest）。
週次レポート（kl_weekly_report.py）は summarize() の結果を「選定の予測と実績」の節に載せる。

■ 行の形式（type で区別）
  type="prediction": 制作前（またはスレート選択時）に、候補ごとに1件。次の8項目＋管理項目。
    id            "P-YYYYMMDD-NN"（自動）
    recorded_at   記録した日時（ISO、秒まで。事前記録の証拠。公開日より後なら「事後」として集計から外す）
    week_of       その週の月曜（YYYY-MM-DD。順位当ての「同じ週」の単位）
    candidate_id  news_candidates.json の ID（無ければ空）
    selected      true=制作に選んだ／false=選ばなかった候補（結果は出ないが判断の傾向が残る）
    ep            制作した回（klNNN）。制作に入ったら predict-link で足す
    ── 項目1 genre（ai/humanoid/medical/food_health/life_tech）, topic_type（題材の型）, source_kind（企業発表/報道/論文/テーマ持ち込み/シリーズ回）
    ── 項目2 question_type（KL 用: いつ来る/本当か/どこまで使える/どう変わる、外部用: なぜ〜なのか/正体・誰が/何年に実現/問いなし）, question_text（問いの全文）
            後付け（backfilled=true）は札だけで記録でき、段・理由・外部の参照は不要（集計に数えない）
    ── 項目3 has_real_object（もう動いている実物があるか）, jp_available（日本で使える・来る話か）
    ── 項目4 title_known_name（タイトル先頭の既知の名前）, tangible, emma_click（エマのクリック度 1〜5）
    ── 項目5 similar_eps（似ている過去回 [{ep, views, impressions, ctr_pct}]）
    ── 項目6 predicted_tier（上/中/下＝本編7日再生の段）, week_rank（同じ週の選んだ回の中の順位。1が最上位）,
            reason（理由1行）, if_wrong（外れたら何が違っていたことになるか1行）
    ── 項目7 選ばなかった候補にも同じ項目を付ける（selected=false）
    ── 項目8 external_ref: {"strong": true/false/null, "examples": [{"channel","title","ratio","fetched"}], "note": ""}
            strong は「2チャンネル以上で、チャンネル内倍率2以上」のとき true。該当なしは strong=false・note="外部の例なし"。
            no_borrow_ok: 借りない型（CLAUDE.md「避ける型（借りない型）」。恋人ロボ・性的／兵器・暴力・恐怖の未来／3年超の予言／投資の助言／健康・生活の助言／【衝撃】）に当たらないことを確認したか
    backfilled    true=後付け（kl050〜067 への札の後付けなど）。集計に数えない
    decider       "user"（〜2026-12-28）／"editor"（2026-12-29〜）。決定者の記録
  type="link": {"type":"link","id":<prediction id>,"ep":"klNNN","recorded_at":...}  制作した回との対応
  type="note": {"type":"note","id":..,"text":..}  補足（任意）

■ 検証の形（002）
  1. 同じ週の順位当て: 同じ週に選んだ回のうち、ep が付き本編7日値が出た回どうしの全ペアで、予測順位と実績順位（7日再生）が
     同じ向きなら的中。予測が同順位・実績が同数のペアは数えない。偶然は5割。17/24 組（約7割）以上で偶然ではないと言える目安。
  2. 段の一致: predicted_tier と、実績の7日再生から決めた段（上: 70以上／中: 15〜69／下: 15未満）の一致。偶然は約1/3。
  3. 「外部で強い」札: 同じ週のペアのうち、片方だけ external_ref.strong=true のペアで、札のある回が上位だった割合。
  集計に数えるのは、backfilled でなく、recorded_at の日付が公開日以前の予測だけ。
  段の線は編集長の案（kl050〜060 がほぼ3等分になる線）。変えるのは月次評価だけ。
"""
import json
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PRED_JSONL = ROOT / "data" / "selection_predictions.jsonl"
EARLY = ROOT / "data" / "early_metrics.json"

TIER_HIGH, TIER_MID = 70, 15           # 7日再生: 上 >=70 / 中 15〜69 / 下 <15
TIERS = ("上", "中", "下")
QUESTION_TYPES_KL = ("いつ来る", "本当か", "どこまで使える", "どう変わる")          # KL 用の4つ
QUESTION_TYPES_EXT = ("なぜ〜なのか", "正体・誰が", "何年に実現", "問いなし")         # 外部用の4つ（案件 2026-12-09-005、札の定義の承認 2026-12-09）
QUESTION_TYPES = QUESTION_TYPES_KL + QUESTION_TYPES_EXT
# 札の定義の正本は docs/question_types.md（2026-12-09 に主問・「本当か」・「どこまで使える」の範囲を見直し。値の集合は変わらない）
SOURCE_KINDS = ("企業発表", "報道", "論文", "テーマ持ち込み", "シリーズ回")
GENRES = ("ai", "humanoid", "medical", "food_health", "life_tech")
HIT_PAIRS_NOTE = "偶然は5割。24組なら17組（約7割）以上で偶然ではないと言える目安"


def view_tier(views: int) -> str:
    return TIERS[0] if views >= TIER_HIGH else (TIERS[1] if views >= TIER_MID else TIERS[2])


def load_rows(path: Path = PRED_JSONL) -> list:
    if not path.exists():
        return []
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if ln:
            out.append(json.loads(ln))
    return out


def append_row(row: dict, path: Path = PRED_JSONL):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def merged(rows: list) -> list:
    """prediction 行に、link（最新の ep）と note を合成して返す。"""
    preds = {r["id"]: dict(r, notes=[]) for r in rows if r.get("type") == "prediction"}
    for r in rows:
        if r.get("type") == "link" and r.get("id") in preds:
            preds[r["id"]]["ep"] = r["ep"]
        elif r.get("type") == "select" and r.get("id") in preds:   # 選ばれなかった候補を後から selected=false にする（predict-unselect）
            preds[r["id"]]["selected"] = bool(r.get("selected"))
        elif r.get("type") == "note" and r.get("id") in preds:
            preds[r["id"]]["notes"].append(r.get("text", ""))
    return list(preds.values())


def next_id(rows: list, today: date = None) -> str:
    today = today or date.today()
    pre = f"P-{today.strftime('%Y%m%d')}-"
    n = sum(1 for r in rows if r.get("type") == "prediction" and str(r.get("id", "")).startswith(pre))
    return f"{pre}{n + 1:02d}"


def validate_prediction(p: dict) -> list:
    errs = []
    back = bool(p.get("backfilled"))            # 後付けは札の記録が目的。予測（段・順位・理由）は不要（集計に数えない）
    if p.get("question_type") and p["question_type"] not in QUESTION_TYPES:
        errs.append(f"question_type は {QUESTION_TYPES} のどれか（定義の承認後に増減）")
    if back:
        if not p.get("question_type"):
            errs.append("後付けには question_type（札）が必要")
        return errs
    if p.get("predicted_tier") not in TIERS:
        errs.append(f"predicted_tier は {TIERS} のどれか")
    if p.get("selected") and not isinstance(p.get("week_rank"), int):
        errs.append("選んだ回には week_rank（同じ週の順位、1が最上位）が必要")
    if not p.get("reason") or not p.get("if_wrong"):
        errs.append("reason（理由1行）と if_wrong（外れたら何が違っていたか1行）が必要")
    if p.get("external_ref") is None:
        errs.append("external_ref（項目8）が必要。該当なしは strong=false・note=外部の例なし")
    return errs


def _early_index(early: dict) -> dict:
    """ep -> {views7, publish_date}（本編の7日窓。窓が完了していれば行がある）"""
    idx = {}
    for r in early.get("rows", []):
        if r.get("kind") == "main" and r.get("window_days") == 7:
            idx[r["ep"]] = {"views": r["views"], "publish_date": r.get("publish_date")}
    return idx


def _d(s):
    return datetime.fromisoformat(str(s)[:10]).date()


def summarize(rows: list, early: dict) -> dict:
    """検証の集計。返り値は週次レポート用の辞書。"""
    preds = merged(rows)
    idx = _early_index(early)
    live = [p for p in preds if not p.get("backfilled")]
    selected, seen_ep = [], set()
    for p in sorted((q for q in live if q.get("selected")), key=lambda q: q["recorded_at"]):
        if p.get("ep") and p["ep"] in seen_ep:      # 同じ回の予測の出し直しは最初の1件だけ数える（二重計上を避ける）
            continue
        seen_ep.add(p.get("ep"))
        selected.append(p)
    s = {"total": len(preds), "backfilled": len(preds) - len(live), "unselected": sum(1 for p in live if not p.get("selected")),
         "selected": len(selected), "pending": [], "late": [], "scored": [], "pairs": 0, "pair_hits": 0,
         "tier_n": 0, "tier_hits": 0, "ext_pairs": 0, "ext_hits": 0, "ext_labeled": 0, "by_week": {}}
    for p in selected:
        ep = p.get("ep")
        if not ep:
            s["pending"].append(p["id"] + "（回未対応）")
            continue
        a = idx.get(ep)
        if not a:
            s["pending"].append(f"{ep}（7日窓が未完了）")
            continue
        if a.get("publish_date") and _d(p["recorded_at"]) > _d(a["publish_date"]):
            s["late"].append(ep)           # 公開後の記録は事前記録と認めない
            continue
        s["scored"].append(dict(p, views7=a["views"], actual_tier=view_tier(a["views"])))
    for p in s["scored"]:
        s["tier_n"] += 1
        s["tier_hits"] += p["predicted_tier"] == p["actual_tier"]
        s["ext_labeled"] += bool((p.get("external_ref") or {}).get("strong"))
    weeks = {}
    for p in s["scored"]:
        weeks.setdefault(p["week_of"], []).append(p)
    for wk, items in sorted(weeks.items()):
        pairs = hits = ep_pairs = ep_hits = 0
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if a["views7"] == b["views7"]:
                    continue
                hi, lo = (a, b) if a["views7"] > b["views7"] else (b, a)
                if a.get("week_rank") != b.get("week_rank"):
                    pairs += 1
                    hits += hi["week_rank"] < lo["week_rank"]
                sa = bool((a.get("external_ref") or {}).get("strong"))
                sb = bool((b.get("external_ref") or {}).get("strong"))
                if sa != sb:
                    ep_pairs += 1
                    ep_hits += (hi is a) == sa
        s["by_week"][wk] = {"n": len(items), "pairs": pairs, "hits": hits, "ext_pairs": ep_pairs, "ext_hits": ep_hits}
        s["pairs"] += pairs
        s["pair_hits"] += hits
        s["ext_pairs"] += ep_pairs
        s["ext_hits"] += ep_hits
    return s


def report_lines(rows: list, early: dict) -> list:
    """週次レポートの節（「選定の予測と実績」）の行。"""
    L = ["", "*選定の予測と実績（編集長の総合予測の事前記録と事後検証）*"]
    if not rows:
        return L + ["• 記録なし（data/selection_predictions.jsonl が空。記録の開始は編集長の判断。2026-12-28 までは記録のみの段階）"]
    s = summarize(rows, early)
    L.append(f"• 記録: 選んだ回 {s['selected']}件・選ばなかった候補 {s['unselected']}件（後付け {s['backfilled']}件は集計外）")
    if s["pending"]:
        L.append("• 結果待ち: " + "、".join(s["pending"][:8]) + (f" ほか{len(s['pending']) - 8}件" if len(s["pending"]) > 8 else ""))
    if s["late"]:
        L.append("• 公開後の記録のため集計外: " + "、".join(s["late"]))
    if not s["scored"]:
        return L + ["• 検証できる回なし（7日窓が完了した、事前記録つきの回がまだない）"]
    L.append(f"• 週内の順位当て: {s['pair_hits']}/{s['pairs']}組 的中（{HIT_PAIRS_NOTE}）" if s["pairs"]
             else "• 週内の順位当て: 比べられる組なし（同じ週に2回以上の結果が必要）")
    for wk, w in s["by_week"].items():
        if w["pairs"]:
            L.append(f"   ・{wk}の週: {w['hits']}/{w['pairs']}組（{w['n']}本）")
    L.append(f"• 段の一致（予測の段＝実績の段）: {s['tier_hits']}/{s['tier_n']}本（偶然は約1/3）")
    L.append("• 「外部で強い」札: " + (f"札のある回が同じ週の札の無い回より上位だった組 {s['ext_hits']}/{s['ext_pairs']}（偶然は5割。向きだけを見る）"
                                   if s["ext_pairs"] else f"比べられる組なし（札のある回 {s['ext_labeled']}本）"))
    return L


def selftest() -> int:
    early = {"rows": [{"ep": e, "kind": "main", "window_days": 7, "publish_date": "2026-12-15", "views": v}
                      for e, v in (("kl070", 100), ("kl071", 20), ("kl072", 5), ("kl073", 20))]}

    def P(i, ep, rank, tier, strong=False, rec="2026-12-14T10:00:00", wk="2026-12-14", back=False):
        return {"type": "prediction", "id": i, "recorded_at": rec, "week_of": wk, "selected": True, "ep": ep, "week_rank": rank,
                "predicted_tier": tier, "reason": "r", "if_wrong": "w", "external_ref": {"strong": strong}, "backfilled": back}
    rows = [P("a", "kl070", 1, "上", True), P("b", "kl071", 2, "中"), P("c", "kl072", 3, "下"),
            P("d", "kl073", 3, "上", rec="2026-12-20T00:00:00"),   # 公開後の記録 → 集計外
            P("e", "kl070", 1, "上", back=True),                    # 後付け → 集計外
            {"type": "prediction", "id": "f", "recorded_at": "2026-12-14T10:00:00", "week_of": "2026-12-14", "selected": False,
             "predicted_tier": "中", "reason": "r", "if_wrong": "w", "external_ref": {"strong": False}}]
    s = summarize(rows, early)
    ok = [(s["pairs"], 3), (s["pair_hits"], 3), (s["tier_n"], 3), (s["tier_hits"], 3), (s["late"], ["kl073"]),
          (s["backfilled"], 1), (s["unselected"], 1), (s["ext_pairs"], 2), (s["ext_hits"], 2)]
    # 逆順の予測は的中0
    rows2 = [P("a", "kl070", 3, "下"), P("b", "kl071", 2, "中"), P("c", "kl072", 1, "上")]
    s2 = summarize(rows2, early)
    ok += [(s2["pair_hits"], 0), (s2["pairs"], 3), (s2["tier_hits"], 1)]
    bad = [x for x in ok if x[0] != x[1]]
    for x in bad:
        print("NG:", x)
    txt = "\n".join(report_lines(rows, early))
    ok += [("3/3組" in txt, True), ("3/3本" in txt, True), ("3/3組 的中" in txt or "的中" in txt, True),
           ("記録なし" in "\n".join(report_lines([], early)), True)]
    bad = [x for x in ok if x[0] != x[1]]
    ok_val = not validate_prediction(P("z", "kl070", 1, "上")) and validate_prediction({"predicted_tier": "X"}) != []
    for qt in QUESTION_TYPES:                                    # 札の8つ（KL 4＋外部 4）がすべて受理される
        ok_val = ok_val and not validate_prediction(dict(P("z", "kl070", 1, "上"), question_type=qt))
    ok_val = ok_val and validate_prediction(dict(P("z", "kl070", 1, "上"), question_type="判定不能")) != []
    bfrow = {"type": "prediction", "id": "bf", "recorded_at": "2026-12-14T10:00:00", "week_of": "2026-12-14", "selected": True,
             "ep": "kl070", "predicted_tier": None, "reason": None, "if_wrong": None, "external_ref": None,
             "question_type": "問いなし", "backfilled": True}     # CLI が実際に書く形（段・理由が None）を集計・表示まで通す
    sbf = summarize(rows + [bfrow], early)
    ok_val = ok_val and sbf["backfilled"] == 2 and sbf["tier_n"] == 3 and "".join(report_lines(rows + [bfrow], early)) != ""
    ok_val = ok_val and (merged([bfrow])[0].get("reason") or "")[:40] == ""
    bf = {"backfilled": True, "question_type": "問いなし"}       # 後付けは段・理由なしで通り、札が無ければ拒否
    ok_val = ok_val and not validate_prediction(bf) and validate_prediction({"backfilled": True}) != []
    print("kl_predictions selftest:", "FAIL" if bad or not ok_val else f"OK（{len(ok) + 1}件）")
    return 1 if bad or not ok_val else 0
