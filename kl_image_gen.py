"""
kl_image_gen.py — くらしを変える科学 静止画生成スクリプト

episodes/kl{NNN}.json の各シーンのimage_promptに、シーンtypeに応じた
BASE_CONTEXT（物語シーン用）またはCHART_CONTEXT（dataタイプ用）を付与して
gemini-nano-banana-2.1（Nano Banana 2.1）で静止画を生成する（CLAUDE.md「画像スタイル」参照）。
thumbnail_promptも同様にBASE_CONTEXTを付与して生成する。

生成後、Gemini Visionによる自動QA（sc_image_gen.pyと同じ考え方）を行い、
問題があれば指摘内容をプロンプトに反映して自動再生成する（最大2回試行）。

teaser画像について（2026-09-04〜）:
  teaser（および他の任意のシーン）に"reuse_scene_id"（同一エピソード内の別scene_id）
  があれば、その画像が既に存在する場合は再生成せずファイルコピーのみで済ませる
  （API呼び出しなし）。teaserはimpact等の内容を先出しするため、同じ画像を
  ティザーと本編の両方で使い回すのは自然な演出でもある。参照先が未生成の場合は
  独立生成にフォールバックする。

Shorts画像について（2026-09-04〜）:
  Shortsの各カットに"scene_id"（本編scene_idへの参照）があれば、本編(16:9)で
  既にQA承認済みの画像をGeminiで9:16に再構成する（ゼロから独立生成しない。
  samurai-chroniclesのsc_image_gen.pyと同じ仕組み）。scene_idが無い、または
  参照先の本編画像が未生成の場合は、Shorts独自のimage_promptから独立生成する
  旧方式にフォールバックする（kl001〜kl013はscene_id未対応のため）。

Shorts冒頭の顔アップフックについて（2026-09-06〜）:
  shorts[].face_hook_image_promptがあれば、shorts{M}_S00_face.pngとして
  専用スタイル（FACE_HOOK_CONTEXT、極端なクローズアップ）で生成する
  （CLAUDE.md「Shorts冒頭の顔アップフック」参照。samurai-chroniclesの
  shorts_face_image_prompt/S00_face.pngを踏襲）。kl_video_gen.pyがこの
  画像を冒頭2秒の無音カットとして自動的に差し込む。

生成済みならスキップ（2026-09-04〜、sc_image_gen.pyと同じ考え方）:
  --scenes未指定のフル実行では、既に画像・サムネイル・Shortsが存在する分は
  再生成しない（タイムアウト等で中断して同じコマンドを再実行しても、成功済み
  分を無駄に作り直さない）。--scenes/--thumbnail-only/--shorts-scenesで
  個別指定した場合は常に再生成する。全て強制的に作り直す場合は --force。

使い方:
  python3 kl_image_gen.py --episode kl001                  # 全シーン+サムネイル生成
  python3 kl_image_gen.py --episode kl001 --scenes 5,6,9    # 指定シーンのみ再生成
  python3 kl_image_gen.py --episode kl001 --thumbnail-only  # サムネイルのみ
  python3 kl_image_gen.py --episode kl001 --shorts-only     # Shortsのみ（9:16）
  python3 kl_image_gen.py --episode kl001 --no-qa           # QAをスキップ（旧動作）
  python3 kl_image_gen.py --episode kl001 --force           # 既存ファイルも含め全て再生成

出力: ~/Desktop/kagaku-life/images/S{NN}.png, thumbnail.png,
      shorts{M}_S{NN}.png（Shorts、9:16）, shorts{M}_S00_face.png（顔アップフック、任意）
      ~/Desktop/kagaku-life/image_qa_result.json（QAレポート）
      （Desktopは常に最新1エピソード分の確認用。エピソードIDのサブフォルダは作らない）
"""

import argparse
import json
import os
import kl_gemini_model as gm
import re
import shutil
import sys
from pathlib import Path

from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(line_buffering=True)

BASE_DIR = Path(__file__).parent
DESKTOP_DIR = Path.home() / "Desktop" / "kagaku-life"

API_KEY = os.environ.get("GEMINI_API_KEY_KL") or os.environ.get("GEMINI_API_KEY", "")
MODEL = gm.image_model()   # 2026-11-29 案件E: ID は kl_gemini_model.py に集約
QA_MODEL = gm.primary()
REQUEST_TIMEOUT_MS = 60_000
MAX_QA_ATTEMPTS = 2  # SCの実績（89話分・3回目のリトライは効果薄）を踏襲し2回に抑える


def guard_desktop_episode(desktop_dir: Path, episode: str) -> None:
    """Desktopに別エピソードの素材が残っているまま生成を始めると、.current_episode が新しいエピソードに
    書き換わり、kl_finalize.py の取り違え防止（マーカー照合）をすり抜けて、残っていた素材が新しい
    エピソードのDriveフォルダへ上書きコピーされる（2026-10-05、kl032の素材がKL031へ上書きされた事故）。
    マーカーと違うエピソードの素材（images/narration）が残っていたら、生成を止める。"""
    marker = desktop_dir / ".current_episode"
    current = marker.read_text(encoding="utf-8").strip() if marker.exists() else None
    if current is None or current == episode:
        return
    leftovers = [d for d in ("images", "narration", "output") if (desktop_dir / d).exists()
                 and any((desktop_dir / d).iterdir())]
    if leftovers:
        print(f"❌ Desktopには {current} の素材（{', '.join(leftovers)}）が残っています。{episode} の生成を始めると "
              f"kl_finalize.py の取り違え防止をすり抜けて上書きされるため止めます。\n"
              f"   {current} がDriveへ同期済みなら、{desktop_dir}/{{images,narration,output}} を片付けてから実行してください。",
              file=sys.stderr)
        sys.exit(1)


def sniff_image_mime(data: bytes) -> str:
    """出力は拡張子が.pngでも実体がJPEGのことがあるため、ファイル先頭バイトから
    実際の画像形式を判定する（拡張子は信用しない。sc_image_gen.pyと同じ関数）。"""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    return "image/png"  # フォールバック


def image_part_from_path(path: Path) -> types.Part:
    """画像ファイルを生バイト列のままPartとして渡す。PIL.Imageオブジェクトを渡すと
    SDK内部でJPEG q75に再エンコードされてしまうため2026-09-04修正
    （Fable 5.1監査の指摘、sc_image_gen.pyと同じ対応。QA・画風ドリフトチェック用。
    サムネイルのテキスト合成(composite_thumbnail_text)はPILでの実編集のため対象外）。"""
    data = path.read_bytes()
    return types.Part.from_bytes(data=data, mime_type=sniff_image_mime(data))

# サムネイルテキスト合成（2026-08-22追加）。日本語はAI画像生成に任せず、
# lamp-whisperのmake_thumbnail_gemini.pyと同じ「背景はAI生成（無地）、
# テキストはPillowで実フォント合成」方式を踏襲する。
FONT_BOLD = Path("/System/Library/Fonts/ヒラギノ角ゴシック W8.ttc")
FONT_MEDIUM = Path("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc")
THUMB_HEADLINE_COLOR = (255, 255, 255)
THUMB_SUB_COLOR = (240, 168, 104)  # チャンネル配色の暖色コーラルアクセント
THUMB_SHADOW_COLOR = (0, 0, 0)


def composite_thumbnail_text(image_path: Path, headline: str, sub: str = "") -> None:
    """サムネイル画像（テキストなしで生成済み）に、大きく太いアウトライン付き見出し
    （画面上部）と控えめなサブコピー（画面下部）をPillowで合成する。

    2026-08-25改訂: 従来は下部の暗い帯に控えめなドロップシャドウ付きテキストを
    小さめに配置していたが、ユーザーからSC（samurai-chronicles）のサムネイルの
    ように「テキストをバーンと出したほうがいい」との指摘があった。見出しを
    画面上部に大きく・太いアウトライン（stroke）付きで配置する構成に変更した。
    """
    img = Image.open(image_path).convert("RGBA")
    w, h = img.size

    top_band_h = int(h * 0.42)
    top_gradient = Image.new("L", (1, top_band_h), 0)
    for y in range(top_band_h):
        alpha = int(215 * (1 - y / top_band_h) ** 1.2)
        top_gradient.putpixel((0, y), alpha)
    top_gradient = top_gradient.resize((w, top_band_h))
    top_band = Image.new("RGBA", (w, top_band_h), (10, 20, 35, 0))
    top_band.putalpha(top_gradient)
    img.alpha_composite(top_band, (0, 0))

    draw = ImageDraw.Draw(img)
    margin_x = int(w * 0.05)

    headline_size = int(h * 0.19)
    font_headline = ImageFont.truetype(str(FONT_BOLD), headline_size)
    stroke_w = max(4, headline_size // 14)
    while (
        draw.textbbox((0, 0), headline, font=font_headline, stroke_width=stroke_w)[2] > w - margin_x * 2
        and headline_size > 48
    ):
        headline_size -= 4
        font_headline = ImageFont.truetype(str(FONT_BOLD), headline_size)
        stroke_w = max(4, headline_size // 14)

    hy = int(h * 0.06)
    draw.text(
        (margin_x, hy + int(headline_size * 0.06)), headline, font=font_headline,
        fill=THUMB_HEADLINE_COLOR, stroke_width=stroke_w, stroke_fill=THUMB_SHADOW_COLOR,
    )

    if sub:
        band_h = int(h * 0.22)
        gradient = Image.new("L", (1, band_h), 0)
        for y in range(band_h):
            alpha = int(190 * (y / band_h) ** 1.3)
            gradient.putpixel((0, y), alpha)
        gradient = gradient.resize((w, band_h))
        band = Image.new("RGBA", (w, band_h), (10, 20, 35, 0))
        band.putalpha(gradient)
        img.alpha_composite(band, (0, h - band_h))

        sub_size = int(h * 0.06)
        font_sub = ImageFont.truetype(str(FONT_MEDIUM), sub_size)
        sub_stroke = max(2, sub_size // 12)
        while (
            draw.textbbox((0, 0), sub, font=font_sub, stroke_width=sub_stroke)[2] > w - margin_x * 2
            and sub_size > 24
        ):
            sub_size -= 2
            font_sub = ImageFont.truetype(str(FONT_MEDIUM), sub_size)
            sub_stroke = max(2, sub_size // 12)
        sy = h - int(band_h * 0.5) - sub_size // 2
        draw.text(
            (margin_x, sy), sub, font=font_sub,
            fill=THUMB_SUB_COLOR, stroke_width=sub_stroke, stroke_fill=THUMB_SHADOW_COLOR,
        )

    img.convert("RGB").save(image_path, "PNG")


THUMB_KEYWORD_COLOR = (255, 214, 0)  # B案のキーワード（黄）


def composite_thumbnail_keyword(image_path: Path, keyword: str, line: str = "") -> None:
    """サムネイルのB案（2026-09-29追加、PIPELINE_REDESIGN.md §9）。競合調査で伸びていた型
    （濃い地に極太文字10〜15字、キーワード1語を最大）に合わせ、画面全体を暗く落として
    キーワード1語を黄色で最大に、残りを白で1行に出す。A案（composite_thumbnail_text）と
    YouTube Studioの「テストと比較」で比べるために作る（本編のみ対象、Shortsは対象外）。"""
    img = Image.open(image_path).convert("RGBA")
    w, h = img.size

    # 左から右へ薄くなる暗幕（文字側を濃く、絵の見どころは右側に残す）
    shade = Image.new("L", (w, 1), 0)
    for x in range(w):
        t = x / w
        shade.putpixel((x, 0), int(150 if t < 0.5 else 150 - (t - 0.5) * 2 * 110))
    shade = shade.resize((w, h))
    dark = Image.new("RGBA", (w, h), (8, 14, 26, 0))
    dark.putalpha(shade)
    img.alpha_composite(dark, (0, 0))

    draw = ImageDraw.Draw(img)
    margin_x = int(w * 0.05)
    max_w = int(w * 0.62)

    def fit(text: str, size: int, min_size: int):
        font = ImageFont.truetype(str(FONT_BOLD), size)
        stroke = max(4, size // 12)
        while draw.textbbox((0, 0), text, font=font, stroke_width=stroke)[2] > max_w and size > min_size:
            size -= 4
            font = ImageFont.truetype(str(FONT_BOLD), size)
            stroke = max(4, size // 12)
        return font, stroke, size

    kw_font, kw_stroke, kw_size = fit(keyword, int(h * 0.34), 60)
    line_font, line_stroke, line_size = fit(line, int(h * 0.13), 36) if line else (None, 0, 0)
    block_h = kw_size + (int(line_size * 1.3) if line else 0)
    y = (h - block_h) // 2
    draw.text((margin_x, y), keyword, font=kw_font, fill=THUMB_KEYWORD_COLOR,
              stroke_width=kw_stroke, stroke_fill=THUMB_SHADOW_COLOR)
    if line:
        draw.text((margin_x, y + int(kw_size * 1.1)), line, font=line_font, fill=THUMB_HEADLINE_COLOR,
                  stroke_width=line_stroke, stroke_fill=THUMB_SHADOW_COLOR)

    img.convert("RGB").save(image_path, "PNG")

# CLAUDE.md「画像スタイル（2026-08-21改訂）」確定版
BASE_CONTEXT = (
    "Rich flat editorial illustration style with soft warm lamp/window lighting and a "
    "subtle grain/noise texture overlay: naturalistic character proportions and skin "
    "tones, gentle shading gradients rather than flat cel-shading. Muted, sophisticated "
    "palette (slate blue, teal, warm gray) with one warm coral/amber accent light "
    "glowing softly within the scene. Cozy, intimate, magazine-editorial illustration "
    "quality. Not photorealistic, no anime style, no harsh dramatic light rays. "
    "Characters have authentically Japanese facial features (this is a Japanese-audience "
    "channel) — not Western or ambiguous."
)

CHART_CONTEXT = (
    "Simple, clean, minimalist flat infographic diagram or chart — like a basic data "
    "visualization slide, NOT an artistic or abstract illustration. Follow the scene "
    "description below for the actual diagram type/layout (it may or may not be a bar "
    "chart — do not default to a bar chart if the scene describes something else, e.g. "
    "arrows, icons converging on a shared point, a trend line, etc.). Plain solid flat "
    "colors only, no dramatic lighting, no light rays, no gradients, no texture, no "
    "decorative background shapes. Cool color palette (deep blue, teal) for baseline "
    "elements, one warm coral/orange color for the improved/highlighted element. "
    "If the scene description below specifies Japanese text labels (e.g. a short title "
    "or group names), render them directly in the image in a clean, legible sans-serif "
    "font as accurately-spelled Japanese text, matching the flat infographic style — do "
    "not omit them. Do NOT invent or add any text, numbers, or labels beyond exactly "
    "what the scene description specifies; if no specific number/percentage is given in "
    "the scene description, do not fabricate one. "
    "CRITICAL LAYOUT CONSTRAINT: leave the bottom 22% of the frame completely empty — "
    "plain flat background color and absolutely NOTHING else there: no bars, no icons, "
    "no text, no labels, no captions, no decorative elements of any kind, not even a "
    "single character. Do NOT invent a caption or label to fill that empty space — a "
    "burned-in Japanese subtitle is overlaid across that exact bottom strip in the final "
    "video and would collide with and obscure absolutely anything placed there. Keep the "
    "title, all bars/icons, and every text label confined entirely to the upper 78% of "
    "the frame; the bottom 22% must render as pure, untouched flat background."
)


# Shorts冒頭専用「顔アップフック」用スタイル（2026-09-06追加）。
# samurai-chroniclesのshorts_face_image_prompt/S00_face.pngを踏襲。実データ
# （kl_analytics_report.py）でチャンネルのトラフィックの9割以上がShortsフィード
# 経由と判明し、SC側で既に実証済みの「冒頭0秒目の感情の乗った顔アップでスクロール
# を止める」設計を移植した。BASE_CONTEXTと同じ画風だが、極端なクローズアップ・
# 縦構図・強い感情表現を追加で指示する。SCの顔アップは「冷徹な計算」のような
# 硬い表情だったが、このチャンネルの温かいトーン（CLAUDE.md BGMルール参照）に
# 合わせ、安堵・喜び・驚きといった温かい感情を想定する（シーン記述側で具体的な
# 感情を指定する）。
FACE_HOOK_CONTEXT = (
    "Rich flat editorial illustration style with soft warm lamp/window lighting and a "
    "subtle grain/noise texture overlay: naturalistic character proportions and skin "
    "tones, gentle shading gradients rather than flat cel-shading. Muted, sophisticated "
    "palette (slate blue, teal, warm gray) with one warm coral/amber accent light "
    "glowing softly within the scene. Not photorealistic, no anime style. "
    "Character has authentically Japanese facial features (this is a Japanese-audience "
    "channel) — not Western or ambiguous. "
    "EXTREME CLOSE-UP of the protagonist's face only (from forehead to chin, filling "
    "most of the vertical frame) — this is a scroll-stopping opening shot for a short "
    "vertical video, not a wide establishing shot. Vertical 9:16 portrait composition. "
    "The expression must convey a strong, genuine, warm emotion (e.g. quiet relief, "
    "wonder, joy, hope) as specified in the scene description — make the eyes and facial "
    "muscles clearly readable even at a glance. No text, no captions, no UI elements."
)


# 掛け合い形式（2026-10-04〜）: 画面の左下・右下に二人の立ち絵、下部に字幕帯を重ねるため、
# その位置に主題を置かない構図にする。check（答え合わせ）はチャート調。
CHART_TYPES = ("data", "check")
# 注意: 「立ち絵や字幕が重なる」と書くと、画像生成AIがその字幕帯や人物の小窓を描き込んでしまう
# （kl031の初回で発生）。重ね合わせの話は書かず、空けておく場所を「無地の背景」として指示する。
DIALOGUE_NARRATIVE_LAYOUT = (
    "\n\nCOMPOSITION: place the main subject and all important details in the upper and central "
    "part of the frame (the central 70% of the width, the top 75% of the height). In the lower-left "
    "corner, the lower-right corner and the bottom fifth of the frame, simply continue the same scene's "
    "floor, rug, table surface or wall naturally, with no important objects there — never leave it blank, "
    "white, empty or cut out. The image is one single continuous, fully painted scene edge to edge: "
    "no borders, no frames, no inset pictures, no panels, no bars, no captions."
)
DIALOGUE_CHART_LAYOUT = (
    "\n\nADDITIONAL LAYOUT: keep every bar, icon, label and the title within the central 70% of the "
    "width; the leftmost 15% and rightmost 15% of the frame are plain background."
)
DIALOGUE_THUMB_LAYOUT = (
    "\n\nCOMPOSITION: put the visual subject in the middle band of the frame, centered horizontally. "
    "In the top 30%, the lower-left corner and the lower-right corner, simply continue the same scene's "
    "background naturally (softly out of focus, never blank, white or cut out). Fully painted edge to edge. "
    "One single continuous image: no people other than those described, no borders, no inset pictures, "
    "no text."
)


# 固定素材（assets/*.png）の説明。Shortsで9:16に再構成するときのプロンプトに使う
ASSET_DESCRIPTIONS = {
    "base_cafe": ("A cozy small café table by a large window in the early evening: two ceramic coffee cups, "
                  "printed research papers, a tablet and a small potted plant on a wooden table, two empty chairs, "
                  "warm pendant lamp light, blurred dusk city lights outside. No people."),
    "base_cafe_b": ("The same café window-side table seen from a different, oblique angle in the early evening: wooden table with "
                    "two ceramic coffee cups, printed research papers, a tablet and a small potted plant, wooden chairs, a warm "
                    "pendant lamp, blurred dusk city lights in the large windows. No people."),
}


def style_for(scene_type: str) -> str:
    return CHART_CONTEXT if scene_type in CHART_TYPES else BASE_CONTEXT


def layout_note(ep: dict, scene_type: str) -> str:
    if ep.get("format") != "dialogue":
        return ""
    return DIALOGUE_CHART_LAYOUT if scene_type in CHART_TYPES else DIALOGUE_NARRATIVE_LAYOUT


def build_shorts_reframe_prompt(scene_prompt: str) -> str:
    """本編(16:9)で承認済みの画像を9:16に再構成するためのプロンプト。
    ゼロから独立生成せず、同一内容を縦構図に拡張するだけなのでMISMATCHが
    起きにくく、コスト面でも新規生成+QAの往復を避けられる
    （samurai-chroniclesのsc_image_gen.pyと同じ考え方、2026-09-04導入）。"""
    return (
        "Reframe this exact reference image into a 9:16 vertical portrait composition for "
        "mobile short-form video. Keep the same subject, character appearance, setting, "
        "lighting, and art style exactly as in the reference image — do not change the "
        "scene content. Extend/recompose the framing so the main subject is centered and "
        "prominent in a vertical frame, generating plausible additional scene content "
        "above/below as needed to fill the vertical canvas.\n\n"
        f"Scene: {scene_prompt}"
    )


# --- Shorts画像を本編画像の切り出しでまかなう（2026-11-14、削減プラン項目J）-----------------
# kl057以降の制作分から既定で有効（--shorts-crop / --no-shorts-crop で上書き）。本編(16:9)の承認済み画像から、
# 主被写体が1つの場面だけ縦(9:16)に切り出す。図・資料カード（CHART_TYPES）、固定素材、被写体が2つ以上、
# 切り出しがQAを通らない場合は None を返し、呼び出し側が従来の「Geminiで縦に再構成」へ回す。
SHORTS_CROP_FROM_EPISODE = 57
SHORTS_SIZE = (768, 1376)  # kl_dialogue.SHORTS_LAYOUT の W, H


def shorts_crop_default(episode_id: str) -> bool:
    m = re.search(r"(\d+)", episode_id or "")
    return bool(m) and int(m.group(1)) >= SHORTS_CROP_FROM_EPISODE


def crop_main_to_shorts(client, main_scene: dict, main_img_path: Path, out_path: Path,
                        skip_qa: bool = False):
    """本編画像から縦の窓を切り出して 768x1376 に保存する。使えなければ (None, 理由)、成功なら (結果dict, "")。"""
    if main_scene.get("type") in CHART_TYPES:
        return None, "図・資料カードは切り出さない"
    if main_scene.get("image_asset") or not main_scene.get("image_prompt"):
        return None, "固定素材（image_prompt無し）は切り出さない"
    try:
        import kl_zoom_anchor
        info = kl_zoom_anchor.determine_zoom_anchor(client, main_img_path)
    except Exception as e:  # noqa: BLE001 — 判定できなければ安全側（従来方式）
        return None, f"被写体の判定に失敗: {e}"
    if info.get("subject_count") != "one":
        return None, f"被写体が1つではない（{info.get('subject_count')}）"
    za = main_scene.get("zoom_anchor") or {}
    cx = float(za.get("x", info["x"]))
    with Image.open(main_img_path) as im:
        im = im.convert("RGB")
        w, h = im.size
        win_w = int(round(h * 9 / 16))
        if win_w >= w:
            return None, "本編画像が縦長で切り出せない"
        left = max(0, min(w - win_w, int(round(cx * w - win_w / 2))))
        # 被写体の中心が窓の中央50%に入らない（端に寄っていて切れる）なら使わない
        if not (left + win_w * 0.25 <= cx * w <= left + win_w * 0.75):
            return None, "被写体が画像の端に寄っていて縦の窓に収まらない"
        im.crop((left, 0, left + win_w, h)).resize(SHORTS_SIZE, Image.LANCZOS).save(out_path)
    if skip_qa:
        print(f"✅ {out_path.name}（本編 {main_img_path.name} の切り出し、AI生成なし）")
        return {"ok": True, "issues": [], "attempts": 0, "cropped_from": main_img_path.name}, ""
    qa = qa_image_with_gemini(client, out_path, main_scene["image_prompt"])
    if not qa["ok"]:
        return None, "切り出し結果がQA不合格: " + "; ".join(str(i) for i in qa["issues"])
    qa["attempts"] = 0
    qa["cropped_from"] = main_img_path.name
    print(f"✅ {out_path.name}（本編 {main_img_path.name} の切り出し、AI生成なし） [QA: OK]")
    return qa, ""


def _shorts_crop_or_log(client, main_scene, main_img_path, out_path, skip_qa):
    res, reason = crop_main_to_shorts(client, main_scene, main_img_path, out_path, skip_qa=skip_qa)
    if res is None:
        print(f"↪️  {out_path.name}: 切り出し不可（{reason}）→ 従来の生成にフォールバック")
    return res


def gen_image(client: genai.Client, prompt: str, out_path: Path, aspect_ratio: str = None,
              reference_image_path: Path = None) -> bool:
    config_kwargs = {"response_modalities": ["IMAGE"]}
    if aspect_ratio:
        config_kwargs["image_config"] = types.ImageConfig(aspect_ratio=aspect_ratio)
    contents = prompt
    if reference_image_path is not None:
        # 参照画像を渡して背景（部屋・窓・人物サイズ等）を踏襲させる。複数シーンに
        # わたって同じ「雲の外側」を独立生成すると細部が毎回ばらつく問題への対処
        # （2026-08-25追加、kl004 S14〜S16で発覚）。
        ref_bytes = reference_image_path.read_bytes()
        contents = [
            types.Part.from_bytes(data=ref_bytes, mime_type="image/png"),
            prompt,
        ]
    resp = client.models.generate_content(
        model=MODEL,
        contents=contents,
        config=types.GenerateContentConfig(**config_kwargs),
    )
    candidate = resp.candidates[0] if resp.candidates else None
    parts = candidate.content.parts if (candidate and candidate.content) else None
    if not parts:
        return False
    for part in parts:
        if part.inline_data:
            out_path.write_bytes(part.inline_data.data)
            return True
    return False


# ── 画像QA（Gemini Vision） ──────────────────────────────────────────

QA_PROMPT_TEMPLATE = """You are a quality-control reviewer for AI-generated illustrations used in a
Japanese YouTube channel about AI/robotics research and its effect on everyday life
("幸せな未来のサイエンスチャンネル"). The house style is a warm, cozy editorial
illustration (or, for data/diagram scenes, a clean flat infographic) — see the scene
description for which applies.

Check the image against the intended scene description for these issue types:
- MISMATCH: the image does not match the scene description (wrong subject, action, or setting)
- DISTORTION: anatomical errors, malformed faces/hands/bodies, broken or warped objects
- TEXT: {text_rule}
- STYLE: the rendering does not match the intended house style described above (e.g. an
  artistic/dramatic illustration where a clean flat infographic was called for, or vice versa;
  photorealistic where illustration was called for; anime/manga style)
- FACE: if the scene description specifies a robot with a mechanical head/sensor (no human
  face), but the image instead shows the robot with a human-like face (eyes, nose, mouth,
  humanoid facial features) — this reads as unsettling/uncanny and must be flagged
- DUPLICATE_PERSON: if the scene description calls for multiple distinct/different people
  (e.g. different households, different researchers), but two or more of them look like the
  same person (same hairstyle, build, and clothing) in the image
- COMPOSITION: the spatial arrangement of objects/characters is physically or logically
  illogical for the real-world scene being depicted, even if each individual element looks
  fine on its own — e.g. a television or monitor screen facing directly out of the frame
  toward the viewer instead of naturally facing the people who are supposed to be watching
  it; a mirror, window, or screen showing a reflection/view that doesn't match its position;
  furniture or people arranged in a way that couldn't physically coexist in the described room

Scene description: {image_prompt}

Respond with ONLY a JSON object, no other text, in this exact format:
{{"ok": true, "issues": []}}
or
{{"ok": false, "issues": ["ISSUE_TYPE: brief description", ...]}}
"""


TEXT_RULE_NO_TEXT = (
    "any readable text, letters, numerals, captions, watermarks, or logos appear "
    "in the image"
)
TEXT_RULE_ALLOW_LABELS = (
    "the image contains text that was NOT called for by the scene description, OR "
    "contains garbled/misspelled/unreadable Japanese text, OR contains fabricated "
    "numbers/percentages not present in the scene description. Correctly-rendered, "
    "legible Japanese text labels that match what the scene description explicitly "
    "asks for (e.g. a short title, group names) are expected and must NOT be flagged."
)


def qa_image_with_gemini(client: genai.Client, image_path: Path, image_prompt: str,
                          allow_text: bool = False) -> dict:
    """生成画像をGemini Visionで自動チェックする。問題があれば issues に格納する。
    allow_text=True の場合（dataタイプ等、意図的に日本語テキストラベルを含める
    チャート）は、テキストの存在そのものではなく、ガーブレ・誤字・シーン記述に
    ない数値の捏造のみをTEXT issueとして扱う（2026-08-26追加。以前はdataタイプの
    チャートに一切テキストを入れない方針だったが、gemini-3.1-flash-imageの日本語
    テキスト描画精度が実用レベルに達したため、CLAUDE.mdの方針を改訂した）。
    """
    try:
        image = image_part_from_path(image_path)
        text_rule = TEXT_RULE_ALLOW_LABELS if allow_text else TEXT_RULE_NO_TEXT
        qa_prompt = QA_PROMPT_TEMPLATE.format(image_prompt=image_prompt, text_rule=text_rule)
        response = client.models.generate_content(
            model=QA_MODEL,
            contents=[qa_prompt, image],
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_budget=0)
            ),
        )
        text = response.text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        result = json.loads(text)
        return {"ok": bool(result.get("ok", True)), "issues": result.get("issues", [])}
    except Exception as e:
        # QA自体が失敗した場合はサイレントにOK扱いせず、issueとして扱い
        # 既存のリトライ機構に乗せる（API障害等を「問題なし」と誤認しないため）。
        return {"ok": False, "issues": [f"QA_ERROR: {e}"]}


# 左右（laterality）系のQA指摘は、画像生成モデルが同じ指示に対しても左右を
# 安定して制御できないことが多く（kl016で繰り返し確認）、プロンプトを直して
# 作り直しても五分五分でしか直らない。一方、QAが「左右が逆」と指摘した画像は
# 単純な水平反転で機械的に解決できることが多いため、作り直しの前にまず反転を
# 試す（2026-09-07追加、kl016での手動対応の反省を踏まえてスクリプト化）。
LATERALITY_KEYWORDS = [
    "left leg", "right leg", "left arm", "right arm", "left hand", "right hand",
    "left foot", "right foot", "left side", "right side", "opposite leg",
    "opposite side", "opposite foot", "mirrored",
]


def _mentions_laterality(issues: list) -> bool:
    text = " ".join(issues).lower()
    return any(kw in text for kw in LATERALITY_KEYWORDS)


def _try_flip_fix(client: genai.Client, out_path: Path, image_prompt_for_qa: str,
                   allow_text: bool = False):
    """QAが左右系の指摘をした直後に、水平反転だけで解決できないか試す。
    解決すればQA結果（ok=True）を返し、解決しなければNoneを返して
    通常の作り直しフローにフォールバックさせる。"""
    flip_path = out_path.with_name(out_path.stem + ".flip_test" + out_path.suffix)
    try:
        Image.open(out_path).transpose(Image.FLIP_LEFT_RIGHT).save(flip_path)
        flip_qa = qa_image_with_gemini(client, flip_path, image_prompt_for_qa, allow_text=allow_text)
        if flip_qa["ok"]:
            shutil.move(str(flip_path), str(out_path))
            return flip_qa
        return None
    finally:
        if flip_path.exists():
            flip_path.unlink()


def _correction_note(issues: list, allow_text: bool = False) -> str:
    """QAで見つかった issue の種類ごとに、プロンプトへ追記する修正指示を組み立てる。"""
    notes = []
    seen = set()
    for issue in issues:
        prefix = issue.split(":", 1)[0].strip().upper()
        if prefix in seen:
            continue
        if prefix == "TEXT":
            if allow_text:
                notes.append(
                    "Fix the text: render ONLY correctly-spelled, legible "
                    "Japanese text exactly matching what the scene description "
                    "specifies — no garbled characters, no misspellings, no "
                    "extra text or fabricated numbers beyond what is specified."
                )
            else:
                notes.append(
                    "ABSOLUTELY NO readable text, letters, numerals, captions, "
                    "watermarks, or logos anywhere in the image."
                )
        elif prefix == "DISTORTION":
            notes.append(
                "Render all hands, faces, and anatomy with correct, natural "
                "proportions — no malformed or distorted body parts."
            )
        elif prefix == "MISMATCH":
            notes.append(
                "Follow the scene description exactly — do not add extra "
                "elements or deviate from the specified composition, subject, "
                "and setting."
            )
        elif prefix == "STYLE":
            notes.append(
                "Match the intended house style exactly as described in the "
                "context (warm editorial illustration or clean flat "
                "infographic) — do not deviate into a different rendering style."
            )
        elif prefix == "FACE":
            notes.append(
                "The robot's head/face must be clearly mechanical — a camera "
                "lens, sensor panel, or similar — with NO human-like face: no "
                "eyes, no nose, no mouth, nothing resembling a human head."
            )
        elif prefix == "DUPLICATE_PERSON":
            notes.append(
                "Every person in this scene must look visibly distinct from "
                "the others — different hairstyles, builds, ages, and "
                "clothing colors. Do not repeat the same-looking person."
            )
        elif prefix == "COMPOSITION":
            notes.append(
                "Fix the spatial arrangement so it is physically and "
                "logically consistent with a real version of this scene — "
                "objects like screens/mirrors/windows must be oriented and "
                "positioned the way they naturally would be relative to the "
                "people in the room, not artificially turned toward the "
                "camera. Prioritize a believable, natural composition over "
                "showing every element head-on."
            )
        seen.add(prefix)
    return " ".join(notes)


# ── シーン間の画風ドリフト検出（2026-09-01追加） ──────────────────────────
# 上記のQA_PROMPT_TEMPLATEによる単体チェックは「このシーンが文章で書かれた
# ハウススタイル（BASE_CONTEXT等）に合っているか」しか見ていないため、各シーンが
# 個別には「物語調イラストらしい」条件を満たしていても、エピソード内の他シーンと
# 比べて質感（グレインの強さ・線の太さ・陰影のつけ方・彩度）がズレているケースを
# 見逃す（前回制作で実際に発生）。同一エピソードの物語シーン画像を横並びでGemini
# Visionに渡し、相対比較で外れ値を検出する専用チェックを追加する。
STYLE_DRIFT_PROMPT_TEMPLATE = """You are a quality-control reviewer checking VISUAL CONSISTENCY across a set of
illustrations from the same Japanese YouTube episode. All images below are supposed to
share one consistent "house style" — a warm editorial illustration touch (soft grain/
noise texture, gentle gradient shading, muted desaturated palette, similar line weight).

Do NOT evaluate whether each image individually matches that style description in the
abstract — evaluate whether they are RENDERED CONSISTENTLY WITH EACH OTHER. Compare:
- grain/noise texture density
- line weight / edge sharpness
- shading approach (soft gradient vs flatter cel-shading vs more painterly/photoreal)
- color saturation and warmth
- overall rendering technique

Each image is preceded by its label (e.g. "S05"). Identify any image(s) whose rendering
touch clearly stands out from the consistent majority, even if that image looks fine on
its own. Minor scene-to-scene variation in lighting/color due to different times of day
or settings is normal and should NOT be flagged — only flag a genuinely different
rendering technique/touch.

Images to compare: {labels}

Respond with ONLY a JSON object, no other text, in this exact format:
{{"consistent": true, "outliers": []}}
or
{{"consistent": false, "outliers": [{{"label": "S05", "reason": "brief description of how its touch differs from the rest"}}]}}
"""

MIN_IMAGES_FOR_STYLE_DRIFT_CHECK = 3  # 比較対象が少なすぎると誤検知しやすいため


def check_style_drift(client: genai.Client, entries: list) -> dict:
    """entries: [{"label": str, "path": Path}, ...]（物語調イラストのみ、dataタイプは
    意図的にトーンが異なるため対象外）。戻り値: {label: reason} の外れ値マップ。"""
    if len(entries) < MIN_IMAGES_FOR_STYLE_DRIFT_CHECK:
        return {}
    try:
        labels = [e["label"] for e in entries]
        prompt = STYLE_DRIFT_PROMPT_TEMPLATE.format(labels=", ".join(labels))
        contents = [prompt]
        for e in entries:
            contents.append(f"Image labeled {e['label']}:")
            contents.append(image_part_from_path(e["path"]))
        response = client.models.generate_content(
            model=QA_MODEL, contents=contents,
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_budget=0)
            ),
        )
        text = response.text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        result = json.loads(text)
        outliers = {}
        for o in result.get("outliers", []):
            label = o.get("label")
            if label:
                outliers[label] = o.get("reason", "")
        return outliers
    except Exception as e:
        print(f"⚠️ 画風ドリフトチェックに失敗（スキップ）: {e}", file=sys.stderr)
        return {}


def build_retry_prompt(base_prompt: str, issues: list, allow_text: bool = False) -> str:
    note = _correction_note(issues, allow_text=allow_text)
    prompt = base_prompt
    if note:
        prompt = f"{prompt}\n\nIMPORTANT CORRECTIONS: {note}"
    if issues:
        specific = "\n".join(f"- {issue}" for issue in issues)
        prompt = (
            f"{prompt}\n\nSpecific issues detected by QA in the previous attempt "
            f"(fix these exactly):\n{specific}"
        )
    return prompt


def generate_with_qa(client: genai.Client, base_prompt: str, image_prompt_for_qa: str,
                      out_path: Path, aspect_ratio: str = None, skip_qa: bool = False,
                      reference_image_path: Path = None, allow_text: bool = False) -> dict:
    """生成→QA→（NGなら）修正指示付きで再生成、を最大MAX_QA_ATTEMPTS回試行する。"""
    prompt = base_prompt
    result = {"ok": False, "issues": ["画像生成失敗（QA未実行）"], "attempts": 0}
    for attempt in range(1, MAX_QA_ATTEMPTS + 1):
        suffix = f"（{attempt}回目）" if attempt > 1 else ""
        ok = gen_image(client, prompt, out_path, aspect_ratio=aspect_ratio,
                        reference_image_path=reference_image_path)
        if not ok:
            print(f"⚠️ {out_path.name}: 画像データなし{suffix}", file=sys.stderr)
            result = {"ok": False, "issues": ["画像データなし"], "attempts": attempt}
            return result
        if skip_qa:
            print(f"✅ {out_path.name}")
            return {"ok": True, "issues": [], "attempts": attempt}
        qa = qa_image_with_gemini(client, out_path, image_prompt_for_qa, allow_text=allow_text)
        qa["attempts"] = attempt
        if qa["ok"]:
            print(f"✅ {out_path.name}{suffix} [QA: OK]")
            return qa
        print(f"⚠️  {out_path.name}{suffix} [QA: {len(qa['issues'])}件] " + "; ".join(qa["issues"]))
        if qa["issues"] and all(str(i).startswith("QA_ERROR") for i in qa["issues"]):
            # QA自体がAPIエラーで判定できなかっただけ（画像の問題ではない）。再生成すると
            # 画像を無駄に作り直すうえ、API障害中は生成側の例外で全体が止まる（kl047で発生）
            print(f"   → QAが判定できませんでした（APIエラー）。画像は生成済み。目視確認してください: {out_path.name}")
            qa["qa_error"] = True
            return qa
        if _mentions_laterality(qa["issues"]):
            flip_qa = _try_flip_fix(client, out_path, image_prompt_for_qa, allow_text=allow_text)
            if flip_qa is not None:
                flip_qa["attempts"] = attempt
                print(f"   → 左右反転で解決: {out_path.name}")
                return flip_qa
            print(f"   → 左右反転を試したが未解決、通常の再生成にフォールバック: {out_path.name}")
        result = qa
        if attempt < MAX_QA_ATTEMPTS:
            prompt = build_retry_prompt(base_prompt, qa["issues"], allow_text=allow_text)
    print(f"   → {MAX_QA_ATTEMPTS}回試行して未解決。目視確認してください: {out_path.name}")
    return result


def main():
    parser = argparse.ArgumentParser(description="くらしを変える科学 静止画生成")
    parser.add_argument("--episode", required=True, help="エピソードID（例: kl001）")
    parser.add_argument("--scenes", help="生成するscene_idをカンマ区切りで指定（省略時は全シーン）")
    parser.add_argument("--thumbnail-only", action="store_true", help="サムネイルのみ生成")
    parser.add_argument("--no-thumbnail", action="store_true", help="サムネイルを生成しない")
    parser.add_argument("--shorts-only", action="store_true", help="Shortsのみ生成")
    parser.add_argument("--shorts-scenes", help="Shorts内の生成する番号をカンマ区切りで指定（例: 4）。指定時は自動的に--shorts-only扱い")
    parser.add_argument("--shorts-crop", dest="shorts_crop", action="store_true", default=None,
                         help="Shortsの画像を本編画像の縦切り出しでまかなう（kl057以降は既定で有効。使えない/QA不合格の枚だけ従来生成）")
    parser.add_argument("--no-shorts-crop", dest="shorts_crop", action="store_false",
                         help="Shortsの切り出しを使わず、従来どおり全て生成する")
    parser.add_argument("--recomposite-thumbnail", action="store_true",
                         help="掛け合い形式: 保存済みの背景（thumbnail_bg.png）に見出し・立ち絵・判定ラベルを合成し直す"
                              "（画像は生成しない。キャラクターの名前や判定を変えたときに使う）")
    parser.add_argument("--no-qa", action="store_true", help="Gemini Vision QAをスキップ（旧動作）")
    parser.add_argument("--reference-scene", type=int,
                         help="指定したscene_idの生成済み画像を参照画像として渡し、背景の一貫性を高める（--scenesで対象を絞って使う）")
    parser.add_argument("--force", action="store_true",
                         help="--scenes未指定のフル実行で、既存ファイルがあっても全て再生成する（デフォルトは既存ファイルをスキップ）")
    args = parser.parse_args()

    # 「生成済みならスキップ」（2026-09-04〜、sc_image_gen.pyと同じ考え方）:
    # --scenes未指定のフル実行では、既に出力ファイルが存在するシーン/サムネ/Shortsは
    # 再生成しない。--scenesで個別指定した場合は常に再生成する（従来動作を変えない）。
    skip_existing = args.scenes is None and not args.force

    if not API_KEY:
        print("❌ GEMINI_API_KEY が設定されていません", file=sys.stderr)
        sys.exit(1)

    ep_path = BASE_DIR / "episodes" / f"{args.episode}.json"
    if not ep_path.exists():
        print(f"❌ {ep_path} がありません", file=sys.stderr)
        sys.exit(1)
    ep = json.loads(ep_path.read_text())
    import kl_qa_gate
    kl_qa_gate.preflight("image_qa", args.episode)   # 停止中なら画像を作り始めずに終了コード11（案件D）

    out_dir = DESKTOP_DIR / "images"
    DESKTOP_DIR.mkdir(parents=True, exist_ok=True)
    guard_desktop_episode(DESKTOP_DIR, args.episode)
    out_dir.mkdir(parents=True, exist_ok=True)
    (DESKTOP_DIR / ".current_episode").write_text(args.episode, encoding="utf-8")

    if args.recomposite_thumbnail:
        # Desktopに背景が無ければ、Driveに保存済みの背景（kl_finalize.pyが格納）を使う
        bg = out_dir / "thumbnail_bg.png"
        drive_bg = (Path.home() / "Library/CloudStorage/GoogleDrive-naru.nakajima@gmail.com/マイドライブ/Kagaku-Life"
                    / args.episode.upper() / "images" / "thumbnail_bg.png")
        if not bg.exists() and drive_bg.exists():
            shutil.copyfile(drive_bg, bg)
        if not bg.exists():
            print(f"❌ サムネイルの背景（thumbnail_bg.png）が見つかりません: {bg} / {drive_bg}\n"
                  "   --thumbnail-only で背景から作り直してください", file=sys.stderr)
            sys.exit(1)
        import kl_dialogue
        shutil.copyfile(bg, out_dir / "thumbnail.png")
        kl_dialogue.composite_thumbnail_dialogue(out_dir / "thumbnail.png", ep)
        print(f"✅ サムネイルを合成し直しました: {out_dir / 'thumbnail.png'}")
        if kl_dialogue.composite_thumbnail_b_dialogue(bg, out_dir / "thumbnail_b.png", ep):
            print(f"✅ B案のサムネイルを合成し直しました: {out_dir / 'thumbnail_b.png'}（「{ep['thumbnail_headline_b']}」）")
        return

    client = gm.wrap_client(genai.Client(api_key=API_KEY, http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS)))

    qa_results = []

    shorts_only = args.shorts_only or bool(args.shorts_scenes)
    use_shorts_crop = shorts_crop_default(args.episode) if args.shorts_crop is None else args.shorts_crop

    if not args.thumbnail_only and not shorts_only:
        target_ids = None
        if args.scenes:
            target_ids = {int(s) for s in args.scenes.split(",")}

        ref_path = (out_dir / f"S{args.reference_scene:02d}.png") if args.reference_scene else None
        if ref_path is not None and not ref_path.exists():
            print(f"❌ 参照画像が見つかりません: {ref_path}", file=sys.stderr)
            sys.exit(1)

        scenes_to_run = [s for s in ep["scenes"] if target_ids is None or s["scene_id"] in target_ids]
        # reuse_scene_id を持つシーン（teaser等、他シーンと同じ画像を使い回す）は、
        # 参照先の画像が先に存在している必要があるため後回しにする（2026-09-04〜）。
        normal_scenes = [s for s in scenes_to_run if not s.get("reuse_scene_id")]
        reuse_scenes = [s for s in scenes_to_run if s.get("reuse_scene_id")]
        newly_generated_count = 0  # 画風ドリフトチェックを実行するか判定用（下記参照）

        for scene in normal_scenes:
            sid = scene["scene_id"]
            out_path = out_dir / f"S{sid:02d}.png"
            if skip_existing and out_path.exists():
                print(f"✅ {out_path.name}（既存ファイルをスキップ）")
                qa_results.append({"name": out_path.name, "ok": True, "issues": [], "attempts": 0, "skipped": True})
                continue
            if scene.get("image_asset"):
                # 毎回同じ背景（掛け合いの二人の「いつもの場所」など）は固定素材をコピーする
                asset = BASE_DIR / "assets" / f"{scene['image_asset']}.png"
                shutil.copy(asset, out_path)
                print(f"✅ {out_path.name}（固定素材 {asset.name} をコピー）")
                qa_results.append({"name": out_path.name, "ok": True, "issues": [], "attempts": 0})
                continue
            prompt = f"{style_for(scene['type'])}\n\nScene: {scene['image_prompt']}{layout_note(ep, scene['type'])}"
            r = generate_with_qa(client, prompt, scene["image_prompt"], out_path, skip_qa=args.no_qa,
                                  reference_image_path=ref_path, allow_text=(scene["type"] in CHART_TYPES))
            r["name"] = out_path.name
            qa_results.append(r)
            newly_generated_count += 1

        if reuse_scenes:
            all_scenes_by_id = {s["scene_id"]: s for s in ep["scenes"]}
        for scene in reuse_scenes:
            sid = scene["scene_id"]
            out_path = out_dir / f"S{sid:02d}.png"
            if skip_existing and out_path.exists():
                print(f"✅ {out_path.name}（既存ファイルをスキップ）")
                qa_results.append({"name": out_path.name, "ok": True, "issues": [], "attempts": 0, "skipped": True})
                continue
            src_id = scene["reuse_scene_id"]
            src_path = out_dir / f"S{src_id:02d}.png"
            if src_path.exists():
                shutil.copy(src_path, out_path)
                print(f"✅ {out_path.name}（S{src_id:02d}.pngを流用、API呼び出しなし）")
                qa_results.append({"name": out_path.name, "ok": True, "issues": [], "attempts": 0})
                continue
            print(f"⚠️  S{src_id:02d}.png が見つからないため独立生成にフォールバック: {out_path.name}",
                  file=sys.stderr)
            src_scene = all_scenes_by_id.get(src_id)
            image_prompt = scene.get("image_prompt") or (src_scene["image_prompt"] if src_scene else None)
            if not image_prompt:
                print(f"❌ S{sid:02d}: image_promptもreuse_scene_id参照先も見つかりません", file=sys.stderr)
                sys.exit(1)
            prompt = f"{style_for(scene['type'])}\n\nScene: {image_prompt}{layout_note(ep, scene['type'])}"
            r = generate_with_qa(client, prompt, image_prompt, out_path, skip_qa=args.no_qa,
                                  reference_image_path=ref_path, allow_text=(scene["type"] in CHART_TYPES))
            r["name"] = out_path.name
            qa_results.append(r)
            newly_generated_count += 1

    # 画風ドリフトチェック（2026-09-04〜スキップ条件追加）: 今回新規生成したシーンが
    # 1枚もない（全て既存ファイルのスキップ or 流用コピー）場合、画風が変化する
    # 要因が無いのでチェック自体を省略する（Fable 5.1監査の「毎回全画像を再送信」
    # 指摘への対応。何か新規生成があった場合は、従来通り本編画像全体を比較する
    # ——新規分だけでなく既存分も含めて相対比較する必要があるチェックの性質上、
    # 対象を絞ると誤検知しやすくなるため、送信対象そのものは変えない）。
    if not args.thumbnail_only and not shorts_only and not args.no_qa and newly_generated_count > 0:
        narrative_entries = []
        for scene in ep["scenes"]:
            if scene["type"] in CHART_TYPES or scene.get("image_asset"):
                continue
            p = out_dir / f"S{scene['scene_id']:02d}.png"
            if p.exists():
                narrative_entries.append({"label": p.stem, "path": p, "scene": scene})

        outliers = check_style_drift(client, narrative_entries)
        if outliers:
            print(f"\n⚠️ 画風ドリフト検出: {len(outliers)}件 " +
                  "; ".join(f"{label}: {reason}" for label, reason in outliers.items()))
            ok_entries = [e for e in narrative_entries if e["label"] not in outliers]
            ref_entry = ok_entries[0] if ok_entries else None
            for e in narrative_entries:
                if e["label"] not in outliers:
                    continue
                scene = e["scene"]
                image_prompt = scene.get("image_prompt")
                if not image_prompt and scene.get("reuse_scene_id"):
                    src_scene = next((s for s in ep["scenes"] if s["scene_id"] == scene["reuse_scene_id"]), None)
                    image_prompt = src_scene.get("image_prompt") if src_scene else None
                if not image_prompt:
                    # reuse_scene_id経由のシーンで参照先にもimage_promptが無い場合、
                    # このシーン単体では再生成しようがない（流用元S{src}.pngを直接
                    # 差し替える必要があるため、ここではスキップし警告のみ出す）
                    print(f"   → {e['path'].name} image_promptが見つからないため画風修正をスキップ", file=sys.stderr)
                    continue
                base_prompt = f"{style_for(scene['type'])}\n\nScene: {image_prompt}{layout_note(ep, scene['type'])}"
                drift_note = (
                    "\n\nIMPORTANT: A consistency reviewer flagged this image's illustration "
                    "touch (grain texture, line weight, shading approach, color saturation) as "
                    f"visibly different from the rest of this episode's images: {outliers[e['label']]}. "
                    "Match the same rendering technique used across the rest of the episode — "
                    "the reference image provided shows the correct touch to match."
                )
                retry_prompt = base_prompt + drift_note
                ref_path = ref_entry["path"] if ref_entry else None
                ok = gen_image(client, retry_prompt, e["path"], reference_image_path=ref_path)
                if ok:
                    qa = qa_image_with_gemini(client, e["path"], image_prompt, allow_text=False)
                    status = "OK" if qa["ok"] else "; ".join(qa["issues"])
                    print(f"   → {e['path'].name} 画風修正のうえ再生成 [QA: {status}]")
                    qa_results.append({"name": f"{e['path'].name}（画風ドリフト修正）",
                                        "ok": qa["ok"], "issues": qa["issues"]})
                else:
                    print(f"   → {e['path'].name} 画風修正の再生成に失敗", file=sys.stderr)
                    qa_results.append({"name": f"{e['path'].name}（画風ドリフト修正）",
                                        "ok": False, "issues": ["画像データなし"]})
        elif narrative_entries:
            print(f"✅ 画風ドリフトチェック: {len(narrative_entries)}枚 一貫性OK")

    if not args.no_thumbnail and not shorts_only and (args.thumbnail_only or args.scenes is None):
        thumb_path = out_dir / "thumbnail.png"
        if skip_existing and not args.thumbnail_only and thumb_path.exists():
            print(f"✅ {thumb_path.name}（既存ファイルをスキップ）")
            qa_results.append({"name": thumb_path.name, "ok": True, "issues": [], "attempts": 0, "skipped": True})
        else:
            thumb_prompt = f"{BASE_CONTEXT}\n\nThumbnail (16:9): {ep['thumbnail_prompt']}"
            if ep.get("format") == "dialogue":
                thumb_prompt += DIALOGUE_THUMB_LAYOUT
            r = generate_with_qa(client, thumb_prompt, ep["thumbnail_prompt"], thumb_path,
                                  skip_qa=args.no_qa)
            r["name"] = "thumbnail.png"
            qa_results.append(r)
            headline = ep.get("thumbnail_headline")
            # 文字・立ち絵の合成は、QAがOKか、QA自体のAPIエラー（画像は生成済み）のときに行う（kl047で合成が飛んだ）
            thumb_ready = r["ok"] or bool(r.get("qa_error"))
            thumb_b = ep.get("thumbnail_b") or {}
            if thumb_b.get("keyword") and thumb_ready:
                # B案はA案の文字を合成する前の背景から作る（2026-09-29追加）
                thumb_b_path = out_dir / "thumbnail_b.png"
                shutil.copyfile(thumb_path, thumb_b_path)
                composite_thumbnail_keyword(thumb_b_path, thumb_b["keyword"], thumb_b.get("line", ""))
                print(f"   → B案: 「{thumb_b['keyword']}」{thumb_b.get('line', '')}（{thumb_b_path.name}）")
            if ep.get("format") == "dialogue" and thumb_ready:
                # 掛け合い形式: 見出し＋二人の立ち絵＋判定ラベル（kl_dialogue.composite_thumbnail_dialogue）。
                # 背景だけの画像も残しておく（判定や名前を変えたときに合成だけやり直せるように）
                import kl_dialogue
                shutil.copyfile(thumb_path, out_dir / "thumbnail_bg.png")
                kl_dialogue.composite_thumbnail_dialogue(thumb_path, ep)
                print(f"   → 掛け合い形式のサムネイルを合成: 「{headline}」")
                # B案（2026-12-10〜、「テストと比較」）: 同じ背景に thumbnail_headline_b の見出しで合成
                if kl_dialogue.composite_thumbnail_b_dialogue(out_dir / "thumbnail_bg.png",
                                                             out_dir / "thumbnail_b.png", ep):
                    print(f"   → B案: 「{ep['thumbnail_headline_b']}」（thumbnail_b.png）")
            elif headline and thumb_ready:
                composite_thumbnail_text(thumb_path, headline, ep.get("thumbnail_subcopy", ""))
                print(f"   → テキスト合成: 「{headline}」")

    if shorts_only or (not args.thumbnail_only and args.scenes is None):
        scenes_by_id = {sc["scene_id"]: sc for sc in ep["scenes"]}
        shorts_target_ids = None
        if args.shorts_scenes:
            shorts_target_ids = {int(s) for s in args.shorts_scenes.split(",")}
        for shorts in ep.get("shorts", []):
            mid = shorts["shorts_id"]

            # 顔アップフックカット（2026-09-06追加、CLAUDE.md「Shorts冒頭の
            # 顔アップフック」参照）。face_hook_image_promptが無いエピソードは
            # 生成しない（kl_video_gen.py側もこのファイルが無ければ従来通り
            # 顔アップなしにフォールバックする）。
            face_prompt = shorts.get("face_hook_image_prompt")
            if face_prompt and (shorts_target_ids is None or 0 in shorts_target_ids):
                face_path = out_dir / f"shorts{mid}_S00_face.png"
                if skip_existing and not args.shorts_scenes and face_path.exists():
                    print(f"✅ {face_path.name}（既存ファイルをスキップ）")
                    qa_results.append({"name": face_path.name, "ok": True, "issues": [], "attempts": 0, "skipped": True})
                else:
                    prompt = f"{FACE_HOOK_CONTEXT}\n\nScene: {face_prompt}"
                    r = generate_with_qa(client, prompt, face_prompt, face_path,
                                          aspect_ratio="9:16", skip_qa=args.no_qa)
                    r["name"] = face_path.name
                    qa_results.append(r)

            photo_uses = {}  # 写真の素材ごとの使った回数（同じ写真が続くときに構図を変える。対象外のカットも数える）
            for i, s in enumerate(shorts["scenes"], start=1):
                ref_main = scenes_by_id.get(s.get("scene_id")) if s.get("scene_id") else None
                photo_asset = (ref_main.get("image_asset") or "") if (ref_main and ref_main.get("real_photo")) else ""
                if not ref_main and s.get("real_photo"):
                    # 本編と別の題材の Shorts（standalone、2026-12-10〜）: 本編の scene_id を持たず、カット自身が
                    # 実物の写真（image_asset: "photos/…"、real_photo）を持つ
                    photo_asset = s.get("image_asset") or ""
                photo_use_index = photo_uses.get(photo_asset, 0) if photo_asset.startswith("photos/") else 0
                if photo_asset.startswith("photos/"):
                    photo_uses[photo_asset] = photo_use_index + 1
                if shorts_target_ids is not None and i not in shorts_target_ids:
                    continue
                out_path = out_dir / f"shorts{mid}_S{i:02d}.png"

                if skip_existing and not args.shorts_scenes and out_path.exists():
                    print(f"✅ {out_path.name}（既存ファイルをスキップ）")
                    qa_results.append({"name": out_path.name, "ok": True, "issues": [], "attempts": 0, "skipped": True})
                    continue

                # scene_idがあれば本編シーンの切り出し（再構成、独立生成しない）。
                # 無い場合は旧方式（Shorts専用のimage_promptから独立生成）に
                # フォールバックする（kl001〜kl013はscene_id未対応のため）。
                ref_scene_id = s.get("scene_id")
                main_scene = scenes_by_id.get(ref_scene_id) if ref_scene_id else None
                main_img_path = (out_dir / f"S{ref_scene_id:02d}.png") if ref_scene_id else None

                if photo_asset.startswith("photos/"):
                    # 実物の写真のシーン（real_photo）は AI で描き直さない（2026-11-08、kl054）。描き直すと「実物ではない
                    # 写真風の画像」になり、実物の写真を使ったと言いながら偽の写真を出すことになる（画風の QA にも通らない）。
                    # 元の写真を縦の枠に置き、余白を同じ写真のぼかしで埋め、クレジットを焼き込む（kl_photo_commons）。
                    # カットに photo_view（{"fit": "contain"|"fill", "focus": [x, y], "zoom": z, "credit_top": px}）があればその構図にする
                    import kl_photo_commons
                    try:
                        info = kl_photo_commons.vertical_from_asset(photo_asset, out_path, view=s.get("photo_view"),
                                                                    use_index=photo_use_index)
                        print(f"✅ {out_path.name}（実物の写真 {photo_asset} から作成、AI不使用。構図: {info['view']}）")
                        r = {"ok": True, "issues": [], "attempts": 0, "real_photo": photo_asset, "view": info["view"]}
                    except Exception as e:  # noqa: BLE001 — 元の写真が無い・ハッシュ不一致など。AI の描き直しには逃げない
                        print(f"❌ {out_path.name}: 写真から縦長画像を作れません: {e}", file=sys.stderr)
                        r = {"ok": False, "issues": [f"写真から縦長画像を作れません: {e}"], "attempts": 0}
                elif (use_shorts_crop and main_scene is not None and main_img_path.exists()
                      and (crop_out := _shorts_crop_or_log(client, main_scene, main_img_path, out_path, args.no_qa)) is not None):
                    r = crop_out  # 本編画像の切り出し（AI生成なし）。使えない・QA不合格なら次の elif（従来の再構成生成）へ
                elif main_scene is not None and main_img_path.exists():
                    # 固定素材（image_asset）のシーンには image_prompt が無いので、素材の説明で代用する
                    image_prompt = main_scene.get("image_prompt") or ASSET_DESCRIPTIONS.get(
                        main_scene.get("image_asset"), "the same scene as the reference image")
                    is_chart = main_scene["type"] in CHART_TYPES
                    prompt = build_shorts_reframe_prompt(image_prompt)
                    if ep.get("format") == "dialogue" and is_chart:
                        # 2026-10-16: Shorts の字幕は画面の56%の高さに出る（kl_dialogue.SHORTS_LAYOUT）。図が縦の中央に
                        # 広がると字幕が棒・ラベルに重なった（kl041 shorts1_S04/S05）ので、図を上半分より上に収める
                        prompt += ("\n\nCOMPOSITION: place the ENTIRE chart (title, every row/bar, every label and value) "
                                   "within the TOP 45% of the vertical frame, scaled down as needed. Everything below 48% "
                                   "of the frame height must be the same plain light background only — no chart elements, "
                                   "no text, no decorations. One single image: no borders, no inset pictures.")
                    elif ep.get("format") == "dialogue":
                        prompt += ("\n\nCOMPOSITION: keep the main subject in the upper half of the vertical "
                                   "frame; in the bottom 30%, continue the same scene's floor or wall naturally with no important objects "
                                   "(never blank, white or cut out). One single "
                                   "continuous image: no borders, no inset pictures, no bars, no captions.")
                    r = generate_with_qa(client, prompt, image_prompt, out_path,
                                          aspect_ratio="9:16", skip_qa=args.no_qa,
                                          reference_image_path=main_img_path, allow_text=is_chart)
                else:
                    if ref_scene_id and main_scene is None:
                        print(f"⚠️  shorts{mid} scene{i}: scene_id={ref_scene_id} が本編scenesに"
                              f"見つかりません。独立生成にフォールバック", file=sys.stderr)
                    elif ref_scene_id and main_scene is not None:
                        print(f"⚠️  S{ref_scene_id:02d}.png が未生成のため独立生成にフォールバック "
                              f"（本編を先に生成すると再構成でコストを抑えられます）: {out_path.name}",
                              file=sys.stderr)
                    image_prompt = s.get("image_prompt") or (main_scene["image_prompt"] if main_scene else None)
                    if not image_prompt:
                        print(f"❌ shorts{mid} scene{i}: image_promptもscene_id参照先も"
                              f"見つかりません", file=sys.stderr)
                        sys.exit(1)
                    is_chart = s.get("style") == "chart" or (main_scene and main_scene["type"] in CHART_TYPES)
                    style = CHART_CONTEXT if is_chart else BASE_CONTEXT
                    prompt = f"{style}\n\nScene: {image_prompt}"
                    if shorts.get("standalone") and ep.get("format") == "dialogue" and not is_chart:
                        # 別題材の Shorts は本編の絵を縦に描き直す経路を通らないので、字幕（画面の56%）と立ち絵を避ける構図をここで足す
                        prompt += ("\n\nCOMPOSITION: vertical 9:16 frame; keep the main subject in the upper half; "
                                   "in the bottom 30%, continue the same scene's floor or wall naturally with no important "
                                   "objects (never blank). One single continuous image: no borders, no inset pictures, "
                                   "no bars, no captions.")
                    r = generate_with_qa(client, prompt, image_prompt, out_path,
                                          aspect_ratio="9:16", skip_qa=args.no_qa, allow_text=is_chart)
                r["name"] = out_path.name
                qa_results.append(r)

    import kl_qa_gate
    qa_report_path = out_dir.parent / "image_qa_result.json"
    if args.no_qa:
        # --no-qa でもQAをしない画像の「生成失敗（画像データなし）」は不合格に拾う（exit 0 の失敗だった）
        kl_qa_gate.gate("image_qa", args.episode,
                        fails=[f"{r['name']}: 画像データなし" for r in qa_results if not r.get("ok")])
    else:
        # 作り直していない画像の前回のNGを引き継ぐ（引数なし再実行で「既存スキップ＝ok」になって合格扱いになる、
        # --scenes で一部だけ直すと他のNGが判定から消える、を防ぐ。編集長の指摘、2026-11-29）
        now_names = {r["name"] for r in qa_results if not r.get("skipped")}   # 既存スキップは今回の判定ではない
        try:
            prev = json.loads(qa_report_path.read_text(encoding="utf-8")).get("results", [])
        except Exception:
            prev = []
        carried = [r for r in prev if not r.get("ok") and r.get("name") not in now_names
                   and (out_dir / str(r.get("name"))).exists()]
        carried_names = {r["name"] for r in carried}
        merged = carried + [r for r in qa_results if r["name"] not in carried_names]
        ng = [r for r in merged if not r["ok"]]
        if merged:
            print(f"\n画像QA結果: {len(merged) - len(ng)}/{len(merged)} 件 OK"
                  + (f"（うち前回のNG {len(carried)}件を引き継ぎ）" if carried else ""))
            if ng:
                print(f"⚠️ 要確認: {len(ng)}件")
                for r in ng:
                    print(f"  - {r['name']}: " + "; ".join(map(str, r["issues"])))
            qa_report_path.write_text(
                json.dumps({"total": len(merged), "ng_count": len(ng), "results": merged},
                           ensure_ascii=False, indent=2)
            )
        # 共通のQA判定（kl_qa_gate、案件D）。不合格: QAがNGのまま上限（MAX_QA_ATTEMPTS）で終えた画像・生成できなかった画像。
        # 注意: QA自体がAPIエラーで判定できなかった画像（生成済み。目視確認）。連続3回の不合格で停止。
        kl_qa_gate.gate(
            "image_qa", args.episode,
            fails=[f"{r['name']}: " + "; ".join(map(str, r["issues"]))[:120] for r in ng if not r.get("qa_error")],
            warns=[f"{r['name']}: QA判定できず（目視確認）" for r in ng if r.get("qa_error")])

    print(f"\n完了。保存先: {out_dir}")


if __name__ == "__main__":
    import kl_report
    kl_report.run_guarded("kl_image_gen.py", main)
