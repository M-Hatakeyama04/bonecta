#!/usr/bin/env python3
"""販促チラシ（A4縦・300dpi相当）を test フォルダに出力する。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
FONT = REPO / "fonts" / "NotoSansJP-VF.ttf"

W, H = 2480, 3508  # A4 @ ~300dpi
GREEN = (112, 192, 64)
GREEN_DARK = (72, 140, 40)
TEXT = (34, 34, 34)
SUB = (90, 90, 90)
BG = (252, 252, 248)
CARD = (255, 255, 255)


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size=size)


def _rounded_rect(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    radius: int,
    fill: tuple[int, ...],
    outline: tuple[int, ...] | None = None,
    width: int = 2,
) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def _draw_phone_mock(
    base: Image.Image,
    xy: tuple[int, int],
    photo: Image.Image,
    caption: str,
) -> None:
    pw, ph = 520, 980
    x, y = xy
    layer = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    _rounded_rect(d, (0, 0, pw - 1, ph - 1), 48, (30, 30, 30))
    screen = (24, 24, 24, 255)
    _rounded_rect(d, (20, 20, pw - 21, ph - 21), 36, screen)

    inner_w, inner_h = pw - 80, ph - 160
    screen_img = Image.new("RGB", (inner_w, inner_h), (236, 236, 224))
    sd = ImageDraw.Draw(screen_img)
    # 9:16 風の写真エリア
    photo_fit = ImageOps.fit(photo, (inner_w, int(inner_h * 0.72)), method=Image.Resampling.LANCZOS)
    screen_img.paste(photo_fit, (0, 0))
    # テロップ帯
    _rounded_rect(
        sd,
        (24, inner_h - 200, inner_w - 24, inner_h - 48),
        16,
        (255, 255, 255, 230),
    )
    sd.text((48, inner_h - 175), "地元の秋祭りに", fill=TEXT, font=_font(36))
    sd.text((48, inner_h - 120), "参加しました", fill=TEXT, font=_font(36))
    badge_y = inner_h - 320
    sd.rounded_rectangle((24, badge_y, 280, badge_y + 56), radius=28, fill=GREEN)
    sd.text((48, badge_y + 10), "活動記録", fill=(255, 255, 255), font=_font(28))

    screen_img = screen_img.convert("RGBA")
    layer.paste(screen_img, (40, 80), screen_img)
    base.paste(layer, (x, y), layer)

    cd = ImageDraw.Draw(base)
    tw = cd.textbbox((0, 0), caption, font=_font(32))[2]
    cd.text((x + (pw - tw) // 2, y + ph + 24), caption, fill=SUB, font=_font(32))


def _draw_article_card(base: Image.Image, xy: tuple[int, int], photo: Image.Image) -> None:
    cw, ch = 520, 620
    x, y = xy
    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    _rounded_rect(d, (0, 0, cw - 1, ch - 1), 24, CARD, outline=(220, 220, 215), width=2)
    d.text((32, 28), "活動記録（ブログ）", fill=SUB, font=_font(28))
    d.text((32, 72), "【地域活動】秋祭り", fill=TEXT, font=_font(34))
    thumb = ImageOps.fit(photo, (cw - 64, 280), method=Image.Resampling.LANCZOS)
    card.paste(thumb, (32, 130))
    body = "今日は地元の秋祭りに\n来ました！"
    d.multiline_text((32, 430), body, fill=TEXT, font=_font(30), spacing=8)
    base.paste(card, (x, y), card)


def main() -> None:
    profile = ROOT / "プロフィール.jpg"
    if not profile.exists():
        raise SystemExit(f"プロフィール画像がありません: {profile}")

    photo = Image.open(profile).convert("RGB")

    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # ヘッダー帯
    draw.rectangle((0, 0, W, 320), fill=GREEN)
    draw.text((120, 72), "新機能", fill=(255, 255, 255), font=_font(44))
    draw.text((120, 140), "活動記録からショート動画を自動作成", fill=(255, 255, 255), font=_font(72))
    draw.text((120, 240), "記事を書くだけ。縦型動画とYouTube用文案が用意されます。", fill=(240, 255, 230), font=_font(36))

    # Before / After
    draw.text((120, 380), "Before → After", fill=GREEN_DARK, font=_font(40))
    _draw_article_card(img, (120, 460), photo)
    draw.text((680, 720), "→", fill=GREEN, font=_font(120))
    _draw_phone_mock(img, (820, 460), photo, "縦型ショート動画（約23秒）")

    # 3 steps
    draw.text((120, 1520), "使い方（3ステップ）", fill=GREEN_DARK, font=_font(44))
    steps = [
        ("1", "いつもどおり活動記録を投稿", "写真付きの記事がおすすめ"),
        ("2", "公開と同時に自動で動画を生成", "追加の編集ソフトは不要"),
        ("3", "管理画面からダウンロード", "YouTube用タイトル・説明をコピー"),
    ]
    sy = 1600
    for num, title, sub in steps:
        _rounded_rect(draw, (120, sy, W - 120, sy + 140), 20, CARD, outline=(230, 230, 225))
        draw.rounded_rectangle((150, sy + 30, 230, sy + 110), radius=40, fill=GREEN)
        draw.text((172, sy + 48), num, fill=(255, 255, 255), font=_font(48))
        draw.text((260, sy + 36), title, fill=TEXT, font=_font(40))
        draw.text((260, sy + 88), sub, fill=SUB, font=_font(30))
        sy += 168

    # 向き不向き
    draw.text((120, 2180), "こんな記事向き", fill=GREEN_DARK, font=_font(44))
    tips = [
        "◎ イベント・視察・地域活動 ＋ 写真が複数枚",
        "○ 短い一言 ＋ 写真（テロップ中心のショート）",
        "△ リンク・埋め込み中心（表示は記事内容に応じて変わります）",
        "× テスト投稿・写真も文章もほぼない → 動画を作らない場合があります",
    ]
    ty = 2260
    for line in tips:
        draw.text((140, ty), line, fill=TEXT, font=_font(32))
        ty += 56

    draw.text((120, 3320), "選挙ドットコム（go2senkyo）｜2026年10月〜順次", fill=SUB, font=_font(28))

    out = ROOT / "promo_flyer_a4.png"
    img.save(out, optimize=True)
    print(f"出力: {out}")


if __name__ == "__main__":
    main()
