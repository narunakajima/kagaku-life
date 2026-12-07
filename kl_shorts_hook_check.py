"""
kl_shorts_hook_check.py — Shorts の1カット目を、BGM を重ねた完成の音声で聞き直す（2026-12-07 追加）

背景（kl065）: Shorts の1カット目「仮想のロボ、包丁を幼児の横へ」が、なるさんの耳では「横い」に聞こえた。
読み照合QA（kl_reading_qa.py、ナレーション単体の音素認識）は「ヨコエ」と判定して合格にしていた。
同じ行を6回作り直しても再現せず、元の音声は上書きで残っていなかったため原因は確かめられなかった。
Shorts の1カット目は、前後の文脈なしに最初の1秒で一度だけ聞かれるうえ、BGM が重なる。そこで
完成した Shorts の頭の音声（BGM 込み）を Gemini で3回書き起こし、1回でも台本の読みと違えば知らせる
（なるさんの決定、2026-12-07「両方入れる」）。

使い方:
  python3 kl_shorts_hook_check.py --episode kl065 [--video PATH] [--times 3]
終了コード: 0＝3回とも台本どおり、10＝台本と違う音に聞こえた回がある（言い換えを検討する）、2＝実行できない

限界: Gemini は文脈から正しい語に直して書き起こすことがあるので、合格は「聞き違えない」保証ではない。
逆に、BGM で子音が埋もれると誤検知が出る。不合格のときは、聞こえ方（書き起こし）を見て言い換えるかを判断する。
"""
import argparse
import difflib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import kl_reading_qa as R

DESKTOP = Path.home() / "Desktop" / "kagaku-life"
NARR_DELAY = 0.5   # kl_video_gen.NARR_DELAY と同じ（Shorts の各カットはこの秒数の後に声が始まる）
PROMPT = ("この日本語音声を、聞こえたとおりにすべてカタカナで書き起こしてください。"
          "漢字に直さず、発音どおりに。意味が通らなくても、聞こえた音のまま書いてください。出力は書き起こしのみ。")


def _phon(kana: str) -> list:
    k = R.to_katakana(kana).replace("ヲ", "オ")
    return R.tolerant(R.kana_to_phonemes(k))[0]


def _ignorable(exp: list, got: list) -> bool:
    """書き起こしの書き方の差（を→オの省略、へ→ヘ と書いた h）は聞き違いとして数えない。"""
    return (exp == ["o"] and got == []) or (exp == [] and got == ["h"])


def compare(expected_kana: str, heard_kana: str) -> list:
    e, g = _phon(expected_kana), _phon(heard_kana)
    out = []
    for tag, a0, a1, b0, b1 in difflib.SequenceMatcher(None, e, g, autojunk=False).get_opcodes():
        if tag != "equal" and not _ignorable(e[a0:a1], g[b0:b1]):
            out.append({"expected": " ".join(e[max(0, a0 - 3):a1 + 3]), "heard": " ".join(g[max(0, b0 - 3):b1 + 3])})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--video", help="Shorts の mp4（既定: Desktop/kagaku-life/output/{ep}_shorts.mp4）")
    ap.add_argument("--times", type=int, default=3)
    a = ap.parse_args()
    ep_id = a.episode
    ep = json.load(open(f"episodes/{ep_id}.json", encoding="utf-8"))
    shorts = (ep.get("shorts") or [{}])[0]
    cut = (shorts.get("scenes") or [{}])[0]
    text = cut.get("narration", "")
    mid = shorts.get("shorts_id", 1)
    video = Path(a.video) if a.video else DESKTOP / "output" / f"{ep_id}_shorts.mp4"
    wav = DESKTOP / "narration" / f"shorts{mid}_S01.wav"
    from kl_finalize import GDRIVE_ROOT
    drive = GDRIVE_ROOT / ep_id.upper()
    if not video.exists() and not a.video:
        video = drive / "output" / f"{ep_id}_shorts.mp4"   # Desktop を片付けた後は Drive の格納分で確かめる
    if not wav.exists():
        wav = drive / "narration" / f"shorts{mid}_S01.wav"
    if not text or not video.exists() or not wav.exists():
        print(f"❌ 実行できません（台詞・{video}・{wav} のどれかが無い）")
        sys.exit(2)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)],
                               capture_output=True, text=True, check=True).stdout.strip())

    from google import genai
    from google.genai import types
    import kl_gemini_model as gm
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY_KL") or os.environ["GEMINI_API_KEY"])
    rq = R.ReadingQA(client)
    reading = rq.reading(text)
    kana = reading.get("kana") if isinstance(reading, dict) else reading
    alts = (reading.get("alt") or []) if isinstance(reading, dict) else []
    if not kana:
        print("❌ 台本の読みを取得できませんでした")
        sys.exit(2)

    with tempfile.TemporaryDirectory() as td:
        clip = Path(td) / "hook.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-t", f"{NARR_DELAY + dur + 0.2:.2f}", "-i", str(video),
                        "-vn", "-ac", "1", "-ar", "24000", str(clip)], check=True)
        audio = clip.read_bytes()

    print(f"Shorts 1カット目: 「{text}」（期待する読み: {kana}）")
    bad = 0
    results = []
    for n in range(1, a.times + 1):
        r = gm.generate_with_fallback(client.models.generate_content, gm.primary(),
                                      contents=[types.Part.from_bytes(data=audio, mime_type="audio/wav"), PROMPT])
        heard = (r.text or "").strip()
        diffs = min((compare(k, heard) for k in [kana] + list(alts)), key=len)
        ok = not diffs
        bad += 0 if ok else 1
        results.append({"heard": heard, "ok": ok, "diffs": diffs})
        print(f"  {n}回目: {heard}  → {'台本どおり' if ok else '違う音: ' + '／'.join(d['expected'] + ' → ' + d['heard'] for d in diffs)}")
    out = DESKTOP / "narration" / "shorts_hook_check.json"
    try:
        out.write_text(json.dumps({"text": text, "kana": kana, "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    if bad:
        print(f"⚠ {a.times}回中{bad}回、台本と違う音に聞こえました。聞こえ方を見て、聞き違えにくい言い方に替えるか判断してください"
              "（文末の母音1つ・弱い子音で始まる語に注意。kl-new.md STEP 12）")
        sys.exit(10)
    print(f"✅ {a.times}回とも台本どおりに聞こえました")


if __name__ == "__main__":
    main()
