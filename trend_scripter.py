"""Free real-time trend research (Google Trends RSS + Reddit) + hook/title-scored Short scripting."""

from __future__ import annotations

from datetime import datetime
import json
import re
import sys
from typing import List
import urllib.request
import xml.etree.ElementTree as ET

from pydantic import BaseModel, Field

from config import IST, YT_SKILL_DIR, create_structured_interaction, load_history
from telegram_notifier import pop_custom_topic
from youtube_growth import get_channel_insights, get_viral_niche_patterns

sys.path.insert(0, str(YT_SKILL_DIR / "yt-script"))
sys.path.insert(0, str(YT_SKILL_DIR / "yt-package"))
import hookscore  # noqa: E402
import title as title_linter  # noqa: E402


class SceneBeat(BaseModel):
    search_query: str = Field(
        description="2-4 word concrete visual search query for Wikimedia/public photos (e.g. 'esports arena crowd', 'rocket launch night')."
    )
    beat_headline: str = Field(
        description="Short 2-4 word high-impact visual label for this beat (uppercase, no punctuation clutter)."
    )
    accent_hex: str = Field(
        description="Hex accent color fitting the mood, e.g. '#FF3B30', '#00E5FF', '#FFB800', '#A855F7'."
    )


class ShortScript(BaseModel):
    topic_slug: str = Field(description="Short lowercase kebab-case slug for filenames.")
    trend_source: str = Field(
        description="1-sentence summary of the real-time trend or viral topic used."
    )
    title_candidates: List[str] = Field(
        min_length=3,
        max_length=3,
        description="3 distinct YouTube Shorts title options under 60 chars, containing concrete numbers or names.",
    )
    hook_candidates: List[str] = Field(
        min_length=3,
        max_length=3,
        description="3 distinct opening hook lines (9-20 words each) using proven formulas from hooks.json.",
    )
    body_and_payoff: str = Field(
        description=(
            "The rest of the spoken narration AFTER the opening hook (28-40 words). "
            "Rapid escalation with concrete facts/numbers and a punchy ending twist."
        )
    )
    description: str = Field(
        description="2 crisp lines summarizing the Short followed by #Shorts and 10-14 relevant hashtags."
    )
    hashtags: List[str] = Field(
        min_length=8,
        max_length=14,
        description="8-14 focused hashtags starting with # (always include #Shorts).",
    )
    tags: List[str] = Field(
        min_length=15,
        max_length=30,
        description="15-30 relevant YouTube search keyword tags without # (mix of topic, creator/niche, and Shorts discovery terms).",
    )
    scenes: List[SceneBeat] = Field(
        min_length=4,
        max_length=4,
        description="Exactly 4 fast visual beats covering the hook, escalation, reveal, and twist.",
    )
    thumbnail_text: str = Field(
        description="3-part uppercase cover formula 'PREFIX|RED_BOX_SUBJECT|GOLD_HEADLINE' (must NOT repeat the title words; e.g. 'THE|BILL GATES|AGENDA', 'INSIDE|MRBEAST|SECRET', 'WHY|GTA 6|DELAYED')."
    )
    title: str = ""
    narration: str = ""
    hook_score: int = 0
    hook_formula: str = ""
    title_score: int = 0


def fetch_free_trends() -> list[dict[str, str]]:
    """Collect live trend headlines from Google Trends RSS and Reddit JSON (no API keys)."""
    trends: list[dict[str, str]] = []
    headers = {"User-Agent": "HypeVaultBot/1.0 (educational automation)"}

    for geo in ("US", "IN"):
        try:
            req = urllib.request.Request(
                f"https://trends.google.com/trending/rss?geo={geo}",
                headers=headers,
            )
            xml_bytes = urllib.request.urlopen(req, timeout=10).read()
            root = ET.fromstring(xml_bytes)
            for item in root.findall(".//item")[:8]:
                t_el = item.find("title")
                if t_el is not None and t_el.text:
                    trends.append({"source": f"GoogleTrends-{geo}", "headline": t_el.text.strip()})
        except Exception:
            pass

    for sub in ("Damnthatsinteresting", "gaming", "nextfuckinglevel", "todayilearned"):
        try:
            req = urllib.request.Request(
                f"https://www.reddit.com/r/{sub}/hot.json?limit=6",
                headers=headers,
            )
            data = json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))
            for child in data.get("data", {}).get("children", []):
                post = child.get("data", {})
                if post.get("stickied"):
                    continue
                post_title = (post.get("title") or "").strip()
                if post_title:
                    trends.append(
                        {
                            "source": f"r/{sub}",
                            "headline": post_title[:160],
                            "image_url": post.get("url_overridden_by_dest", ""),
                        }
                    )
        except Exception:
            pass

    return trends


def generate_short_plan(revision_feedback: str | None = None) -> ShortScript:
    """Research free live trends, generate candidate hooks/titles, and score them deterministically."""
    history = load_history(limit=30)
    recent_titles = [
        f"- {item.get('title', item.get('topic_slug', 'unknown'))}"
        for item in history
        if item.get("title") or item.get("topic_slug")
    ]
    stop_toks = {
        "the", "and", "for", "why", "how", "are", "you", "can", "not", "all", "new",
        "this", "that", "with", "from", "into", "just", "most", "best", "real",
        "inside", "reality", "years", "year", "record", "video", "short", "shorts", "2026",
    }
    used_tokens = set()
    for item in history:
        for field in (item.get("title", ""), item.get("topic_slug", "")):
            for tok in re.findall(r"[a-z0-9]{3,}", field.lower()):
                if tok not in stop_toks:
                    used_tokens.add(tok)

    raw_trends = fetch_free_trends()
    trends = [
        t
        for t in raw_trends
        if len(set(re.findall(r"[a-z0-9]{3,}", t["headline"].lower())) & used_tokens) < 2
    ] or raw_trends
    trend_lines = "\n".join(
        f"- [{t['source']}] {t['headline']}" for t in trends[:24]
    ) or "- [Evergreen Viral] World record gaming speedrun glitch / bizarre deep-sea discovery"
    avoid_block = (
        "\nRecent videos already covered (DO NOT repeat these topics):\n" + "\n".join(recent_titles)
        if recent_titles
        else ""
    )

    formulas_path = YT_SKILL_DIR / "yt-script" / "hooks.json"
    formulas = json.loads(formulas_path.read_text(encoding="utf-8"))["hooks"]
    formula_summary = "\n".join(
        f"- {f['name']}: {f['shape']} (Ex: {f['example']})" for f in formulas[:10]
    )

    revision_block = (
        f"\n\nREVISION FEEDBACK FROM VIRAL REVIEWER (fix these issues):\n{revision_feedback}"
        if revision_feedback
        else ""
    )

    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    channel_insights = get_channel_insights()
    niche_patterns = get_viral_niche_patterns()
    insights_block = ""
    if channel_insights:
        insights_block += f"\nHYPEVAULT PERFORMANCE FEEDBACK:\n{channel_insights}\n"
    if niche_patterns:
        insights_block += f"\n{niche_patterns}\n"
    # Check if the user requested a specific topic via Telegram; otherwise alternate modes
    requested_topic = pop_custom_topic() if not revision_feedback else None
    creator_mode = (len(history) % 2 == 0)
    if requested_topic:
        angle_directive = (
            f"PRIORITY TOPIC REQUESTED BY OWNER ON TELEGRAM: {requested_topic}\n"
            "Build this Short around that exact topic in HypeVault's high-energy style (zero fabricated numbers)."
        )
    elif creator_mode:
        angle_directive = (
            "FOCUS FOR THIS VIDEO (Creator Challenge / MrBeast-Style Breakdown): "
            "Tell an authentic, surprising behind-the-scenes story, challenge mechanic, record, or strategy from MrBeast or top YouTube/gaming creators (original transformative commentary, zero fabricated numbers)."
        )
    else:
        angle_directive = (
            "FOCUS FOR THIS VIDEO (Live Viral Trend): "
            "Pick ONE high-curiosity trend or story above that strictly fits HypeVault (gaming, internet culture, viral discoveries, tech stunts, extreme challenges, or wild real-world facts; skip dry stock/earnings news, routine politics, and tragedies)."
        )

    prompt = f"""You are the viral producer for **HypeVault** (@hypevaultclips.360) — a YouTube Shorts channel covering unbelievable real-world moments, MrBeast & creator challenge breakdowns, gaming records, and shocking twists.

Current time: {now_ist}
{insights_block}
LIVE TRENDS & VIRAL HEADLINES RIGHT NOW:
{trend_lines}
{avoid_block}

PROVEN HOOK FORMULAS:
{formula_summary}

{angle_directive}

TASK:
1. Choose one specific, factual topic matching the focus directive above. NEVER invent fake percentages, dollar amounts, firings, or fabricated stats—if a figure is not known/verified, do NOT make one up.
2. Write `hook_candidates`: **3 distinct opening hook lines** (10–18 words each) designed to score high on Specificity (concrete real name/year/place), Direct Address ("you"/"your" early if natural), Stakes, and Open Curiosity (no self-answering "because").
3. Write `body_and_payoff`: 28–40 spoken words continuing immediately from the hook with rapid escalation, a real twist/payoff, and a punchy final 4–6 word question or loop line that sparks comments.
4. Write `title_candidates`: **3 distinct titles under 58 characters** (include a real name or year; max 2 all-caps words; no vague filler like "amazing/incredible/insane"; never invent fake numbers).
5. Write `scenes`: **4 visual beats** (`search_query` using simple 2–3 word concrete nouns that return crisp real action videos/photos such as "rocket launch", "gaming esports", "money vault", "ocean waves" + `beat_headline` 2–4 words).
6. Write `thumbnail_text`: **3-part uppercase documentary cover formula `PREFIX|RED_BOX|GOLD_WORD`** (e.g., `THE|MRBEAST|SECRET`, `INSIDE|GTA 6|DELAYED`, `HOW|NVIDIA|TOOK OVER`) that complements (NOT repeats) the title. Keep `PREFIX` 1 short word, `RED_BOX` 1–2 short words, `GOLD_WORD` 1–2 impactful words.
{revision_block}
"""

    output_text = create_structured_interaction(
        prompt,
        ShortScript.model_json_schema(),
        timeout_ms=45_000,
    )
    plan = ShortScript.model_validate_json(output_text)

    # Score hooks deterministically with youtube-agent-skill's hookscore.py
    scored_hooks = []
    for h in plan.hook_candidates:
        _, verdict, formula_name, _ = hookscore.score(h)
        scored_hooks.append((verdict, formula_name, h.strip()))
    scored_hooks.sort(key=lambda x: -x[0])
    best_verdict, best_formula, best_hook = scored_hooks[0]

    # Score titles deterministically with youtube-agent-skill's title.py (paired with thumbnail_text)
    clean_thumb_words = plan.thumbnail_text.replace("|", " ").strip()
    scored_titles = [title_linter.check(t, thumb=clean_thumb_words) for t in plan.title_candidates]
    scored_titles.sort(key=lambda r: -r["score"])
    best_title = scored_titles[0]

    plan.hook_score = best_verdict
    plan.hook_formula = best_formula
    plan.title_score = best_title["score"]
    plan.title = best_title["title"]
    plan.topic_slug = re.sub(r"[^a-z0-9-]+", "-", plan.topic_slug.lower()).strip("-")[:48] or "hypevault-short"
    # Ensure 10-14 clean unique hashtags are present in description without crossing YouTube spam limits
    existing_tags = {h.lower() for h in re.findall(r"#\w+", plan.description)}
    extra_tags = []
    for raw_tag in ["#Shorts", "#YouTubeShorts", "#ViralShorts", "#Trending", *plan.hashtags]:
        clean = "#" + re.sub(r"[^A-Za-z0-9_]", "", raw_tag.lstrip("#"))
        if len(clean) > 1 and clean.lower() not in existing_tags and len(existing_tags) + len(extra_tags) < 14:
            existing_tags.add(clean.lower())
            extra_tags.append(clean)
    if extra_tags:
        plan.description = f"{plan.description.strip()}\n\n{' '.join(extra_tags)}"
    plan.narration = f"{best_hook} {plan.body_and_payoff.strip()}".strip()
    return plan
