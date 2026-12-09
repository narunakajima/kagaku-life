"""
kl_video_gen.py — くらしを変える科学 動画生成スクリプト

samurai-chroniclesの sc_video_gen.py と同じ設計思想（Ken Burns + クロスフェード +
BGM3曲ミックス + テロップ焼き込み）を踏襲する。kl_image_gen.py / kl_tts_gen.py /
kl_zoom_anchor.py / kl_telop_gen.py / kl_bgm_library.py で用意した素材を1本の動画に
組み立てる最終工程。

構成: [ティザー(scenes 1-N, teaser type)] → [ロゴイントロ] →
      [本編(残りのscenes)] → [ロゴアウトロ]
（CLAUDE.md「動画全体構成」参照。SCと違い、ティザーは独立した特別枠ではなく
scenes配列内のteaserタイプシーンとして扱う）

使い方:
  python3 kl_video_gen.py --episode kl001
  python3 kl_video_gen.py --episode kl001 --out ~/Desktop/kagaku-life/kl001/output

前提: kl_image_gen.py / kl_tts_gen.py / kl_zoom_anchor.py / kl_telop_gen.py plan /
kl_bgm_library.py --add がすべて完了していること（Google Driveに画像・音声・BGMが
格納済み、episode JSONにzoom_anchor・telop_cardsが書き込み済み）。
"""

import argparse
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import ImageFont

sys.stdout.reconfigure(line_buffering=True)

BASE_DIR = Path(__file__).parent
DRIVE_BASE = (
    Path.home()
    / "Library/CloudStorage"
    / "GoogleDrive-naru.nakajima@gmail.com"
    / "マイドライブ"
    / "Kagaku-Life"
)
DESKTOP_DIR = Path.home() / "Desktop" / "kagaku-life"

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"

OUTPUT_W = 1408
OUTPUT_H = 768
FPS = 24

NARR_DELAY = 0.5
NARR_TAIL = 1.0
# 掛け合い形式の冒頭の自己紹介カードの出し方は kl_dialogue.INTRO_*（大輔0〜4秒、沙織3〜7秒。台詞は遅らせない）
MIN_CLIP_FLOOR = 3.0
CROSSFADE_DURATION = 0.8

KB_ZOOM_FACTOR = 1.40
KB_ZOOM_SPEED = 0.0006

# 研究ボイス（Orus）が生活者ボイス（Leda）より聞き取りづらいという指摘のため、
# ナレーター別に音量を補正する（2026-08-21追加）。
NARRATOR_VOLUME = {"persona": 1.0, "research": 1.5}

BGM_VOLUME = 0.12
BGM_FADE_IN = 5
BGM_FADE_OUT = 6
BGM_CROSSFADE = 4.0
BGM_ROLES = ["intro", "main", "outro"]
# 曲が区間より短いときのループのつなぎ目（2026-10-06）。以前は aloop で曲の末尾から頭へ
# いきなり戻していたため、30秒前後の main 曲（掛け合い形式の main 区間は160〜200秒）で
# 5〜6回つなぎ目が出ていた。曲の頭と末尾の無音を落とし、BGM_LOOP_XFADE 秒のクロスフェードで
# 前のコピーの末尾と次のコピーの頭を重ねた「つなぎ済みの長い曲」を先に作ってから使う。
BGM_LOOP_XFADE = 1.5
BGM_SILENCE_THRESHOLD = "-50dB"

OUTRO_DURATION = 7.0
LOGO_PATH = DRIVE_BASE / "LOGO.PNG"
FONT_BOLD = Path("/System/Library/Fonts/ヒラギノ角ゴシック W8.ttc")
FONT_REGULAR = Path("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc")
FONT_TMP_BOLD = Path("/tmp/kl_font_bold.ttc")
FONT_TMP_REGULAR = Path("/tmp/kl_font_regular.ttc")

OFFICIAL_SITE = "kagaku-life.com"
OUTRO_LINE1 = OFFICIAL_SITE
# 2026-10-05: 「週3回更新」は外した（制作ペースを週1〜2本に落とすため。なるさんの指示）
OUTRO_LINE2 = "チャンネル登録お願いします"

TELOP_FONTSIZE = 44
TELOP_CENTER_Y = 0.88
TELOP_LINE_SPACING = 64
TEASER_TELOP_FONTSIZE = 84  # SCのキネティック字幕（110pt@1920幅）を1408幅に換算

# シーン単位の左上バッジ（scene.badge_textが設定されたシーンのみ、シーン全体の
# 表示時間を通して出す。telop_cardsのような発話タイミング追従ではなく、
# 「これは想像シーンである」等の状態を示す常時表示ラベル用、2026-08-27追加）
BADGE_FONTSIZE = 30
BADGE_MARGIN_X = 28
BADGE_MARGIN_Y = 24

# Shorts（縦動画）用
SHORTS_W = 768
SHORTS_H = 1376
SHORTS_XFADE = 0.4
SHORTS_TELOP_FONTSIZE = 48
# 2026-09-06改訂: 下寄り(0.82)よりSC(shorts_caption_for_clip、y=(h-text_h)/2で
# 画面中央)の方がインパクトがあるとの指摘を受け、中央寄りに変更。
SHORTS_TELOP_CENTER_Y = 0.5
# 冒頭フックテキスト（SCのshorts_hook_text_filterを1408x768→768x1376比で換算）
SHORTS_HOOK_CONFIGS = [(114, "h*0.07"), (89, "h*0.16")]
# Shortsの最後のカットに重ねる本編への誘導（2026-09-29追加）。YouTube公式ブログの助言
# 「Shortsの最後の5秒で、言葉と画面の両方で関連動画（本編）へ誘導する」に対応。
# ナレーション側の誘導はSTEP2の生成ルール（最後のカットで「本編」に触れる）が担う。
SHORTS_END_CTA_TEXT = "↓ 続きは本編で"
# 本編と別の題材の Shorts（shorts[0].standalone: true、2026-12-10〜）は本編に誘導せず、チャンネル登録を促す
SHORTS_STANDALONE_CTA_TEXT = OUTRO_LINE2
SHORTS_END_CTA_FONTSIZE = 64
SHORTS_END_CTA_Y = "h*0.80"


def run_cmd(cmd: list, label: str = ""):
    print(f"  ▶ {label}")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:], file=sys.stderr)
        raise RuntimeError(f"ffmpeg失敗: {label}")


def probe_audio_duration(path: Path) -> float:
    r = subprocess.run(
        [FFPROBE, "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
        capture_output=True, text=True,
    )
    return float(json.loads(r.stdout)["format"]["duration"])


def make_ken_burns(src: Path, dst: Path, duration: float, effect: str, anchor: tuple = (0.5, 0.5),
                   w: int = OUTPUT_W, h: int = OUTPUT_H, ambient: bool = False):
    """画像にKen Burnsエフェクトを適用して動画クリップを生成する（SCのmake_ken_burnsと同じ仕組み）。"""
    if effect == "pan_zoom_out":
        # 2人構図用の汎用値。左右どちら向きにパンするかはSCと同じくランダムに
        # 決める（JSON側では方向を固定せず、kl_zoom_anchor.pyが「2人構図」と
        # 判定したシーンに一律"pan_zoom_out"を書き込む設計）。
        effect = random.choice(["pan_zoom_out_lr", "pan_zoom_out_rl"])
    total_frames = max(1, int(duration * FPS))
    z = KB_ZOOM_FACTOR
    buf_w, buf_h = w * 2, h * 2
    # 縦横比が出力と違う画像（gemini-nano-banana-2.1の横長は1376×768で、旧モデルの
    # 1408×768と幅が違う）を引き伸ばさないよう、拡大して覆ってから中央で切り抜く
    # （SCのsc_video_gen.pyと同じ方式。2026-10-07追加）。
    prescale = (f"scale={buf_w}:{buf_h}:flags=lanczos:force_original_aspect_ratio=increase,"
                f"crop={buf_w}:{buf_h}")
    px, py = anchor

    # zoom_inは固定速度(KB_ZOOM_SPEED)だと、クリップが約28秒を超える長さの場合
    # （kagaku-lifeは1シーンのナレーションが長く、context/findingシーンで
    # 30〜45秒のクリップになることが多い）最大倍率(KB_ZOOM_FACTOR)に途中で
    # 到達してしまい、残り時間ずっとズームが完全静止する。これが「カクッと
    # 止まる」体感の原因だった（2026-08-25発見・修正）。zoom_out は元々
    # クリップ全長に応じた可変速度（z_step_dn）で最後まで動き続ける設計に
    # なっていたため、zoom_inも同様に「固定速度」と「クリップ全長で割った
    # 可変速度」の遅い方を採用するようにし、短いクリップ（ティザー等）は
    # 従来通りの控えめな速度、長いクリップは最後まで途切れず動き続けるように
    # 統一した。
    zoom_step = min(KB_ZOOM_SPEED, (z - 1.0) / max(total_frames, 1))
    z_end = round(1.0 + zoom_step * total_frames, 6)
    z_step_dn = round((z - 1.0) / max(total_frames, 1), 8)

    if effect == "zoom_in":
        vf = (
            f"{prescale},"
            f"zoompan=z='min(1+{zoom_step}*on,{z_end})'"
            f":x='{px}*(iw-iw/zoom)':y='{py}*(ih-ih/zoom)'"
            f":d={total_frames}:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p"
        )
    elif effect == "zoom_out":
        vf = (
            f"{prescale},"
            f"zoompan=z='max({z}-{z_step_dn}*on,1)'"
            f":x='{px}*(iw-iw/zoom)':y='{py}*(ih-ih/zoom)'"
            f":d={total_frames}:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p"
        )
    elif effect == "pan_right":
        vf = (
            f"{prescale},"
            f"zoompan=z='{z}'"
            f":x='iw/2-(iw/zoom/2)+({buf_w}-{buf_w}/{z})/2*on/{total_frames}'"
            f":y='ih/2-(ih/zoom/2)'"
            f":d={total_frames}:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p"
        )
    elif effect == "pan_left":
        vf = (
            f"{prescale},"
            f"zoompan=z='{z}'"
            f":x='iw/2-(iw/zoom/2)+({buf_w}-{buf_w}/{z})/2*(1-on/{total_frames})'"
            f":y='ih/2-(ih/zoom/2)'"
            f":d={total_frames}:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p"
        )
    elif effect in ("pan_zoom_out_lr", "pan_zoom_out_rl"):
        # 2人構図用: フェーズ1（60%）で片側→反対側へパン、フェーズ2（40%）で
        # パン先の位置からズームアウトして全体を見せる（SCのpan_zoom_out_lr/rlと同じ仕組み）。
        # 各フェーズはsmoothstep（ease-in-out, 3t^2-2t^3）でイージングする。線形補間
        # だと動き出し・フェーズ切り替わり地点（60%地点）で速度が不連続にジャンプし
        # カクついて見えるため（2026-08-25、SC側での検証結果をkagaku-lifeにも移植）。
        # smoothstepはt=0/t=1で速度がゼロになるため、フェーズ1の終端とフェーズ2の
        # 始端がどちらも速度ゼロで滑らかにつながる。
        pf = int(total_frames * 0.6)
        zf = max(total_frames - pf, 1)
        pan_range = round(buf_w * (1 - 1 / z), 4)

        t1 = f"(on/{pf})"
        ease1 = f"(3*pow({t1}\\,2)-2*pow({t1}\\,3))"
        t2 = f"((on-{pf})/{zf})"
        ease2 = f"(3*pow({t2}\\,2)-2*pow({t2}\\,3))"

        z_expr = f"if(lt(on\\,{pf})\\,{z}\\,({z}-({z}-1)*{ease2}))"
        if effect == "pan_zoom_out_lr":
            x_expr = f"if(lt(on\\,{pf})\\,{pan_range}*{ease1}\\,iw-iw/zoom)"
        else:
            x_expr = f"if(lt(on\\,{pf})\\,{pan_range}*(1-{ease1})\\,0)"
        vf = (
            f"{prescale},"
            f"zoompan=z='{z_expr}'"
            f":x='{x_expr}':y='ih/2-(ih/zoom/2)'"
            f":d={total_frames}:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p"
        )
    elif effect in ("gentle_zoom", "gentle_zoom_out"):
        # 写真用（2026-11-08）: 1.0〜1.06倍だけゆっくり寄る（または引く）。右上に焼き込んだクレジットが切れない範囲
        zs = round(0.06 / max(total_frames, 1), 8)
        z_expr = f"1+{zs}*on" if effect == "gentle_zoom" else f"1.06-{zs}*on"
        vf = (
            f"{prescale},"
            f"zoompan=z='{z_expr}'"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={total_frames}:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p"
        )
    else:  # static
        # kl_zoom_anchor.pyが人数に応じてken_burnsを自動決定する仕様（SCと
        # 同じ）になったため、"static"は狙って選ばれることがなくなったが、
        # 唯一の例外としてtype="data"（グラフ・比較図）のシーンだけ
        # kl_zoom_anchor.pyが明示的にこの値を設定する。グラフはズーム/パンで
        # 動かすと数値の位置関係が読み取りにくくなり不自然という指摘が
        # あったため（2026-08-25）、意図的に完全な静止にする。旧実装は
        # KB_ZOOM_FACTOR*0.98（約1.37倍）にズームインした状態で固定していた
        # （人物ショット用に「やや寄った構図で保持する」意図の名残）が、
        # グラフは画像全体が意味を持つため端が見切れて分かりにくくなると
        # 指摘を受けた。等倍(z=1.0、クロップなし)で完全に静止させる。
        vf = (
            f"{prescale},"
            f"zoompan=z='1.0'"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={total_frames}:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p"
        )

    if ambient and effect != "static":
        # イラストシーンの緩い動き（2026-11-07）: ズームに加えて、光がゆっくり揺らぐ（明るさ±1.8%・周期7秒）。
        # 構図は動かさないので、立ち絵・字幕の見やすさには影響しない。--no-motion で外れる
        vf = vf.replace(",setsar=1,format=yuv420p",
                        ",eq=brightness='0.018*sin(2*PI*t/7)':eval=frame,setsar=1,format=yuv420p")
    run_cmd(
        [
            FFMPEG, "-y", "-loop", "1", "-i", str(src),
            "-vf", vf, "-t", str(duration), "-r", str(FPS),
            "-c:v", "libx264", "-crf", "18", "-preset", "slow",
            "-pix_fmt", "yuv420p", str(dst),
        ],
        f"KB {effect} {src.stem} ({duration:.1f}s)",
    )


def crossfade_concat_n(clips: list, durations: list, dst: Path, xfade_dur: float = CROSSFADE_DURATION):
    n = len(clips)
    if n == 1:
        run_cmd([FFMPEG, "-y", "-i", str(clips[0]), "-c", "copy", str(dst)], "copy (1 clip)")
        return

    offsets, cumulative = [], 0.0
    for i in range(n - 1):
        cumulative += durations[i] - xfade_dur
        offsets.append(round(cumulative, 3))

    inputs = []
    for c in clips:
        inputs += ["-i", str(c)]

    fc_parts, prev = [], "0:v"
    for i in range(1, n):
        out_label = f"v{i}"
        fc_parts.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={xfade_dur}:offset={offsets[i-1]}[{out_label}]")
        prev = out_label

    run_cmd(
        [FFMPEG, "-y"] + inputs + [
            "-filter_complex", ";".join(fc_parts),
            "-map", f"[{prev}]",
            "-c:v", "libx264", "-crf", "18", "-preset", "slow",
            str(dst),
        ],
        f"crossfade concat ({n}クリップ)",
    )


def concat_video_clips(clips: list, dst: Path):
    """複数の動画クリップをハードカットで結合する（logo等、クロスフェード不要な結合用）。"""
    list_file = dst.parent / "_concat_list.txt"
    list_file.write_text("\n".join(f"file '{c}'" for c in clips), encoding="utf-8")
    run_cmd(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
         "-c:v", "libx264", "-crf", "18", "-preset", "slow", str(dst)],
        "concat clips",
    )


def make_logo_clip(dst: Path, duration: float, lines: list, tmp: Path):
    """静止画ロゴから、暗い背景+ロゴ+テキスト+フェードのバンパークリップを生成する
    （SCのmake_intro_clip/make_outro_clipと同じ仕組み。別途動画ファイルは不要）。
    """
    shutil.copy(str(FONT_BOLD), str(FONT_TMP_BOLD))
    shutil.copy(str(FONT_REGULAR), str(FONT_TMP_REGULAR))

    logo_w = 320
    logo_y = f"(H-h)/2-90"

    drawtexts = []
    y_positions = [f"h/2+{110 + i*50}" for i in range(len(lines))]
    for i, (text, font, size, color) in enumerate(lines):
        tf = tmp / f"logo_text_{dst.stem}_{i}.txt"
        tf.write_text(text, encoding="utf-8")
        drawtexts.append(
            f"drawtext=fontfile={font}:textfile={tf}:expansion=none"
            f":fontsize={size}:fontcolor={color}"
            f":x=(w-text_w)/2:y={y_positions[i]}"
            f":shadowx=1:shadowy=1:shadowcolor=black@0.6"
        )

    text_chain = ",".join(drawtexts)
    fade_out_start = max(0.0, duration - 1.0)

    vf = (
        f"[1:v]scale={logo_w}:-1,format=rgba[logo];"
        f"[0:v][logo]overlay=(W-w)/2:{logo_y},"
        f"{text_chain},"
        f"fade=t=in:st=0:d=0.8,"
        f"fade=t=out:st={fade_out_start:.2f}:d=1.0"
    )

    run_cmd(
        [
            FFMPEG, "-y",
            "-f", "lavfi", "-i", f"color=c=0x0a1626:size={OUTPUT_W}x{OUTPUT_H}:rate={FPS}:d={duration}",
            "-i", str(LOGO_PATH),
            "-filter_complex", vf,
            "-t", str(duration),
            "-c:v", "libx264", "-crf", "18", "-preset", "slow",
            "-pix_fmt", "yuv420p", str(dst),
        ],
        f"logo clip ({dst.stem}, {duration:.1f}s)",
    )


def resolve_bgm_paths(ep: dict) -> dict:
    sources = ep.get("bgm_sources") or {}
    if all(sources.get(r) for r in BGM_ROLES):
        paths = {r: DRIVE_BASE / sources[r] for r in BGM_ROLES}
        if all(p.exists() for p in paths.values()):
            return paths
        missing = [r for r, p in paths.items() if not p.exists()]
        raise FileNotFoundError(f"bgm_sourcesのファイルが見つかりません: {missing}")
    raise FileNotFoundError("bgm_sourcesが3役割とも設定されていません（kl_bgm_library.py --add で登録してください）")


# CLAUDE.md「シーンタイプ体系とBGM3曲構成の対応」の役割表そのもの。
# 境界計算はこの役割マッピングに基づいて行う（type名を個別にハードコード
# しない）。
# 2026-08-22改訂: 「自己紹介＋課題の紹介（〜context）」と「研究の紹介
# （citation〜）」で区切る方が物語上自然、というユーザーの判断により、
# contextをintro側に、citationをmain側に変更した（旧: context=main,
# citation=intro）。
BGM_ROLE_BY_TYPE = {
    "teaser": "intro", "hook": "intro", "context": "intro",
    "citation": "main", "finding": "main", "data": "main",
    "impact": "outro", "closing": "outro",
}


def compute_bgm_segments(bgm_paths: dict, main_scenes: list, main_offsets: list,
                         intro_block_dur: float, total_dur: float) -> list:
    """CLAUDE.md「境界計算ルール」: 境界1=最初のmain役割シーン開始、
    境界2=最初のoutro役割シーン開始（いずれも本編=main_scenes内でのオフセット、
    intro_block_dur=ティザー+ロゴイントロの尺を加算してグローバル時刻にする）。
    """
    # 掛け合い形式（2026-10-04〜）はシーンの並びを固定しないため、type ではなく scene.bgm_role で決める
    roles = [s.get("bgm_role") or BGM_ROLE_BY_TYPE.get(s.get("type", ""), "main") for s in main_scenes]
    n = len(main_scenes)
    b1_idx = next((i for i, r in enumerate(roles) if r != "intro"), n // 3)
    b2_idx = next((i for i, r in enumerate(roles) if r == "outro"), n * 2 // 3)
    if b2_idx <= b1_idx:
        b2_idx = min(max(b1_idx + 1, n * 2 // 3), n - 1)

    b1 = intro_block_dur + main_offsets[b1_idx]
    b2 = intro_block_dur + main_offsets[b2_idx]
    print(f"  BGM切替: intro→main {b1:.1f}s (S{main_scenes[b1_idx]['scene_id']:02d})"
          f" / main→outro {b2:.1f}s (S{main_scenes[b2_idx]['scene_id']:02d})")

    half_xf = BGM_CROSSFADE / 2
    return [
        (bgm_paths["intro"], 0.0, min(b1 + half_xf, total_dur)),
        (bgm_paths["main"], max(0.0, b1 - half_xf), min(b2 + half_xf, total_dur)),
        (bgm_paths["outro"], max(0.0, b2 - half_xf), total_dur),
    ]


def _bgm_segment_filter(in_idx: int, start: float, end: float, is_first: bool, is_last: bool, out_label: str) -> str:
    seg_dur = end - start
    fade_in = BGM_FADE_IN if is_first else BGM_CROSSFADE
    fade_out = BGM_FADE_OUT if is_last else BGM_CROSSFADE
    fade_out_start = max(0.0, seg_dur - fade_out)
    delay_ms = int(start * 1000)
    return (
        f"[{in_idx}:a]aloop=loop=-1:size=2000000000,"
        f"atrim=duration={seg_dur:.3f},"
        f"volume={BGM_VOLUME},"
        f"afade=t=in:st=0:d={fade_in},"
        f"afade=t=out:st={fade_out_start:.3f}:d={fade_out},"
        f"adelay={delay_ms}:all=1[{out_label}]"
    )


def make_seamless_bgm(src: Path, need_dur: float, work_dir: Path, label: str = "bgm") -> Path:
    """曲が need_dur 秒より短いとき、つなぎ目をクロスフェードでならした長い曲を作って返す。

    曲の頭と末尾の無音（フェードアウト後の余白など）を落としてから、同じ曲を必要な回数だけ
    並べ、隣どうしを BGM_LOOP_XFADE 秒の acrossfade でつなぐ。曲が十分長ければ src をそのまま返す
    （既存の長い曲の音は変わらない）。失敗したら src を返し、従来どおり aloop に任せる。
    """
    try:
        src_dur = probe_audio_duration(src)
    except Exception:
        return src
    if src_dur >= need_dur:
        return src

    work_dir.mkdir(parents=True, exist_ok=True)
    trimmed = work_dir / f"{label}_trimmed.wav"
    th = BGM_SILENCE_THRESHOLD
    try:
        run_cmd(
            [FFMPEG, "-y", "-i", str(src), "-af",
             f"silenceremove=start_periods=1:start_threshold={th},"
             f"areverse,silenceremove=start_periods=1:start_threshold={th},areverse",
             "-ar", "44100", "-ac", "2", str(trimmed)],
            f"BGMの前後の無音を除去 ({label})",
        )
        one = probe_audio_duration(trimmed)
    except Exception:
        return src
    xf = min(BGM_LOOP_XFADE, one / 4)
    if one <= xf * 2:
        return src
    # n 本並べると n*one - (n-1)*xf 秒になる
    n = 2
    while n * one - (n - 1) * xf < need_dur + 1.0:
        n += 1
    inputs = []
    for _ in range(n):
        inputs += ["-i", str(trimmed)]
    chain, prev = [], "[0:a]"
    for k in range(1, n):
        out = f"[x{k}]" if k < n - 1 else "[out]"
        chain.append(f"{prev}[{k}:a]acrossfade=d={xf:.3f}:c1=qsin:c2=qsin{out}")
        prev = out
    looped = work_dir / f"{label}_looped.wav"
    try:
        run_cmd(
            [FFMPEG, "-y"] + inputs + ["-filter_complex", ";".join(chain), "-map", "[out]", str(looped)],
            f"BGMをつなぎ目なしでループ ({label}: {src_dur:.1f}s × {n} → {need_dur:.1f}s)",
        )
    except Exception:
        return src
    return looped


def build_audio_track(all_scenes: list, all_offsets: list, narration_dir: Path,
                      total_dur: float, bgm_segments: list, dst: Path):
    """全シーンのナレーション（テイザー+本編、グローバルオフセット）とBGM3曲をミックスする。"""
    bgm_segments = [
        (make_seamless_bgm(p, end - start, dst.parent / "bgm_loops", f"seg{si}"), start, end)
        for si, (p, start, end) in enumerate(bgm_segments)
    ]
    narr_inputs, narr_filters, all_labels = [], [], []

    for i, scene in enumerate(all_scenes):
        sid = scene["scene_id"]
        wav = narration_dir / f"S{sid:02d}.wav"
        if not wav.exists():
            continue
        offset_ms = int(all_offsets[i] * 1000 + (NARR_DELAY + scene.get("_lead_in", 0.0)) * 1000)
        idx = len(narr_inputs)
        narr_inputs.append(wav)
        lbl = f"n{i}"
        vol = NARRATOR_VOLUME.get(scene.get("narrator"), 1.0)
        narr_filters.append(f"[{idx}:a]volume={vol},adelay={offset_ms}:all=1[{lbl}]")
        all_labels.append(f"[{lbl}]")

    n_narr = len(narr_inputs)
    n_bgm = len(bgm_segments)
    bgm_labels = []
    for si, (bgm_path, start, end) in enumerate(bgm_segments):
        lbl = f"bgm{si}"
        narr_filters.append(_bgm_segment_filter(n_narr + si, start, end, si == 0, si == n_bgm - 1, lbl))
        bgm_labels.append(f"[{lbl}]")

    narr_filters.append(f"{''.join(all_labels)}amix=inputs={n_narr}:duration=longest:normalize=0[narr_mix]")
    narr_filters.append(f"[narr_mix]apad=whole_dur={total_dur}[narr_padded]")
    narr_filters.append(
        f"[narr_padded]{''.join(bgm_labels)}amix=inputs={1 + n_bgm}:duration=first:normalize=0[mix]"
    )
    narr_filters.append(f"[mix]atrim=duration={total_dur:.3f},asetpts=N/SR/TB[aout]")

    inputs_flat = []
    for wav in narr_inputs:
        inputs_flat += ["-i", str(wav)]
    for bgm_path, _, _ in bgm_segments:
        inputs_flat += ["-i", str(bgm_path)]

    run_cmd(
        [FFMPEG, "-y"] + inputs_flat + [
            "-filter_complex", ";".join(narr_filters),
            "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(dst),
        ],
        "音声ミックス",
    )


def _fit_font_size(text: str, font_path: Path, max_size: int, max_width: int, min_size: int = 32) -> int:
    """指定した最大幅に収まるまでフォントサイズを縮小する（2026-08-22追加。
    ティザーの大型テロップが長い文で画面端からはみ出す問題への対処）。
    """
    size = max_size
    while size > min_size:
        font = ImageFont.truetype(str(font_path), size)
        w = font.getbbox(text)[2]
        if w <= max_width:
            return size
        size -= 4
    return min_size


def _fit_or_wrap_shorts_telop(text: str, font_path: Path, max_size: int, max_width: int,
                               min_size: int = 32) -> tuple:
    """Shortsのテロップは横幅が本編の約半分（768px）しかなく、_fit_font_sizeの
    フロア(min_size)まで縮小しても1行に収まらない長いナレーション文で画面端から
    はみ出す事故が実際に発生した（2026-09-08、kl017 shorts1_S01で発覚）。
    1行でmin_sizeでも収まらない場合のみ、句読点に近い位置で2行に折り返す
    （drawtextの改行はテキストファイル中の実改行で表現できる）。

    2026-09-14改訂（kl021 shorts1_S01で再発）: 句読点が文の片側に偏って分布する
    文（例:「視野が、少しずつ狭くなっていく——そう言われた日から、ずっと不安でした。」）
    では、「文字位置としての中央に最も近い句読点」を選ぶ旧ロジックが27字/9字のような
    極端に不均等な分割を作ってしまい、長い方の行がmin_sizeまで縮めても画面幅に
    収まらず、はみ出したままフォールバックしていた（while...elseのoff-by-oneで
    「収まっていないサイズ」を収まったかのように返す不具合もあった）。
    句読点ベースの分割と、文字数だけで機械的に二等分する分割の両方を試し、
    「長い方の行の文字数」がより小さい方を採用するよう修正。
    戻り値: (drawtextに渡すテキスト, フォントサイズ)。
    """
    size = max_size
    while size >= min_size:
        font = ImageFont.truetype(str(font_path), size)
        if font.getbbox(text)[2] <= max_width:
            return text, size
        size -= 4

    # min_sizeでも1行に収まらない → 2行に分割する。句読点ベースと機械的な
    # 二等分、両方の候補を作り、実際のピクセル幅で長い方が短くなる方を採用する。
    # 2026-09-14再改訂: 文字数を「長さ」の代用にしていたが、半角文字（数字・
    # 引用符等）と全角文字（漢字・かな）が混在する文（例:「2026年、目を"若返
    # らせる"遺伝子治療が、」）では同じ文字数でも実測幅が大きく異なり、文字数
    # ベースで「短い」と判定した行が実際には画面幅を超えて残っていた
    # （kl021 shorts1_S03で発覚）。以降は必ずfont.getbbox()の実測幅で判定する。
    mid = len(text) // 2
    punct_best = None
    for i, ch in enumerate(text):
        if ch in "、。！？":
            if punct_best is None or abs((i + 1) - mid) < abs(punct_best - mid):
                punct_best = i + 1

    candidates = []
    if punct_best and 0 < punct_best < len(text):
        candidates.append(punct_best)
    candidates.append(mid)

    ref_font = ImageFont.truetype(str(font_path), max_size)

    def max_line_width(split_at: int) -> int:
        w1 = ref_font.getbbox(text[:split_at])[2]
        w2 = ref_font.getbbox(text[split_at:])[2]
        return max(w1, w2)

    best_split = min(candidates, key=max_line_width)
    line1, line2 = text[:best_split], text[best_split:]

    def fits_both(l1: str, l2: str, size: int) -> bool:
        font = ImageFont.truetype(str(font_path), size)
        return font.getbbox(l1)[2] <= max_width and font.getbbox(l2)[2] <= max_width

    size = max_size
    while size >= min_size:
        if fits_both(line1, line2, size):
            break
        size -= 4
    else:
        size = min_size

    # それでも両方は収まらない場合（非常に長い文）は3行に分割してもう一度縮小を試みる。
    if not fits_both(line1, line2, size) and len(text) > 2:
        third = max(1, len(text) // 3)
        line1, line2, line3 = text[:third], text[third:third * 2], text[third * 2:]

        def fits_all3(size: int) -> bool:
            font = ImageFont.truetype(str(font_path), size)
            return all(font.getbbox(l)[2] <= max_width for l in (line1, line2, line3))

        size = max_size
        while size >= min_size:
            if fits_all3(size):
                break
            size -= 4
        else:
            size = min_size
        return f"{line1}\n{line2}\n{line3}", size
    return f"{line1}\n{line2}", size


def burn_telop_global(video: Path, all_scenes: list, all_offsets: list, all_durs: list, dst: Path, tmp: Path):
    """全シーンのtelop_cards（シーン内相対時刻）にシーンのグローバルオフセットを加算し、
    動画全体にdrawtextで焼き込む（kl_telop_gen.pyのburn_telopと同じ仕組み）。
    あわせて、scene.badge_textが設定されたシーンには、シーン表示時間を通して
    左上に常時ラベルを焼き込む（telop_cardsとは独立、発話タイミングに追従しない）。
    """
    shutil.copy(str(FONT_BOLD), str(FONT_TMP_BOLD))
    shutil.copy(str(FONT_REGULAR), str(FONT_TMP_REGULAR))
    font = str(FONT_TMP_REGULAR)
    font_bold = str(FONT_TMP_BOLD)
    cy = TELOP_CENTER_Y

    filter_parts, prev, idx = [], "0:v", 0
    for scene, offset, dur in zip(all_scenes, all_offsets, all_durs):
        badge_text = scene.get("badge_text")
        if badge_text:
            tf = tmp / f"badge_{idx}.txt"
            tf.write_text(badge_text.replace("\r", ""), encoding="utf-8")
            enable = f"between(t\\,{offset:.2f}\\,{offset + dur:.2f})"
            out = f"dv{idx}"
            filter_parts.append(
                f"[{prev}]drawtext=fontfile={font}:textfile={tf}:expansion=none"
                f":fontcolor=white:fontsize={BADGE_FONTSIZE}"
                f":box=1:boxcolor=black@0.45:boxborderw=12"
                f":x={BADGE_MARGIN_X}:y={BADGE_MARGIN_Y}:enable={enable}[{out}]"
            )
            prev = out
            idx += 1
        is_teaser = scene["type"] == "teaser"
        for card in scene.get("telop_cards", []):
            t_start = offset + NARR_DELAY + card["start"]
            t_end = offset + NARR_DELAY + card["end"]
            line = card["lines"][0]
            tf = tmp / f"telop_{idx}.txt"
            tf.write_text(line.replace("\r", ""), encoding="utf-8")
            enable = f"between(t\\,{t_start:.2f}\\,{t_end:.2f})"
            out = f"dv{idx}"
            if is_teaser:
                # ティザーはSCのキネティック字幕（画面中央・大型フォント）を踏襲し、
                # 通常の下部テロップと差別化してフックの強さを出す（2026-08-22追加）。
                # 長い文で画面端からはみ出さないよう、幅に応じてフォントサイズを縮小する
                # （2026-08-22追加。S04のような長めのフレーズではみ出す事故が実際に発生）。
                fs = _fit_font_size(line, FONT_BOLD, TEASER_TELOP_FONTSIZE, int(OUTPUT_W * 0.92))
                filter_parts.append(
                    f"[{prev}]drawtext=fontfile={font_bold}:textfile={tf}:expansion=none"
                    f":fontcolor=white:fontsize={fs}"
                    f":borderw=9:bordercolor=black@1.0"
                    f":x=(w-text_w)/2:y=(h*0.5-text_h/2):enable={enable}[{out}]"
                )
            else:
                filter_parts.append(
                    f"[{prev}]drawtext=fontfile={font}:textfile={tf}:expansion=none"
                    f":fontcolor=white:fontsize={TELOP_FONTSIZE}"
                    f":borderw=7:bordercolor=black@1.0"
                    f":shadowx=2:shadowy=2:shadowcolor=black@0.75"
                    f":x=(w-text_w)/2:y=(h*{cy}-text_h/2):enable={enable}[{out}]"
                )
            prev = out
            idx += 1

    if not filter_parts:
        run_cmd([FFMPEG, "-y", "-i", str(video), "-c", "copy", str(dst)], "copy (no telop)")
        return

    run_cmd(
        [
            FFMPEG, "-y", "-i", str(video),
            "-filter_complex", ";".join(filter_parts),
            "-map", f"[{prev}]", "-map", "0:a",
            "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-c:a", "copy",
            str(dst),
        ],
        f"テロップ焼き込み（{idx}枚）",
    )


def static_cast_requested(flag: bool = False) -> bool:
    """立ち絵を従来の静止画だけにするか（--static-cast または環境変数 KL_STATIC_CAST=1）。"""
    import os
    return flag or os.environ.get("KL_STATIC_CAST", "") not in ("", "0")


def no_talk_requested(flag: bool = False) -> bool:
    """口パク（話している間のループ）を止めて待機ループだけにするか（--no-talk または環境変数 KL_NO_TALK=1）。"""
    import os
    return flag or os.environ.get("KL_NO_TALK", "") not in ("", "0")


def overlay_dialogue(video_with_audio: Path, events: list, total_dur: float, layout: dict, cast: dict,
                     tmp: Path, out: Path, static_cast: bool = False, blank_after: float = None,
                     limit: float = None, label: str = "字幕・立ち絵の重ね合わせ", talk: bool = True,
                     focus: bool = True):
    """掛け合い形式の重ね合わせ。static_cast=False で assets/cast/video/*.webm がある表情は動画の立ち絵にする
    （2026-10-17、パイロット）。重ねる順: 背景 → 字幕帯 → 大輔 → 沙織 → 字幕・名札・判定ラベル等。
    static_cast=True、または動画の立ち絵が1つも無いときは従来どおり（立ち絵も字幕帯も1本の重ね合わせ動画）。
    limit を渡すと先頭の limit 秒だけ出す（確認用）。"""
    import kl_dialogue as D
    dur = min(total_dur, limit) if limit else total_dur
    overlay = tmp / "overlay.mov"
    use_video = not static_cast and D.cast_video_available()
    if not use_video:
        D.build_overlay_track(events, dur, layout, cast, tmp, overlay, FPS, FFMPEG, blank_after=blank_after, pop=focus)
        run_cmd(
            [FFMPEG, "-y", "-i", str(video_with_audio), "-i", str(overlay),
             "-filter_complex", "[0:v][1:v]overlay=0:0:eof_action=pass,format=yuv420p[v]",
             "-map", "[v]", "-map", "0:a", "-t", f"{dur:.3f}", "-c:v", "libx264", "-crf", "18", "-preset", "slow",
             "-c:a", "copy", str(out)],
            label,
        )
        return
    D.build_overlay_track(events, dur, layout, cast, tmp, overlay, FPS, FFMPEG, blank_after=blank_after,
                          sprites=False, bar=False, pop=focus)
    sp = D.build_sprite_tracks(events, dur, layout, cast, tmp, FPS, FFMPEG, blank_after=blank_after, talk=talk, focus=focus)
    inputs = ["-i", str(video_with_audio), "-i", str(overlay)]
    chain, prev, k = [], "0:v", 2
    if sp["bar"] and sp["bar"]["spans"]:
        b = sp["bar"]
        inputs += ["-loop", "1", "-framerate", str(FPS), "-i", str(b["png"])]
        en = "+".join(f"between(t,{a:.3f},{e - 0.001:.3f})" for a, e in b["spans"])
        chain.append(f"[{prev}][{k}:v]overlay={b['x']}:{b['y']}:shortest=1:enable='{en}'[bar]")
        prev, k = "bar", k + 1
    for t in sp["tracks"]:
        ins, flt, used = D.sprite_track_filter(t, k, FPS, f"s{k}")
        inputs += ins
        chain.append(f"{flt};[{prev}][s{k}]overlay={t['x']}:{t['y']}:eof_action=pass[o{k}]")
        prev, k = f"o{k}", k + used
    chain.append(f"[{prev}][1:v]overlay=0:0:eof_action=pass,format=yuv420p[v]")
    run_cmd(
        [FFMPEG, "-y"] + inputs + [
            "-filter_complex", ";".join(chain),
            "-map", "[v]", "-map", "0:a", "-t", f"{dur:.3f}", "-c:v", "libx264", "-crf", "18", "-preset", "slow",
            "-c:a", "copy", str(out)],
        label + "（動画の立ち絵）",
    )


def motion_requested(no_motion: bool = False) -> bool:
    """資料カード・グラフを動かすか（既定は動かす。--no-motion または環境変数 KL_NO_MOTION=1 で静止に戻す）。"""
    import os
    return not (no_motion or os.environ.get("KL_NO_MOTION", "") not in ("", "0"))


PHOTO_EFFECTS = ("gentle_zoom", "gentle_zoom_out", "static")   # 写真（クレジット入り）に使う動き


def scene_is_real_photo(scene: dict, scenes: list) -> bool:
    """シーンの画像が実物の写真（右上にクレジットを焼き込んだもの）か。reuse_scene_id で写真のシーンの画像を流用する
    シーン（ティザーなど）も写真として扱う（2026-11-08、kl054: ティザーの zoom_in／zoom_out でクレジットの右端が切れた）。"""
    by_id = {s.get("scene_id"): s for s in scenes}
    seen = set()
    s = scene
    while s is not None and s.get("scene_id") not in seen:
        if s.get("real_photo"):
            return True
        seen.add(s.get("scene_id"))
        s = by_id.get(s.get("reuse_scene_id")) if s.get("reuse_scene_id") else None
    return False


def photo_effect(effect: str) -> str:
    """写真に使う動きに置き換える。強い寄り・引き・パンは、寄りの向きだけ残して1.06倍までのゆっくりした動きにする。"""
    if effect in PHOTO_EFFECTS:
        return effect
    return "gentle_zoom_out" if effect in ("zoom_out", "pan_zoom_out") else "gentle_zoom"


def make_visuals_clip(scene: dict, scene_img: Path, dur: float, dst: Path, tmp: Path, no_motion: bool = False,
                      episode_id: str = "", all_scenes: list = None):
    """scene.visuals（画像の列）のシーンを1本のクリップにする（2026-11-08）。
    画像ごとに Ken Burns（写真・シーン画像）か動き（カード・グラフ・まとめ。kl_motion）のクリップを作り、
    VISUAL_XFADE 秒のクロスフェードでつなぐ。全体の長さはシーンの長さ（dur）と同じになる。
    写真・カードの素材はリポジトリの assets/ から直接読む（資料カードの動きと同じ。シーン画像だけ Drive の S{NN}.png）。"""
    import kl_dialogue as D
    import kl_motion
    sid = scene["scene_id"]
    segs = D.visual_segments(scene, dur, NARR_DELAY)
    xf = D.VISUAL_XFADE
    n = len(segs)
    clips, durs = [], []
    for k, (a, b, v) in enumerate(segs):
        seg_dur = round((b - a) + (xf if k < n - 1 else 0.0), 3)
        sub = tmp / f"kb_S{sid:02d}_v{k + 1}.mp4"
        src = D.visual_source(v)
        anchor = v.get("zoom_anchor") or {"x": 0.5, "y": 0.5}
        if src == "scene_image":
            anchor = v.get("zoom_anchor") or scene.get("zoom_anchor") or {"x": 0.5, "y": 0.5}
            effect = v.get("ken_burns") or scene.get("ken_burns", "static")
            is_photo = scene_is_real_photo(scene, all_scenes or [scene])
            if is_photo and effect not in PHOTO_EFFECTS:
                # シーン自体の画像が写真（image_asset が photos/ の real_photo）なら、写真と同じゆっくりした動きにする
                # （2026-11-08、kl054 S06・S08・S10 の頭で zoom_out／zoom_in がクレジットを切っていた）
                new = photo_effect(effect)
                print(f"  ⚠ S{sid:02d} 画像{k + 1}: 写真に {effect} は使わない（クレジットが切れる）→ {new}")
                effect = new
            make_ken_burns(scene_img, sub, seg_dur, effect,
                           (anchor["x"], anchor["y"]), ambient=motion_requested(no_motion) and not is_photo)
        elif src == "image_asset":
            asset = BASE_DIR / "assets" / f"{v['image_asset']}.png"
            # 写真はゆっくり寄るだけ（1.06倍まで。右上のクレジットを切らない。光の揺らぎも付けない＝実物の色を変えない）。
            # 文字の画像（cards/）は動かさない
            effect = v.get("ken_burns") or ("static" if v["image_asset"].startswith("cards/") else "gentle_zoom")
            if v.get("real_photo") and effect not in PHOTO_EFFECTS:
                print(f"  ⚠ S{sid:02d} 画像{k + 1}: 写真に {effect} は使わない（クレジットが切れる）→ gentle_zoom")
                effect = "gentle_zoom"
            make_ken_burns(asset, sub, seg_dur, effect, (anchor["x"], anchor["y"]))
        elif motion_requested(no_motion):
            print(f"  動きのクリップ S{sid:02d} 画像{k + 1} ({seg_dur:.1f}s)")
            kl_motion.make_motion_clip(D.visual_motion_scene(v), seg_dur, sub, FPS, FFMPEG, OUTPUT_W, OUTPUT_H)
        else:
            png = BASE_DIR / "assets" / f"{D.visual_asset_name({'episode_id': episode_id}, scene, k)}.png"
            make_ken_burns(png, sub, seg_dur, "static")
        clips.append(sub)
        durs.append(seg_dur)
    print(f"  画像の列 S{sid:02d}: {n}枚（" + " / ".join(f"{a:.1f}s〜" for a, _b, _v in segs) + "）")
    crossfade_concat_n(clips, durs, dst, xfade_dur=xf)


def gen_video(episode_id: str, out_dir: Path = None, static_cast: bool = False, limit: float = None,
              no_talk: bool = False, no_motion: bool = False):
    ep_path = BASE_DIR / "episodes" / f"{episode_id}.json"
    ep = json.loads(ep_path.read_text())

    img_dir = DRIVE_BASE / episode_id / "images"
    narration_dir = DRIVE_BASE / episode_id / "narration"
    bgm_paths = resolve_bgm_paths(ep)

    if out_dir is None:
        out_dir = DESKTOP_DIR / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    scenes = ep["scenes"]
    if ep.get("format") == "dialogue":
        # 台詞を直したのに音声を作り直していない事故を止める（lines_hash は kl_tts_gen.py が記録）
        import kl_dialogue as D
        stale = [s["scene_id"] for s in scenes if s.get("lines_hash") != D.lines_hash(s)]
        if stale:
            raise RuntimeError(f"台詞が音声生成後に変わっています: S{stale}。kl_tts_gen.py --scenes で作り直してください")
    teaser_scenes = [s for s in scenes if s["type"] == "teaser"]
    main_scenes = [s for s in scenes if s["type"] != "teaser"]
    if ep.get("format") == "dialogue" and ep.get("intro_card", True) and main_scenes:
        # 掛け合い形式: ティザーの直後（最初の本編シーンの頭）に、二人の自己紹介の吹き出しを出す
        # （2026-10-05、「誰？」とならないように。大輔→沙織の順。台詞は吹き出しと関係なく頭から始まる。
        #  episodes の intro_card: false で外せる）
        main_scenes[0]["_intro_card"] = True

    print(f"\n{'━'*60}\n  {episode_id} — 動画生成開始\n"
          f"  ティザー{len(teaser_scenes)}シーン + 本編{len(main_scenes)}シーン\n{'━'*60}\n")

    def scene_durations_and_offsets(group: list) -> tuple:
        durations = []
        for scene in group:
            wav = narration_dir / f"S{scene['scene_id']:02d}.wav"
            narr_dur = probe_audio_duration(wav) if wav.exists() else 3.0
            durations.append(round(max(MIN_CLIP_FLOOR, narr_dur + NARR_DELAY + scene.get("_lead_in", 0.0) + NARR_TAIL), 2))
        offsets = [0.0]
        for i in range(1, len(group)):
            offsets.append(round(offsets[-1] + durations[i - 1] - CROSSFADE_DURATION, 3))
        return durations, offsets

    teaser_durs, teaser_offsets = scene_durations_and_offsets(teaser_scenes)
    main_durs, main_offsets = scene_durations_and_offsets(main_scenes)
    teaser_block_dur = (teaser_offsets[-1] + teaser_durs[-1]) if teaser_scenes else 0.0
    main_block_dur = main_offsets[-1] + main_durs[-1]

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)

        def make_group_clips(group: list, durations: list) -> list:
            paths = []
            for scene, dur in zip(group, durations):
                sid = scene["scene_id"]
                img = img_dir / f"S{sid:02d}.png"
                clip = tmp / f"kb_S{sid:02d}.mp4"
                anchor = (scene.get("zoom_anchor") or {"x": 0.5, "y": 0.5})
                import kl_motion
                import kl_dialogue as D
                if D.scene_visuals(scene):
                    # 1シーンの中で、台詞の流れに合わせて画像を替える（scene.visuals、2026-11-08）
                    make_visuals_clip(scene, img, dur, clip, tmp, no_motion, episode_id, scenes)
                elif motion_requested(no_motion) and kl_motion.has_motion(scene):
                    # 資料カード・グラフ: 紙が落ち着き、マーカーが引かれ、箇条書きが現れ、棒が伸びる（2026-11-07）
                    print(f"  動きのクリップ S{sid:02d} ({dur:.1f}s)")
                    kl_motion.make_motion_clip(scene, dur, clip, FPS, FFMPEG, OUTPUT_W, OUTPUT_H)
                else:
                    effect = scene.get("ken_burns", "static")
                    is_photo = scene_is_real_photo(scene, scenes)
                    if is_photo and effect not in PHOTO_EFFECTS:
                        # 写真は寄りすぎると右上のクレジットが切れる（2026-11-08）。写真のシーンを流用するティザーも同じ
                        new = photo_effect(effect)
                        print(f"  S{sid:02d}: 写真に {effect} は使わない（クレジットが切れる）→ {new}")
                        effect = new
                    make_ken_burns(img, clip, dur, effect, (anchor["x"], anchor["y"]),
                                   ambient=motion_requested(no_motion) and not is_photo)
                paths.append(clip)
            return paths

        print("--- Ken Burnsクリップ生成 ---")
        teaser_clips = make_group_clips(teaser_scenes, teaser_durs)
        main_clips = make_group_clips(main_scenes, main_durs)

        print("\n--- クロスフェード結合 ---")
        teaser_video = tmp / "teaser_video.mp4"
        main_video = tmp / "main_video.mp4"
        if teaser_clips:
            crossfade_concat_n(teaser_clips, teaser_durs, teaser_video)
        crossfade_concat_n(main_clips, main_durs, main_video)

        # 本編冒頭のロゴイントロ（4秒）は2026-09-29に廃止した。YouTube公式の助言
        # 「長尺動画は冒頭5〜10秒で約束した話題に入る。冒頭にもたつくロゴを置かない」と、
        # 本編の平均視聴が17〜73秒で冒頭に離脱が集中していた実データに基づく
        # （PIPELINE_REDESIGN.md §9）。ティザーの直後に本編（hook）が続く。
        print("\n--- ロゴクリップ生成（アウトロのみ） ---")
        outro_logo = tmp / "outro_logo.mp4"
        make_logo_clip(outro_logo, OUTRO_DURATION,
                        [(OUTRO_LINE1, str(FONT_TMP_BOLD), 40, "0xf0a868"),
                         (OUTRO_LINE2, str(FONT_TMP_REGULAR), 26, "white")], tmp)

        print("\n--- 映像全結合 ---")
        video_parts = ([teaser_video] if teaser_scenes else []) + [main_video, outro_logo]
        full_video = tmp / "full_video.mp4"
        concat_video_clips(video_parts, full_video)

        intro_block_dur = teaser_block_dur
        total_dur = intro_block_dur + main_block_dur + OUTRO_DURATION
        print(f"\n  合計尺: {total_dur:.1f}s ({total_dur/60:.1f}分)"
              f"（ティザー{teaser_block_dur:.1f}s"
              f" + 本編{main_block_dur:.1f}s + ロゴ{OUTRO_DURATION:.0f}s）")

        all_scenes = teaser_scenes + main_scenes
        all_offsets = teaser_offsets + [o + intro_block_dur for o in main_offsets]
        all_durs = teaser_durs + main_durs

        print("\n--- 音声ミックス ---")
        bgm_segments = compute_bgm_segments(bgm_paths, main_scenes, main_offsets, intro_block_dur, total_dur)
        audio_track = tmp / "audio_track.aac"
        build_audio_track(all_scenes, all_offsets, narration_dir, total_dur, bgm_segments, audio_track)

        print("\n--- テロップ焼き込み ---")
        video_with_audio = tmp / "video_with_audio.mp4"
        run_cmd(
            [FFMPEG, "-y", "-i", str(full_video), "-i", str(audio_track),
             "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", "-shortest",
             str(video_with_audio)],
            "映像+音声結合",
        )
        output_file = out_dir / f"{episode_id}.mp4"
        if ep.get("format") == "dialogue":
            # 掛け合い形式: 字幕・立ち絵・名札・判定ラベル・バッジを1本の透明な重ね合わせ動画にして重ねる
            import kl_dialogue as D
            cast = D.load_cast()
            events = D.main_timeline(ep, all_scenes, all_offsets, all_durs, NARR_DELAY, total_dur, cast)
            overlay_dialogue(video_with_audio, events, total_dur, D.MAIN_LAYOUT, cast, tmp, output_file,
                             static_cast=static_cast_requested(static_cast),
                             blank_after=intro_block_dur + main_block_dur, limit=limit,
                             talk=not no_talk_requested(no_talk), focus=motion_requested(no_motion))
        else:
            burn_telop_global(video_with_audio, all_scenes, all_offsets, all_durs, output_file, tmp)

    print(f"\n{'━'*60}\n  ✓ 完成: {output_file}\n"
          f"  合計尺: {total_dur:.1f}s ({total_dur/60:.1f}分)\n{'━'*60}")


def gen_shorts_video(episode_id: str, out_dir: Path = None, static_cast: bool = False, limit: float = None,
                     no_talk: bool = False):
    """Shorts（9:16縦動画）を1本組み立てる。本編と違いロゴイントロ/アウトロは
    付けず（短尺のため）、シンプルにシーンをクロスフェード結合するのみ。
    BGMはbgm_sources.mainを全編通して1トラックのみ使う。
    """
    ep_path = BASE_DIR / "episodes" / f"{episode_id}.json"
    ep = json.loads(ep_path.read_text())
    shorts_list = ep.get("shorts") or []
    if not shorts_list:
        print("⚠️ shortsフィールドがありません。スキップします。")
        return

    img_dir = DRIVE_BASE / episode_id / "images"
    narration_dir = DRIVE_BASE / episode_id / "narration"

    if out_dir is None:
        out_dir = DESKTOP_DIR / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    mid = shorts_list[0]["shorts_id"]
    scenes = shorts_list[0]["scenes"]

    # 冒頭2秒の無音の顔アップカット（2026-09-06導入）は2026-09-29に廃止した。
    # 導入後のkl016〜018でShortsのエンゲージ率が急落していたことと、YouTube公式ブログの
    # 「Shortsのフックに使えるのは1秒」を踏まえ、1カット目のナレーション（問い・驚き）から
    # 始める（CLAUDE.md「冒頭2秒の無音はやめる」、PIPELINE_REDESIGN.md §9）。
    print(f"\n{'━'*60}\n  {episode_id} — Shorts動画生成開始（{len(scenes)}シーン）\n{'━'*60}\n")

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)

        durations = []
        narr_durs = []  # 口パク: 各カットの台詞の長さ
        for i, scene in enumerate(scenes, start=1):
            wav = narration_dir / f"shorts{mid}_S{i:02d}.wav"
            narr_dur = probe_audio_duration(wav) if wav.exists() else 2.0
            narr_durs.append(narr_dur if wav.exists() else 0.0)
            durations.append(max(1.5, narr_dur + NARR_DELAY + 0.3))

        offsets = [0.0]
        for i in range(1, len(durations)):
            offsets.append(offsets[-1] + durations[i - 1] - SHORTS_XFADE)
        total_dur = offsets[-1] + durations[-1]
        print(f"  合計尺: {total_dur:.1f}s")

        print("\n--- Ken Burnsクリップ生成 ---")
        clips = []
        for i, scene in enumerate(scenes, start=1):
            img = img_dir / f"shorts{mid}_S{i:02d}.png"
            dst = tmp / f"kb_shorts_S{i:02d}.mp4"
            # チャート系のカット（style="chart"）は本編のdataシーンと同じ理由
            # （ズームすると数値の位置関係が読み取りにくくなる）で完全静止にする
            # （2026-08-25追加。本編側の修正時にShortsが対象外だったことに気づいた）。
            effect = "static" if scene.get("style") == "chart" else "zoom_in"
            ref = next((s for s in ep["scenes"] if s["scene_id"] == scene.get("scene_id")), None) if scene.get("scene_id") else None
            if ref is None and scene.get("real_photo"):
                ref = scene   # 本編と別の題材の Shorts（standalone）は、カット自身が写真（image_asset）を持つ
            if effect == "zoom_in" and ref and ref.get("real_photo") and (ref.get("image_asset") or "").startswith("photos/"):
                # 実物の写真から作ったカット（kl_image_gen が kl_photo_commons.vertical_from_asset で作る、2026-11-08）は、
                # 焼き込んだクレジットが切れないよう、本編の写真と同じゆっくりした寄り（最大1.06倍）にする
                effect = "gentle_zoom"
            make_ken_burns(img, dst, durations[i - 1], effect, w=SHORTS_W, h=SHORTS_H)
            clips.append(dst)

        print("\n--- クロスフェード結合 ---")
        scenes_video = tmp / "shorts_video.mp4"
        crossfade_concat_n(clips, durations, scenes_video, xfade_dur=SHORTS_XFADE)

        print("\n--- 音声ミックス ---")
        narr_inputs, narr_filters, all_labels = [], [], []
        for i, scene in enumerate(scenes, start=1):
            wav = narration_dir / f"shorts{mid}_S{i:02d}.wav"
            if not wav.exists():
                continue
            offset_ms = int(offsets[i - 1] * 1000 + NARR_DELAY * 1000)
            idx = len(narr_inputs)
            narr_inputs.append(wav)
            lbl = f"n{i}"
            vol = NARRATOR_VOLUME.get(scene.get("narrator"), 1.0)
            narr_filters.append(f"[{idx}:a]volume={vol},adelay={offset_ms}:all=1[{lbl}]")
            all_labels.append(f"[{lbl}]")

        n_narr = len(narr_inputs)
        try:
            bgm_paths = resolve_bgm_paths(ep)
            bgm_input = make_seamless_bgm(bgm_paths["main"], total_dur, tmp / "bgm_loops", "shorts_main")
            narr_filters.append(_bgm_segment_filter(n_narr, 0.0, total_dur, True, True, "bgm0"))
            has_bgm = True
        except FileNotFoundError:
            print("  ⚠️ BGM未設定のためナレーションのみでミックスします")
            has_bgm = False

        narr_filters.append(f"{''.join(all_labels)}amix=inputs={n_narr}:duration=longest:normalize=0[narr_mix]")
        narr_filters.append(f"[narr_mix]apad=whole_dur={total_dur}[narr_padded]")
        if has_bgm:
            narr_filters.append(f"[narr_padded][bgm0]amix=inputs=2:duration=first:normalize=0[mix]")
        else:
            narr_filters.append(f"[narr_padded]anull[mix]")
        narr_filters.append(f"[mix]atrim=duration={total_dur:.3f},asetpts=N/SR/TB[aout]")

        inputs_flat = []
        for wav in narr_inputs:
            inputs_flat += ["-i", str(wav)]
        if has_bgm:
            inputs_flat += ["-i", str(bgm_input)]
        audio_track = tmp / "audio.aac"
        run_cmd(
            [FFMPEG, "-y"] + inputs_flat + [
                "-filter_complex", ";".join(narr_filters),
                "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(audio_track),
            ],
            "音声ミックス",
        )

        video_with_audio = tmp / "video_with_audio.mp4"
        run_cmd(
            [FFMPEG, "-y", "-i", str(scenes_video), "-i", str(audio_track),
             "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", "-shortest",
             str(video_with_audio)],
            "映像+音声結合",
        )

        if ep.get("format") == "dialogue":
            # 掛け合い形式のShorts: 字幕・立ち絵・「判定は本編で」ラベルを重ね合わせ動画で載せ、
            # その上にフック文字（hook_lines）だけ drawtext で焼き込む
            import kl_dialogue as D
            cast = D.load_cast()
            events = D.shorts_timeline(ep, scenes, offsets, durations, NARR_DELAY, cast, narr_durs=narr_durs)
            layered = tmp / "layered.mp4"
            overlay_dialogue(video_with_audio, events, total_dur, D.SHORTS_LAYOUT, cast, tmp, layered,
                             static_cast=static_cast_requested(static_cast), limit=limit,
                             talk=not no_talk_requested(no_talk), focus=False)
            video_with_audio = layered

        print("\n--- テロップ焼き込み ---")
        shutil.copy(str(FONT_REGULAR), str(FONT_TMP_REGULAR))
        shutil.copy(str(FONT_BOLD), str(FONT_TMP_BOLD))
        font = str(FONT_TMP_REGULAR)
        font_bold = str(FONT_TMP_BOLD)
        filter_parts, prev, idx = [], "0:v", 0

        # hook_linesはshorts[]の要素ではなくエピソードのトップレベルフィールド
        # （CLAUDE.md「hook_lines（トップレベル、2行、必須）」参照）。
        # shorts_list[0].get("hook_lines")は常にNoneを返す誤り箇所だった
        # （2026-09-06発覚、kl015で焼き込みが一度も実行されていなかった）。
        hook_lines = ep.get("hook_lines") or []
        if hook_lines:
            # 1カット目の間だけ表示する大型フックテキスト（SCのshorts_hook_text_filter踏襲）。
            # 2026-09-29〜: 無音の顔アップカットを廃止したため、1カット目のナレーションと同時に出る
            hook_end = durations[0]
            for i, text in enumerate(hook_lines[:2]):
                fs, y = SHORTS_HOOK_CONFIGS[i]
                fs = _fit_font_size(text, FONT_BOLD, fs, int(SHORTS_W * 0.92))
                tf = tmp / f"hook_{i}.txt"
                tf.write_text(text.replace("\r", ""), encoding="utf-8")
                bw = 9 if i == 0 else 7
                out = f"hook{i}"
                filter_parts.append(
                    f"[{prev}]drawtext=fontfile={font_bold}:textfile={tf}:expansion=none"
                    f":fontcolor=white:fontsize={fs}:borderw={bw}:bordercolor=black@1.0"
                    f":shadowx=4:shadowy=4:shadowcolor=black@0.75"
                    f":x=(w-text_w)/2:y={y}:enable=between(t\\,0\\,{hook_end:.2f})[{out}]"
                )
                prev = out
                idx += 1

        for i, (scene, offset, dur) in enumerate(zip(scenes, offsets, durations)):
            if ep.get("format") == "dialogue":
                break  # 字幕は重ね合わせ動画に含めた
            t_start = offset + NARR_DELAY
            t_end = offset + dur
            telop_text = scene.get("telop_text", scene["narration"])
            wrapped_text, fs = _fit_or_wrap_shorts_telop(
                telop_text, FONT_REGULAR, SHORTS_TELOP_FONTSIZE, int(SHORTS_W * 0.92)
            )
            tf = tmp / f"telop_{idx}.txt"
            tf.write_text(wrapped_text.replace("\r", ""), encoding="utf-8")
            enable = f"between(t\\,{t_start:.2f}\\,{t_end:.2f})"
            out = f"dv{idx}"
            filter_parts.append(
                f"[{prev}]drawtext=fontfile={font}:textfile={tf}:expansion=none"
                f":fontcolor=white:fontsize={fs}:line_spacing=14"
                f":borderw=7:bordercolor=black@1.0"
                f":shadowx=2:shadowy=2:shadowcolor=black@0.75"
                f":x=(w-text_w)/2:y=(h*{SHORTS_TELOP_CENTER_Y}-text_h/2):enable={enable}[{out}]"
            )
            prev = out
            idx += 1

        # 最後のカットに本編への誘導を重ねる（2026-09-29追加。掛け合い形式は重ね合わせ動画に含めた）
        cta_tf = tmp / "end_cta.txt"
        standalone = bool(((ep.get("shorts") or [{}])[0] or {}).get("standalone"))
        cta_tf.write_text(SHORTS_STANDALONE_CTA_TEXT if standalone else SHORTS_END_CTA_TEXT, encoding="utf-8")
        cta_start = offsets[-1]
        if ep.get("format") != "dialogue":
            filter_parts.append(
                f"[{prev}]drawtext=fontfile={font_bold}:textfile={cta_tf}:expansion=none"
                f":fontcolor=0xf0a868:fontsize={SHORTS_END_CTA_FONTSIZE}:borderw=7:bordercolor=black@1.0"
                f":shadowx=3:shadowy=3:shadowcolor=black@0.75"
                f":x=(w-text_w)/2:y={SHORTS_END_CTA_Y}:enable=between(t\\,{cta_start:.2f}\\,{total_dur:.2f})[endcta]"
            )
            prev = "endcta"
            idx += 1

        output_file = out_dir / f"{episode_id}_shorts.mp4"
        run_cmd(
            [
                FFMPEG, "-y", "-i", str(video_with_audio),
                "-filter_complex", ";".join(filter_parts),
                "-map", f"[{prev}]", "-map", "0:a",
                "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-c:a", "copy",
                str(output_file),
            ],
            f"テロップ焼き込み（{idx}枚）",
        )

    print(f"\n{'━'*60}\n  ✓ Shorts完成: {output_file}\n"
          f"  合計尺: {total_dur:.1f}s\n{'━'*60}")


def main():
    parser = argparse.ArgumentParser(description="くらしを変える科学 動画生成")
    parser.add_argument("--episode", required=True, help="エピソードID（例: kl001）")
    parser.add_argument("--out", help="出力先ディレクトリ（省略時: ~/Desktop/kagaku-life/output）")
    parser.add_argument("--shorts-only", action="store_true", help="Shorts動画のみ生成（本編はスキップ）")
    parser.add_argument("--no-shorts", action="store_true", help="Shorts動画を生成しない（本編のみ）")
    parser.add_argument("--static-cast", action="store_true",
                        help="立ち絵を従来の静止画だけにする（動画の立ち絵 assets/cast/video/*.webm を使わない。"
                             "環境変数 KL_STATIC_CAST=1 でも同じ）")
    parser.add_argument("--no-motion", action="store_true",
                        help="資料カード・グラフを動かさず、従来どおり静止画にする")
    parser.add_argument("--no-talk", action="store_true",
                        help="口パク（話している間のループ *_talk.webm）を使わず、待機ループだけにする（環境変数 KL_NO_TALK=1 でも同じ）")
    parser.add_argument("--limit-seconds", type=float,
                        help="確認用: 完成動画を先頭のこの秒数で切る（短くなるのは最後の重ね合わせだけで、背景・音声は全編作る）。--out と一緒に使う")
    parser.add_argument("--skip-beginner-review", action="store_true",
                        help="初見レビュー（kl-new STEP5.5）が「済」でなくても続行する。rounds_v3・rounds_v4 の kl046 以降は、しばらくは必須"
                             "（なるさんの指示、2026-10-19）。制作者の了承なしに使わない。KL_SKIP_BEGINNER_REVIEW=1 でも同じ")
    args = parser.parse_args()
    # 初見レビューの確認（本編・Shorts のどの経路でも、生成を始める前に。2026-10-19）
    _ep_path = BASE_DIR / "episodes" / f"{args.episode}.json"
    if _ep_path.exists():
        import kl_dialogue as _D
        _D.enforce_beginner_review(json.loads(_ep_path.read_text(encoding="utf-8")), args.episode,
                                   skip=args.skip_beginner_review, tool="kl_video_gen.py")
    out_dir = Path(args.out).expanduser() if args.out else None
    if args.limit_seconds and not out_dir:
        parser.error("--limit-seconds は本番の出力を上書きしないよう --out と一緒に指定してください")
    if not args.shorts_only:
        gen_video(args.episode, out_dir, static_cast=args.static_cast, limit=args.limit_seconds, no_talk=args.no_talk,
                  no_motion=args.no_motion)
    if not args.no_shorts:
        gen_shorts_video(args.episode, out_dir, static_cast=args.static_cast, limit=args.limit_seconds,
                         no_talk=args.no_talk)


if __name__ == "__main__":
    import kl_report
    kl_report.run_guarded("kl_video_gen.py", main)
