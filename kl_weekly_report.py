#!/usr/bin/env python3
"""週次フィードバックレポート（案件 2026-11-30-020）。data/early_metrics.json と data/weekly_feedback_config.json から
Slack #kagaku-life 向けの文面を作る。投稿は team_scheduled.py の post_weekly_report が行う（週次の更新の後）。
  python3 kl_weekly_report.py   # 文面を標準出力に出すだけ（投稿しない）

編集長（ケビン）の判断で決めた書式・基準:
- 本編: 公開後7日の窓が完了した回のうち、直近2週に公開した回を対象。imp の段は 100未満／100〜999／1,000以上。
  CTR は imp 500以上の回だけ、クリック（ctr×imp）合算 ÷ imp 合算。
- Shorts: 公開後3日の窓が完了した回のうち直近2週に公開した回。3日再生の段（同じ3段）と100未満の本数。
- 旗: 対象の回が、その回より前に公開した同種の直前8本（3本以上あるとき）の中央値の5分の1未満、または5倍超なら「いつもと違う動き」。
  閾値は BASE_N・FLAG_RATIO。2026-11-30 のセッションで実データ（kl031 以降）を見て決めた:
  3倍では Shorts の約半数に旗が立つ（Shorts は「フィードに乗って1,000前後」か「乗らずに100未満」の二極で、中央値がその谷に来るため）。
  10倍では本編 kl055（直前8本の中央値の約7.6倍）を見逃す。基準を「直近2週より前の8本」にすると、伸びた時期の回が
  古い低い時期と比べられて旗だらけになるので、回ごとに「その回の直前8本」と比べる。
- 段階1（観察のみ・4週）は「変更なし（観察期間）」。段階2以降は active_change の事前登録内容を載せる。"""
import json
import statistics
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EARLY = ROOT / "data" / "early_metrics.json"
CONFIG = ROOT / "data" / "weekly_feedback_config.json"
RECENT_DAYS = 14
CTR_MIN_IMP = 500
TIERS = ("100未満", "100〜999", "1,000以上")


def tier(n: int) -> str:
    return TIERS[0] if n < 100 else (TIERS[1] if n < 1000 else TIERS[2])


def _d(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


def _split(rows, kind, win, latest):
    """窓が完了した回を (直近2週に窓が終わった回, 全部（公開順）) に分ける。その window_days の行があること自体が窓の完了を意味する。"""
    rs = sorted([r for r in rows if r["kind"] == kind and r["window_days"] == win and r.get("publish_date")],
                key=lambda r: (r["publish_date"], r["ep"]))
    cutoff = latest - timedelta(days=win + RECENT_DAYS - 1)
    recent = sorted([r for r in rs if _d(r["publish_date"]) >= cutoff], key=lambda r: r["ep"])
    return recent, rs


BASE_N = 8        # 基準線 = その回より前に公開した同種の直前 BASE_N 本の中央値
FLAG_RATIO = 5    # 中央値の 1/FLAG_RATIO 未満、または FLAG_RATIO 倍超で旗


def _flag(recent, all_rows, key, label):
    out = []
    for r in recent:
        i = all_rows.index(r)
        prev = all_rows[max(0, i - BASE_N):i]
        if len(prev) < 3:
            continue
        med = statistics.median(p[key] for p in prev)
        if med <= 0:
            continue
        if r[key] < med / FLAG_RATIO:
            out.append(f"{r['ep']} の{label} {r[key]:,}（直前{len(prev)}本の中央値 {med:,.0f} の{FLAG_RATIO}分の1未満）")
        elif r[key] > med * FLAG_RATIO:
            out.append(f"{r['ep']} の{label} {r[key]:,}（直前{len(prev)}本の中央値 {med:,.0f} の{FLAG_RATIO}倍超）")
    return out


def _tier_line(label, items, key):
    counts = {t: 0 for t in TIERS}
    for r in items:
        counts[tier(r[key])] += 1
    return f"• {label}: " + " ／ ".join(f"{t} {counts[t]}本" for t in TIERS)


def build_report(early: dict, config: dict, today: date = None) -> str:
    today = today or date.today()
    latest = _d(early["latest_data_date"])
    rows = early["rows"]
    L = [f"📊 *週次フィードバック（{today.isoformat()}、最新データ {latest.isoformat()}）*", ""]

    m_recent, m_older = _split(rows, "main", 7, latest)
    L.append("*本編（公開後7日値・7日窓が直近2週で終わった回）*")
    if m_recent:
        L.append(_tier_line("imp の段", m_recent, "impressions"))
        for r in m_recent:
            L.append(f"   ・{r['ep']}: imp {r['impressions']:,}（{tier(r['impressions'])}）")
        big = [r for r in m_recent if r["impressions"] >= CTR_MIN_IMP]
        if big:
            clicks = sum(r["ctr_pct"] * r["impressions"] / 100 for r in big)
            imp = sum(r["impressions"] for r in big)
            L.append(f"• CTR（imp {CTR_MIN_IMP}以上の{len(big)}本の合算）: {clicks / imp * 100:.1f}%（クリック約{clicks:.0f} ÷ imp {imp:,}）")
        else:
            L.append(f"• CTR: 対象なし（imp {CTR_MIN_IMP}以上の回がない）")
    else:
        L.append("• 対象の回なし（直近2週に7日窓が完了した本編がない）")

    s_recent, s_older = _split(rows, "shorts", 3, latest)
    L += ["", "*Shorts（公開後3日値・3日窓が直近2週で終わった回）*"]
    if s_recent:
        L.append(_tier_line("3日再生の段", s_recent, "views"))
        for r in s_recent:
            L.append(f"   ・{r['ep']}: 3日再生 {r['views']:,}（{tier(r['views'])}）")
        low = sum(1 for r in s_recent if r["views"] < 100)
        L.append(f"• 3日再生が100未満: {low}本 / {len(s_recent)}本")
    else:
        L.append("• 対象の回なし（直近2週に3日窓が完了したShortsがない）")

    flags = _flag(m_recent, m_older, "impressions", "7日imp") + _flag(s_recent, s_older, "views", "3日再生")
    L += ["", "*旗（いつもと違う動き）*"]
    L += [f"• 🚩 {f}" for f in flags] if flags else ["• なし"]

    try:   # 選定の予測と実績（案件 2026-12-09-004）。失敗しても週次レポート本体は出す
        import kl_predictions as kp
        L += kp.report_lines(kp.load_rows(), early)
    except Exception as e:  # noqa: BLE001
        L += ["", "*選定の予測と実績*", f"• 集計できませんでした（{type(e).__name__}: {e}）"]

    L += ["", "*施策*"]
    stage = config.get("stage", 1)
    if stage <= 1:
        wk, total = "", config.get("stage1_weeks", 4)
        if config.get("stage1_start"):
            n = (today - _d(config["stage1_start"])).days // 7 + 1
            wk = f"（{min(n, total)}週目 / {total}週）"
        L.append(f"• 変更なし（観察期間）{wk}")
        if wk and n > total:
            L.append(f"• 観察期間の{total}週を経過。段階2への移行は編集長の判断待ち")
    else:
        ch = config.get("active_change")
        if ch:
            L += [f"• 走っている変更: {ch.get('name', '')}",
                  f"   ・仮説: {ch.get('hypothesis', '')}", f"   ・狙う指標: {ch.get('metric', '')}",
                  f"   ・判定日: {ch.get('judge_date', '')}", f"   ・戻す条件: {ch.get('revert_condition', '')}"]
        else:
            L.append(f"• 変更なし（段階{stage}・走っている変更はない）")
    return "\n".join(L)


def build_from_files() -> str:
    early = json.loads(EARLY.read_text(encoding="utf-8"))
    config = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    return build_report(early, config)


if __name__ == "__main__":
    print(build_from_files())
