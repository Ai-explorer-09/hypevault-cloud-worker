"""Deterministic physical verb -> visual animation verifier (Part 6).

Scans every beat's narration (EN & HI) for physical action verbs and verifies
that the storyboard beat defines the corresponding visible physical action in `do`
(never silently replacing physical actions with static standing or pointing).
"""
from __future__ import annotations

import re

# (trigger words regex, allowed animation verbs / props, friendly requirement)
VERB_RULES = [
    (r"\b(jump|jumped|leap|leapt|sprang|hopped|bounce|bounced)\b|कूद|उछल", {"jump", "hop", "pop"}, "jump/hop"),
    (r"\b(fall|fell|trip|tripped|dropped|slipped|crash|crashed)\b|गिर|फिसल|टूट", {"fall", "drop", "sink", "collapse", "slump", "trip_fall", "fall_back"}, "fall/drop/sink"),
    (r"\b(run|ran|sprint|sprinted|dashed|chased)\b|दौड़|भाग", {"run", "walk", "ride"}, "run/walk"),
    (r"\b(walk|walked|strolled|marched)\b|चल|टहल", {"walk", "run"}, "walk/run"),
    (r"\b(give|gave|handed|passed|transfer)\b|दिया|दी|थमा", {"give", "hold", "scoop"}, "give/hold"),
    (r"\b(eat|ate|bit|bite|chewed)\b|खा|खाया", {"eat"}, "eat"),
    (r"\b(ride|rode|pedaled|cruised|drove)\b|सवारी|चला", {"ride", "rock_race"}, "ride"),
    (r"\b(slap|slapped|punch|punched|hit|smack|smacked|kick|kicked|struck)\b|थप्पड़|मारा|लात", {"slap", "hit", "kick", "punch", "fall"}, "slap/hit/kick"),
    (r"\b(sit|sat|seated)\b|बैठ", {"sit"}, "sit"),
    (r"\b(sleep|slept|nap|napped)\b|सो|सोया", {"sleep", "lie"}, "sleep/lie"),
    (r"\b(hug|hugged|embraced)\b|गले", {"hug"}, "hug"),
    (r"\b(high[\s-]?five|slapped hands)\b", {"high_five"}, "high_five"),
    (r"\b(fly|flew|floated|soared|hovered)\b|उड़|तैर", {"fly", "jump", "hop", "pop"}, "fly/jump"),
    (r"\b(throw|threw|tossed|toss|flung)\b|फेंक", {"give", "hold", "slap", "loop", "fall"}, "action matching throw/toss"),
    (r"\b(pick|picked|grab|grabbed|hold|held|carried|grip|gripped)\b|पकड़|उठा", {"hold", "scoop", "give", "eat", "pull", "push", "tug"}, "hold/pull/give"),
    (r"\b(open|opened|unlock|unlocked)\b|खोला|खोल", {"walk", "run", "give", "hold", "loop", "pose", "high_five", "wave", "pull", "kick"}, "physical open gesture"),
    (r"\b(push|pushed|pull|pulled|shove|shoved)\b|धक्का|खींच", {"walk", "run", "slap", "fall", "loop", "pull", "push", "tug"}, "push/pull/tug"),
]


def audit_plan(plan: dict) -> list[str]:
    """Return list of physical-action mismatch errors across all beats."""
    errors: list[str] = []
    beats = plan.get("beats") or []
    for idx, b in enumerate(beats):
        text = (b.get("text") or "").lower()
        hi = (b.get("hi") or "")
        combined = f"{text} {hi}"
        actions = b.get("do") or []
        verbs = {str(d.get("do", "")).lower() for d in actions if isinstance(d, dict)}
        # Special case: moving bus or moving turkey prop counts for transport/chase context when paired with actors
        has_bus = b.get("bus") is not None
        has_turkeys = bool(b.get("turkeys"))

        only_static = verbs.issubset({"", "point", "face", "turn", "alive", "hide", "show"})

        for pat, allowed, label in VERB_RULES:
            m = re.search(pat, combined, flags=re.I)
            if not m:
                continue
            matched = bool(verbs & allowed)
            if has_bus and ("drove" in combined or "chased" in combined):
                matched = True
            if has_turkeys and ("fly" in combined or "chase" in combined or "step" in combined):
                if verbs & {"walk", "run", "jump"}:
                    matched = True
            if not matched:
                token = m.group(0)
                if only_static:
                    errors.append(
                        f"beat {idx}: spoken verb '{token}' cannot be replaced by static {sorted(verbs)}; needs {label}"
                    )
                else:
                    errors.append(
                        f"beat {idx}: spoken verb '{token}' expects {label}, got {sorted(verbs)}"
                    )
    return errors
