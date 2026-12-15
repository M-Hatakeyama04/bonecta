import tempfile
import unittest
from pathlib import Path

from bonecta.analyzer import parse_blog_post
from bonecta.composer import build_video_plan
from bonecta.models import MediaKind, PoliticianInfo
from bonecta.oped import ClipProbe, _video_norm_filter, build_xfade_filter_complex


class TestOpEdIntegration(unittest.TestCase):
    def _sample_post(self):
        pol = PoliticianInfo(name="イチニ太郎", name_reading="いちにたろう", age="54歳")
        return parse_blog_post(
            text="イチニ市民総合プラザは平日夜20時まで窓口が開いており、仕事帰りに各種証明書の発行や手続きが可能です。",
            politician=pol,
            media_specs=[],
            title="イチニ市おすすめ施設",
        )

    def test_custom_ed_omits_duplicate_standard_end_card(self):
        post = self._sample_post()
        with tempfile.TemporaryDirectory() as td:
            op = Path(td) / "op.mp4"
            ed = Path(td) / "ed.mp4"
            op.write_bytes(b"dummy")
            ed.write_bytes(b"dummy")

            plan = build_video_plan(post, op_video_path=op, ed_video_path=ed)
            self.assertEqual(plan.end_card_duration, 0.0)
            self.assertEqual(plan.total_duration, plan.content_duration)
            self.assertFalse(any(s.asset.kind == MediaKind.END_CARD for s in plan.segments))
            self.assertEqual(plan.segments[-1].fade_out, 0.0)

    def test_keep_end_card_retains_both_standard_and_custom_ed(self):
        post = self._sample_post()
        with tempfile.TemporaryDirectory() as td:
            ed = Path(td) / "ed.mp4"
            ed.write_bytes(b"dummy")

            plan = build_video_plan(post, ed_video_path=ed, keep_end_card=True)
            self.assertGreater(plan.end_card_duration, 0.0)
            self.assertTrue(any(s.asset.kind == MediaKind.END_CARD for s in plan.segments))
            self.assertEqual(plan.ed_video_path, ed)

    def test_deleted_ed_file_auto_fallbacks_to_standard_end_card(self):
        post = self._sample_post()
        missing_ed = Path("/tmp/non_existent_ed_video_12345.mp4")

        plan = build_video_plan(post, ed_video_path=missing_ed)
        self.assertIsNone(plan.ed_video_path)
        self.assertGreater(plan.end_card_duration, 0.0)
        self.assertTrue(any(s.asset.kind == MediaKind.END_CARD for s in plan.segments))

    def test_landscape_op_ed_uses_blur_pillarbox(self):
        portrait = ClipProbe(width=1080, height=1920, duration=8.0, has_audio=True)
        landscape = ClipProbe(width=1920, height=1080, duration=8.0, has_audio=True)

        self.assertFalse(portrait.is_landscape_or_wide)
        self.assertNotIn("boxblur", _video_norm_filter(portrait))

        self.assertTrue(landscape.is_landscape_or_wide)
        self.assertIn("boxblur", _video_norm_filter(landscape))

    def test_xfade_filter_complex_offsets(self):
        fc = build_xfade_filter_complex([8.0, 20.0, 7.0], fade_sec=0.30)
        self.assertIn("xfade=transition=fade:duration=0.300:offset=7.700", fc)
        self.assertIn("xfade=transition=fade:duration=0.300:offset=27.400", fc)
        self.assertIn("acrossfade=d=0.300:c1=tri:c2=tri", fc)

    def test_xfade_supports_fadewhite_and_smoothleft(self):
        fc_white = build_xfade_filter_complex([8.0, 15.0], fade_sec=0.30, transition="fadewhite")
        self.assertIn("xfade=transition=fadewhite:duration=0.300:offset=7.700", fc_white)

        fc_slide = build_xfade_filter_complex([8.0, 15.0], fade_sec=0.35, transition="smoothleft")
        self.assertIn("xfade=transition=smoothleft:duration=0.350:offset=7.650", fc_slide)


if __name__ == "__main__":
    unittest.main()
