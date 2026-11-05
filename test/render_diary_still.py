#!/usr/bin/env python3
"""画像なし記事のレイアウト見本（コンパクトなテロップ枠＋「活動記録」見出しタブ）。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from bonecta.bgm import pick_bgm_by_id
from bonecta.fonts import load_font
from bonecta.models import VideoPlan
from bonecta.overlays import (
    HEIGHT,
    SENKYO_GREEN,
    TEXT_PRIMARY,
    WIDTH,
    _render_name_badge,
    render_end_card_frame,
)

PORTRAIT = (
    ROOT
    / "output/go2senkyo/07_no_images_no_thumb/media/politician_portrait.jpg"
)
STILL_OUT = Path(__file__).parent / "diary_still_yamagata.png"
VIDEO_OUT = Path(__file__).parent / "diary_yamagata.mp4"

PHOTO_SIZE = 900
PHOTO_Y = 216
PHOTO_RADIUS = 48

# 記事本文にある事実だけを、4秒ずつ切り替えるテロップに分けている
TELOPS = [
    "中野や高円寺は\n若い頃から通うエリアです",
    "安くて美味しい個人店が\n多くて好きな場所です",
    "中野サンプラザの再開発\n残念に思っています",
    "次に見ているのは杉並区です",
    "先人の町並みを残し\n活かす方向へ進んでほしい",
]
SLIDE_SEC = 4
END_CARD_SEC = 3.0
END_CROSSFADE_SEC = 0.5
BGM_VOLUME = 0.18
FPS = 24
ZOOM_END = 1.08
STILL_AT = 11.4  # 3枚目テロップ（2行）が最後まで表示された時点

CHAR_INTERVAL = 0.10  # 1文字あたりの表示間隔
FADE_OUT = 0.55  # 今の文がふわっと消える時間
TYPE_DELAY = 0.25  # 消えたあと次の文が打ち始めるまでの間


def _ease(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


def _photo_mask() -> Image.Image:
    mask = Image.new("L", (PHOTO_SIZE, PHOTO_SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, PHOTO_SIZE - 1, PHOTO_SIZE - 1),
        radius=PHOTO_RADIUS,
        fill=255,
    )
    return mask


def _zoomed_photo(src: Image.Image, zoom: float, mask: Image.Image) -> Image.Image:
    crop = max(2, int(round(PHOTO_SIZE / zoom)))
    left = (PHOTO_SIZE - crop) // 2
    top = (PHOTO_SIZE - crop) // 2
    cropped = src.crop((left, top, left + crop, top + crop))
    scaled = cropped.resize((PHOTO_SIZE, PHOTO_SIZE), Image.Resampling.LANCZOS).convert(
        "RGBA"
    )
    scaled.putalpha(mask)
    return scaled


def _telop_box() -> tuple[int, int, int, int]:
    """画面下部まで広げたテロップ枠。"""
    px = (WIDTH - PHOTO_SIZE) // 2
    left = px - 8
    right = px + PHOTO_SIZE + 8
    top = PHOTO_Y + PHOTO_SIZE + 76
    bottom = HEIGHT - 64
    return (left, top, right, bottom)


def _textured_background() -> Image.Image:
    """ベタ塗りの重さを和らげる、縮小表示や動画エンコード後でも質感が見える明るい和紙・リネン調テクスチャ背景。"""
    rng = np.random.default_rng(42)
    y_grid, x_grid = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
    yn = y_grid / HEIGHT
    xn = x_grid / WIDTH

    # ベースを #ECECE0 よりワントーン明るいアイボリー寄りにし、上部・中央にやわらかい抜け感を作る
    radial_light = 8.0 * np.exp(-((xn - 0.5) ** 2 + (yn - 0.32) ** 2) / 0.55)

    # 1) 縮小しても潰れないリネン（布目・折り目）の縦横クロスハッチ（周期12px & 28px）
    linen_x = np.sin(x_grid * (2.0 * np.pi / 12.0)) * 3.2 + np.sin(x_grid * (2.0 * np.pi / 28.0)) * 2.0
    linen_y = np.sin(y_grid * (2.0 * np.pi / 12.0)) * 3.2 + np.sin(y_grid * (2.0 * np.pi / 28.0)) * 2.0
    # 斜めの極薄ピンストライプ織り目（周期16px）
    diag = np.sin((x_grid + y_grid) * (2.0 * np.pi / 16.0)) * 2.4

    # 2) 和紙・コットン紙のような柔らかい繊維ムラ（中スケール＋大スケール）
    mid = rng.normal(0.0, 1.0, (HEIGHT // 6, WIDTH // 6)).astype(np.float32)
    mid_img = (
        Image.fromarray(np.clip(mid * 36 + 128, 0, 255).astype(np.uint8))
        .resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)
        .filter(ImageFilter.GaussianBlur(radius=3.5))
    )
    mid_fiber = (np.asarray(mid_img, dtype=np.float32) - 128.0) / 36.0 * 6.5

    macro = rng.normal(0.0, 1.0, (HEIGHT // 24, WIDTH // 24)).astype(np.float32)
    macro_img = (
        Image.fromarray(np.clip(macro * 36 + 128, 0, 255).astype(np.uint8))
        .resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)
        .filter(ImageFilter.GaussianBlur(radius=10.0))
    )
    macro_cloud = (np.asarray(macro_img, dtype=np.float32) - 128.0) / 36.0 * 5.5

    delta = (
        0.5 * radial_light
        + 0.22 * (linen_x + linen_y)
        + 0.16 * diag
        + 0.35 * mid_fiber
        + 0.35 * macro_cloud
    )

    # ほんのり明るいトーン（240, 240, 230 中心）に控えめなテクスチャを重ねる
    base_r, base_g, base_b = 240.0, 240.0, 230.0
    r = np.clip(base_r + delta, 230, 250).astype(np.uint8)
    g = np.clip(base_g + delta, 230, 250).astype(np.uint8)
    b = np.clip(base_b + delta * 1.05, 220, 242).astype(np.uint8)
    return Image.fromarray(np.stack([r, g, b], axis=-1), mode="RGB").convert("RGBA")


def _base_page(badge: Image.Image) -> Image.Image:
    page = _textured_background()
    draw = ImageDraw.Draw(page)
    box = _telop_box()
    draw.rounded_rectangle(box, radius=36, fill=(255, 255, 255, 255))
    draw.rounded_rectangle(box, radius=36, outline=(*SENKYO_GREEN, 255), width=3)

    # テロップ枠左上の「活動記録」見出しタブ
    tab_w, tab_h = 230, 52
    tx0 = box[0] + 44
    ty0 = box[1] - tab_h // 2
    draw.rounded_rectangle(
        (tx0, ty0, tx0 + tab_w, ty0 + tab_h),
        radius=tab_h // 2,
        fill=(*SENKYO_GREEN, 255),
    )
    tf = load_font(29, bold=True)
    tb = draw.textbbox((0, 0), "活動記録", font=tf)
    draw.text(
        (
            tx0 + (tab_w - (tb[2] - tb[0])) // 2 - tb[0],
            ty0 + (tab_h - (tb[3] - tb[1])) // 2 - tb[1],
        ),
        "活動記録",
        fill=(255, 255, 255, 255),
        font=tf,
    )

    return Image.alpha_composite(page, badge)


def _typed(text: str, elapsed: float) -> str:
    shown = int(elapsed / CHAR_INTERVAL)
    count = 0
    out: list[str] = []
    for ch in text:
        if ch == "\n":
            if count < shown:
                out.append(ch)
            continue
        if count >= shown:
            break
        out.append(ch)
        count += 1
    return "".join(out)


def _draw_block_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    x: int,
    y_start: int,
    line_step: int,
    fill: tuple[int, int, int, int],
) -> None:
    for i, line in enumerate(text.split("\n")):
        if not line:
            continue
        y = y_start + i * line_step
        bbox = draw.textbbox((0, 0), line, font=font)
        draw.text((x, y - bbox[1]), line, fill=fill, font=font)


def _draw_telops(
    page: Image.Image,
    slide: int,
    elapsed: float,
) -> None:
    layer = Image.new("RGBA", page.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    box_left, box_top, _, box_bottom = _telop_box()
    font = load_font(56, weight=500)

    tx = box_left + 44
    line_step = 96
    box_h = box_bottom - box_top
    curr_block_h = line_step + 56
    curr_y0 = box_top + (box_h - curr_block_h) // 2

    if slide == 0:
        current = _typed(TELOPS[0], elapsed)
        if current.strip():
            _draw_block_lines(
                draw,
                current,
                font,
                tx,
                curr_y0,
                line_step,
                (*TEXT_PRIMARY, 255),
            )
        page.alpha_composite(layer)
        return

    if elapsed < FADE_OUT:
        gone = _ease(elapsed / FADE_OUT)
        alpha = int(round(255 * (1 - gone)))
        if alpha > 0:
            _draw_block_lines(
                draw,
                TELOPS[slide - 1],
                font,
                tx,
                curr_y0,
                line_step,
                (*TEXT_PRIMARY, alpha),
            )
        page.alpha_composite(layer)
        return

    type_elapsed = max(elapsed - FADE_OUT - TYPE_DELAY, 0.0)
    current = _typed(TELOPS[slide], type_elapsed)
    if current.strip():
        _draw_block_lines(
            draw,
            current,
            font,
            tx,
            curr_y0,
            line_step,
            (*TEXT_PRIMARY, 255),
        )
    page.alpha_composite(layer)


def render_frame(
    t: float,
    *,
    base: Image.Image,
    src: Image.Image,
    mask: Image.Image,
    duration: float,
) -> Image.Image:
    slide = min(int(t // SLIDE_SEC), len(TELOPS) - 1)
    zoom = 1 + (ZOOM_END - 1) * (t / duration)
    frame = base.copy()
    px = (WIDTH - PHOTO_SIZE) // 2
    frame.alpha_composite(_zoomed_photo(src, zoom, mask), (px, PHOTO_Y))
    _draw_telops(frame, slide, t - slide * SLIDE_SEC)
    return frame.convert("RGB")


def main() -> None:
    work = Path(__file__).parent / ".diary_work"
    work.mkdir(parents=True, exist_ok=True)

    src = ImageOps.fit(
        Image.open(PORTRAIT).convert("RGB"),
        (PHOTO_SIZE, PHOTO_SIZE),
        method=Image.Resampling.LANCZOS,
    )
    mask = _photo_mask()
    plan = VideoPlan(
        segments=[],
        telops=[],
        total_duration=0,
        watermark="山片 賢一",
        party_color="#555555",
        portrait_path=PORTRAIT,
        name_reading="ヤマガタケンイチ",
        age="59歳",
    )
    badge = Image.open(_render_name_badge(plan, work)).convert("RGBA")
    base = _base_page(badge)
    end_card = Image.open(
        render_end_card_frame(plan, work, background=_textured_background())
    ).convert("RGB")
    content_duration = float(SLIDE_SEC * len(TELOPS))
    total_duration = content_duration - END_CROSSFADE_SEC + END_CARD_SEC
    frame_count = int(round(total_duration * FPS))
    still_index = min(int(STILL_AT * FPS), frame_count - 1)
    xfade_start = content_duration - END_CROSSFADE_SEC

    bgm_path = pick_bgm_by_id("bgm_01")
    fade_out_audio = max(total_duration - 0.8, 0.0)
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "-",
    ]
    if bgm_path and bgm_path.exists():
        cmd.extend(
            [
                "-i",
                str(bgm_path),
                "-filter_complex",
                f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_duration},"
                f"volume={BGM_VOLUME},afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_audio:.3f}:d=0.8[aout]",
                "-map",
                "0:v",
                "-map",
                "[aout]",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
            ]
        )
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-t",
            str(total_duration),
            str(VIDEO_OUT),
        ]
    )

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None
    try:
        for i in range(frame_count):
            t = i / FPS
            if t < xfade_start:
                rgb = render_frame(
                    t, base=base, src=src, mask=mask, duration=content_duration
                )
            elif t < content_duration:
                content_rgb = render_frame(
                    t, base=base, src=src, mask=mask, duration=content_duration
                )
                alpha = _ease((t - xfade_start) / END_CROSSFADE_SEC)
                rgb = Image.blend(content_rgb, end_card, alpha)
            else:
                rgb = end_card
            if i == still_index:
                rgb.save(STILL_OUT, optimize=True)
            proc.stdin.write(rgb.tobytes())
    finally:
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        code = proc.wait()
    if code != 0:
        raise RuntimeError(stderr[-4000:])

    print(f"静止画: {STILL_OUT}")
    print(f"動画: {VIDEO_OUT}")


if __name__ == "__main__":
    main()
