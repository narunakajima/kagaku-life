#!/usr/bin/env python3
"""kl_cost.py — Gemini API の費用の自動記録と月次の突き合わせ（案件2026-11-30-014 H1、LW 移行プラン P1 の横展開）。

方式（LW の共通設計と同じ考え方）: 単価は rates.json（出典・取得日つき）、呼び出しごとに record_call() が
トークン数を data/api_cost_log.jsonl に1行追記する。**金額は記録時ではなく集計時に rates.json で計算する**ので、
単価を直せば過去の分も直る。単価の無いモデルは「単価なし」として呼び出し数・トークンだけ残し、金額に足さない。

挿入点: kl_gemini_model.wrap_client() の generate_content（KL の Gemini 呼び出しの大半がここを通る。TTS・画像・
ファクトチェック・ニュース採点・BGM QA 等）。記録の失敗は握りつぶす（制作を止めない）。wrap_client を使わない
kl_bgm_tag_library.py・kl_cast_gen.py・kl_cast_video.py の呼び出しは今回は対象外（記録されない＝請求額より少なく出る）。

使い方:
  python3 kl_cost.py month 2026-11                      # 月次の集計（モデル別・スクリプト別・検索クエリ）
  python3 kl_cost.py reconcile 2026-11 --billed 12.34   # 請求額（USD）との突き合わせ。差が大きければ警告
  python3 kl_cost.py selftest                           # ダミーでの自己テスト（実ログには触らない）
環境変数: KL_COST_LOG でログの場所を差し替え（試験用）、KL_COST_OFF=1 で記録を止める。
"""
import json
import os
import sys
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RATES = ROOT / "rates.json"
RECONCILE_WARN = 0.15      # 記録合計と請求額の差がこの割合を超えたら警告（検索課金・未記録スクリプトで少なめに出るのが普通）


def log_path() -> Path:
    return Path(os.environ.get("KL_COST_LOG") or ROOT / "data" / "api_cost_log.jsonl")


def _n(x) -> int:
    try:
        return int(x or 0)
    except (TypeError, ValueError):
        return 0


def _modality_tokens(details, name: str) -> int:
    """candidates_tokens_details（[{modality, token_count}]）から指定モダリティの合計。"""
    tot = 0
    for d in details or []:
        mod = getattr(d, "modality", None)
        mod = getattr(mod, "name", mod)
        if str(mod).upper().endswith(name):
            tot += _n(getattr(d, "token_count", 0))
    return tot


def extract(resp) -> dict:
    """応答の usage_metadata から、記録するトークン数を取る。取れなければ空の辞書。"""
    u = getattr(resp, "usage_metadata", None)
    if u is None:
        return {}
    cand = _n(getattr(u, "candidates_token_count", 0))
    think = _n(getattr(u, "thoughts_token_count", 0))
    details = getattr(u, "candidates_tokens_details", None)
    audio = _modality_tokens(details, "AUDIO")
    image = _modality_tokens(details, "IMAGE")
    text_out = max(cand - audio - image, 0) + think        # 出力（thinking 込み）の文章分
    queries = 0
    for c in (getattr(resp, "candidates", None) or []):
        gm = getattr(c, "grounding_metadata", None)
        queries += len(getattr(gm, "web_search_queries", None) or [])
    return {"prompt": _n(getattr(u, "prompt_token_count", 0)) + _n(getattr(u, "tool_use_prompt_token_count", 0)),
            "out": text_out, "audio_out": audio, "image_out": image, "search_queries": queries}


def record_call(model: str, resp, script: str = None) -> None:
    """1回の呼び出しを追記する。どんな失敗でも例外を出さない（本処理を止めない）。"""
    try:
        if os.environ.get("KL_COST_OFF"):
            return
        t = extract(resp)
        if not t:
            t = {"prompt": 0, "out": 0, "audio_out": 0, "image_out": 0, "search_queries": 0, "no_usage": True}
        if not script:
            script = Path(sys.argv[0]).name if sys.argv and sys.argv[0] else "?"
        row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "model": str(model).replace("models/", ""), "script": script, **t}
        p = log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:       # 追記1行。複数プロセスが同時に書いても行が混ざりにくい
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        pass


def load_rates() -> dict:
    return json.loads(RATES.read_text(encoding="utf-8"))


def _period(model_rates: dict, day: str):
    for p in model_rates.get("periods", []):
        if p.get("from") and day < p["from"]:
            continue
        if p.get("until") and day > p["until"]:
            continue
        return p
    return None


def cost_of(row: dict, rates: dict):
    """1行の金額（USD）。単価が無ければ None。"""
    m = (rates.get("models") or {}).get(row.get("model"))
    if not m or m.get("unpriced"):
        return None
    p = _period(m, (row.get("ts") or "")[:10])
    if not p:
        return None
    usd = _n(row.get("prompt")) * p.get("input", 0) / 1e6
    usd += _n(row.get("out")) * p.get("output", 0) / 1e6
    usd += _n(row.get("audio_out")) * p.get("audio_output", p.get("output", 0)) / 1e6
    usd += _n(row.get("image_out")) * p.get("image_output", p.get("output", 0)) / 1e6
    return usd


def read_rows(month: str = None) -> list:
    p = log_path()
    rows = []
    if not p.exists():
        return rows
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if month is None or (r.get("ts") or "").startswith(month):
            rows.append(r)
    return rows


def log_span():
    """ログ全体の (最初の日, 最後の日, 行数)。ログが無ければ (None, None, 0)。"""
    days = sorted((r.get("ts") or "")[:10] for r in read_rows() if r.get("ts"))
    return (days[0], days[-1], len(days)) if days else (None, None, 0)


def summarize(month: str, rates: dict = None) -> dict:
    rates = rates or load_rates()
    rows = read_rows(month)
    first, last, total = log_span()
    by_model = defaultdict(lambda: {"calls": 0, "usd": 0.0, "unpriced_calls": 0})
    by_script = defaultdict(float)
    queries = 0
    for r in rows:
        c = cost_of(r, rates)
        b = by_model[r["model"]]
        b["calls"] += 1
        if c is None:
            b["unpriced_calls"] += 1
        else:
            b["usd"] += c
            by_script[r.get("script", "?")] += c
        queries += _n(r.get("search_queries"))
    sg = rates.get("search_grounding") or {}
    billable_q = max(queries - _n(sg.get("free_queries_per_month")), 0)
    search_usd = billable_q / 1000 * float(sg.get("usd_per_1000_queries_after_free", 0))
    token_usd = sum(b["usd"] for b in by_model.values())
    return {"month": month, "calls": len(rows), "token_usd": token_usd, "search_queries": queries,
            "log_first": first, "log_last": last, "log_total": total,
            "search_usd": search_usd, "total_usd": token_usd + search_usd,
            "no_usage_calls": sum(1 for r in rows if r.get("no_usage")),
            "by_model": dict(by_model), "by_script": dict(by_script)}


def print_summary(s: dict) -> None:
    print(f"== {s['month']} Gemini 費用（記録からの推計。単価 rates.json）==")
    print(f"呼び出し {s['calls']} 回 / トークン分 ${s['token_usd']:.2f} / 検索 {s['search_queries']} クエリ "
          f"（無料枠超過分 ${s['search_usd']:.2f}）/ 合計 ${s['total_usd']:.2f}")
    for m, b in sorted(s["by_model"].items(), key=lambda kv: -kv[1]["usd"]):
        extra = f"（単価なし {b['unpriced_calls']} 回は金額に未算入）" if b["unpriced_calls"] else ""
        print(f"  {m:<28} {b['calls']:>5} 回  ${b['usd']:.2f} {extra}")
    for sc, usd in sorted(s["by_script"].items(), key=lambda kv: -kv[1])[:10]:
        print(f"  [script] {sc:<30} ${usd:.2f}")
    # 2026-12-10: 11月の評価で「ログ1,136行あるのに11月は1回」と読まれた。記録の開始は 2026-11-30（H1）で、
    # 1,136行のほとんどは12月分だった。集計が拾えていないのではなく、記録の開始前で記録が無い。誤読を防ぐため、
    # 対象月の初日より後に記録が始まっていれば、その旨と、ログ全体の行数・期間を必ず出す。
    first = s.get("log_first")
    if first is None:
        print(f"  注意: 費用ログ（{log_path()}）がまだありません")
    else:
        print(f"  ログ全体: {s['log_total']} 行（{first}〜{s['log_last']}）。このうち {s['month']} は {s['calls']} 行")
        if first > f"{s['month']}-01" and first[:7] <= s["month"]:
            print(f"  注意: 費用の記録は {first} に始まった（kl_cost.py の導入日）。{s['month']} のそれより前の呼び出しは"
                  "記録されていないので、この月の金額は実際より少ない（請求額は Google の画面で見る）")
        elif first[:7] > s["month"]:
            print(f"  注意: 費用の記録は {first} に始まった。{s['month']} は記録の開始前なので、ここからは出せない")
    if s["no_usage_calls"]:
        print(f"  注意: usage_metadata が取れなかった呼び出し {s['no_usage_calls']} 回（金額に入っていない）")


def reconcile(month: str, billed: float) -> int:
    s = summarize(month)
    print_summary(s)
    est = s["total_usd"]
    diff = est - billed
    ratio = (diff / billed) if billed else 0.0
    print(f"\n請求額 ${billed:.2f} / 記録の推計 ${est:.2f} / 差 {diff:+.2f}（{ratio:+.0%}）")
    unpriced = sum(b["unpriced_calls"] for b in s["by_model"].values())
    if abs(ratio) > RECONCILE_WARN:
        print(f"⚠️ 差が±{RECONCILE_WARN:.0%}を超えています。確認する点: 単価の更新漏れ（rates.json）、単価なしモデル（{unpriced}回）、"
              "記録していないスクリプト（kl_bgm_tag_library / kl_cast_gen / kl_cast_video）、プロンプト200k超の割増、"
              "Gemini 以外の課金（Freesound 等。Openverse は無料・匿名）。")
        return 1
    print("差は許容内です。")
    return 0


def selftest() -> int:
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="klcost_"))
    os.environ["KL_COST_LOG"] = str(tmp / "log.jsonl")
    os.environ.pop("KL_COST_OFF", None)
    bad = []

    def chk(name, cond):
        print(("OK  " if cond else "NG  ") + name)
        if not cond:
            bad.append(name)

    class NS:
        def __init__(self, **k):
            self.__dict__.update(k)

    def resp(prompt, cand, think=0, audio=0, queries=0):
        det = [NS(modality=NS(name="AUDIO"), token_count=audio)] if audio else None
        gm = NS(web_search_queries=["q"] * queries)
        return NS(usage_metadata=NS(prompt_token_count=prompt, candidates_token_count=cand, thoughts_token_count=think,
                                    tool_use_prompt_token_count=0, candidates_tokens_details=det),
                  candidates=[NS(grounding_metadata=gm)])

    rates = load_rates()
    chk("rates.json に出典と取得日", bool(rates.get("source")) and bool(rates.get("fetched_at")))
    record_call("models/gemini-3.8-flash", resp(1_000_000, 500_000, 500_000), "t.py")      # 入力0.75 + 出力(0.5+0.5)M×3.75
    record_call("gemini-3.8-flash-tts", resp(100_000, 1_000_000, 0, 1_000_000), "t.py")    # 入力0.05 + 音声9.00
    record_call("gemini-3.7-flash", resp(10, 10), "u.py")                                  # 単価なし
    record_call("gemini-3.8-flash", object(), "u.py")                                      # usage 無し
    rows = read_rows()
    chk("4行追記・models/ を除去", len(rows) == 4 and rows[0]["model"] == "gemini-3.8-flash")
    chk("flash の金額 = 0.75 + 3.75", abs(cost_of(rows[0], rates) - 4.5) < 1e-9)
    chk("tts の金額 = 0.05 + 9.00（音声は音声単価）", abs(cost_of(rows[1], rates) - 9.05) < 1e-9)
    chk("単価なしは None", cost_of(rows[2], rates) is None)
    s = summarize(time.strftime("%Y-%m"), rates)
    chk("集計: 合計 13.55・単価なし1・usage無し1", abs(s["token_usd"] - 13.55) < 1e-6
        and s["by_model"]["gemini-3.7-flash"]["unpriced_calls"] == 1 and s["no_usage_calls"] == 1)
    old = {"ts": "2027-02-01T00:00:00", "model": "gemini-3.8-flash", "prompt": 1_000_000, "out": 0}
    chk("価格改定（2027-01-01〜）の単価が使われる", abs(cost_of(old, rates) - 1.50) < 1e-9)
    chk("reconcile: 差が小さければ 0", reconcile(time.strftime("%Y-%m"), 13.5) == 0)
    chk("reconcile: 差が大きければ 1", reconcile(time.strftime("%Y-%m"), 30.0) == 1)
    os.environ["KL_COST_OFF"] = "1"
    record_call("gemini-3.8-flash", resp(1, 1), "x.py")
    chk("KL_COST_OFF で記録しない", len(read_rows()) == 4)
    (tmp / "not_a_dir").write_text("x")  # ファイルの下には書けない（環境変数にヌル文字は入れられない）
    os.environ["KL_COST_LOG"] = str(tmp / "not_a_dir" / "log.jsonl")
    os.environ.pop("KL_COST_OFF")
    try:
        record_call("gemini-3.8-flash", resp(1, 1), "x.py")
        ok = True
    except Exception:  # noqa: BLE001
        ok = False
    chk("書き込み不能でも例外を出さない", ok)
    print("\n" + ("全て合格" if not bad else f"不合格 {len(bad)} 件: {bad}"))
    return 0 if not bad else 1


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("month", "reconcile", "selftest"):
        print(__doc__)
        return 2
    if a[0] == "selftest":
        return selftest()
    month = a[1] if len(a) > 1 else date.today().strftime("%Y-%m")
    if a[0] == "month":
        print_summary(summarize(month))
        return 0
    if "--billed" not in a:
        sys.exit("reconcile には --billed <USD> が必要です")
    return reconcile(month, float(a[a.index("--billed") + 1]))


if __name__ == "__main__":
    sys.exit(main())
