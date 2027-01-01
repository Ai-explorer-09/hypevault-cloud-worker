"""Multimodal viral-potential reviewer that inspects rendered keyframes/video + hook/title scores."""

from __future__ import annotations

import base64
from pathlib import Path
import subprocess
import sys
from typing import List

from pydantic import BaseModel, Field

from config import YT_SKILL_DIR, create_structured_interaction, get_ffmpeg_exe
from trend_scripter import ShortScript

sys.path.insert(0, str(YT_SKILL_DIR / "yt-package"))
import title as title_linter  # noqa: E402


class ViralReview(BaseModel):
    virality_score: int = Field(ge=0, le=100, description="Overall viral score 0-100.")
    hook_score: int = Field(ge=1, le=10, description="First 3-second hook strength 1-10.")
    visual_quality_score: int = Field(ge=1, le=10, description="Visual clarity and contrast 1-10.")
    audio_pacing_score: int = Field(ge=1, le=10, description="Narration, captions, and pacing 1-10.")
    approved: bool = Field(
        description="True only if virality_score >= 90 and there are zero loop, clipping, or audio/caption defects."
    )
    critique: str = Field(description="Concise assessment of strengths and weaknesses.")
    improved_title: str = Field(
        description="Even stronger YouTube Shorts title under 58 chars."
    )
    improved_description: str = Field(
        description="Polished YouTube Shorts description including #Shorts and 10-14 relevant hashtags."
    )
    improved_tags: List[str] = Field(
        min_length=15,
        max_length=30,
        description="15-30 refined YouTube search tags without #.",
    )
    revision_notes: str = Field(
        description="Actionable instructions for regenerating if approved is False; empty if approved."
    )


def _extract_review_frames(video_path: Path, out_dir: Path, count: int = 8) -> list[Path]:
    """Extract evenly spaced JPEG frames across the full MP4 for loop, mute, and quality audit."""
    import re as _re

    ffmpeg_exe = get_ffmpeg_exe()
    probe = subprocess.run([ffmpeg_exe, "-i", str(video_path)], capture_output=True, text=True)
    m = _re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", probe.stderr or "")
    dur = (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else 58.0
    timestamps = [round(max(0.5, (dur - 0.8) * (i + 0.5) / count), 2) for i in range(count)]

    frames: list[Path] = []
    for idx, ts in enumerate(timestamps, start=1):
        frame_path = out_dir / f"review_frame_{idx}.jpg"
        proc = subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-ss",
                str(ts),
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "4",
                str(frame_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0 and frame_path.exists():
            frames.append(frame_path)
    return frames


def review_short_video(
    video_path: Path,
    plan: object,
    min_score: int = 85,
) -> ViralReview:
    """Inspect rendered frames across the full MP4 + metadata with strict 80+ virality enforcement."""
    if not video_path.exists() or video_path.stat().st_size < 50_000:
        raise RuntimeError(f"Rendered video missing or corrupt: {video_path}")

    frames = _extract_review_frames(video_path, video_path.parent, count=8)
    if not frames:
        raise RuntimeError(f"Could not extract inspection frames from {video_path}")

    input_parts: list[dict] = []
    for fpath in frames:
        input_parts.append(
            {
                "type": "image",
                "mime_type": "image/jpeg",
                "data": base64.b64encode(fpath.read_bytes()).decode("utf-8"),
            }
        )

    hook_formula = getattr(plan, "hook_formula", "In-Medias-Res Story")
    trend_source = getattr(plan, "trend_source", getattr(plan, "source_topic", "Ricks Story Engine"))
    review_prompt = f"""You are a strict YouTube Shorts & Instagram Reels growth director auditing a finished 9:16 video for **HypeVault** (@hypevaultclips.360) BEFORE publishing.

You are looking at {len(frames)} sequential frames extracted across the ENTIRE finished MP4.

Metadata & deterministic scores:
- Title: {plan.title} (title linter score: {plan.title_score}/100)
- Hook formula: {hook_formula} (hookscore: {plan.hook_score}/100)
- Description: {plan.description}
- Source: {trend_source}
- Full narration: {plan.narration}

Grade HARSHLY against these viral story & quality rules (if quality is below reference standard, REJECT):
1. **Physical Verb-Action Contact (CRITICAL FAIL IF VIOLATED):** If the narration uses any physical verb (jump, clip, tap, hand over, fall, pushup, grab, shake hands), the character MUST visibly perform that exact action with contact. A character merely standing or pointing near an object = AUTOMATIC FAIL (score <= 65, approved = false).
2. **First 3-Second Hook & Retention:** Frame 1 + opening line must immediately hook with the craziest/funniest moment and clear visual energy so viewers stay to the end.
3. **Aesthetic Fullness & Comedy:** Scenes must look rich, colorful, and populated (background details, props, expressive faces/reactions) — NEVER dull or empty.
4. **Visual Progression & Mute Test:** Can you follow the story changing location/action across these {len(frames)} frames WITHOUT sound? No looping or caption overlap.

Set `approved = true` ONLY if `virality_score >= {min_score}` AND every quality rule passes cleanly.
Refine `improved_title` (< 58 chars), keep existing hashtags in `improved_description` (do NOT strip `#` tags), and provide 15-30 `improved_tags`.
"""
    input_parts.append({"type": "text", "text": review_prompt})

    output_text = create_structured_interaction(
        input_parts,
        ViralReview.model_json_schema(),
        timeout_ms=45_000,
    )
    review = ViralReview.model_validate_json(output_text)
    orig_score = title_linter.check(plan.title)["score"]
    new_score = title_linter.check(review.improved_title)["score"]
    if orig_score > new_score:
        review.improved_title = plan.title
    review.approved = bool(review.approved and review.virality_score >= min_score)
    return review
