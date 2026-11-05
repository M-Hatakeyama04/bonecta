#!/usr/bin/env python3
"""ショート動画1コマ相当の静止画（1080x1920）を出力する。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image

from bonecta.analyzer import parse_blog_post
from bonecta.composer import build_video_plan
from bonecta.models import PoliticianInfo
from bonecta.overlays import render_overlays
from bonecta.renderer import _build_image_vf


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)}\n{result.stderr[-4000:]}")


def main() -> None:
    post_json = Path(__file__).parent / "ichini_facilities_post.json"
    media_dir = ROOT / "data" / "media" / "ichini_promo"
    portrait = Path(__file__).parent / "プロフィール.jpg"
    work = Path(__file__).parent / ".still_work"
    work.mkdir(parents=True, exist_ok=True)
    out = Path(__file__).parent / "ichini_short_still.png"

    raw = json.loads(post_json.read_text(encoding="utf-8"))
    politician = PoliticianInfo(**raw["politician"])
    post = parse_blog_post(
        text=raw["text"],
        politician=politician,
        media_specs=raw["media"],
        local_media_dir=media_dir,
        title=raw.get("title", ""),
        description=raw.get("description", ""),
        published_at=raw.get("published_at", ""),
        telops_override=raw.get("telops"),
    )
    post.portrait_path = portrait

    plan = build_video_plan(post)
    if plan.skip_render:
        raise SystemExit(plan.skip_reason)

    seg = next(s for s in plan.segments if s.asset.local_path)
    vf = _build_image_vf(
        seg.asset,
        4.0,
        seg.transition_zoom,
        seg.blur_bg_motion,
        seg.crop_preset,
    )
    base_path = work / "base.png"
    _run(
        [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            str(seg.asset.local_path),
            "-vf",
            vf,
            "-frames:v",
            "1",
            str(base_path),
        ]
    )

    wm_path, telop_paths = render_overlays(plan, work)
    base = Image.open(base_path).convert("RGBA")
    base = Image.alpha_composite(base, Image.open(wm_path).convert("RGBA"))
    if telop_paths:
        # 背景は1施設目 → 2本目テロップ（プラザ）を載せる
        idx = 1 if len(telop_paths) > 1 else 0
        base = Image.alpha_composite(base, Image.open(telop_paths[idx][0]).convert("RGBA"))
    base.convert("RGB").save(out, optimize=True)
    print(f"出力: {out}")
    print(f"名前: {plan.watermark} / {plan.age} / 顔: {portrait.name}")


if __name__ == "__main__":
    main()
