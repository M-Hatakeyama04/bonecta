from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from bonecta.diary_layout import should_use_diary_layout
from bonecta.media_fetcher import MAX_IMAGE_DIM, _image_spec_from_file
from bonecta.models import MediaAsset, MediaKind, Orientation, SizeTier, TelopSlide, TimelineSegment, VideoPlan
from bonecta.renderer import FG_MAX_HEIGHT, _build_image_vf, _foreground_scale, _is_fullscreen_portrait, build_ffmpeg_command


class TestImageFittingAndExif(unittest.TestCase):
    def test_exif_orientation_transposed_and_classified_portrait(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "phone_photo.jpg"
            img = Image.new("RGB", (1200, 900), (200, 210, 220))
            exif = img.getexif()
            exif[274] = 6  # 90 deg CW display -> upright 900x1200
            img.save(p, format="JPEG", exif=exif)

            spec = _image_spec_from_file(p, {"id": "p1", "kind": "image", "url": ""})
            self.assertEqual(spec["width"], 900)
            self.assertEqual(spec["height"], 1200)
            self.assertEqual(spec["orientation"], "portrait")

            with Image.open(p) as reloaded:
                self.assertEqual(reloaded.size, (900, 1200))
                self.assertNotIn(274, reloaded.getexif())

    def test_transparent_png_flattened_to_white(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "illust.png"
            img = Image.new("RGBA", (800, 600), (0, 0, 0, 0))
            img.putpixel((400, 300), (200, 30, 30, 255))
            img.save(p, format="PNG")

            _image_spec_from_file(p, {"id": "png1", "kind": "image", "url": ""})
            with Image.open(p) as reloaded:
                self.assertEqual(reloaded.mode, "RGB")
                self.assertEqual(reloaded.getpixel((0, 0)), (255, 255, 255))
                self.assertEqual(reloaded.getpixel((400, 300)), (200, 30, 30))

    def test_huge_photo_downsampled_to_max_dim(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "huge.jpg"
            img = Image.new("RGB", (4320, 3240), (180, 190, 200))
            img.save(p, format="JPEG")

            spec = _image_spec_from_file(p, {"id": "h1", "kind": "image", "url": ""})
            self.assertEqual(spec["width"], MAX_IMAGE_DIM)
            self.assertEqual(spec["height"], 1620)
            self.assertEqual(spec["orientation"], "landscape")

    def test_fullscreen_portrait_only_for_9_16_to_2_3(self):
        tall_9_16 = MediaAsset(
            id="t", kind=MediaKind.IMAGE, orientation=Orientation.PORTRAIT,
            size_tier=SizeTier.NORMAL, width=1080, height=1920,
        )
        dslr_2_3 = MediaAsset(
            id="d", kind=MediaKind.IMAGE, orientation=Orientation.PORTRAIT,
            size_tier=SizeTier.NORMAL, width=1000, height=1500,
        )
        photo_3_4 = MediaAsset(
            id="p34", kind=MediaKind.IMAGE, orientation=Orientation.PORTRAIT,
            size_tier=SizeTier.NORMAL, width=1200, height=1600,
        )
        photo_4_5 = MediaAsset(
            id="p45", kind=MediaKind.IMAGE, orientation=Orientation.PORTRAIT,
            size_tier=SizeTier.NORMAL, width=1080, height=1350,
        )
        small_tall = MediaAsset(
            id="sm", kind=MediaKind.IMAGE, orientation=Orientation.PORTRAIT,
            size_tier=SizeTier.SMALL, width=320, height=640,
        )
        ultra_tall = MediaAsset(
            id="ut", kind=MediaKind.IMAGE, orientation=Orientation.PORTRAIT,
            size_tier=SizeTier.NORMAL, width=400, height=1800,
        )
        self.assertTrue(_is_fullscreen_portrait(tall_9_16))
        self.assertTrue(_is_fullscreen_portrait(dslr_2_3))
        self.assertFalse(_is_fullscreen_portrait(photo_3_4))
        self.assertFalse(_is_fullscreen_portrait(photo_4_5))
        self.assertFalse(_is_fullscreen_portrait(small_tall))
        self.assertFalse(_is_fullscreen_portrait(ultra_tall))

    def test_foreground_scale_caps_height_and_no_close_crop_on_blur_bg(self):
        photo_3_4 = MediaAsset(
            id="p34", kind=MediaKind.IMAGE, orientation=Orientation.PORTRAIT,
            size_tier=SizeTier.NORMAL, width=1200, height=1600,
        )
        fg = _foreground_scale(photo_3_4, "default")
        self.assertIn(f"h={FG_MAX_HEIGHT}", fg)
        self.assertIn("force_original_aspect_ratio=decrease", fg)

        vf_close = _build_image_vf(photo_3_4, 4.0, crop_preset="close")
        self.assertIn("boxblur=", vf_close)
        self.assertNotIn("crop=1080:1920,fps=", vf_close)
        self.assertNotIn("1232", vf_close)  # no 1.14x edge-chopping scale

    def test_no_image_portrait_thumbnail_preserves_original_close_layout(self):
        small_thumb = MediaAsset(
            id="portrait",
            kind=MediaKind.THUMBNAIL,
            orientation=Orientation.SQUARE,
            size_tier=SizeTier.SMALL,
            width=600,
            height=650,
        )
        vf_thumb = _build_image_vf(small_thumb, 20.0, crop_preset="close")
        self.assertIn("scale=1232:2188", vf_thumb)

        normal_portrait_thumb = MediaAsset(
            id="portrait",
            kind=MediaKind.THUMBNAIL,
            orientation=Orientation.PORTRAIT,
            size_tier=SizeTier.NORMAL,
            width=945,
            height=1092,
        )
        self.assertTrue(_is_fullscreen_portrait(normal_portrait_thumb))
        vf_full_thumb = _build_image_vf(normal_portrait_thumb, 20.0, crop_preset="close")
        self.assertNotIn("boxblur=", vf_full_thumb)
        self.assertIn("scale=1232:2188", vf_full_thumb)

    def test_diary_layout_activated_only_for_no_image_portrait_fallbacks(self):
        with tempfile.TemporaryDirectory() as tmp:
            portrait = Path(tmp) / "portrait.jpg"
            Image.new("RGB", (600, 650), (120, 140, 160)).save(portrait, format="JPEG")

            thumb_asset = MediaAsset(
                id="portrait", kind=MediaKind.THUMBNAIL, local_path=portrait,
                orientation=Orientation.SQUARE, size_tier=SizeTier.SMALL, width=600, height=650,
            )
            fb_asset = MediaAsset(
                id="fb_1", kind=MediaKind.EMBED_THUMBNAIL, local_path=portrait,
                embed_platform="facebook", orientation=Orientation.SQUARE, width=600, height=650,
            )
            yt_asset = MediaAsset(
                id="yt_1", kind=MediaKind.EMBED_THUMBNAIL, local_path=portrait,
                embed_platform="youtube", orientation=Orientation.LANDSCAPE, width=1280, height=720,
            )
            blog_img = MediaAsset(
                id="img_1", kind=MediaKind.IMAGE, local_path=portrait,
                orientation=Orientation.PORTRAIT, width=600, height=800,
            )
            telops = [TelopSlide(index=1, text="テストです。", start_sec=0.0, end_sec=4.0)]

            plan_thumb = VideoPlan(
                segments=[TimelineSegment(asset=thumb_asset, start_sec=0.0, end_sec=4.0)],
                telops=telops, total_duration=6.5, watermark="候補者", party_color="#555555", portrait_path=portrait,
            )
            self.assertTrue(should_use_diary_layout(plan_thumb))
            manifest = build_ffmpeg_command(plan_thumb, Path(tmp) / "out.mp4")
            self.assertEqual(manifest["steps"][0]["layout"], "diary_card")

            plan_fb = VideoPlan(
                segments=[TimelineSegment(asset=fb_asset, start_sec=0.0, end_sec=4.0)],
                telops=telops, total_duration=6.5, watermark="候補者", party_color="#555555", portrait_path=portrait,
            )
            self.assertTrue(should_use_diary_layout(plan_fb))

            plan_yt = VideoPlan(
                segments=[TimelineSegment(asset=yt_asset, start_sec=0.0, end_sec=4.0)],
                telops=telops, total_duration=6.5, watermark="候補者", party_color="#555555", portrait_path=portrait,
            )
            self.assertFalse(should_use_diary_layout(plan_yt))

            plan_img = VideoPlan(
                segments=[TimelineSegment(asset=blog_img, start_sec=0.0, end_sec=4.0)],
                telops=telops, total_duration=6.5, watermark="候補者", party_color="#555555", portrait_path=portrait,
            )
            self.assertFalse(should_use_diary_layout(plan_img))
