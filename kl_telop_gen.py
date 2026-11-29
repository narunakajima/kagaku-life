"""
kl_telop_gen.py — くらしを変える科学 テロップ生成・焼き込みスクリプト

lamp-whisperの lw_video_gen.py のテロップ機能と同じ見た目（drawtext焼き込み）・
同じタイミング決定方法（Whisperによる音声解析）を踏襲する。

**2026-08-21改訂:** 当初「ナレーション文もTTS音声の長さも既知だからWhisperは
不要、文字数比例でタイミングを割り当てればよい」という設計にしたが、実際に
生成した動画で確認したところナレーションとテロップのタイミングが大きくズレて
いた。誤りは「テキストが分かっている＝いつ発話されるかも分かる」という前提
そのもので、実際の発話は句読点でのポーズ・数字の読み上げ等でペースが不均一
なため、文字数比例では実際の発話タイミングと一致しない。LWと同じくWhisperで
実際の音声を解析してタイミングを取得する方式に修正した。

LWとの違い: LWは自由形式の台本のため、Whisperの書き起こしと台本テキストが
食い違うことを前提にSequenceMatcherで頑健にマッチングする必要がある。
kagaku-lifeはTTS音声が「エピソードJSONのナレーション文をそのまま読み上げた
もの」であり、テキストと音声の対応が自明に近いため仕組みは流用しつつも
より単純なケースとして扱える（ただしWhisperの書き起こし精度・数字表記の
揺れは依然あるため、LWと同じSequenceMatcherによる頑健なマッチングは踏襲する）。

使い方:
  # 1. シーンごとの telop_cards（テキスト＋シーン内相対タイミング）を生成
  python3 kl_telop_gen.py --episode kl001 plan

  # 2. 動作確認用: 1シーンの画像+音声から静止画クリップを作り、テロップを焼き込む
  python3 kl_telop_gen.py --episode kl001 burn-test --scene 2

出力:
  plan: episodes/kl{NNN}.json の各シーンに telop_cards を書き込む
        （scene内相対時刻。動画全体でのオフセットは kl_video_gen.py 側で加算する想定）
  burn-test: ~/Desktop/kagaku-life/telop_test_S{NN}.mp4
  （Desktopは常に最新1エピソード分の確認用。エピソードIDのサブフォルダは作らない）
"""

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import wave

from janome.tokenizer import Tokenizer as JanomeTokenizer
from pathlib import Path

sys.stdout.reconfigure(line_buffering=True)

BASE_DIR = Path(__file__).parent


def atomic_write_json(path: Path, data) -> None:
    """同じディレクトリに一時ファイルを書いてからos.replaceでアトミックに置き換える。
    書き込み中にプロセスが落ちても、既存のJSONが壊れた状態で残らないようにする
    （2026-09-04追加、Fable 5.1監査の指摘）。"""
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)
DESKTOP_DIR = Path.home() / "Desktop" / "kagaku-life"

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FONT_SRC = Path("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc")
FONT_TMP = Path("/tmp/kl_font.ttc")

MAX_LINE_CHARS = 20          # kagaku-lifeの物語調ナレーションはLWよりやや長めの文が多いため
TELOP_FONTSIZE = 50
TELOP_LINE_SPACING = 72
TELOP_CENTER_Y = 0.85        # 下部寄り（画面下15%付近）に表示
GAP = 0.15                   # カード間の最小間隔（秒）

# 半角?!や閉じ括弧（』」）も区切り候補に含める（2026-08-21追加。
# 半角の?!がBREAK_CHARSになく、強制分割が単語の途中にかかる問題が
# 実際の動画で発覚したため）。
BREAK_CHARS = "、。！？!?　 』」）"

# 句読点が無い長い文でも単語・複合語の途中で切らないよう、janome（形態素解析）で
# 実際の形態素境界を取得し、その境界以外では分割しない（2026-08-23改訂）。
# 従来は助詞の文字列マッチングによるヒューリスティックだったが、「変わらない」→
# 「変わ」/「らない」、「消える」→「消」/「える」、「もらう」→「しても」/「らう」等、
# 助詞マッチが見つからずmax_charsで強制分割される際に単語の途中で切れる事故が
# 実際の動画（kl002）で複数発覚した。形態素解析で得られる境界は常に単語の切れ目と
# 一致するため、この種の事故を構造的に防げる。


def get_wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path)) as wf:
        return wf.getnframes() / wf.getframerate()


# janome（IPADIC）が誤って複合語の途中にトークン境界を置く既知の口語表現
# （例:「なんとかする」を「なんと」+「かする（掠する）」という稀な動詞に
# 誤analyze する）。形態素境界ベースの分割だけでは防げないため、数字連続と
# 同じ「保護区間」の仕組みで個別にブロックする（2026-08-23追加、kl002で発覚）。
PROTECTED_PHRASES = ["なんとか", "なんとなく", "どうにか", "どうにかして", "いつのまにか"]


# 数字の直後に付く単位・助数詞。ここで挙げた文字の直前が数字の場合、
# 数字とセットで読まれる一体感が強く、間で分割すると「8」「割」のように
# 数字だけが取り残されて不自然に見えるため、数字連続の一部として保護する
# （2026-09-16追加、kl023の「8割」「0.65」分割で発覚）。
_COUNTER_SUFFIXES = set("割人名歳円位台個回度倍年月日時分秒件本冊匹頭番級")


def _in_number_run(text: str, pos: int) -> bool:
    """posが数字（%・小数点含む）の連続や、数字+助数詞の途中にあるかどうか判定する。
    例: "92%" の "9"と"2"の間、"2"と"%"の間、"0.65"の"0"と"."の間、
    "8割"の"8"と"割"の間はどれもTrue。
    """
    if pos <= 0 or pos >= len(text):
        return False
    before, after = text[pos - 1], text[pos]
    digit_or_pct = lambda c: c.isdigit() or c == "%"
    if digit_or_pct(before) and digit_or_pct(after):
        return True
    if before.isdigit() and after in (".", "．"):
        return True
    if before in (".", "．") and after.isdigit():
        return True
    if before.isdigit() and after in _COUNTER_SUFFIXES:
        return True
    return False


def _in_protected_phrase(text: str, pos: int) -> bool:
    """posがPROTECTED_PHRASESのいずれかの途中にあるかどうか判定する。"""
    if pos <= 0 or pos >= len(text):
        return False
    for phrase in PROTECTED_PHRASES:
        start = max(0, pos - len(phrase) + 1)
        idx = text.find(phrase, start, pos + len(phrase))
        while idx != -1 and idx <= pos - 1:
            if idx < pos < idx + len(phrase):
                return True
            idx = text.find(phrase, idx + 1, pos + len(phrase))
    return False


def _in_unsafe_run(text: str, pos: int) -> bool:
    return _in_number_run(text, pos) or _in_protected_phrase(text, pos)


def _nearest_safe_split(text: str, pos: int, floor: int = 1) -> int:
    """posが数字や保護フレーズの途中なら、外側に安全な区切り位置を探す。"""
    if not _in_unsafe_run(text, pos):
        return pos
    # 保護区間の先頭（前方）を探す
    back = pos
    while back > floor and _in_unsafe_run(text, back):
        back -= 1
    if back > floor:
        return back
    # 戻れない場合は保護区間の直後まで進める
    fwd = pos
    while fwd < len(text) and _in_unsafe_run(text, fwd):
        fwd += 1
    return fwd


_janome_tokenizer = None


def _load_janome() -> JanomeTokenizer:
    global _janome_tokenizer
    if _janome_tokenizer is None:
        _janome_tokenizer = JanomeTokenizer()
    return _janome_tokenizer


def _token_boundaries(text: str) -> list:
    """形態素解析で得られる「文節」相当の切れ目（文字オフセット）の一覧を返す
    （0とlen(text)を含む）。janomeの生の形態素境界をそのまま使うと、
    「だった」「でした」「ません」等の頻出する助動詞・活用語尾がだっ+た、
    でし+た、ませ+ん…のように複数形態素に割れ、その内部にたまたま
    max_charsの境界が来ると「〜だっ」「た〜」のような不自然な位置で
    テロップが分割されてしまう不具合が実際に起きた（2026-08-25、
    PROTECTED_PHRASESへの個別語追加では際限がないと判明）。助詞・助動詞は
    単独で行頭に来ることがまず無いため、これらのトークンは直前のトークンへ
    常に結合してから境界を計算する（＝形態素境界ではなく文節境界に近い
    ものになる）。
    **「動詞,接尾」「動詞,非自立」も同様に結合する（2026-08-26追加）:**
    「される」「されている」のような受身・使役・進行形は、janome(IPADIC)の
    品詞体系では「れる/られる」「ている」の部分が助詞・助動詞ではなく
    「動詞,接尾」または「動詞,非自立」に分類される（例:
    「比較され」→「比較(名詞)/さ(動詞,自立)/れ(動詞,接尾)」）。この分類漏れに
    より「比較さ」「れています」のように活用の途中で分割される不具合が
    kl005で実際に発生した。助詞・助動詞と同じ理由でこれらも単独で
    行頭に来ることはまず無いため、直前のトークンへ結合する。
    """
    boundaries = [0]
    pos = 0
    for tok in _load_janome().tokenize(text):
        pos += len(tok.surface)
        attach_to_prev = tok.part_of_speech.startswith(
            ("助詞", "助動詞", "動詞,接尾", "動詞,非自立")
        ) and len(boundaries) > 1
        if not attach_to_prev:
            boundaries.append(pos)
        else:
            boundaries[-1] = pos
    if boundaries[-1] != len(text):
        boundaries.append(len(text))
    return boundaries


def chunk_narration(text: str, max_chars: int = MAX_LINE_CHARS) -> list:
    """長いナレーション文を読みやすい長さのチャンクに分割する。
    句読点を優先して自然な位置で区切り、句読点が見つからない場合は形態素境界
    （janome）のうちmax_charsに最も近いものを使う。どちらの場合も、数字（%等）
    の途中では絶対に分割しない。
    """
    chunks = []
    remaining = text
    while remaining:
        if len(remaining) <= max_chars:
            chunks.append(remaining)
            break
        window = remaining[:max_chars + 5]
        split_pos = None
        # max_chars付近で句読点を後方から探す（自然な区切りを優先）
        for i in range(min(max_chars, len(window) - 1), max(0, max_chars - 8), -1):
            if window[i] in BREAK_CHARS:
                split_pos = i + 1
                break
        if split_pos is None:
            # 前方に句読点がないか少し先まで探す
            for i in range(max_chars, min(len(window), max_chars + 5)):
                if window[i] in BREAK_CHARS:
                    split_pos = i + 1
                    break
        if split_pos is None:
            # 句読点が無い場合、形態素境界のうちmax_charsに最も近いものを使う
            # （単語・複合語の途中で切れるのを構造的に防ぐ）
            boundaries = [
                b for b in _token_boundaries(remaining)
                if 1 <= b < len(remaining)
            ]
            if boundaries:
                split_pos = min(boundaries, key=lambda b: abs(b - max_chars))
        if split_pos is None:
            split_pos = max_chars
        split_pos = _nearest_safe_split(remaining, split_pos)
        split_pos = max(1, min(split_pos, len(remaining)))
        chunk = remaining[:split_pos].strip()
        if chunk:
            chunks.append(chunk)
        remaining = remaining[split_pos:]
    return chunks


def normalize(t: str) -> str:
    """句読点・記号・空白を除去して純粋な読み文字列にする（lw_video_gen.pyと同じ）。"""
    return "".join(
        ch for ch in t
        if unicodedata.category(ch) not in ("Po", "Ps", "Pe", "Pd", "Zs", "Cc")
    )


_whisper_model = None


def _load_whisper():
    global _whisper_model
    if _whisper_model is None:
        import whisper as _whisper
        print("  Whisperモデル読み込み中（初回はダウンロードあり）...")
        _whisper_model = _whisper.load_model("small")
    return _whisper_model


def plan_telop_cards(narration: str, wav_path: Path, duration: float, max_chars: int = MAX_LINE_CHARS) -> list:
    """ナレーション文をチャンクに分割し、Whisperで実際の音声を解析してタイミングを割り当てる
    （lw_video_gen.py の generate_telop_from_whisper と同じ考え方: Whisperの書き起こしと
    既知のナレーション文をSequenceMatcherで対応付け、文字ごとのタイムスタンプを補間する）。
    """
    chunks = chunk_narration(narration, max_chars)

    model = _load_whisper()
    result = model.transcribe(str(wav_path), language="ja", word_timestamps=True)

    all_chars, char_times = "", []
    for seg in result["segments"]:
        for w in seg.get("words", []):
            norm = normalize(w["word"])
            for ch in norm:
                all_chars += ch
                char_times.append((w["start"], w["end"]))

    if not char_times:
        # Whisperが単語タイムスタンプを取得できなかった場合のみ、文字数比例にフォールバックする
        print("  ⚠️ word_timestampsが取得できず、文字数比例にフォールバックします")
        total_chars = sum(len(c) for c in chunks) or 1
        cards, pos = [], 0.0
        usable = max(0.0, duration - GAP * (len(chunks) - 1))
        for chunk in chunks:
            share = len(chunk) / total_chars * usable
            start, end = round(pos, 2), round(pos + share, 2)
            cards.append({"lines": [chunk], "start": start, "end": end})
            pos = end + GAP
        return cards

    script_full = normalize(narration)
    matcher = difflib.SequenceMatcher(None, all_chars, script_full, autojunk=False)

    s2w: dict = {}
    for w_pos, s_pos, length in matcher.get_matching_blocks():
        for i in range(length):
            if s_pos + i not in s2w:
                s2w[s_pos + i] = w_pos + i

    # 各文字の開始・終了時刻を直接計算する（2026-08-23改訂）。
    # 従来はscript_full上の文字位置をchar_times配列のインデックスに変換してから
    # 時刻を引いていたが、Whisperの認識文字数が台本より少ない場合（数字の
    # 聞き取りミス等）、末尾の未マッチ文字がインデックスの上限にクランプされ、
    # 複数文字が同じ時刻を指してしまい、該当カードの表示時間がほぼ0秒になる
    # （＝一瞬で消える）事故が実際の動画（kl002）で発覚した。文字インデックスでは
    # なく時刻そのものを補間することで、この種のクランプを構造的に防ぐ。
    known = sorted(s2w)
    char_start = [None] * len(script_full)
    char_end = [None] * len(script_full)
    for i in known:
        ci = s2w[i]
        char_start[i] = char_times[ci][0]
        char_end[i] = char_times[ci][1]

    if known:
        span = char_end[known[-1]] - char_start[known[0]]
        n_known_chars = known[-1] - known[0] + 1
        avg_pace = span / n_known_chars if n_known_chars > 0 and span > 0 else 0.15

        # 先頭（最初のマッチより前）: 既知区間の先頭からペースを遡って外挿
        for i in range(known[0] - 1, -1, -1):
            steps_back = known[0] - i
            s = max(0.0, char_start[known[0]] - steps_back * avg_pace)
            char_start[i] = s
            char_end[i] = s + avg_pace

        # 末尾（最後のマッチより後）: 既知区間の末尾から音声終端（duration）までの
        # 「実際に残っている時間」を文字数で比例配分する（2026-08-23再改訂）。
        # 当初は既知区間の平均ペース（avg_pace）で外挿してからdurationで
        # クランプしていたが、avg_paceがdurationまでの実際の残り時間より
        # 大きい場合、複数文字がdurationに丸められて同じ時刻に collapse し、
        # 末尾カードの表示時間がほぼ0秒になる事故が実際の動画（kl002 S07）で
        # 発覚した。残り時間を残り文字数で単純に割ることで、常にdurationに
        # ちょうど収まる自然な配分になり、この種のcollapseが起こらない。
        tail_start = char_end[known[-1]]
        tail_chars = len(script_full) - known[-1] - 1
        remaining = max(0.0, duration - tail_start)
        tail_pace = (remaining / tail_chars) if tail_chars > 0 and remaining > 0 else avg_pace
        for i in range(known[-1] + 1, len(script_full)):
            steps_fwd = i - known[-1]
            s = min(duration, tail_start + (steps_fwd - 1) * tail_pace)
            char_start[i] = s
            char_end[i] = min(duration, s + tail_pace)

        # 既知区間どうしの間（マッチが飛んでいる箇所）を時刻ベースで線形補間
        for j in range(len(known) - 1):
            s1, s2 = known[j], known[j + 1]
            gap_chars = s2 - s1 - 1
            if gap_chars <= 0:
                continue
            t1e, t2s = char_end[s1], char_start[s2]
            gap_span = t2s - t1e
            step = gap_span / (gap_chars + 1) if gap_span > 0 else avg_pace
            for k, i in enumerate(range(s1 + 1, s2), start=1):
                if char_start[i] is None:
                    char_start[i] = t1e + step * (k - 1)
                    char_end[i] = t1e + step * k

    cards, s_pos = [], 0
    for chunk in chunks:
        norm_chunk = normalize(chunk)
        n = len(norm_chunk)
        if n == 0:
            continue
        start_t = round(max(0.0, char_start[s_pos]), 2) if char_start[s_pos] is not None else 0.0
        end_idx = s_pos + n - 1
        end_t = round(char_end[end_idx], 2) if char_end[end_idx] is not None else start_t + 0.5
        cards.append({"lines": [chunk], "start": start_t, "end": end_t})
        s_pos += n

    # カード間に最小GAPを確保しつつ、各カードの最小表示時間も保証する。
    # 最小表示時間は固定0.5秒ではなく文字数に応じて決める（2026-08-23改訂。
    # 0.5秒固定だと6〜9文字程度のカードでも一瞬で消えてしまい、読み切れない
    # という指摘が実際にあったため）。また、従来はcards[0]（先頭カード）が
    # このチェックの対象外だったため、先頭カードにも同様に適用する。
    def min_dur_of(card) -> float:
        text_len = len("".join(card["lines"]))
        return max(MIN_CARD_DUR_FLOOR, text_len * MIN_SEC_PER_CHAR)

    MIN_SEC_PER_CHAR = 0.15  # 上限おおよそ6.7文字/秒（読み取れる最低限の速さ）
    MIN_CARD_DUR_FLOOR = 0.6
    hard_end_cap = round(duration + 0.2, 2)

    # 全カードの最小表示時間の合計が音声実長を超える場合（ナレーションが
    # 密で全体的に読み上げが速いシーン）、後段の後方パスは必ず先頭カード
    # （reversed()で最後に処理される＝一番シワ寄せが行く）を犠牲にして
    # 帳尻を合わせてしまう。実際にkl004 S12（数字を含む冒頭カードが
    # Whisperの誤タイムスタンプで0.73秒に潰れた）で発覚した。他の全カード
    # がちょうど最小値ぴったりに収まっていたため、不足分がすべて先頭カード
    # に集中していた。全カードのmin_dur要求を均等に按分縮小することで、
    # 特定の1枚だけが極端に犠牲になるのを防ぐ（2026-08-25追加）。
    available = duration - GAP * max(0, len(cards) - 1)
    total_min = sum(min_dur_of(c) for c in cards)
    scale = min(1.0, available / total_min) if total_min > 0 and available > 0 else 1.0

    def min_dur_of_scaled(card) -> float:
        return max(MIN_CARD_DUR_FLOOR * scale, min_dur_of(card) * scale)

    prev_end = None
    for card in cards:
        min_start = round(prev_end + GAP, 2) if prev_end is not None else 0.0
        if card["start"] < min_start:
            shift = min_start - card["start"]
            card["start"] = min_start
            card["end"] = round(card["end"] + shift, 2)
        min_dur = min_dur_of_scaled(card)
        if card["end"] - card["start"] < min_dur:
            card["end"] = round(card["start"] + min_dur, 2)
        prev_end = card["end"]

    # 末尾から遡って、クロスフェードの安全域（音声実長+0.2秒）を超えている
    # カードのendを切り詰め、その結果min_durを割り込む場合はstartを前に
    # 押し出す（2026-08-23再改訂）。これを最終カードだけに限定すると、直前の
    # カード自体が既にhard_end_capを超えているケース（forward passのmin_dur
    # 確保で、末尾付近のカードがhard_end_capを意識せず押し出されていたため）
    # に対応できず、そのカードは超過したまま・最終カードだけ0秒に潰れる事故が
    # 実際に起きた（kl002 S11/S12/S17）。末尾から連鎖的に遡ることで、
    # 影響が及ぶ範囲すべてのカードにこの制約を適用する。
    ceiling = hard_end_cap
    for card in reversed(cards):
        if card["end"] > ceiling:
            card["end"] = round(ceiling, 2)
        min_dur = min_dur_of_scaled(card)
        if card["end"] - card["start"] < min_dur:
            card["start"] = round(max(0.0, card["end"] - min_dur), 2)
        ceiling = round(card["start"] - GAP, 2)

    return cards


def cmd_plan(episode_id: str, scene_filter: list = None, force: bool = False):
    ep_path = BASE_DIR / "episodes" / f"{episode_id}.json"
    ep = json.loads(ep_path.read_text())
    narration_dir = DESKTOP_DIR / "narration"

    # 「生成済みならスキップ」（2026-09-04〜、sc_image_gen.py等と同じ考え方）:
    # Whisperはローカル推論のためAPI課金は無いが、全シーン分の音声解析は
    # 実行時間がかかる。--scenes未指定のフル実行では、既にtelop_cardsが
    # 設定済みのシーンは再解析しない（Fable 5.1監査の指摘）。個別に
    # 再生成したい場合は --scenes または --force を使う。
    skip_existing = scene_filter is None and not force
    skipped = []

    updated = 0
    for scene in ep["scenes"]:
        sid = scene["scene_id"]
        if scene_filter and sid not in scene_filter:
            continue
        if skip_existing and scene.get("telop_cards"):
            skipped.append(sid)
            continue
        wav_path = narration_dir / f"S{sid:02d}.wav"
        if not wav_path.exists():
            print(f"  ⚠️  S{sid:02d}: 音声ファイルが見つかりません（スキップ）")
            continue
        duration = get_wav_duration(wav_path)
        print(f"  S{sid:02d}: Whisperで解析中...")
        cards = plan_telop_cards(scene["narration"], wav_path, duration)
        scene["telop_cards"] = cards
        updated += 1
        print(f"  S{sid:02d}: {len(cards)}枚のカード（音声長 {duration:.2f}s）")
        for c in cards:
            print(f"      {c['start']:.2f}〜{c['end']:.2f}  {c['lines'][0]}")

    if skipped:
        labels = ", ".join(f"S{s:02d}" for s in skipped)
        print(f"  スキップ（生成済み）: {labels}")

    atomic_write_json(ep_path, ep)
    print(f"\n完了: {updated}シーンに telop_cards を書き込みました")


def burn_telop(video: Path, cards: list, dst: Path, tmp: Path):
    """cards（{"lines":[...], "start":, "end":}）を drawtext で焼き込む。
    lw_video_gen.py の burn_telop と同じ仕組み（textfile方式でエスケープ回避）。
    """
    shutil.copy(str(FONT_SRC), str(FONT_TMP))
    font = str(FONT_TMP)
    cy = TELOP_CENTER_Y

    filter_parts = []
    prev = "0:v"
    idx = 0
    for ci, card in enumerate(cards):
        lines = card["lines"]
        t_start, t_end = card["start"], card["end"]
        enable = f"between(t\\,{t_start:.2f}\\,{t_end:.2f})"
        n = len(lines)
        for li, line in enumerate(lines[:2]):
            tf = tmp / f"telop_{ci}_{li}.txt"
            tf.write_text(line.replace("\r", ""), encoding="utf-8")
            if n == 1:
                y_expr = f"h*{cy}-text_h/2"
            else:
                half_gap = TELOP_LINE_SPACING / 2
                offset = -half_gap if li == 0 else half_gap
                y_expr = f"h*{cy}-text_h/2+{offset}"
            out = f"dv{idx}"
            filter_parts.append(
                f"[{prev}]drawtext="
                f"fontfile={font}"
                f":textfile={tf}"
                f":expansion=none"
                f":fontcolor=white:fontsize={TELOP_FONTSIZE}"
                f":borderw=7:bordercolor=black@1.0"
                f":shadowx=2:shadowy=2:shadowcolor=black@0.75"
                f":x=(w-text_w)/2"
                f":y=({y_expr})"
                f":enable={enable}"
                f"[{out}]"
            )
            prev = out
            idx += 1

    if not filter_parts:
        subprocess.run([FFMPEG, "-y", "-i", str(video), "-c", "copy", str(dst)], check=True)
        return

    subprocess.run(
        [
            FFMPEG, "-y", "-i", str(video),
            "-filter_complex", ";".join(filter_parts),
            "-map", f"[{prev}]",
            "-map", "0:a" if _has_audio(video) else "0:v",
            "-c:v", "libx264", "-crf", "18", "-preset", "slow",
        ] + (["-c:a", "copy"] if _has_audio(video) else [])
        + [str(dst)],
        check=True,
    )


def _has_audio(video: Path) -> bool:
    r = subprocess.run(
        [shutil.which("ffprobe") or "ffprobe", "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=index", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True,
    )
    return bool(r.stdout.strip())


def cmd_burn_test(episode_id: str, scene_id: int):
    ep_path = BASE_DIR / "episodes" / f"{episode_id}.json"
    ep = json.loads(ep_path.read_text())
    scene = next(s for s in ep["scenes"] if s["scene_id"] == scene_id)
    if "telop_cards" not in scene:
        print("❌ telop_cards がありません。先に `plan` を実行してください", file=sys.stderr)
        sys.exit(1)

    img_path = DESKTOP_DIR / "images" / f"S{scene_id:02d}.png"
    wav_path = DESKTOP_DIR / "narration" / f"S{scene_id:02d}.wav"
    if not img_path.exists() or not wav_path.exists():
        print(f"❌ 画像またはナレーション音声が見つかりません: {img_path} / {wav_path}", file=sys.stderr)
        sys.exit(1)

    out_dir = DESKTOP_DIR
    tmp_dir = out_dir / "_telop_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    duration = get_wav_duration(wav_path)
    silent_clip = tmp_dir / "base.mp4"
    subprocess.run(
        [
            FFMPEG, "-y", "-loop", "1", "-i", str(img_path), "-i", str(wav_path),
            "-t", str(duration), "-vf", "scale=1408:768:force_original_aspect_ratio=increase,crop=1408:768",
            "-c:v", "libx264", "-crf", "18", "-preset", "fast",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(silent_clip),
        ],
        check=True,
    )

    out_path = out_dir / f"telop_test_S{scene_id:02d}.mp4"
    burn_telop(silent_clip, scene["telop_cards"], out_path, tmp_dir)
    shutil.rmtree(tmp_dir, ignore_errors=True)
    print(f"✅ テスト動画を保存しました: {out_path}")


# 掛け合い形式（2026-10-04〜）の字幕: 1枚の字幕は最大2行（1行おおよそ20字）まで。
DIALOGUE_CARD_MAX = 20   # 2026-10-06: 38→20。字幕は1枚1行（40px・立ち絵を避けた幅868pxに全角20字=806pxが収まる）。2行だと文字が縮んで読みにくい


def cmd_plan_dialogue(episode_id: str, scene_filter: list = None, force: bool = False):
    """掛け合い形式の字幕計画。台詞1行ごとに、短い行（DIALOGUE_CARD_MAX字以下）は1枚の字幕を
    行の音声全体に出し、長い行だけWhisperで行ごとの音声を解析して複数枚に分ける。
    lines[].cards に行内の相対時刻で書き込む（kl_video_gen.py が lines[].t0 を足して使う）。
    行ごとの音声（narration/S{NN}_L{KK}.wav）は kl_tts_gen.py が作る。"""
    ep_path = BASE_DIR / "episodes" / f"{episode_id}.json"
    ep = json.loads(ep_path.read_text())
    narration_dir = DESKTOP_DIR / "narration"
    n_split = 0
    for scene in ep["scenes"]:
        sid = scene["scene_id"]
        if scene_filter and sid not in scene_filter:
            continue
        for k, line in enumerate(scene["lines"], start=1):
            if line.get("cards") and not force and not scene_filter:
                continue
            dur = line.get("dur")
            if dur is None:
                print(f"  ⚠️ S{sid:02d} 行{k}: dur がありません（kl_tts_gen.py を先に実行）")
                continue
            text = line.get("display") or line["text"]
            if len(text) <= DIALOGUE_CARD_MAX:
                line["cards"] = [{"text": text, "start": 0.0, "end": round(dur, 2)}]
                continue
            if line.get("display"):
                # 字幕だけ別表記（display）の行は、音声と字幕の文字が一致せずWhisperの突き合わせができない。
                # 字幕を1行の長さに分け、行の音声の長さを文字数に比例して配分する（2026-10-06）
                chunks = chunk_narration(text, DIALOGUE_CARD_MAX)
                total = sum(len(c) for c in chunks) or 1
                pos, cards_ = 0, []
                for c in chunks:
                    st = dur * pos / total
                    pos += len(c)
                    cards_.append({"text": c, "start": round(st, 2), "end": round(dur * pos / total, 2)})
                line["cards"] = cards_
                n_split += 1
                print(f"  S{sid:02d} 行{k}: {len(cards_)}枚に分割（display行・文字数比例）")
                continue
            wav = narration_dir / f"S{sid:02d}_L{k:02d}.wav"
            cards = plan_telop_cards(text, wav, dur, max_chars=DIALOGUE_CARD_MAX)
            line["cards"] = [{"text": c["lines"][0], "start": c["start"], "end": c["end"]} for c in cards]
            n_split += 1
            print(f"  S{sid:02d} 行{k}: {len(cards)}枚に分割")
            for c in line["cards"]:
                print(f"      {c['start']:.2f}〜{c['end']:.2f}  {c['text']}")
    # 2026-10-06: 仕上げに、1行（描画幅）に収まらないカードを実測幅でさらに分ける。字幕は1枚1行（2行だと
    # 文字が縮んで読みにくい）。分けた枚数ぶん、元のカードの区間を文字数に比例して配分する
    import kl_dialogue as D
    n_refined = 0
    for scene in ep["scenes"]:
        if scene.get("type") == "teaser" or (scene_filter and scene["scene_id"] not in scene_filter):
            continue
        for line in scene["lines"]:
            new_cards = []
            for c in line.get("cards") or []:
                parts = D.split_to_width(c["text"], D.MAIN_LAYOUT)
                if len(parts) == 1:
                    new_cards.append(c)
                    continue
                total = sum(len(x) for x in parts) or 1
                pos = 0
                for x in parts:
                    st = c["start"] + (c["end"] - c["start"]) * pos / total
                    pos += len(x)
                    new_cards.append({"text": x, "start": round(st, 2),
                                      "end": round(c["start"] + (c["end"] - c["start"]) * pos / total, 2)})
                n_refined += 1
            # 「ない？」のような極端に短い断片が出た行は、行全体を幅で分け直して均等にする（時間は文字数比例）
            if len(new_cards) > 1 and any(len(c["text"]) <= 3 for c in new_cards) and line.get("dur"):
                full = "".join(c["text"] for c in new_cards)
                parts = D.split_to_width(full, D.MAIN_LAYOUT)
                if len(parts) >= 2 and all(len(x) > 3 for x in parts):
                    total = sum(len(x) for x in parts) or 1
                    pos, rebuilt = 0, []
                    for x in parts:
                        st = line["dur"] * pos / total
                        pos += len(x)
                        rebuilt.append({"text": x, "start": round(st, 2), "end": round(line["dur"] * pos / total, 2)})
                    new_cards = rebuilt
            if line.get("cards"):
                line["cards"] = new_cards
    atomic_write_json(ep_path, ep)
    print(f"\n完了: 字幕を書き込みました（Whisperで分割した行: {n_split}、実測幅でさらに分けたカード: {n_refined}）")


def main():
    parser = argparse.ArgumentParser(description="くらしを変える科学 テロップ生成・焼き込み")
    parser.add_argument("--episode", required=True, help="エピソードID（例: kl001）")
    parser.add_argument("command", choices=["plan", "burn-test"])
    parser.add_argument("--scenes", help="対象scene_idをカンマ区切りで指定（plan用、省略時は全シーン）")
    parser.add_argument("--scene", type=int, help="対象scene_id（burn-test用）")
    parser.add_argument("--force", action="store_true", help="plan用: 生成済みのtelop_cardsも再解析する")
    args = parser.parse_args()

    if args.command == "plan":
        scene_filter = [int(s) for s in args.scenes.split(",")] if args.scenes else None
        ep = json.loads((BASE_DIR / "episodes" / f"{args.episode}.json").read_text())
        if ep.get("format") == "dialogue":
            cmd_plan_dialogue(args.episode, scene_filter, force=args.force)
        else:
            cmd_plan(args.episode, scene_filter, force=args.force)
    elif args.command == "burn-test":
        if not args.scene:
            parser.error("burn-test には --scene が必要です")
        cmd_burn_test(args.episode, args.scene)


if __name__ == "__main__":
    import kl_report
    kl_report.run_guarded("kl_telop_gen.py", main)
