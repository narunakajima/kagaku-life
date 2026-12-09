"""
kl_fact_check.py — くらしを変える科学 台本ファクトチェックスクリプト

STAGE3（kl_paper_hypecheck.py）は論文選定段階で「論文本体 vs 二次報道」を検証するが、
台本執筆後に「実際に書いたナレーション vs 論文本体」が食い違っていないかは
これまで人間の目視チェック（kl_confirmation_doc.pyのチェックリスト）任せだった。
本スクリプトはそこをGemini（Google Searchグラウンディング付き）で自動化する。

episodes/kl{NNN}.json の reference_index 付きシーン（finding/data）を参照論文ごとに
まとめ、Geminiに実際に論文を検索・確認させたうえで、以下を照合する:
- 数値（成功率・人数・統計的有意差等）が論文本文の記載と一致しているか
- 所属機関名が出典の記載と一致しているか
- ヘッジ表現（研究段階である旨・限界の記載）が省略されていないか
- 論文が扱っていないスコープにまで話を広げていないか（誇張の混入）

「査読」「プレプリント」語のナレーション内混入チェックは検索不要の単純な
文字列チェックのため、Gemini呼び出しとは別にPythonで直接行う。

2026-09-29追加: 健康の話題の語り方のチェック（検索なし、エピソード全体で1回）。
YouTubeは2026年7月、AIの語り手が専門家を装って健康・医療の助言をする内容を
収益化の対象外にした（YouTubeヘルプ「不自然なコンテンツ」）。一方、特定の医学研究の
結果を紹介・議論すること自体は医療に関する誤情報ポリシーの例外として明記されている。
そこで台本が「研究結果の紹介」にとどまり、①視聴者への健康上の助言（「〜しましょう」
「〜すれば治る」、薬・サプリの勧め等）、②語り手が医師・専門家を名乗る、
③研究段階の結果を確立した治療法のように語る、のいずれにもなっていないかを確認する
（ネタ選定パイプライン作り直し、PIPELINE_REDESIGN.md §9）。

Opusは使わない。Geminiのみで完結する（STAGE2/STAGE3と同方針）。

2026-12-10追加: 一次資料の本文をスクリプトが取得して照合の入力に入れる（11月の月次評価 提案3）。それまでは
Gemini の検索だけに任せていたため、①検索で見つかる版が古い（kl062: 資料の更新前の版と照合して誤検知5回）、
②本文に無い表・グラフのデータを読めない（kl065: ページに埋め込まれたグラフのデータの列 sim_stated を読み落とし、
条件も取り違えて high_risk 2件）という誤検知が続き、免除4件になった。今は references[].url（無ければ doi）を
取得し、HTML は表を「|」区切りの行に、図の説明・画像の代替テキスト・SVG のラベルを残し、ページの <script> に
埋め込まれたグラフのデータ（JSON）を台詞・カードの数字と重なる順に抜き出して渡す。PDF は pypdf で本文を取る。
取得できなかった資料は従来どおり検索だけで照合する（--no-fetch で全資料を従来どおりにできる）。
取り出し結果は --source-preview N で API を呼ばずに確かめられる。

使い方:
  python3 kl_fact_check.py --episode kl001

出力: ~/Desktop/kagaku-life/fact_check_result.json
（Desktopは常に最新1エピソード分の確認用。エピソードIDのサブフォルダは作らない）
"""

import argparse
import json
import os
import kl_gemini_model as gm
import kl_search_stats as kss
import re
import sys
import time
from pathlib import Path

from google import genai
from google.genai import types

sys.stdout.reconfigure(line_buffering=True)

BASE_DIR = Path(__file__).parent
DESKTOP_DIR = Path.home() / "Desktop" / "kagaku-life"

API_KEY = os.environ.get("GEMINI_API_KEY_KL") or os.environ.get("GEMINI_API_KEY", "")
MODEL = "models/" + gm.primary()
CALL_DELAY_SEC = 1.5
# 2026-11-24: 台詞・資料カードが多い資料（kl061 の index 0、カード9枚）は検索つきの照合が60秒を越え、
# 504 DEADLINE_EXCEEDED で3回とも落ちた。既定は変えず、--timeout-sec（または環境変数）で延ばせるようにした。
REQUEST_TIMEOUT_MS = int(os.environ.get("KL_FACT_CHECK_TIMEOUT_MS", "60000"))

JARGON_WORDS = ["査読", "プレプリント"]

# 一次資料の取得（2026-12-10〜）。上限は1資料あたりの文字数（Flash の入力単価で1資料 約$0.03 以内）
SOURCE_TEXT_MAX = 80_000        # 本文（表・図の説明を含む）
SOURCE_DATA_MAX = 120_000       # ページに埋め込まれたグラフ・表のデータ（JSON。長い文字列は60字に縮める）
SOURCE_FETCH_TIMEOUT = 30
SOURCE_UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
             "Accept-Language": "en,ja;q=0.8"}

PROMPT_TEMPLATE = """あなたは懐疑的なファクトチェック担当者です。以下の論文について実際に検索・
確認し、番組のナレーション原稿がその論文の内容と食い違っていないかを検証してください。

【論文】
タイトル: {title}
著者: {authors}
掲載誌: {venue}
発表年: {year}
DOI/URL: {doi_url}
所属機関（ナレーションでの表記）: {institution}

【この論文について書かれたナレーション原稿（複数シーンをまとめて表示）】
{narration_block}
{card_block}{source_block}
確認すること:
- ナレーション内の具体的な数値（成功率・人数・統計的有意差の有無等）が、論文本文の
  実際の記載と一致しているか
- 所属機関名がナレーションの表記と一致しているか
- 論文側のヘッジ表現（「予備的な結果」「限定的な条件下」等）や研究段階であることが、
  ナレーションで断定的な表現に変わっていないか
- ナレーションが、論文が実際には扱っていない範囲にまで話を広げていないか（誇張）
{card_instructions}{source_instructions}
出力は次のJSON形式のみで、他のテキスト・Markdown装飾は一切含めないこと:
{{"numbers_match": true|false, "institution_match": true|false, "hedging_preserved": true|false,
"scope_exaggerated": true|false, {card_json}"issues": ["具体的な問題点", ...], "overall": "ok|caution|high_risk",
"reasoning": "..."}}
"""


HEALTH_TONE_PROMPT = """あなたはYouTubeのポリシーに詳しい台本チェック担当です。以下は、学術研究を一般向けに
紹介する日本語チャンネルの台本（ナレーション全文・タイトル・概要欄）です。語り手の声はAIで
合成しています。登場するのは固定の二人（架空の人物、声はAI）です。

このチャンネルは「研究結果を紹介する」番組であり、視聴者に健康上の助言をする番組ではありません。
次のいずれかに当たる箇所がないか確認してください。
1. 視聴者への健康・医療上の助言や指示（例:「〜しましょう」「〜を試してみてください」
   「〜すれば治ります」、薬・サプリ・治療法を勧める、用量を示す）。二人が自分のこととして
   語る仮定の話や、研究内容の説明は助言に当たらない
2. 語り手が医師・専門家・研究者本人を名乗る、またはそう装う
3. 研究段階の結果（動物実験・小規模試験・承認前の治療など）を、すでに確立した治療法や
   誰にでも効く方法のように語っている

【タイトル】{title}
【概要欄】{description}
【ナレーション】
{narrations}

出力は次のJSON形式のみで、他のテキスト・Markdown装飾は一切含めないこと。該当がなければ issues は空配列:
{{"issues": [{{"where": "S05 など場所", "type": "advice|expert_claim|overclaim", "text": "該当箇所の引用", "fix": "直し方の案"}}],
"overall": "ok|caution|high_risk", "reasoning": "..."}}
"""


# 2026-10-16: 構成 v2 の資料カード（scene.source_card）を資料ごとの照合に入れる。
# カードは画面に「原文」として出るので、quote_type が「原文」の引用は一字一句の一致まで確かめる。
CARD_MARKER = "［画面の資料カード］"

CARD_BLOCK_TEMPLATE = """
【この資料について画面に出す「資料カード」（一次資料の該当箇所を文字で見せるカード）】
{cards}
"""

CARD_INSTRUCTIONS = """- 資料カードの「原文の引用」（quote_type: 原文）が、この資料の本文と一字一句同じか（句読点・英数字・
  かな漢字の表記まで）。原文の1文から連続した一部を抜き出したもの（前後を切っただけ）は一致とみなす。
  途中の語の言い換え・抜け・語順の違いがあれば不一致。「要約」の行は、内容・数字・条文番号が
  資料の記載と合っているか
"""


SOURCE_BLOCK_TEMPLATE = """
【この資料の現在の本文（番組のスクリプトが {fetched_at} に {url} から取得したもの。表は1行ずつ「|」区切り、
図の説明・画像の代替テキストは［図］、ページに埋め込まれたグラフ・表のデータは【グラフ・表のデータ】の下に JSON で示す）】
{text}
"""

SOURCE_INSTRUCTIONS = """- 数値・引用の照合は、まず上の「現在の本文」（表・図の説明・グラフのデータを含む）で行うこと。検索で見つかる版は
  更新前の古い版のことがある。現在の本文と検索結果が食い違うときは現在の本文を正とし、検索結果だけにある数字を
  根拠に「誤り」としない
- 本文の文章に無い数字でも、表・図の説明・グラフのデータのどこかにあれば「資料に無い」としない。グラフのデータは
  条件（系列名・列名・キー）ごとに値が分かれているので、台詞が言っている条件と同じ系列・列の値と比べ、
  別の条件の値と取り違えないこと。問題として挙げるときは、根拠にした本文の箇所（表・データのキー名を含む）を issues に書く
"""


def _html_to_text(html: str) -> tuple:
    """HTML → (本文, 埋め込みデータのブロックのリスト)。表は行ごとに「|」区切り、図の説明・alt・SVG のラベルを残す。"""
    import html as htmllib
    datas = []
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.I | re.S):
        attrs, body = m.group(1), m.group(2).strip()
        if not body or re.search(r"\bsrc\s*=", attrs) or "self.__next_f" in body \
                or "__reactRouterContext" in body:
            continue    # 外部スクリプト・Next.js の描画データ（表示済みの本文の重複と SVG のパスで、照合に使える数字はほぼ無い）
        # グラフ・表のデータらしいもの: JSON の型、または「"キー": 数字」が多い（ライブラリのコードは落とす）
        is_json = re.search(r"application/(ld\+)?json", attrs, re.I) is not None
        if is_json or len(re.findall(r"\"[^\"\n]{1,80}\"\s*:\s*-?\d", body)) >= 5:
            datas.append(re.sub(r"\s+", " ", body))
    h = re.sub(r"<(script|style|noscript|template)\b.*?</\1>", " ", html, flags=re.I | re.S)
    h = re.sub(r"<!--.*?-->", " ", h, flags=re.S)

    def _row(m):    # 表の1行を「| セル | セル |」の1行にする（セルの中の改行・div で行が割れないように）
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)(?=<t[dh]\b|$)", m.group(1), flags=re.I | re.S)
        cells = [re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in cells]
        return "\n| " + " | ".join(cells) + " |\n" if any(cells) else "\n"
    h = re.sub(r"<tr\b[^>]*>(.*?)</tr\s*>", _row, h, flags=re.I | re.S)
    h = re.sub(r"<img\b[^>]*?\balt\s*=\s*[\"']([^\"']+)[\"'][^>]*>", lambda m: f"\n［図］{m.group(1)}\n", h, flags=re.I)
    h = re.sub(r"<figcaption\b[^>]*>", "\n［図］", h, flags=re.I)
    h = re.sub(r"<caption\b[^>]*>", "\n［表］", h, flags=re.I)
    h = re.sub(r"<(br|/p|/div|/li|/h[1-6]|/tr|/table|/figure|/figcaption|/caption|/section|/article|/blockquote|/pre|/text|/tspan)\b[^>]*>",
               "\n", h, flags=re.I)
    h = re.sub(r"<li\b[^>]*>", "\n・", h, flags=re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    h = htmllib.unescape(h)
    lines = [re.sub(r"[ \t\u00a0]+", " ", ln).strip() for ln in h.splitlines()]
    out, prev = [], None
    for ln in lines:
        if not ln or ln in ("|", "| |") or ln == prev:
            continue
        out.append(ln)
        prev = ln
    return "\n".join(out), datas


def _pdf_to_text(raw: bytes) -> str:
    try:
        import io
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        return "\n".join((pg.extract_text() or "") for pg in reader.pages[:60])
    except Exception:  # noqa: BLE001
        return ""


def _numbers(text: str) -> set:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text or "")}


COMMON_NUMBERS = {str(i) for i in range(11)} | {"100"}


def _js_literals(js: str) -> list:
    """スクリプト中の「= {…}」「= […]」のうち、JSON として読めるものを取り出す（JS のコードは落ちる）。"""
    out = []
    for m in re.finditer(r"=\s*([\[{])", js):
        i, depth, instr, esc = m.start(1), 0, None, False
        for j in range(i, len(js)):
            c = js[j]
            if instr:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == instr:
                    instr = None
                continue
            if c in "\"'`":
                instr = c
            elif c in "[{":
                depth += 1
            elif c in "]}":
                depth -= 1
                if depth == 0:
                    try:
                        out.append(json.loads(js[i:j + 1]))
                    except ValueError:
                        pass
                    break
    return out


def _shrink(o, n: int = 60):
    """長い文字列（本文の重複・HTML の説明）を縮めて、数字とキーを残す。"""
    if isinstance(o, str):
        return o if len(o) <= n else o[:n] + "…"
    if isinstance(o, list):
        return [_shrink(x, n) for x in o]
    if isinstance(o, dict):
        return {k: _shrink(v, n) for k, v in o.items()}
    return o


def _data_pieces(datas: list) -> list:
    """埋め込みスクリプト → 照合に渡すデータの文字列のリスト。JSON として読めた値だけを縮めて使い、
    読めなければ（JSON 型のスクリプトなど）空白を詰めた原文を2万字まで使う。"""
    pieces = []
    for d in datas:
        lits = [json.dumps(_shrink(x), ensure_ascii=False, separators=(",", ":")) for x in _js_literals(d)]
        lits = [x for x in lits if len(x) > 40]
        if lits:
            pieces += lits
        else:
            try:
                pieces.append(json.dumps(_shrink(json.loads(d)), ensure_ascii=False, separators=(",", ":")))
            except ValueError:
                pieces.append(d[:20_000])
    return pieces


def _pick_data(datas: list, claim_text: str, limit: int) -> str:
    """埋め込みデータを、台詞・カードの数字（0〜10・100 のようなありふれた数は除く）と重なる数が多い順に、上限まで並べる。"""
    want = _numbers(claim_text) - COMMON_NUMBERS
    ranked = sorted(_data_pieces(datas), key=lambda d: -len(want & _numbers(d)))
    out, used = [], 0
    for d in ranked:
        if used >= limit:
            break
        piece = d[: limit - used]
        out.append(piece)
        used += len(piece)
    return "\n".join(out)


def fetch_source_text(ref: dict, claim_text: str = "") -> dict:
    """一次資料を取得して照合用の本文にする。{"url", "fetched_at", "text", "chars", "data_blocks", "error"}。
    取得・解析の失敗は例外にせず error に入れる（検索だけの照合に戻す）。"""
    import urllib.request
    url = ref.get("url") or (f"https://doi.org/{ref['doi']}" if ref.get("doi") else "")
    res = {"url": url, "fetched_at": time.strftime("%Y-%m-%d %H:%M"), "text": "", "chars": 0, "data_blocks": 0, "error": None}
    if not url:
        res["error"] = "URL・DOI が無い"
        return res
    import urllib.error
    import urllib.parse

    def _get(u):
        with urllib.request.urlopen(urllib.request.Request(u, headers=SOURCE_UA), timeout=SOURCE_FETCH_TIMEOUT) as r:
            return r.read(20_000_000), r.headers.get("Content-Type", ""), r.headers.get_content_charset()
    try:
        try:
            raw, ctype, charset = _get(url)
        except urllib.error.HTTPError as e:   # Python 3.9 の urllib は 308 をたどらない（kl062 の figure.ai）
            loc = e.headers.get("Location") if e.code in (307, 308) else None
            if not loc:
                raise
            raw, ctype, charset = _get(urllib.parse.urljoin(url, loc))
        if not charset:
            m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", raw[:5000], re.I)
            charset = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    except Exception as e:  # noqa: BLE001
        res["error"] = f"取得失敗: {type(e).__name__}: {e}"[:200]
        return res
    if raw[:5] == b"%PDF-" or "pdf" in ctype.lower():
        text, datas = _pdf_to_text(raw), []
    else:
        try:
            decoded = raw.decode(charset, "replace")
        except LookupError:
            decoded = raw.decode("utf-8", "replace")
        text, datas = _html_to_text(decoded)
    if len(text.strip()) < 200 and not datas:
        res["error"] = f"本文をほとんど取り出せなかった（{len(text.strip())}字。PDF の画像だけ・ログインが要るページなど）"
        return res
    body = text[:SOURCE_TEXT_MAX]
    if len(text) > SOURCE_TEXT_MAX:
        # 長い資料（PDF の論文など）は先頭の 3/4 と、残りのうち台詞・カードの数字（ありふれた数を除く）を含む行を渡す。
        # 表・図の説明は論文の後半にあることが多く、先頭だけで切ると数字の照合ができないため
        head_max = SOURCE_TEXT_MAX * 3 // 4
        want = _numbers(claim_text) - COMMON_NUMBERS
        rest, used = [], 0
        for ln in text[head_max:].splitlines():
            if want & _numbers(ln) and used + len(ln) <= SOURCE_TEXT_MAX - head_max:
                rest.append(ln)
                used += len(ln) + 1
        body = (text[:head_max] + f"\n…（本文が長いので先頭 {head_max} 字で切り、以下は残りのうち台詞・カードの数字を含む行だけ）\n"
                + "\n".join(rest))
    data = _pick_data(datas, claim_text, SOURCE_DATA_MAX) if datas else ""
    if data:
        body += "\n\n【グラフ・表のデータ（ページに埋め込まれていたもの）】\n" + data
    res.update(text=body, chars=len(body), data_blocks=len(datas))
    return res


def card_entries(scene: dict) -> list:
    """シーンの source_card を、照合用の文字列にする（reference_index, 文字列）のリスト。
    scene.visuals（画像の列、2026-11-08）の資料カード・グラフも、それぞれの資料に照合する。"""
    import kl_dialogue as D
    out = []
    for v in D.scene_visuals(scene):
        src = D.visual_source(v)
        if src not in ("source_card", "chart"):
            continue
        pseudo = {"scene_id": scene["scene_id"], src: v[src],
                  "reference_index": v.get("reference_index", v[src].get("reference_index", scene.get("reference_index")))}
        out += _card_entries_one(pseudo)
    return out + _card_entries_one(scene)


def _card_entries_one(scene: dict) -> list:
    ch = scene.get("chart")
    if ch and not scene.get("source_card"):
        import kl_motion
        idx = ch.get("reference_index", scene.get("reference_index"))
        if idx is None:
            return []
        return [(idx, f"S{scene['scene_id']:02d} 画面のグラフ（数字は資料の記載と一致しているか）: " + kl_motion.chart_text(ch))]
    card = scene.get("source_card")
    if not card:
        return []
    idx = card.get("reference_index", scene.get("reference_index"))
    if idx is None:
        return []
    parts = [f"S{scene['scene_id']:02d} 出典表示: {card.get('source', '')}"]
    if card.get("quote"):
        parts.append(f"  引用（{card.get('quote_type', '原文')}）: 「{card['quote']}」")
    for it in card.get("items") or []:
        parts.append(f"  要約: {it}")
    return [(idx, "\n".join(parts))]


def strip_code_fence(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    return m.group(1) if m else text


def check_reference(client: genai.Client, ref: dict, narrations: list, retries: int = 3,
                    cards: "list | None" = None, source: "dict | None" = None) -> dict:
    narration_block = "\n\n".join(f"- {n}" for n in narrations) or "（台詞なし。資料カードのみ）"
    cards = cards or []
    has_src = bool(source and source.get("text"))
    prompt = PROMPT_TEMPLATE.format(
        card_block=CARD_BLOCK_TEMPLATE.format(cards="\n".join(cards)) if cards else "",
        card_instructions=CARD_INSTRUCTIONS if cards else "",
        source_block=SOURCE_BLOCK_TEMPLATE.format(fetched_at=source["fetched_at"], url=source["url"], text=source["text"])
        if has_src else "",
        source_instructions=SOURCE_INSTRUCTIONS if has_src else "",
        card_json='"card_quote_exact": true|false|null, ' if cards else "",
        title=ref.get("title") or "(不明)",
        authors=", ".join(ref.get("authors", [])) or "(不明)",
        venue=ref.get("venue") or "(不明)",
        year=ref.get("year") or "(不明)",
        doi_url=ref.get("doi") or ref.get("url") or "(不明)",
        institution=ref.get("institution") or "(不明)",
        narration_block=narration_block,
    )
    for attempt in range(retries):
        try:
            resp = client.models.generate_content(
                model=MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                ),
            )
            raw = strip_code_fence(resp.text or "")
        except Exception as e:  # noqa: BLE001  （呼び出し自体の失敗だけを再試行する）
            if attempt < retries - 1:
                wait = 2 ** (attempt + 1)
                print(f"    ⚠️ Gemini呼び出し失敗、{wait}秒待って再試行: {e}", file=sys.stderr)
                time.sleep(wait)
                continue
            return {
                "numbers_match": None, "institution_match": None, "hedging_preserved": None,
                "scope_exaggerated": None, "issues": [], "overall": "caution",
                "reasoning": f"Gemini呼び出しが{retries}回とも失敗: {e}",
            }
        # 2026-11-13 指示004: JSON が読めないときは検索つきで呼び直さず、1回目の応答を検索なしで1回だけ整形し直す
        # （2026-09-04 の「解析失敗も検索つきで再試行」は廃止。再試行のたびに検索代がかかるため）
        try:
            return kss.parse_with_reformat(client, MODEL, resp, lambda t: json.loads(strip_code_fence(t or "")),
                                           "check_reference")
        except Exception:  # noqa: BLE001
            return {
                "numbers_match": None, "institution_match": None, "hedging_preserved": None,
                "scope_exaggerated": None, "issues": [], "overall": "caution",
                "reasoning": f"Geminiの応答をJSONとして解析できなかった（検索なしの整形し直しでも不可）。生の応答: {raw[:300]}",
            }


def check_jargon(scenes: list) -> list:
    """「査読」「プレプリント」語のナレーション内混入を単純な文字列チェックで検出する。"""
    hits = []
    for s in scenes:
        for word in JARGON_WORDS:
            if word in s.get("narration", ""):
                hits.append(f"S{s['scene_id']:02d}: 「{word}」がナレーションに含まれています")
    return hits


def check_health_tone(client: genai.Client, ep: dict, retries: int = 3) -> dict:
    """健康の話題の語り方（助言・専門家の名乗り・言い過ぎ）をエピソード全体で1回チェックする。"""
    lines = [f"S{s['scene_id']:02d}（{s.get('type')}）: {s.get('narration', '')}" for s in ep.get("scenes", [])]
    for sh in ep.get("shorts", []):
        for i, sc in enumerate(sh.get("scenes", []), start=1):
            lines.append(f"Shorts{sh.get('shorts_id')} S{i:02d}: {sc.get('narration', '')}")
    prompt = HEALTH_TONE_PROMPT.format(
        title=ep.get("youtube_title") or ep.get("episode_title") or "",
        description=(ep.get("youtube_description") or "")[:1500],
        narrations="\n".join(lines),
    )
    for attempt in range(retries):
        try:
            resp = client.models.generate_content(model=MODEL, contents=prompt)
            return json.loads(strip_code_fence(resp.text or ""))
        except Exception as e:  # noqa: BLE001
            if attempt < retries - 1:
                time.sleep(2 ** (attempt + 1))
                continue
            return {"issues": [], "overall": "caution", "reasoning": f"チェックに失敗（{retries}回試行）: {e}"}


def _unjudged(v: dict) -> bool:
    """Gemini 呼び出しの失敗・解析失敗で判定できなかった結果（overall は caution で返るため、exit 0 の失敗になっていた）。"""
    r = str(v.get("reasoning", ""))
    return r.startswith("Gemini呼び出しが") or r.startswith("チェックに失敗") or r.startswith("Geminiの応答をJSONとして解析できなかった")


def gate_fact_check(episode_id: str, results: list, health_tone: dict, jargon_hits: list) -> None:
    """共通のQA判定（kl_qa_gate）へ。不合格: high_risk の資料・健康の語り方が high_risk・判定できなかった資料。
    注意（合否に影響しない）: caution の資料・専門用語の混入。不合格なら終了コード10（上限到達で11）で止まる。"""
    fails, warns = [], []
    for r in results:
        tag = f"資料[{r.get('reference_index')}]"
        if r.get("overall") == "high_risk":
            fails.append(f"{tag} high_risk: " + "; ".join(map(str, r.get("issues", [])))[:120])
        elif _unjudged(r):
            fails.append(f"{tag} 判定できなかった（API失敗）。--ref {r.get('reference_index')} で照合し直す")
        elif r.get("overall") == "caution":
            warns.append(f"{tag} caution")
    if health_tone:
        if health_tone.get("overall") == "high_risk":
            fails.append("健康の語り方 high_risk")
        elif _unjudged(health_tone):
            fails.append("健康の語り方を判定できなかった（API失敗）。再実行する")
    warns += [f"専門用語: {h}" for h in jargon_hits or []]
    import kl_qa_gate
    kl_qa_gate.gate("fact_check", episode_id, fails=fails, warns=warns)


def build_reference_jobs(ep: dict) -> tuple:
    """照合の単位を組み立てる（API を呼ばない）。(references, by_ref, cards_by_ref) を返す。
    by_ref: reference_index → その資料と照合する台詞のリスト。cards_by_ref: reference_index → 資料カードの文字列。
    本編と別の題材の Shorts（shorts[0].standalone: true、2026-12-10〜）は、shorts[0].sources を references の後ろに
    つないで（index = len(references) + j）、Shorts のナレーションをその資料と照合する。カットに source_index
    （shorts[0].sources の番号）があればその資料だけ、無ければ全ての資料と照合する。"""
    references = list(ep.get("references", []))
    scenes = ep["scenes"]

    # reference_index ごとにナレーションをまとめる
    by_ref = {}
    for s in scenes:
        idx = s.get("reference_index")
        lines = s.get("lines") or []
        # 2026-10-06: 掛け合い形式では、1シーンに複数の資料の事実が混じることがある（kl034で、同じシーンに
        # ヘルプセンターと発表ブログの内容があり、行ごとの reference_index を無視して誤指摘が出た）。
        # 行ごとの reference_index があれば、行単位でその資料に振り分ける。無い行はシーンの値を使う。
        if any(l.get("reference_index") is not None for l in lines):
            for l in lines:
                li = l.get("reference_index", idx)
                if li is None:
                    continue
                by_ref.setdefault(li, []).append(l["text"])
            continue
        if idx is None:
            continue
        by_ref.setdefault(idx, []).append(s["narration"].split("\n" + CARD_MARKER)[0])

    cards_by_ref = {}
    for s in scenes:
        for ci, text in card_entries(s):
            cards_by_ref.setdefault(ci, []).append(text)
            by_ref.setdefault(ci, [])

    sh = (ep.get("shorts") or [{}])[0] or {}
    if sh.get("standalone"):
        base = len(references)
        sources = list(sh.get("sources") or [])
        references += [{**src, "title": f"[Shorts] {src.get('title') or ''}"} for src in sources]
        for c in sh.get("scenes") or []:
            n = c.get("narration", "")
            if not n:
                continue
            targets = [c["source_index"]] if c.get("source_index") is not None else range(len(sources))
            for j in targets:
                by_ref.setdefault(base + j, []).append(n)
    return references, by_ref, cards_by_ref


def print_dry_run(ep: dict) -> None:
    """--dry-run: API を呼ばずに、資料ごとに照合する台詞・資料カードの件数と先頭を出す。"""
    references, by_ref, cards_by_ref = build_reference_jobs(ep)
    for idx, narrations in sorted(by_ref.items()):
        title = references[idx].get("title", "") if idx < len(references) else "（references に無い番号。照合しない）"
        print(f"[{idx}] {title[:60]}: 台詞{len(narrations)}件・資料カード{len(cards_by_ref.get(idx, []))}枚")
        for n in narrations[:3]:
            print(f"    - {n[:50]}")


def print_source_preview(ep: dict, idx: int, chars: int = 3000) -> None:
    """--source-preview: API を呼ばずに、資料 idx の取得結果（本文・埋め込みデータ）の大きさと先頭・データ部分を出す。"""
    references, by_ref, cards_by_ref = build_reference_jobs(ep)
    if idx >= len(references):
        sys.exit(f"資料 [{idx}] は references に無い")
    claim = "\n".join(by_ref.get(idx, []) + cards_by_ref.get(idx, []))
    src = fetch_source_text(references[idx], claim)
    print(f"[{idx}] {references[idx].get('title', '')[:60]}\n  URL: {src['url']}\n  取得: {src['fetched_at']} / "
          f"{src['chars']}字 / 埋め込みデータ {src['data_blocks']} ブロック / エラー: {src['error']}")
    text = src["text"]
    head, _, data = text.partition("【グラフ・表のデータ")
    print("---- 本文の先頭 ----\n" + head[:chars])
    if data:
        print("---- 埋め込みデータの先頭 ----\n【グラフ・表のデータ" + data[:chars])


def run(episode_id: str, only_refs: "list | None" = None, timeout_ms: "int | None" = None,
        dry_run: bool = False, ep_path: "Path | None" = None, fetch: bool = True,
        source_preview: "int | None" = None):
    if source_preview is not None:
        ep_path = ep_path or BASE_DIR / "episodes" / f"{episode_id}.json"
        print_source_preview(json.loads(Path(ep_path).read_text()), source_preview)
        return
    if dry_run:
        ep_path = ep_path or BASE_DIR / "episodes" / f"{episode_id}.json"
        print_dry_run(json.loads(Path(ep_path).read_text()))
        return
    import kl_qa_gate
    kl_qa_gate.preflight("fact_check", episode_id)   # 停止中なら課金のある照合を始めずに終了コード11（案件D）
    if not API_KEY:
        print("❌ GEMINI_API_KEY が設定されていません", file=sys.stderr)
        sys.exit(1)

    ep_path = BASE_DIR / "episodes" / f"{episode_id}.json"
    if not ep_path.exists():
        print(f"❌ {ep_path} がありません", file=sys.stderr)
        sys.exit(1)
    ep = json.loads(ep_path.read_text())

    references, by_ref, cards_by_ref = build_reference_jobs(ep)
    scenes = ep["scenes"]

    client = gm.wrap_client(genai.Client(api_key=API_KEY, http_options=types.HttpOptions(timeout=timeout_ms or REQUEST_TIMEOUT_MS)))

    results = []
    counts = {"ok": 0, "caution": 0, "high_risk": 0}
    for idx, narrations in sorted(by_ref.items()):
        if idx >= len(references):
            continue
        if only_refs is not None and idx not in only_refs:
            continue
        ref = references[idx]
        print(f"検証中: [{idx}] {ref.get('title', '')[:50]}... ", end="", flush=True)
        src = None
        if fetch:
            src = fetch_source_text(ref, "\n".join(narrations + (cards_by_ref.get(idx) or [])))
            print(f"(本文 {src['chars']}字・データ {src['data_blocks']}) " if not src["error"]
                  else f"(本文を取得できず検索だけで照合: {src['error'][:60]}) ", end="", flush=True)
        time.sleep(CALL_DELAY_SEC)
        verdict = check_reference(client, ref, narrations, cards=cards_by_ref.get(idx), source=src)
        if src is not None:
            verdict["source_fetch"] = {k: src[k] for k in ("url", "fetched_at", "chars", "data_blocks", "error")}
        if cards_by_ref.get(idx) and verdict.get("card_quote_exact") is False and verdict.get("overall") == "ok":
            verdict["overall"] = "caution"
            verdict.setdefault("issues", []).append("資料カードの原文の引用が一次資料と一字一句一致していない")
        verdict["reference_index"] = idx
        verdict["title"] = ref.get("title")
        results.append(verdict)
        overall = verdict.get("overall", "caution")
        counts[overall] = counts.get(overall, 0) + 1
        icon = {"ok": "✅", "caution": "⚠️", "high_risk": "❌"}.get(overall, "❓")
        card_note = ""
        if cards_by_ref.get(idx):
            card_note = f"（資料カード{len(cards_by_ref[idx])}枚、原文一致: {verdict.get('card_quote_exact')}）"
        print(f"{icon} {overall}{card_note}")
        if verdict.get("issues"):
            for issue in verdict["issues"]:
                print(f"    - {issue}")

    if only_refs is not None:
        # --ref: 指定した資料だけを照合し、前回の結果ファイルの該当分だけを置き換える（健康の語り方などは前回のまま）
        DESKTOP_DIR.mkdir(parents=True, exist_ok=True)
        out_path = DESKTOP_DIR / "fact_check_result.json"
        prev = json.loads(out_path.read_text()) if out_path.exists() else {"results": []}
        kept = [r for r in prev.get("results", []) if r.get("reference_index") not in only_refs]
        merged = sorted(kept + results, key=lambda r: r.get("reference_index", 0))
        total = {"ok": 0, "caution": 0, "high_risk": 0}
        for r in merged:
            total[r.get("overall", "caution")] = total.get(r.get("overall", "caution"), 0) + 1
        prev["results"], prev["counts"] = merged, total
        out_path.write_text(json.dumps(prev, ensure_ascii=False, indent=2))
        print(f"\n=== 資料 {only_refs} だけを照合し直した。全体: ok={total['ok']} caution={total['caution']} "
              f"high_risk={total['high_risk']} ===\n結果を保存しました: {out_path}")
        gate_fact_check(episode_id, merged, prev.get("health_tone") or {}, prev.get("jargon_hits") or [])
        return

    jargon_hits = check_jargon(scenes)
    sh0 = (ep.get("shorts") or [{}])[0] or {}
    if sh0.get("standalone"):
        jargon_hits += [h.replace("S", "Shorts S", 1) for h in check_jargon(
            [{"scene_id": i, "narration": c.get("narration", "")} for i, c in enumerate(sh0.get("scenes") or [], start=1)])]
    if jargon_hits:
        print(f"\n⚠️ 専門用語混入チェック: {len(jargon_hits)}件")
        for h in jargon_hits:
            print(f"  - {h}")
    else:
        print("\n✓ 「査読」「プレプリント」語の混入なし")

    print("\n健康の話題の語り方をチェック中（助言・専門家の名乗り・言い過ぎ）... ", end="", flush=True)
    time.sleep(CALL_DELAY_SEC)
    health_tone = check_health_tone(client, ep)
    tone_overall = health_tone.get("overall", "caution")
    print({"ok": "✅", "caution": "⚠️", "high_risk": "❌"}.get(tone_overall, "❓"), tone_overall)
    for issue in health_tone.get("issues", []):
        print(f"    - [{issue.get('where')}/{issue.get('type')}] {issue.get('text')} → {issue.get('fix')}")

    print(f"\n=== 結果: ok={counts.get('ok', 0)} caution={counts.get('caution', 0)} "
          f"high_risk={counts.get('high_risk', 0)} / 健康の語り方: {tone_overall} ===")

    DESKTOP_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DESKTOP_DIR / "fact_check_result.json"
    out_path.write_text(
        json.dumps({"counts": counts, "results": results, "jargon_hits": jargon_hits, "health_tone": health_tone},
                   ensure_ascii=False, indent=2)
    )
    print(f"\n結果を保存しました: {out_path}")
    gate_fact_check(episode_id, results, health_tone, jargon_hits)


def main():
    parser = argparse.ArgumentParser(description="くらしを変える科学 台本ファクトチェック")
    parser.add_argument("--episode", required=True, help="エピソードID（例: kl001）")
    parser.add_argument("--ref", type=int, action="append",
                        help="この reference_index の資料だけを照合し直す（複数回指定可。結果ファイルの該当分だけ置き換える）")
    parser.add_argument("--timeout-sec", type=int, help="Gemini 1回の呼び出しの締め切り（秒。既定60）")
    parser.add_argument("--dry-run", action="store_true",
                        help="API を呼ばずに、資料ごとの照合の組み立て（台詞・資料カードの件数）だけを出す")
    parser.add_argument("--episode-json", help="--dry-run で読むエピソードJSONのパス（既定 episodes/{episode}.json）")
    parser.add_argument("--no-fetch", action="store_true",
                        help="一次資料の本文を取得せず、検索だけで照合する（2026-12-09 までの動作）")
    parser.add_argument("--source-preview", type=int, metavar="N",
                        help="API を呼ばずに、資料 N の本文の取り出し結果（表・図・埋め込みデータ）を表示する")
    args = parser.parse_args()
    run(args.episode, only_refs=args.ref, timeout_ms=args.timeout_sec * 1000 if args.timeout_sec else None,
        dry_run=args.dry_run, ep_path=Path(args.episode_json) if args.episode_json else None,
        fetch=not args.no_fetch, source_preview=args.source_preview)


if __name__ == "__main__":
    import kl_report
    kl_report.run_guarded("kl_fact_check.py", main)
