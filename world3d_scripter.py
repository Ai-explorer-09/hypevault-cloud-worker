"""Surreal 3D 'What-If' World story scripter (12 beats, 55-62s, Roblox/Pixar 3D aesthetic)."""

from __future__ import annotations

import re
import sys
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from config import IST, YT_SKILL_DIR, get_genai_client, load_history, load_ready_queue

if str(YT_SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(YT_SKILL_DIR))
sys.path.insert(0, str(YT_SKILL_DIR / "yt-script"))
sys.path.insert(0, str(YT_SKILL_DIR / "yt-package"))

import hookscore  # type: ignore  # noqa: E402
import title as title_linter  # type: ignore  # noqa: E402

VALID_CAMERAS = {"zoom_in", "zoom_out", "pan_left", "pan_right", "shake_impact"}
VALID_TRANSITIONS = {"whip", "flash", "cut"}
VALID_SFX = {"none", "whoosh", "pop", "boing", "steam", "thud", "ding", "clack"}
VALID_WORLD_THEMES = {"turtle_town", "vehicle_town", "shark_town", "spiral_city", "giant_ant_city"}


class World3DBeatPlan(BaseModel):
    narration_chunk: str
    image_prompt: str
    camera_motion: str = "zoom_in"
    transition: str = "cut"
    sfx: str = "pop"


class World3DPlan(BaseModel):
    topic_slug: str
    world_theme: str = "vehicle_town"
    title_candidates: List[str]
    description: str
    tags: List[str]
    thumbnail_text: str
    beats: List[World3DBeatPlan]
    title: str = ""
    narration: str = ""
    source_topic: str = ""
    comment_question: str = ""
    lang: str = "en"
    hook_score: int = 0
    title_score: int = 0


VIRAL_WORLD3D_HASHTAGS = [
    "#Shorts", "#ViralShorts", "#3DAnimation", "#RobloxStyle", "#StoryTime",
    "#WhatIf", "#PlotTwist", "#FunnyShorts", "#Animation", "#CrazyStory",
    "#Trending", "#FYP", "#ForYou", "#Reels", "#InstagramReels",
    "#WaitForIt", "#MindBlown", "#Entertainment", "#Comedy", "#HypeVault",
    "#ShortStory", "#Imagination", "#FantasyWorld", "#3DWorld", "#Creative",
    "#YouTubeShorts", "#MustWatch", "#Unexpected", "#WatchTillEnd", "#Viral",
    "#Funny", "#Cartoon", "#CrazyFacts", "#DailyStory", "#SciFi",
    "#WorldBuilding", "#Epic", "#Genius", "#Wild", "#Unbelievable",
]


def _clean_choice(val: str, allowed: set[str], default: str) -> str:
    v = (val or "").strip().lower()
    return v if v in allowed else default


def _build_viral_hashtags(plan: World3DPlan) -> None:
    existing_tags = [re.sub(r"[^a-zA-Z0-9]", "", t) for t in plan.tags if t.strip()]
    story_tags = [f"#{t}" for t in existing_tags if t]
    seen: set[str] = set()
    final_tags: list[str] = []
    for tag in story_tags + VIRAL_WORLD3D_HASHTAGS:
        low = tag.lower()
        if low not in seen and len(tag) > 2:
            seen.add(low)
            final_tags.append(tag)
        if len(final_tags) >= 42:
            break

    base_desc = re.sub(r"#\S+", "", plan.description or "").strip()
    q_line = (plan.comment_question or "Would you survive 24 hours in this town? YES or NO?").strip()
    cta = "Follow on Instagram: @hypevaultclips.360 | Subscribe for crazy daily stories!"
    plan.description = f"{q_line}\n\n{base_desc}\n\n{cta}\n\n{' '.join(final_tags)}".strip()
    plan.tags = [t.lstrip("#") for t in final_tags[:30]]


def generate_world3d_story(
    custom_topic: Optional[str] = None,
    revision_feedback: Optional[str] = None,
    lang: str = "en",
) -> World3DPlan:
    """Generate a 12-beat surreal 3D 'What-If' world story matching the reference Instagram Reels."""
    lang = "hi" if (lang or "en").lower().startswith("hi") else "en"
    history = load_history(limit=200)
    ready = load_ready_queue()
    used_titles = [
        str(x.get("title", "")).strip()
        for x in (history + ready)
        if x.get("title")
    ][-50:]
    avoid_block = (
        "\nALREADY COVERED TOPICS (DO NOT REPEAT):\n- " + "\n- ".join(used_titles)
        if used_titles
        else ""
    )

    topic_directive = (
        f"TOPIC: Write an ultra-imaginative, funny 3D world story about '{custom_topic}'."
        if custom_topic
        else (
            "INVENT ONE WILD, SURREAL 3D 'WHAT-IF' TOWN OR WORLD! "
            "Examples of the exact vibe: a whole town built on the back of a giant swimming sea turtle; "
            "a city built inside a giant shark's open mouth; a town where every school, hospital, and house "
            "is on moving vehicles that can never stop; a giant ant chasing one town for 1,000 years; "
            "or a city where committing crimes makes you richer! Invent a brand-new, unforgettable one!"
        )
    )
    rev_block = f"\nREVISION FEEDBACK:\n{revision_feedback}\n" if revision_feedback else ""
    lang_rule = (
        "1. **NATURAL CONVERSATIONAL HINDI**: Write `narration_chunk` and `comment_question` in everyday spoken Hindi (Devanagari script), simple words and simple names (राजू, बॉब, सैम, मीरा). Keep `image_prompt`, `title_candidates`, `tags`, and JSON keys in English! Use `...` for dramatic pauses/secret whispers and `!` for exaggerated shock!\n"
        if lang == "hi"
        else "1. **SIMPLE WORDS & SIMPLE NAMES**: Use Grade-4/5 everyday English and simple names (Bob, Tom, Sam, Max, Mia). NEVER say 'true story' at the end. Use `...` for dramatic pauses/secret whispers and `!` for exaggerated shock!\n"
    )

    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    prompt = f"""You write viral 55-62 second 3D animated 'What-If World' Shorts (Roblox / stylized low-poly 3D Blender aesthetic).

Current date: {now_ist}
{topic_directive}
{avoid_block}
{rev_block}

STRICT RULES:
{lang_rule}2. **CRAZIEST HOOK IN FIRST 3 SECONDS (Beats 1-2)**: Beat 1 + Beat 2 MUST open with concrete numbers/stakes and instant visual shock (e.g. 'If this 500-bus town stops for 3 seconds, every house crashes!'). Never start with 'Did you know' or 'Imagine'.
3. **12 VISUAL BEATS (~4.5s EACH, ~130-145 WORDS TOTAL)**: Write **12 beats** of **10-13 spoken words each** so the spoken video stays 52-62 seconds.
4. **PHYSICAL VERB & ACTION FIDELITY IN `image_prompt`**: If `narration_chunk` contains ANY physical verb (jump, clip, tap, hand over, fall, pushup, grab, run, drive), the `image_prompt` MUST describe the 3D character visibly performing that exact action WITH contact! Never describe a character just standing next to an object!
5. **VIBRANT 3D VISUALS (`image_prompt`)**: Every `image_prompt` must describe a **bright, saturated, colorful 3D stylized low-poly Roblox/Pixar-style scene**, specifying camera angle (aerial wide shot, low-angle hero, street-level close-up, interior view), lighting, and rich crowded world details. Include **NO text/words/watermarks** in the image!
6. **COMEDY & FUN**: Include funny details, contradictions, overreactions (jaw dropping, eyes popping), or absurd background gags!
7. Output `world_theme` (one of: `turtle_town`, `vehicle_town`, `shark_town`, `spiral_city`, `giant_ant_city`), `comment_question` (max 12 words), 3 `title_candidates` (< 52 chars), `thumbnail_text` (`"PREFIX|SUBJECT|HOOK"`), `description`, and `tags`.

Return STRICT valid JSON only (no markdown fences):
{{
  "topic_slug": "moving-vehicle-town",
  "world_theme": "vehicle_town",
  "title_candidates": ["The Town That Can Never Stop Moving", "Why Every House Here Has Wheels", "Living In A 100 MPH City"],
  "description": "Two fun sentences about this wild world.",
  "comment_question": "Would you live in a school on wheels? YES or NO?",
  "tags": ["shorts", "3danimation", "whatif"],
  "thumbnail_text": "THIS|TOWN|NEVER STOPS",
  "beats": [
    {{
      "narration_chunk": "Every single house in this 10,000-person town drives at 60 miles per hour!",
      "image_prompt": "Bright saturated 3D stylized low-poly Roblox-style aerial wide shot of a colorful town built on giant double-decker buses and trucks racing across a sunny desert highway, tiny blocky houses on vehicle roofs, blue sky, crisp shadows, no text",
      "camera_motion": "zoom_in",
      "transition": "cut",
      "sfx": "whoosh"
    }}
  ]
}}"""

    import threading

    plan: World3DPlan | None = None
    last_err: Exception | None = None
    for model in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.5-flash"):
        box: dict = {}

        def _call(m: str = model) -> None:
            try:
                c = get_genai_client(timeout_ms=55_000)
                resp = c.models.generate_content(model=m, contents=prompt)
                box["text"] = getattr(resp, "text", "") or ""
            except Exception as e:
                box["err"] = e

        th = threading.Thread(target=_call, daemon=True)
        th.start()
        th.join(timeout=60.0)
        if th.is_alive():
            print(f"[World3D Scripter] {model} timed out (>60s), trying next model...", flush=True)
            last_err = TimeoutError(f"{model} timed out")
            continue
        if "err" in box:
            print(f"[World3D Scripter] {model} failed ({str(box['err'])[:80]}), trying next...", flush=True)
            last_err = box["err"]
            continue
        try:
            raw = (box.get("text") or "").strip()
            if not raw:
                continue
            if raw.startswith("```"):
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I | re.S).strip()
            m = re.search(r"\{.*\}", raw, flags=re.S)
            if m:
                raw = m.group(0)
            plan = World3DPlan.model_validate_json(raw)
            break
        except Exception as exc:
            last_err = exc
    if plan is None:
        raise RuntimeError(f"Failed to generate World3D story JSON from Gemini: {last_err}")

    cam_cycle = ["zoom_in", "pan_right", "zoom_out", "pan_left", "shake_impact"]
    for idx, beat in enumerate(plan.beats):
        beat.camera_motion = _clean_choice(beat.camera_motion, VALID_CAMERAS, cam_cycle[idx % len(cam_cycle)])
        beat.transition = _clean_choice(beat.transition, VALID_TRANSITIONS, "cut")
        beat.sfx = _clean_choice(beat.sfx, VALID_SFX, "pop")

    plan.topic_slug = re.sub(r"[^a-z0-9\-]", "", plan.topic_slug.lower().replace(" ", "-"))[:40] or "world3d-story"
    plan.world_theme = _clean_choice(getattr(plan, "world_theme", "vehicle_town"), VALID_WORLD_THEMES, "vehicle_town")
    plan.lang = lang
    plan.narration = " ".join(b.narration_chunk.strip() for b in plan.beats).strip()
    plan.source_topic = custom_topic or ""
    if lang == "hi":
        plan.tags = ["HindiShorts", "HindiStory", "Kahani"] + list(plan.tags)
    _build_viral_hashtags(plan)

    first_two = " ".join(b.narration_chunk.strip() for b in plan.beats[:2]).strip()
    _, verdict, _, _ = hookscore.score(first_two)
    plan.hook_score = int(verdict)
    if plan.hook_score < 50 and not revision_feedback:
        print(f"[World3D Scripter] Hook score {plan.hook_score} < 50; sharpening Beats 1-2...")
        return generate_world3d_story(
            custom_topic=custom_topic,
            revision_feedback=(
                f"Opening hook scored {plan.hook_score}/100. Make Beats 1-2 hit immediately with concrete "
                "numbers, cost, or danger (e.g. 'If this 500-bus town stops for 3 seconds, every house crashes!')."
            ),
            lang=lang,
        )

    clean_thumb = plan.thumbnail_text.replace("|", " ").strip()
    scored_titles = [title_linter.check(t, thumb=clean_thumb) for t in plan.title_candidates]
    scored_titles.sort(key=lambda x: -int(x.get("score", 0)))
    plan.title = scored_titles[0]["title"]
    plan.title_score = int(scored_titles[0].get("score", 0))
    return plan
