"""60s @ricksclips3000-style rapid-cut 3D story scripter (20 shots, ~2.8s/cut, in-medias-res hook)."""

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

VALID_BACKDROPS = {
    "city_street", "car_interior", "city_newspaper", "canyon_rail",
    "aviation_sky", "space_station", "palace_throne", "workshop_lab",
    "ocean_storm", "desert_ruins", "mountain_pass", "xray_cutaway",
}
VALID_OUTFITS = {
    "engineer", "boss", "emperor", "scientist", "pilot",
    "soldier", "merchant", "rival", "officer", "astronaut", "driver",
}
VALID_MOODS = {
    "determined", "smug", "angry_purple", "shocked", "laughing",
    "panicked", "jaw_drop", "dollar_eyes", "deadpan",
}
VALID_ACTIONS = {
    "stand", "walk", "run", "argue", "work", "shake", "celebrate", "drive", "sit",
    "jump", "fall", "hand_over", "tap", "clip", "pushup", "grab", "shake_hands",
}
VALID_BACKGROUND_GAGS = {"none", "pigeon", "passerby", "banana_slip", "ufo", "sign_kid"}
VALID_PROPS = {
    "none", "blueprint", "wrench", "coin", "newspaper", "lantern",
    "goblet", "crown", "magnifying_glass", "scroll", "thermometer",
    "compass", "coffee", "phone", "microphone",
}
VALID_CAMERAS = {"zoom_in", "zoom_out", "pan_left", "pan_right", "shake_impact"}
VALID_SHOT_ANGLES = {
    "establishing_wide", "tracking_follow", "interior_pov",
    "macro_closeup", "confrontation_mid", "hero_low", "disaster_shake",
}
VALID_TRANSITIONS = {"whip", "flash", "slide", "cut"}
VALID_SFX = {"none", "whoosh", "pop", "boing", "steam", "thud", "ding", "clack"}
VALID_SCENE_OBJECTS = {
    "none", "leaning_tower", "rail_bridge", "giant_jar",
    "airplane_window", "roman_pier", "factory_engine", "ship_hull",
    "steering_spike", "crash_counter", "space_toilet", "control_console",
}
VALID_METAPHORS = {"none", "cracks", "rail_buckle", "pressure_arrows"}
VALID_HAIR = {"swoop", "spiky", "bob", "bald", "mustache"}


class RicksChar(BaseModel):
    role: str = "hero"
    outfit: str = "engineer"
    mood: str = "determined"
    action: str = "stand"
    prop: str = "none"
    x_percent: int = 50
    flip: bool = False
    hair_style: str = "swoop"
    sweat: bool = False


class RicksStoryBeat(BaseModel):
    narration_chunk: str
    backdrop: str = "city_street"
    scene_object: str = "none"
    shot_angle: str = "confrontation_mid"
    camera_motion: str = "zoom_in"
    transition: str = "cut"
    sfx: str = "pop"
    visual_metaphor: str = "none"
    headline_chip: str = ""
    background_gag: str = "none"
    custom_svg: str = ""
    newspaper_title: str = ""
    sign_text: str = ""
    crowd_count: int = 0
    characters: List[RicksChar] = Field(default_factory=list)


class RicksStoryPlan(BaseModel):
    topic_slug: str
    title_candidates: List[str]
    description: str
    tags: List[str]
    thumbnail_text: str
    beats: List[RicksStoryBeat]
    title: str = ""
    narration: str = ""
    source_topic: str = ""
    comment_question: str = ""
    lang: str = "en"
    hook_score: int = 0
    title_score: int = 0


VIRAL_STORY_HASHTAGS = [
    "#Shorts", "#ViralShorts", "#Trending", "#FunnyShorts", "#StoryTime",
    "#PlotTwist", "#Animation", "#Cartoon", "#Comedy", "#WaitForIt",
    "#MindBlown", "#DidYouKnow", "#CrazyStory", "#Entertainment", "#Funny",
    "#Viral", "#FYP", "#ForYou", "#Reels", "#InstagramReels",
    "#HypeVault", "#ShortStory", "#3DAnimation", "#Explained", "#Curiosity",
    "#Hilarious", "#YouTubeShorts", "#MustWatch", "#Laugh", "#Unexpected",
    "#CrazyFacts", "#FunFacts", "#GeniusIdea", "#WhatHappened", "#Mystery",
    "#Relatable", "#DailyStory", "#WatchTillEnd", "#EpicFail", "#Genius",
]


def _pick_next_pool_topic(used_items: list[dict]) -> str:
    """Pick the next unused topic from topics_pool.json."""
    from config import PROJECT_DIR
    import json

    pool_path = PROJECT_DIR / "topics_pool.json"
    if not pool_path.exists():
        return ""
    try:
        pool = json.loads(pool_path.read_text(encoding="utf-8"))
    except Exception:
        return ""

    used_titles = {str(x.get("title", "")).strip().lower() for x in used_items}
    used_sources = {str(x.get("source_topic", "")).strip().lower() for x in used_items}
    for entry in pool:
        t = str(entry.get("title", "")).strip()
        if not t or "#movie" in t.lower() or "oh nah" in t.lower():
            continue
        if t.lower() in used_titles or t.lower() in used_sources:
            continue
        return t
    return ""


def _build_viral_hashtags(plan: RicksStoryPlan) -> None:
    """Attach 38-45 targeted + high-reach viral hashtags and tags."""
    existing_tags = [re.sub(r"[^a-zA-Z0-9]", "", t) for t in plan.tags if t.strip()]
    story_tags = [f"#{t}" for t in existing_tags if t]
    seen: set[str] = set()
    final_tags: list[str] = []
    for tag in story_tags + VIRAL_STORY_HASHTAGS:
        low = tag.lower()
        if low not in seen and len(tag) > 2:
            seen.add(low)
            final_tags.append(tag)
        if len(final_tags) >= 42:
            break

    base_desc = re.sub(r"#\S+", "", plan.description or "").strip()
    q_line = (plan.comment_question or "Which part shocked you most? Drop your take below!").strip()
    cta = "Follow on Instagram: @hypevaultclips.360 | Subscribe for crazy daily stories!"
    plan.description = f"{q_line}\n\n{base_desc}\n\n{cta}\n\n{' '.join(final_tags)}".strip()
    plan.tags = [t.lstrip("#") for t in final_tags[:30]]


def _clean_choice(val: str, allowed: set[str], default: str) -> str:
    v = (val or "").strip().lower()
    return v if v in allowed else default


def _sanitize_custom_svg(raw_svg: str) -> str:
    """Validate and sanitize LLM-generated SVG geometry so Remotion renders safely."""
    import xml.etree.ElementTree as ET

    svg = (raw_svg or "").strip()
    if not svg:
        return ""
    if re.search(r"<\s*(script|foreignObject|iframe|embed|object)\b|on\w+\s*=|javascript:", svg, flags=re.I):
        return ""
    try:
        ET.fromstring(f"<svg xmlns='http://www.w3.org/2000/svg'>{svg}</svg>")
    except ET.ParseError:
        return ""
    return svg[:6000]


def generate_ricks_story(
    custom_topic: Optional[str] = None,
    revision_feedback: Optional[str] = None,
    lang: str = "en",
) -> RicksStoryPlan:
    """Generate a rapid-cut 20-beat @ricksclips3000 style 60s 3D animated story."""
    history = load_history(limit=200)
    ready = load_ready_queue()
    used_items = history + ready
    used_titles = [
        str(x.get("title", "")).strip()
        for x in used_items
        if x.get("title")
    ][-50:]
    avoid_block = (
        "\nALREADY COVERED TOPICS (DO NOT REPEAT ANY OF THESE):\n- "
        + "\n- ".join(used_titles)
        if used_titles
        else ""
    )

    chosen_topic = custom_topic or ""

    topic_directive = (
        f"TOPIC TO ADAPT INTO OUR OWN ORIGINAL FUN STORY: Write a 100% original, super-entertaining script inspired by '{chosen_topic}'. "
        "Keep it hilarious, fast-paced, and full of energy using simple everyday words and simple names (like Bob, Tom, Sam, Max, Mia)."
        if chosen_topic
        else (
            "INVENT ONE WILD, IMAGINATIVE, LOGIC-BREAKING OR HILARIOUS STORY CONCEPT! "
            "Do NOT limit yourself to real history — pure imagination is encouraged as long as the viewer is hooked and entertained! "
            "Think wild 'what-if' worlds like: a town where every school, hospital, and house is on moving wheels; "
            "a giant ant chasing one family for 1,000 years; a city where committing crimes makes you richer; "
            "or an absurd everyday rule turned into total chaos."
        )
    )

    rev_block = (
        f"\nCRITICAL REVISION FEEDBACK TO PASS 90+ VIRALITY REVIEW:\n{revision_feedback}\n"
        if revision_feedback
        else ""
    )
    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    lang = "hi" if (lang or "en").lower().startswith("hi") else "en"
    lang_rule = (
        "1. **NATURAL CONVERSATIONAL HINDI (CRITICAL)**: Write `narration_chunk` and `comment_question` in everyday spoken Hindi (Devanagari script, e.g., 'बॉस के तो होश ही उड़ गए!'), simple words and simple names (राजू, बबलू, सैम, बॉब). Keep `headline_chip` (2–4 uppercase English/Hinglish words), `title_candidates` (punchy English/Hinglish), `sign_text`, and JSON keys in English! Use `...` for dramatic pauses/secret whispers and `!` for exaggerated shock!\n"
        if lang == "hi"
        else "1. **SIMPLE WORDS & SIMPLE NAMES (CRITICAL)**: Use Grade-4/5 everyday English! Use simple names only (Bob, Tom, Sam, Max, Mia, Leo) — NEVER complex or hard-to-pronounce names! NEVER say \"true story\" at the end — just tell an awesome, entertaining story (logical or illogical!). Use `...` for dramatic pauses/secret whispers and `!` for exaggerated shock!\n"
    )
    prompt = f"""You write ultra-engaging, funny, viral 58–62 second 2D/3D animated Shorts that keep viewers hooked until the very last second.

Current date: {now_ist}
{topic_directive}
{avoid_block}
{rev_block}

STRICT VIRAL STORY & VISUAL RULES:
{lang_rule}
2. **CRAZIEST HOOK IN FIRST 3 SECONDS (Beats 1–2)**: Drop IMMEDIATELY into a concrete shock + stakes (include a specific number, cost, or risk like `"Bob sold a $5M tower in 10 seconds"` — NEVER vague setup or filler!). Pair it with a bold `headline_chip` (2–4 uppercase words like `"HE SOLD IT?!"`, `"WAIT WHAT?!"`). Never start with "Did you know" or "Imagine".
3. **PHYSICAL VERB FIDELITY (ZERO TOLERANCE)**: If `narration_chunk` contains ANY physical verb (`jump`, `clip`, `tap`, `hand over`, `fall`, `pushup`, `grab`, `shake hands`, `run`, `drive`, `work`, `celebrate`, `argue`), at least one character MUST have that exact matching `action` AND appropriate `prop`! A character just standing (`stand`) or pointing near an object during a physical verb is a FAIL!
4. **COMEDY & FUN (Use naturally when it fits)**:
   - *Contradiction*: e.g. narration says "he was badly injured" while he's doing `pushup` or `celebrate`!
   - *Overreaction*: `mood: "jaw_drop"` (eyes pop out, jaw drops) or `dollar_eyes`!
   - *Delayed reaction*: one beat of `deadpan` silence, THEN `panicked`!
   - *Background gag*: set `background_gag` (`pigeon`, `passerby`, `banana_slip`, `ufo`, `sign_kid`) on 4–6 beats so the world feels alive and hilarious!
   - *Running gag*: set up a joke early, repeat it twice, pay it off in the last beat!
5. **20 FAST BEATS (~2.8 SECONDS PER CUT)**: Write **20 beats** of **5–7 spoken words each** (~125–145 words TOTAL, under 62 seconds).
6. **RICH AESTHETIC VARIETY**: NEVER repeat the same `shot_angle` OR same `backdrop` within 3 consecutive beats! Use at least **8 different `backdrop`s** and **ALL 7 `shot_angle`s** across the 20 beats. Use `headline_chip` on key beats (hooks, twists, punchlines) and `crowd_count` (0–4) when a crowd reaction makes the scene feel full and lively.
7. Also output `comment_question`: 1 short funny/intriguing question (max 12 words) to spark comments!
8. Use ONLY these exact allowed enums:
   - `backdrop`: city_street, car_interior, city_newspaper, canyon_rail, aviation_sky, space_station, palace_throne, workshop_lab, ocean_storm, desert_ruins, mountain_pass, xray_cutaway
   - `scene_object`: none, leaning_tower, rail_bridge, giant_jar, airplane_window, roman_pier, factory_engine, ship_hull, steering_spike, crash_counter, space_toilet, control_console
   - `shot_angle`: establishing_wide, tracking_follow, interior_pov, macro_closeup, confrontation_mid, hero_low, disaster_shake
   - `camera_motion`: zoom_in, zoom_out, pan_left, pan_right, shake_impact
   - `transition`: whip, flash, slide, cut
   - `sfx`: none, whoosh, pop, boing, steam, thud, ding, clack
   - `visual_metaphor`: none, cracks, rail_buckle, pressure_arrows
   - `headline_chip`: 2–4 uppercase words for top banner on hook/twist beats (e.g. `"HE SOLD IT?!"`, `"TOTAL PANIC"`, `""` if none)
   - `background_gag`: none, pigeon, passerby, banana_slip, ufo, sign_kid
   - `custom_svg`: **CRITICAL FOR CLAUDE-LEVEL QUALITY**: Write valid inner SVG elements (`<rect>`, `<circle>`, `<ellipse>`, `<polygon>`, `<path>`, `<line>`, `<text>`) in a `720x1280` canvas (keep main scenery between `x: 40..680, y: 200..820`) that draw the **exact story-specific location, landmark, building, furniture, or object** for this beat (e.g., Eiffel Tower, Hotel with windows, Dining table with plates, Bank vault, Courtroom) with bold `stroke='#111111' stroke-width='4'` cartoon outlines and rich colors! Use single quotes inside attributes so JSON stays valid! Leave `""` only on `macro_closeup`.
   - `sign_text`: Optional 2–4 word crisp text shown on a background sign (e.g. `"NOT FOR SALE"`, `"HOTEL"`, `""` if none)
   - `crowd_count`: integer `0` to `4`
   - `characters` (1–2 items, or 0 on `macro_closeup`): `role` (hero|rival|crowd), `outfit` (engineer|boss|emperor|scientist|pilot|soldier|merchant|rival|officer|astronaut|driver), `mood` (determined|smug|angry_purple|shocked|laughing|panicked|jaw_drop|dollar_eyes|deadpan), `action` (stand|walk|run|argue|work|shake|celebrate|drive|sit|jump|fall|hand_over|tap|clip|pushup|grab|shake_hands), `prop` (none|blueprint|wrench|coin|newspaper|lantern|goblet|crown|magnifying_glass|scroll|thermometer|compass|coffee|phone|microphone), `x_percent` (24..76), `flip` (bool), `hair_style` (swoop|spiky|bob|bald|mustache), `sweat` (bool).
9. `title_candidates`: 3 ultra-clickable, curiosity-gap titles under 52 chars using simple words. `thumbnail_text`: `"PREFIX|BIG SUBJECT|HOOK"`.

Return STRICT valid JSON only (no markdown fences):
{{
  "topic_slug": "the-spike-effect",
  "title_candidates": ["The Deadly Trick That Saved Drivers", "Why Danger Stops Car Crashes", "The Spike That Fixed Traffic"],
  "description": "Two simple sentences explaining the twist. #Shorts #Psychology #RicksStyle",
  "comment_question": "Would you drive faster or safer with a steel spike aimed at you?",
  "tags": ["psychology", "science", "shorts"],
  "thumbnail_text": "THE|SPIKE|EFFECT",
  "beats": [
    {{
      "narration_chunk": "This police chief bolted sharp steel spikes",
      "backdrop": "car_interior",
      "scene_object": "steering_spike",
      "shot_angle": "interior_pov",
      "camera_motion": "zoom_in",
      "transition": "cut",
      "sfx": "clack",
      "visual_metaphor": "none",
      "newspaper_title": "",
      "sign_text": "42 MPH",
      "crowd_count": 0,
      "characters": [
        {{"role": "hero", "outfit": "driver", "mood": "panicked", "action": "drive", "prop": "none", "x_percent": 65, "flip": false, "hair_style": "swoop", "sweat": true}}
      ]
    }}
  ]
}}"""

    client = get_genai_client(timeout_ms=60_000)
    plan: RicksStoryPlan | None = None
    last_err: Exception | None = None
    for model in ("gemini-3.5-flash-lite", "gemini-3.5-flash"):
        try:
            res = client.interactions.create(model=model, input=prompt)
            raw = (res.output_text or "").strip()
            if not raw:
                continue
            if raw.startswith("```"):
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I | re.S).strip()
            m = re.search(r"\{.*\}", raw, flags=re.S)
            if m:
                raw = m.group(0)
            plan = RicksStoryPlan.model_validate_json(raw)
            break
        except Exception as exc:
            last_err = exc
    if plan is None:
        raise RuntimeError(f"Failed to generate Ricks story JSON from Gemini: {last_err}")
    angle_cycle = [
        "establishing_wide", "hero_low", "tracking_follow",
        "confrontation_mid", "interior_pov", "macro_closeup", "disaster_shake",
    ]
    backdrop_cycle = [
        "city_street", "canyon_rail", "workshop_lab", "car_interior",
        "aviation_sky", "mountain_pass", "ocean_storm", "xray_cutaway",
        "palace_throne", "desert_ruins", "space_station",
    ]
    _VERB_ACTION_MAP = (
        (r"\b(jump|jumped|jumping|leap|leapt|hop|hopped)\b", "jump"),
        (r"\b(fall|fell|falling|drop|dropped|trip|tripped|slip|slipped)\b", "fall"),
        (r"\b(hand over|handed|give|gave|pass|passed|deliver|delivered)\b", "hand_over"),
        (r"\b(tap|tapped|tapping|press|pressed|poke|poked|click|clicked)\b", "tap"),
        (r"\b(clip|clipped|clipping|pin|pinned|bolt|bolted|attach|attached)\b", "clip"),
        (r"\b(pushup|push-up|pushups|push-ups)\b", "pushup"),
        (r"\b(grab|grabbed|grabbing|snatch|snatched|steal|stole)\b", "grab"),
        (r"\b(shake hands|shook hands|deal|agreed)\b", "shake_hands"),
    )
    for b_idx, beat in enumerate(plan.beats):
        beat.backdrop = _clean_choice(beat.backdrop, VALID_BACKDROPS, "city_street")
        beat.scene_object = _clean_choice(beat.scene_object, VALID_SCENE_OBJECTS, "none")
        beat.shot_angle = _clean_choice(beat.shot_angle, VALID_SHOT_ANGLES, "confrontation_mid")
        beat.camera_motion = _clean_choice(beat.camera_motion, VALID_CAMERAS, "zoom_in")
        beat.transition = _clean_choice(beat.transition, VALID_TRANSITIONS, "cut")
        beat.sfx = _clean_choice(beat.sfx, VALID_SFX, "pop")
        beat.visual_metaphor = _clean_choice(beat.visual_metaphor, VALID_METAPHORS, "none")
        beat.background_gag = _clean_choice(getattr(beat, "background_gag", "none"), VALID_BACKGROUND_GAGS, "none")
        beat.custom_svg = _sanitize_custom_svg(getattr(beat, "custom_svg", ""))
        beat.headline_chip = (getattr(beat, "headline_chip", "") or "").strip().upper()[:28]
        beat.sign_text = (getattr(beat, "sign_text", "") or "").strip().upper()[:18]
        beat.newspaper_title = ""
        beat.crowd_count = max(0, min(4, int(getattr(beat, "crowd_count", 0) or 0)))

        # Deterministic anti-loop guard: guarantee adjacent beats never reuse backdrop or shot_angle
        recent_b = [plan.beats[j].backdrop for j in range(max(0, b_idx - 2), b_idx)]
        recent_a = [plan.beats[j].shot_angle for j in range(max(0, b_idx - 2), b_idx)]
        if beat.backdrop in recent_b or beat.backdrop == "city_newspaper":
            for cand_b in backdrop_cycle[b_idx % len(backdrop_cycle):] + backdrop_cycle[:b_idx % len(backdrop_cycle)]:
                if cand_b not in recent_b:
                    beat.backdrop = cand_b
                    break
        if beat.shot_angle in recent_a:
            for cand_a in angle_cycle[b_idx % len(angle_cycle):] + angle_cycle[:b_idx % len(angle_cycle)]:
                if cand_a not in recent_a:
                    beat.shot_angle = cand_a
                    break

        # Physical verb-to-action fidelity enforcement
        nar_low = beat.narration_chunk.lower()
        forced_action = ""
        for pat, act in _VERB_ACTION_MAP:
            if re.search(pat, nar_low):
                forced_action = act
                break
        if forced_action and not beat.characters:
            beat.characters.append(RicksChar(role="hero", outfit="engineer", mood="determined", action=forced_action))
        for ch_idx, ch in enumerate(beat.characters):
            ch.outfit = _clean_choice(ch.outfit, VALID_OUTFITS, "engineer")
            ch.mood = _clean_choice(ch.mood, VALID_MOODS, "determined")
            ch.action = _clean_choice(ch.action, VALID_ACTIONS, "stand")
            if forced_action and ch_idx == 0 and ch.action in ("stand", "walk", "sit"):
                ch.action = forced_action
            elif ch.action == "stand" and ch.mood != "deadpan":
                ch.action = ("argue", "work", "walk", "celebrate")[b_idx % 4]
            if ch.action in ("hand_over", "grab") and ch.prop == "none":
                ch.prop = "scroll"
            ch.prop = _clean_choice(ch.prop, VALID_PROPS, "none")
            ch.hair_style = _clean_choice(ch.hair_style, VALID_HAIR, "swoop")
            ch.x_percent = max(18, min(82, int(ch.x_percent)))

    plan.topic_slug = re.sub(r"[^a-z0-9\-]", "", plan.topic_slug.lower().replace(" ", "-"))[:40] or "ricks-story"
    plan.lang = lang
    plan.narration = " ".join(b.narration_chunk.strip() for b in plan.beats).strip()
    plan.source_topic = chosen_topic or ""
    if lang == "hi":
        plan.tags = ["HindiShorts", "HindiStory", "Kahani"] + list(plan.tags)
    _build_viral_hashtags(plan)

    first_line = " ".join(b.narration_chunk.strip() for b in plan.beats[:2]).strip()
    _, verdict, _, _ = hookscore.score(first_line)
    plan.hook_score = int(verdict)
    if not plan.beats[0].headline_chip:
        plan.beats[0].headline_chip = "WAIT FOR IT!"
    if plan.hook_score < 50 and not revision_feedback:
        print(f"[Scripter] Hook score {plan.hook_score} < 50; sharpening opening hook before render...")
        return generate_ricks_story(
            custom_topic=custom_topic,
            revision_feedback=(
                f"Opening hook scored only {plan.hook_score}/100. Rewrite Beats 1-2 to include a concrete number, "
                "cost, or high-stakes danger (e.g. 'Every 10 seconds this town moves or everyone crashes!') "
                "and ensure 15+ beats have rich custom_svg scenery."
            ),
            lang=lang,
        )

    clean_thumb = plan.thumbnail_text.replace("|", " ").strip()
    scored_titles = [title_linter.check(t, thumb=clean_thumb) for t in plan.title_candidates]
    scored_titles.sort(key=lambda x: -int(x.get("score", 0)))
    plan.title = scored_titles[0]["title"]
    plan.title_score = int(scored_titles[0].get("score", 0))
    return plan
