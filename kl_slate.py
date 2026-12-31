#!/usr/bin/env python3
"""週次スレート（制作3本＋次点2本）の記録と表示（2026-11-15、指示 2026-11-15-004）。

週次下書き（月曜、`kl_news_scan.py slack --weekly`）から、ユーザーが選んだ「制作3本＋次点2本」を weekly_slate.json に残す。
次点は差し替え用: 選択後のURL再確認で落ちた・制作日までに鮮度期限（21日）を過ぎた・制作に入って素材不足と分かった、のときに入れ替える。
URL再確認は選択後にこの5件だけ行う（kl-new ケースCの手順4。ここでは行わない）。

使い方:
  python3 kl_slate.py add --main ID ID ID --backup ID ID [--week YYYY-MM-DD]   # スレートを記録（同じ週は上書き）。本命が3本に満たない週は少なくてよい
  python3 kl_slate.py show [--json]       # 未制作分を鮮度期限の近い順に表示（kl-new STEP 1 の入口）。尽きていれば終了コード2
  python3 kl_slate.py swap --out ID --reason 理由 [--in ID]   # 本命を外し、次点（--in 省略時は先頭の次点）を本命に繰り上げる
  python3 kl_slate.py drop --id ID --reason 理由               # 次点などを外す（繰り上げなし）

制作済みかどうかは news_candidates.json の status（used / rejected）で判定する（kl-new が制作時に付ける）。
スレートが無い・尽きた場合の kl-new は、従来のケースC（その場で収集）にフォールバックする。
戻し方: スレートを使わないなら weekly_slate.json を空（{"slates": []}）にするか、このツールを呼ばない。
"""
import argparse
import json
import sys
from datetime import date, datetime, timedelta

import kl_news_scan as ns

MAIN_N, BACKUP_N = 3, 2


def _load() -> dict:
    if ns.SLATE_JSON.exists():
        return json.loads(ns.SLATE_JSON.read_text(encoding="utf-8"))
    return {"_comment": "週次スレート（kl_slate.py が書く）。entries[].role: main（制作）/ backup（次点）/ dropped（外した）", "slates": []}


def _save(d: dict):
    ns.SLATE_JSON.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _deadline(c: dict) -> str:
    """鮮度期限の日付（話題の初出＋21日。ゲートの freshness_score 3 以上と同じ）。"""
    try:
        base = datetime.fromisoformat(ns.fresh_date(c)[:10]).date()
        return (base + timedelta(days=ns.FRESH_DEADLINE_DAYS)).isoformat()
    except Exception:  # noqa: BLE001
        return ""


def _by_id(items: list) -> dict:
    return {c["id"]: c for c in items}


def _entry(c: dict, role: str) -> dict:
    return {"id": c["id"], "title": c.get("title", ""), "role": role, "genre": c.get("genre"),
            "series": bool(ns.series_candidate_info(c)), "freshness_deadline": _deadline(c),
            "selected_on": date.today().isoformat()}


def cmd_add(main_ids, backup_ids, week):
    items = ns.load_candidates()["items"]
    idx = _by_id(items)
    ids = list(main_ids) + list(backup_ids)
    missing = [i for i in ids if i not in idx]
    if missing:
        sys.exit(f"候補が見つかりません: {missing}")
    if len(set(ids)) != len(ids):
        sys.exit("同じ候補が重複しています")
    if len(main_ids) > MAIN_N or len(backup_ids) > BACKUP_N:
        sys.exit(f"制作は最大{MAIN_N}本、次点は最大{BACKUP_N}本です")
    n_series = sum(1 for i in main_ids if ns.series_candidate_info(idx[i]))
    if n_series > 1:      # 指示004 項目8: シリーズ優先枠は「週の3本中1本まで」
        sys.exit(f"シリーズ候補（定点観測）が制作{n_series}本です。週の3本中1本までにしてください")
    n_second = sum(1 for i in main_ids if ns.second_gate_ok(idx[i]) and not ns.emma_gate_ok(idx[i]))
    if n_second > ns.SECOND_GATE_MAX_PER_WEEK:      # 2026-12-14: 本命の2つ目の入口（驚き3・広い関心）は週1本まで
        sys.exit(f"2つ目の入口の候補が制作{n_second}本です。週{ns.SECOND_GATE_MAX_PER_WEEK}本までにしてください")
    week = week or _monday(date.today()).isoformat()
    d = _load()
    entries = [_entry(idx[i], "main") for i in main_ids] + [_entry(idx[i], "backup") for i in backup_ids]
    d["slates"] = [s for s in d["slates"] if s.get("week_of") != week] + [
        {"week_of": week, "recorded_on": date.today().isoformat(), "entries": entries, "swaps": []}]
    d["slates"].sort(key=lambda s: s["week_of"])
    _save(d)
    print(f"週次スレート（{week}）を記録: 制作{len(main_ids)}本＋次点{len(backup_ids)}本")
    if len(main_ids) < MAIN_N:
        print(f"  ※ 制作が{len(main_ids)}本（{MAIN_N}本に満たない弱い週。無理に埋めない）")
    for e in entries:
        print(f"  [{e['role']}] {e['id']} 鮮度期限 {e['freshness_deadline']} {e['title'][:50]}")


def _remaining(deadline: str) -> int:
    try:
        return (datetime.fromisoformat(deadline).date() - date.today()).days
    except Exception:  # noqa: BLE001
        return 999


def cmd_show(as_json):
    d = _load()
    if not d["slates"]:
        print("スレートなし（ケースCのその場収集にフォールバック）")
        sys.exit(2)
    s = d["slates"][-1]
    items = ns.load_candidates()["items"]
    idx = _by_id(items)
    rows = []
    for e in s["entries"]:
        c = idx.get(e["id"])
        status = (c or {}).get("status", "?")
        done = status in ("used", "rejected")
        rem = _remaining(e["freshness_deadline"])
        rows.append(dict(e, status=status, done=done, remaining_days=rem, expired=rem < 0))
    todo_main = sorted([r for r in rows if r["role"] == "main" and not r["done"]], key=lambda r: r["remaining_days"])
    todo_back = sorted([r for r in rows if r["role"] == "backup" and not r["done"]], key=lambda r: r["remaining_days"])
    if as_json:
        print(json.dumps({"week_of": s["week_of"], "main": todo_main, "backup": todo_back}, ensure_ascii=False, indent=2))
    else:
        if s["week_of"] != _monday(date.today()).isoformat():
            print(f"  （注: このスレートは {s['week_of']} 週のもの。今週の分が未記録なら、週次下書きから選び直す。期限が残る未制作分は使える）")
        print(f"週次スレート（{s['week_of']}週）— 未制作の本命 {len(todo_main)}本・次点 {len(todo_back)}本（鮮度期限の近い順）")
        for r in todo_main:
            tag = "【期限切れ→差し替え】" if r["expired"] else ""
            print(f"  本命 {r['id']} あと{r['remaining_days']}日（期限 {r['freshness_deadline']}）{tag} {r['title'][:50]}"
                  + ("  📌シリーズ" if r["series"] else ""))
        for r in todo_back:
            tag = "【期限切れ】" if r["expired"] else ""
            print(f"  次点 {r['id']} あと{r['remaining_days']}日（期限 {r['freshness_deadline']}）{tag} {r['title'][:50]}")
        done = [r for r in rows if r["done"]]
        if done:
            print("  制作済み・却下済み: " + "、".join(f"{r['id']}({r['status']})" for r in done))
        expired = [r for r in todo_main if r["expired"]]
        if expired:
            print(f"  ⚠️ 本命{len(expired)}本が鮮度期限切れ。次点があれば swap で入れ替える")
    live = [r for r in todo_main if not r["expired"]]
    if not live:
        print("本命が尽きています（次点に繰り上げるか、ケースCのその場収集にフォールバック）")
        sys.exit(2)


def cmd_swap(out_id, in_id, reason):
    d = _load()
    if not d["slates"]:
        sys.exit("スレートがありません")
    s = d["slates"][-1]
    ent = {e["id"]: e for e in s["entries"]}
    if out_id not in ent or ent[out_id]["role"] != "main":
        sys.exit(f"{out_id} は本命ではありません")
    if in_id is None:
        backs = sorted([e for e in s["entries"] if e["role"] == "backup" and _remaining(e["freshness_deadline"]) >= 0],
                       key=lambda e: _remaining(e["freshness_deadline"]))
        if not backs:
            sys.exit("繰り上げられる次点がありません（ケースCのその場収集にフォールバック）")
        in_id = backs[0]["id"]
    if in_id not in ent or ent[in_id]["role"] != "backup":
        sys.exit(f"{in_id} は次点ではありません")
    if ent[in_id].get("series") and not ent[out_id].get("series") and sum(
            1 for e in s["entries"] if e["role"] == "main" and e.get("series")) >= 1:
        sys.exit(f"{in_id} はシリーズ候補で、制作に既にシリーズ候補があります（週の3本中1本まで）。別の次点を --in で指定してください")
    ent[out_id]["role"], ent[out_id]["drop_reason"] = "dropped", reason
    ent[in_id]["role"] = "main"
    s["swaps"].append({"date": date.today().isoformat(), "out": out_id, "in": in_id, "reason": reason})
    _save(d)
    print(f"差し替え: {out_id} を外し（{reason}）、次点 {in_id} を本命に繰り上げました")


def cmd_drop(cid, reason):
    d = _load()
    if not d["slates"]:
        sys.exit("スレートがありません")
    for e in d["slates"][-1]["entries"]:
        if e["id"] == cid:
            e["role"], e["drop_reason"] = "dropped", reason
            _save(d)
            print(f"{cid} をスレートから外しました（{reason}）")
            return
    sys.exit(f"{cid} はスレートにありません")


def _tf(v):
    return None if v is None else str(v).lower() in ("1", "true", "yes", "y", "あり", "はい")


def cmd_predict(a):
    """選定の予測を data/selection_predictions.jsonl に追記（kl_predictions.py に形式。編集長の総合予測）。"""
    import kl_predictions as kp
    rows = kp.load_rows()
    now = datetime.now().replace(microsecond=0)
    sim = []
    for x in a.similar or []:                       # ep:views:impressions:ctr
        p = x.split(":")
        sim.append({"ep": p[0], "views": int(p[1]) if len(p) > 1 and p[1] else None,
                    "impressions": int(p[2]) if len(p) > 2 and p[2] else None, "ctr_pct": float(p[3]) if len(p) > 3 and p[3] else None})
    ex = []
    for x in a.ext or []:                           # チャンネル|タイトル|倍率|取得日
        p = x.split("|")
        ex.append({"channel": p[0], "title": p[1] if len(p) > 1 else "", "ratio": float(p[2]) if len(p) > 2 and p[2] else None,
                   "fetched": p[3] if len(p) > 3 else ""})
    strong = len({e["channel"] for e in ex if (e["ratio"] or 0) >= 2}) >= 2 if ex else False
    ext = {"strong": strong, "examples": ex, "note": a.ext_note or ("" if ex else "外部の例なし")}
    rec = {"type": "prediction", "id": kp.next_id(rows), "recorded_at": now.isoformat(),
           "week_of": a.week or _monday(date.today()).isoformat(), "candidate_id": a.cand or "",
           "selected": not a.unselected, "ep": a.ep or "", "genre": a.genre, "topic_type": a.topic_type, "source_kind": a.source_kind,
           "question_type": a.question_type, "question_text": a.question_text, "has_real_object": _tf(a.real_object),
           "jp_available": _tf(a.jp_available), "title_known_name": _tf(a.known_name), "tangible": a.tangible,
           "emma_click": a.emma_click, "similar_eps": sim, "predicted_tier": a.tier,
           "week_rank": a.rank, "reason": a.reason, "if_wrong": a.if_wrong, "external_ref": ext,
           "no_borrow_ok": bool(a.no_borrow_ok), "backfilled": bool(a.backfilled), "decider": a.decider}
    errs = kp.validate_prediction(rec)
    if rec["candidate_id"] and any(p.get("candidate_id") == rec["candidate_id"] and p["week_of"] == rec["week_of"]
                                   for p in kp.merged(rows)):
        errs.append(f"同じ週（{rec['week_of']}）に同じ候補 {rec['candidate_id']} の予測が既にあります（出し直しは検証を歪めるため、"
                    "必要なら predict-link 後に note で補足する）")
    if errs:
        sys.exit("記録できません: " + " / ".join(errs))
    kp.append_row(rec)
    print(f"予測を記録: {rec['id']} week_of={rec['week_of']} {'選んだ' if rec['selected'] else '選ばなかった'} "
          f"段={rec['predicted_tier']} 順位={rec['week_rank']} 外部で強い={ext['strong']}")


def cmd_predict_link(pid, ep):
    import kl_predictions as kp
    rows = kp.load_rows()
    if not any(r.get("type") == "prediction" and r["id"] == pid for r in rows):
        sys.exit(f"{pid} という予測がありません")
    kp.append_row({"type": "link", "id": pid, "ep": ep, "recorded_at": datetime.now().replace(microsecond=0).isoformat()})
    print(f"{pid} を {ep} に対応づけました")


def cmd_predict_unselect(pid, reason):
    """--ep なしで記録した候補のうち、選ばれなかったものを selected=false にする（2026-12-10、kl068 で編集長が指摘した不具合の修正）。"""
    import kl_predictions as kp
    rows = kp.load_rows()
    if not any(r.get("type") == "prediction" and r["id"] == pid for r in rows):
        sys.exit(f"{pid} という予測がありません")
    if any(r.get("type") == "link" and r.get("id") == pid for r in rows):
        sys.exit(f"{pid} は回に対応づけ済みです（選ばれた回は unselect できません）")
    kp.append_row({"type": "select", "id": pid, "selected": False, "reason": reason,
                   "recorded_at": datetime.now().replace(microsecond=0).isoformat()})
    print(f"{pid} を『選ばなかった候補』にしました")


def cmd_predict_show(as_json):
    import kl_predictions as kp
    rows = kp.load_rows()
    early = json.loads(kp.EARLY.read_text(encoding="utf-8")) if kp.EARLY.exists() else {"rows": []}
    if as_json:
        print(json.dumps(kp.summarize(rows, early), ensure_ascii=False, indent=2, default=str))
        return
    for p in kp.merged(rows):
        print(f"{p['id']} {p['week_of']} {'選' if p.get('selected') else '外'} {p.get('ep') or '-'} 段={p['predicted_tier']} "
              f"順位={p.get('week_rank')} 外部強={bool((p.get('external_ref') or {}).get('strong'))}"
              f"{' 後付' if p.get('backfilled') else ''} {(p.get('reason') or '')[:40]}")
    print("\n".join(kp.report_lines(rows, early)))


def main():
    ap = argparse.ArgumentParser(description="週次スレート（制作3本＋次点2本）／選定の予測の記録")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("predict", help="選定の予測を1件記録（編集長の総合予測。8項目）")
    pr.add_argument("--cand", help="news_candidates.json の ID")
    pr.add_argument("--ep", help="制作した回（klNNN。後から predict-link でもよい）")
    pr.add_argument("--week", help="その週の月曜（省略時は今週）")
    pr.add_argument("--unselected", action="store_true", help="選ばなかった候補（項目7）")
    pr.add_argument("--genre")
    pr.add_argument("--topic-type")
    pr.add_argument("--source-kind")
    pr.add_argument("--question-type")
    pr.add_argument("--question-text")
    pr.add_argument("--real-object", help="あり/なし（もう動いている実物）")
    pr.add_argument("--jp-available", help="あり/なし（日本で使える・来る）")
    pr.add_argument("--known-name", help="あり/なし（タイトル先頭の既知の名前）")
    pr.add_argument("--tangible", type=int)
    pr.add_argument("--emma-click", type=int)
    pr.add_argument("--similar", nargs="*", help="似た過去回 ep:7日再生:imp:ctr（例 kl053:109:1800:1.9）")
    pr.add_argument("--tier", help="予測の段（上=7日再生70以上／中=15〜69／下=15未満）")
    pr.add_argument("--rank", type=int, help="同じ週の選んだ回の中の順位（1が最上位）")
    pr.add_argument("--reason", help="理由1行（後付け以外は必須）")
    pr.add_argument("--if-wrong", dest="if_wrong", help="外れたら何が違っていたか1行（後付け以外は必須）")
    pr.add_argument("--ext", nargs="*", help="外部の参照 チャンネル|タイトル|倍率|取得日（2チャンネル以上で倍率2以上なら『外部で強い』）")
    pr.add_argument("--ext-note", help="外部の参照の補足。該当なしなら省略（『外部の例なし』）")
    pr.add_argument("--no-borrow-ok", action="store_true", help="借りない型に当たらないことを確認した")
    pr.add_argument("--backfilled", action="store_true", help="後付け（集計に数えない）")
    pr.add_argument("--decider", default="user", choices=["user", "editor"], help="決定者（2026-12-29〜は editor）")
    pl = sub.add_parser("predict-link", help="予測を制作した回に対応づける")
    pl.add_argument("--id", required=True)
    pl.add_argument("--ep", required=True)
    pu = sub.add_parser("predict-unselect", help="選ばれなかった候補を selected=false にする")
    pu.add_argument("--id", required=True)
    pu.add_argument("--reason", required=True)
    ps = sub.add_parser("predict-show", help="予測の一覧と検証の集計")
    ps.add_argument("--json", action="store_true")
    sub.add_parser("predict-selftest", help="予測の集計ロジックのテスト")
    a = sub.add_parser("add")
    a.add_argument("--main", nargs="*", default=[])
    a.add_argument("--backup", nargs="*", default=[])
    a.add_argument("--week", default=None)
    s = sub.add_parser("show")
    s.add_argument("--json", action="store_true")
    w = sub.add_parser("swap")
    w.add_argument("--out", required=True)
    w.add_argument("--in", dest="in_id", default=None)
    w.add_argument("--reason", required=True)
    r = sub.add_parser("drop")
    r.add_argument("--id", required=True)
    r.add_argument("--reason", required=True)
    args = ap.parse_args()
    if args.cmd == "predict":
        cmd_predict(args)
    elif args.cmd == "predict-link":
        cmd_predict_link(args.id, args.ep)
    elif args.cmd == "predict-unselect":
        cmd_predict_unselect(args.id, args.reason)
    elif args.cmd == "predict-show":
        cmd_predict_show(args.json)
    elif args.cmd == "predict-selftest":
        import kl_predictions as kp
        sys.exit(kp.selftest())
    elif args.cmd == "add":
        cmd_add(args.main, args.backup, args.week)
    elif args.cmd == "show":
        cmd_show(args.json)
    elif args.cmd == "swap":
        cmd_swap(args.out, args.in_id, args.reason)
    else:
        cmd_drop(args.id, args.reason)


if __name__ == "__main__":
    main()
