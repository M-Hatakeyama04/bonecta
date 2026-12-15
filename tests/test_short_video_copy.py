from __future__ import annotations

import unittest

from bonecta.models import BlogPost, MediaAsset, MediaKind, PoliticianInfo, SourceStatus
from bonecta.post_context import PostContext, assess_skip, build_metadata_telops, prepare_body_plain
from bonecta.short_video_copy import generate_short_video_copy


class TestPostContext(unittest.TestCase):
    def test_prepare_body_strips_footer(self):
        raw = "祭りに参加しました。【プロフィール】https://go2senkyo.com/seijika/1"
        self.assertEqual(prepare_body_plain(raw), "祭りに参加しました。")

    def test_metadata_telops_one_liner_with_images(self):
        ctx = PostContext(
            body_plain="地元の秋祭りに来ています",
            title="【地域活動】秋祭りに参加",
            description="",
            published_at="2026-08-15",
            politician_name="山田太郎",
            politician_party="自由民主党",
            image_count=3,
            has_usable_video=False,
        )
        telops = build_metadata_telops(ctx)
        self.assertIsNotNone(telops)
        assert telops is not None
        self.assertEqual(len(telops), 5)
        joined = "".join(telops)
        self.assertNotIn("第1区", joined)
        self.assertNotIn("熱気", joined)
        self.assertIn("山田太郎", telops[-1])

    def test_skip_no_image_no_text(self):
        ctx = PostContext(
            body_plain="テスト",
            title="",
            description="",
            published_at="",
            politician_name="山田太郎",
            politician_party="",
            image_count=0,
            has_usable_video=False,
        )
        skip, reason = assess_skip(ctx)
        self.assertTrue(skip)
        self.assertTrue(reason)

    def test_generate_copy_short_metadata(self):
        ctx = PostContext(
            body_plain="今日は〇〇祭りに来ました",
            title="秋祭り参加",
            description="",
            published_at="2026-08-15",
            politician_name="山田太郎",
            politician_party="",
            image_count=2,
            has_usable_video=False,
        )
        copy = generate_short_video_copy(ctx, use_llm=False)
        self.assertTrue(copy.quality_ok)
        self.assertEqual(len(copy.telops), 5)
        self.assertEqual(copy.source, "metadata")

    def test_short_post_with_double_exclamation_and_truncated_title_not_skipped(self):
        ctx = PostContext(
            body_plain="平賀さん ありがとうございます！ 私なりの想いを動画にまとめていますので、 お手すきの際に見ていただけると嬉しいです！！",
            title="平賀さんありがとうございます！私なりの想いを動画にまとめていますので、お手すきの際に見ていただ...",
            description="",
            published_at="",
            politician_name="鹿田 拓也",
            politician_party="",
            image_count=1,
            has_usable_video=False,
        )
        copy = generate_short_video_copy(ctx, use_llm=False)
        self.assertTrue(copy.quality_ok)
        self.assertEqual(len(copy.telops), 5)
        self.assertEqual(copy.telops[-1], "鹿田 拓也 活動記録")
        self.assertFalse(any(t.endswith("...") for t in copy.telops))
        self.assertFalse(any(t in ("！", "!") for t in copy.telops))

    def test_long_post_rule_telops_no_duplicates_no_truncation_name_last(self):
        ctx = PostContext(
            body_plain=(
                "【今夜22:00〜 プレミア公開！】 今回は、藤田文武さんのYouTubeチャンネルに出演させていただきました！ "
                "かつて共同代表、政調会長として共に活動してきた藤田さんと、今の立場から見える政治のあり方や、"
                "連立政権のリアルなど、さまざまなテーマについて率直にお話ししました。 "
                "後編（11/21公開予定）もあわせて、ぜひチャンネル登録で応援いただけると嬉しいです！"
            ),
            title="【今夜22:00〜プレミア公開！】今回は、藤田文武さんのYouTubeチャンネルに出演させてい...",
            description="",
            published_at="",
            politician_name="斎藤 アレックス",
            politician_party="",
            image_count=1,
            has_usable_video=False,
        )
        copy = generate_short_video_copy(ctx, use_llm=False)
        self.assertTrue(copy.quality_ok)
        self.assertEqual(len(copy.telops), 5)
        self.assertEqual(copy.telops[0], "【今夜22:00〜プレミア公開！】")
        self.assertEqual(copy.telops[-1], "斎藤 アレックス 活動記録")
        self.assertNotIn("プレミア公開", copy.telops[1])
        for t in copy.telops:
            self.assertLessEqual(len(t), 20)
            self.assertFalse(t.endswith("..."))
            self.assertFalse(t.endswith("、"))

    def test_quote_aware_sentence_split_no_dangling_particle(self):
        from bonecta.telop import rule_based_telop_lines

        ctx = PostContext(
            body_plain=(
                "「このまちをもっと元気に！」を掲げて まちまちを全力疾走してきました！ "
                "この選挙戦を通して、素敵な鳥取市民の皆様と出会い、 議員生活２期目、４年間を走り切る準備ができました。 "
                "明日の投票日には「岡田みのり」「岡田みのり」と何卒よろしくお願いします。 "
                "岡田姓の候補が二人います。岡田みのりとフルネームでお願いいたします！"
            ),
            title="「このまちをもっと元気に」の素敵な仲間たち！",
            description="",
            published_at="",
            politician_name="岡田 みのり",
            politician_party="",
            image_count=1,
            has_usable_video=False,
        )
        lines = rule_based_telop_lines(ctx.body_plain, ctx=ctx)
        self.assertEqual(len(lines), 5)
        self.assertFalse(any(line.startswith(("を", "が", "に", "」")) for line in lines))
        self.assertEqual(lines[-1], "岡田 みのり 活動記録")


class TestComposerIntegration(unittest.TestCase):
    def _image_post(self, **kwargs) -> BlogPost:
        politician = PoliticianInfo(name="山田太郎", district="東京第1区")
        media = MediaAsset(
            id="img1",
            kind=MediaKind.IMAGE,
            local_path=None,
            source_status=SourceStatus.AVAILABLE,
        )
        defaults = dict(
            text="",
            politician=politician,
            media=[media],
            title="",
            published_at="",
        )
        defaults.update(kwargs)
        return BlogPost(**defaults)

    def test_skip_render_plan(self):
        from bonecta.composer import build_video_plan
        from pathlib import Path

        post = self._image_post(text="テスト", title="")
        # is_usable requires local_path — emulate no usable images
        post.media = []
        plan = build_video_plan(post)
        self.assertTrue(plan.skip_render)


if __name__ == "__main__":
    unittest.main()
