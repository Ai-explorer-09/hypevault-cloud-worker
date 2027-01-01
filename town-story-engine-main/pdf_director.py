"""HypeVault PDF Story Director — adapts exact scripts from pdf_scripts_40.json into cinematic 3D storyboards."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parent
PDF_SCRIPTS_PATH = ROOT / "pdf_scripts_40.json"

VALID_SETS = (
    "sunny_town", "school_front", "school_hall", "cafeteria", "dining_room",
    "bedroom", "driveway", "playground", "doctor_office", "golden_farm",
    "ocean_island", "vault_plaza",
)

_FALLBACK_AVATARS = (
    "ben", "dad", "dad_rain", "dex", "doctor", "doctor_suit", "fogg", "gary",
    "grandma", "holly", "ivy", "jax", "kai", "lily", "lunchlady", "mayor",
    "mia", "milo", "mom", "mrsclaus", "nora", "pip", "pizza_guy", "principal",
    "red", "remy", "rosa", "santa", "skye", "teacher", "tess", "theo", "zoe",
)
_av_dir = ROOT / "assets" / "avatars_classic"
VALID_AVATARS = tuple(
    sorted(p.name for p in _av_dir.iterdir() if p.is_dir() and (p / "avatar.json").exists())
) if _av_dir.exists() else _FALLBACK_AVATARS
if not VALID_AVATARS:
    VALID_AVATARS = _FALLBACK_AVATARS

HERO_ROTATION_POOL = (
    "kai", "zoe", "milo", "mia", "dex", "ivy", "pip", "red", "remy",
    "rosa", "skye", "tess", "theo", "gary", "holly", "lily", "ben", "nora", "jax",
)
SUPPORT_ROTATION_POOL = (
    "zoe", "ben", "nora", "theo", "lily", "maya" if "maya" in VALID_AVATARS else "mia",
    "dex", "tess", "remy", "skye", "gary", "pip", "holly", "red", "rosa", "pizza_guy", "lunchlady",
)
EXPRESSION_ROTATION = ("shock", "scream", "angry", "sus", "smug", "grin", "worried", "dizzy", "joy", "sad")


def sanitize_title(raw_title: str, fallback: str = "", lang: str = "en") -> str:
    """Strip debug suffixes like (Script Progress X/120) and broken mixed-script words."""
    t = str(raw_title or fallback or "").strip()
    t = re.sub(r"\(\s*Script\s+Progress[^)]*\)", "", t, flags=re.I)
    t = re.sub(r"#shorts\b", "", t, flags=re.I)
    t = re.sub(r"\bरोblox\b", "रोब्लॉक्स" if lang == "hi" else "Roblox", t, flags=re.I)
    t = re.sub(r"\bरॉblox\b", "रोब्लॉक्स" if lang == "hi" else "Roblox", t, flags=re.I)
    t = re.sub(r"\s{2,}", " ", t).strip(" -|:")
    return (t or str(fallback or "Town Rule Story"))[:100]

VALID_PROPS = (
    "remote", "cookie_jar", "cookie", "pizza_slice", "pizza_box_open", "skateboard",
    "soccer_ball", "homework", "tray", "bike", "mud", "puddle", "microphone",
    "swing_set", "sandbox", "finish_ribbon", "mug", "soda", "knife", "marker",
    "ticket", "lamp", "lamp_broken", "mailbag", "console", "cereal_bowl", "plates_broken",
    "gold_coin", "balloon", "lantern", "umbrella", "trophy", "magic_book", "samosa",
    "laddu", "teapot", "kite", "alarm_clock", "dragon_egg", "bucket", "mirror", "piggy_bank",
    "shoe", "bag", "key", "crown", "glasses", "hat", "pillow", "candle", "ice_cream",
    "mango", "banana", "roti", "torch", "letter", "bottle", "soap", "pencil", "cup",
    "whistle", "broom", "cake", "fridge", "bell", "car", "boat", "well", "ladder",
    "suitcase", "gift_box", "fan", "radio", "drum", "scale", "pot", "scooter", "sofa",
    "dog", "cat", "cow", "goat", "duck", "dragon", "whale", "robot", "ghost", "scarecrow",
    "chicken", "elephant",
)

VALID_DO = (
    "walk", "run", "jump", "fall", "fall_back", "hop", "sit", "wave", "point",
    "hold", "give", "hug", "high_five", "eat", "ride", "pull", "push", "kick",
    "slap", "look", "turn", "nod", "shock", "pose", "face", "sink", "loop",
)

VALID_POSES = (
    "neutral", "rest", "point", "both_arms_up", "hands_on_head", "hands_on_face",
    "facepalm", "cover", "shrug", "think", "arms_crossed", "hips", "wave",
    "tada", "ta-da", "headscrub", "hold_forward", "flex_l", "flex_r", "scrub", "carry",
)

HAND_PROPS = (
    "camera", "controller", "cookie", "homework", "knife", "mailbag", "map_paper",
    "marker", "mug", "oven_mitt", "phone", "pizza_box", "pizza_box_open",
    "pizza_slice", "pool_noodle", "remote", "soda", "ticket", "toothbrush", "tray",
    "gold_coin", "balloon", "lantern", "umbrella", "trophy", "magic_book", "samosa",
    "laddu", "teapot", "kite", "shoe", "bag", "key", "crown", "glasses", "hat",
    "pillow", "candle", "ice_cream", "mango", "banana", "roti", "torch", "letter",
    "bottle", "soap", "pencil", "cup", "whistle", "broom",
)

VALID_FACES = (
    "neutral", "grin", "happy", "joy", "love", "blushing", "shock", "scream",
    "terror", "worried", "angry", "furious", "sad", "cry", "sob", "dizzy",
    "pain", "smug", "sus", "evil", "teary",
)


def _resolve_gemini_key() -> str:
    val = os.environ.get("GEMINI_API_KEY", "").strip()
    if val:
        return val
    keys_env = ROOT / "keys.env"
    if keys_env.exists():
        for ln in keys_env.read_text(encoding="utf8", errors="ignore").splitlines():
            if ln.strip().startswith("GEMINI_API_KEY="):
                v = ln.split("=", 1)[1].strip().strip('"').strip("'")
                if v:
                    return v
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as k:
                raw, _ = winreg.QueryValueEx(k, "GEMINI_API_KEY")
                if isinstance(raw, str) and raw.strip():
                    return raw.strip()
        except OSError:
            pass
    raise RuntimeError("GEMINI_API_KEY missing (needed to storyboard PDF scripts).")


def load_pdf_script(script_id: int) -> dict[str, Any]:
    if not PDF_SCRIPTS_PATH.exists():
        raise FileNotFoundError(f"Missing {PDF_SCRIPTS_PATH}")
    data = json.loads(PDF_SCRIPTS_PATH.read_text(encoding="utf8"))
    for entry in data.get("scripts", []):
        if int(entry["id"]) == int(script_id):
            return entry
    raise KeyError(f"Script ID {script_id} not found in {PDF_SCRIPTS_PATH}")


_OUTDOOR_SETS = {
    "sunny_town", "school_front", "driveway", "playground", "golden_farm", "ocean_island", "vault_plaza",
}
_NIGHT_RE = re.compile(r"\b(night|midnight|moon|moonlight|stars|dark|ghost|lantern|shadow)\b", re.I)
_DUSK_RE = re.compile(r"\b(sunset|sundown|dusk|evening|golden hour|orange sky|twilight)\b", re.I)
_FOG_RE = re.compile(r"\b(fog|foggy|mist|misty|haze)\b", re.I)
_RAIN_RE = re.compile(r"\b(rain|raining|monsoon|downpour|storm|puddle|wet)\b", re.I)
_SNOW_RE = re.compile(r"\b(snow|snowing|winter|blizzard|ice|frozen|freezing)\b", re.I)
_IMPACT_RE = re.compile(r"\b(crash|crashed|boom|explod|earthquake|rumble|slammed|fell|smashed|shook|shake)\b", re.I)


def _clean_beat(b: dict[str, Any], idx: int, prev_set: str | None, total: int, aerial_count: list[int], prev_look: str | None = None) -> dict[str, Any]:
    words = str(b.get("text", "")).strip().split()
    if len(words) > 14:
        words = words[:14]
    text = " ".join(words)
    hi = str(b.get("hi", text)).strip()

    s_name = str(b.get("set", "sunny_town")).strip()
    if s_name not in VALID_SETS:
        s_name = "sunny_town"

    look = str(b.get("look") or "").strip().lower() or None
    if look == "aerial":
        if aerial_count[0] >= 3 or (idx > 0 and idx % 2 == 1 and aerial_count[0] > 0) or (prev_set == s_name):
            look = None
        else:
            aerial_count[0] += 1
    elif look in ("dusk", "night", "fog"):
        if s_name not in _OUTDOOR_SETS:
            look = "hall_night" if (look == "night" and s_name in ("school_hall", "cafeteria")) else None
    elif look == "hall_night":
        if s_name not in ("school_hall", "cafeteria"):
            look = "night" if s_name in _OUTDOOR_SETS else None
    elif look == "room":
        if s_name != "bedroom":
            look = None
    else:
        look = None

    if look is None and s_name in _OUTDOOR_SETS:
        if _FOG_RE.search(text):
            look = "fog"
        elif _DUSK_RE.search(text):
            look = "dusk"
        elif _NIGHT_RE.search(text):
            look = "night"
        elif prev_set == s_name and prev_look in ("dusk", "night", "fog"):
            # Maintain consistent lighting across connected scenes in the same location
            look = prev_look
    elif look is None and s_name in ("school_hall", "cafeteria"):
        if _NIGHT_RE.search(text) or (prev_set == s_name and prev_look == "hall_night"):
            look = "hall_night"

    weather = str(b.get("weather") or "").strip().lower() or None
    if weather not in ("rain", "snow"):
        weather = "snow" if (s_name in _OUTDOOR_SETS and _SNOW_RE.search(text)) else ("rain" if (s_name in _OUTDOOR_SETS and _RAIN_RE.search(text)) else None)
    if s_name not in _OUTDOOR_SETS:
        weather = None

    raw_place = b.get("place") or {"hero": [-2.5, 0.5, -15], "other": [3.5, 0.5, 15]}
    place: dict[str, list[float]] = {}
    used_xy: list[tuple[float, float]] = []
    for actor, coords in list(raw_place.items())[:4]:
        try:
            x, y = float(coords[0]), float(coords[1])
            yaw = float(coords[2]) if len(coords) > 2 else 0.0
        except Exception:
            x, y, yaw = (len(place) - 1) * 4.0, 0.0, 0.0
        # Keep actors cleanly separated and inside open stage bounds without oscillating loops
        x = max(-10.0, min(10.0, x))
        y = max(-3.5, min(4.5, y))
        if any(abs(x - ox) < 2.8 and abs(y - oy) < 2.2 for ox, oy in used_xy):
            placed_xy = None
            for dy in (0.0, 2.3, -2.3):
                cy = max(-3.5, min(4.5, y + dy))
                for dx in (0.0, 3.2, -3.2, 6.4, -6.4, 9.6, -9.6, 12.8, -12.8):
                    cx = max(-10.0, min(10.0, x + dx))
                    if not any(abs(cx - ox) < 2.8 and abs(cy - oy) < 2.2 for ox, oy in used_xy):
                        placed_xy = (cx, cy)
                        break
                if placed_xy is not None:
                    break
            if placed_xy is None:
                fallback_xs = (-9.0, -5.0, -1.0, 3.0, 7.0)
                x = fallback_xs[len(used_xy) % len(fallback_xs)]
                y = min(4.5, 0.5 + (len(used_xy) // 2) * 2.3)
            else:
                x, y = placed_xy
        used_xy.append((x, y))
        place[str(actor).lower()] = [round(x, 2), round(y, 2), round(yaw, 1)]
    if not place:
        place = {"hero": [0.0, 0.5, 0.0]}
    actor_names = list(place.keys())

    # Validate actions + auto-map physical verbs present in the sentence
    do_list: list[dict[str, Any]] = []
    for d in (b.get("do") or []):
        if not isinstance(d, dict):
            continue
        who = str(d.get("who", actor_names[0])).lower()
        if who not in place:
            who = actor_names[0]
        act = str(d.get("do", "walk")).lower()
        if act == "punch":
            act = "slap"
        if act not in VALID_DO:
            act = "shock"
        item_d: dict[str, Any] = {"who": who, "do": act, "at": d.get("at", "w0")}
        for k in ("to", "xy", "dx", "dy", "height", "item", "on", "pose", "turn", "nod", "dir", "until", "kind"):
            if k in d and d[k] is not None:
                if k == "item" and str(d[k]) not in HAND_PROPS:
                    continue
                if k == "to" and act in ("give", "hug", "high_five") and str(d[k]).lower() not in place:
                    others = [a for a in actor_names if a != who]
                    if not others:
                        continue
                    item_d[k] = others[0]
                else:
                    item_d[k] = d[k]
        # Guarantee required arguments for every Bounce action verb
        if act in ("walk", "run", "scurry", "carry", "ride"):
            to_v = item_d.get("to")
            if not (isinstance(to_v, (list, tuple)) and len(to_v) >= 2):
                px, py = place[who][0], place[who][1]
                dx_def = 3.0 if px <= 3.0 else -3.0
                item_d["to"] = [round(px + dx_def, 2), round(py + 0.5, 2)]
            else:
                item_d["to"] = [float(to_v[0]), float(to_v[1])]
        elif act in ("give", "hug", "high_five"):
            others = [a for a in actor_names if a != who]
            tgt = str(item_d.get("to", "")).lower()
            if not others:
                act = "shock"
                item_d = {"who": who, "do": "shock", "at": item_d["at"]}
            elif tgt not in place or tgt == who:
                item_d["to"] = others[0]
            else:
                item_d["to"] = tgt
            if act == "give" and item_d.get("item") not in HAND_PROPS:
                item_d["item"] = "cookie"
        elif act == "hold" and item_d.get("item") not in HAND_PROPS:
            item_d["item"] = "phone"
        elif act == "eat" and item_d.get("item") not in HAND_PROPS:
            item_d["item"] = "cookie"
        elif act == "pose":
            if not isinstance(item_d.get("pose"), (str, dict)) or (
                isinstance(item_d.get("pose"), str) and item_d["pose"] not in VALID_POSES
            ):
                act = "shock"
                item_d = {"who": who, "do": "shock", "at": item_d["at"]}
        elif act == "sit":
            item_d["on"] = "floor"
        elif act == "face":
            if str(item_d.get("face", "")).lower() not in VALID_FACES:
                item_d["face"] = "happy"
        if act == "fall":
            item_d.setdefault("dir", 1)
        face = str(d.get("face", "")).lower()
        if face in VALID_FACES:
            item_d["face"] = face
        elif act == "face":
            item_d["face"] = EXPRESSION_ROTATION[idx % len(EXPRESSION_ROTATION)]
        else:
            item_d["face"] = EXPRESSION_ROTATION[(idx + len(do_list)) % len(EXPRESSION_ROTATION)]
        do_list.append(item_d)
    if not do_list:
        do_list = [{
            "who": actor_names[0],
            "do": "run" if idx == 0 else "walk",
            "to": [1.5, 0.5],
            "face": EXPRESSION_ROTATION[idx % len(EXPRESSION_ROTATION)],
            "at": "w0",
        }]

    # Enforce engaging varied camera cuts (>= 2 cuts in opening 20s and every beat >= 2 shots)
    shots: list[dict[str, Any]] = []
    sizes = ("wide", "medium", "close", "xclose")
    heights = ("ground", "chest", "high")
    prev_sig = None
    raw_shots = list(b.get("shots") or [])
    if not raw_shots:
        raw_shots = [
            {"on": actor_names[0], "size": "medium", "height": "ground", "az": -25, "move": "push", "at": 0},
            {"on": actor_names[-1], "size": "close", "height": "chest", "az": 25, "move": "pull", "at": "w5"},
        ]
    if idx <= 5 and len(raw_shots) < 2:
        raw_shots.append({"on": actor_names[-1], "size": "close", "height": "chest", "az": 28, "move": "push", "at": "w4"})
    emo_raw = str(b.get("emotion", "")).lower()
    has_phys_impact = bool(_IMPACT_RE.search(text)) or any(d.get("do") in ("fall", "drop", "slap", "kick") for d in do_list)
    is_climax = bool(b.get("music_drop")) or emo_raw in ("panic", "shock", "hook") or idx == int(total * 0.78)
    is_move_beat = any(d.get("do") in ("walk", "run", "scurry", "ride", "carry") for d in do_list)
    for si, sh in enumerate(raw_shots[:3]):
        if not isinstance(sh, dict):
            continue
        on = sh.get("on", actor_names[0])
        if isinstance(on, str) and not on.startswith("prop:") and on.lower() not in place:
            on = actor_names[0]
        sz = sh.get("size", sizes[si % 3])
        if sz not in sizes:
            sz = "medium"
        ht = sh.get("height", heights[si % 3])
        if ht not in heights:
            ht = "chest"
        az = float(sh.get("az", (-20 if si % 2 == 0 else 20)))
        az = max(-32.0, min(32.0, az))
        if (sz, ht, round(az / 15)) == prev_sig:
            sz = "close" if sz != "close" else "medium"
            az = -az if az != 0 else 20.0
        prev_sig = (sz, ht, round(az / 15))
        default_mv = "push" if (is_climax or si == 0) else "hold"
        raw_mv = sh.get("move", default_mv)
        if not isinstance(raw_mv, str):
            raise ValueError(f"Beat {idx} shot {si}: unsupported camera move {raw_mv!r}; expected 'push', 'pull', 'orbit', 'hold', or 'follow'.")
        mv = raw_mv.strip().lower()
        follow_from_move = False
        whip_from_move = False
        if mv == "follow":
            mv = "push"
            follow_from_move = True
        elif mv == "whip":
            whip_from_move = has_phys_impact or is_move_beat
            mv = "push"
        elif mv not in ("push", "pull", "orbit", "hold"):
            raise ValueError(f"Beat {idx} shot {si}: unsupported camera move {raw_mv!r}; expected 'push', 'pull', 'orbit', 'hold', or 'follow'.")
        entry_sh: dict[str, Any] = {
            "on": on,
            "size": sz,
            "height": ht,
            "az": az,
            "world_az": False,
            "move": mv,
            "at": 0 if si == 0 else sh.get("at", f"w{min(6, si * 3)}"),
        }
        if idx == 0 and si == 0:
            entry_sh["amount"] = max(0.32, float(sh.get("amount", 0.34)))
        elif sh.get("amount") is not None:
            entry_sh["amount"] = float(sh["amount"])
        elif mv == "push":
            entry_sh["amount"] = 0.16
        is_prop_shot = isinstance(on, str) and on.startswith("prop:")
        if not is_prop_shot and (sh.get("follow") or follow_from_move or (is_move_beat and si == 0)):
            entry_sh["follow"] = True
        if sh.get("kick"):
            entry_sh["kick"] = sh["kick"]
        if sh.get("punch"):
            entry_sh["punch"] = sh["punch"]
        elif is_climax and si == 0 and "kick" not in entry_sh:
            entry_sh["punch"] = "w2"
        if sh.get("dutch") is not None:
            entry_sh["dutch"] = max(-7.0, min(7.0, float(sh["dutch"])))
        if sh.get("shake") is not None and (has_phys_impact or idx == 0):
            entry_sh["shake"] = max(0.15, min(0.55, float(sh["shake"])))
            entry_sh["shake_amp"] = float(sh.get("shake_amp", 0.008))
        elif has_phys_impact and si == 0:
            entry_sh["shake"] = 0.30
            entry_sh["shake_amp"] = 0.008
        if sz in ("close", "xclose") and len(actor_names) >= 2 and si == 1 and emo_raw in ("shock", "excited", "sad", "normal"):
            # Reaction close-up often frames the listener responding to key dialogue
            if on == actor_names[0] and not sh.get("on"):
                entry_sh["on"] = actor_names[1]
        if sz == "close" and "shake" not in entry_sh and "dutch" not in entry_sh and is_climax:
            entry_sh["handheld"] = True
        if whip_from_move and not sh.get("type"):
            entry_sh["type"] = "whip"
        if sh.get("type") in ("whip", "ots"):
            entry_sh["type"] = sh["type"]
            if sh["type"] == "ots" and sh.get("over") in place and sh.get("over") != on:
                entry_sh["over"] = sh["over"]
            elif sh["type"] == "ots":
                entry_sh.pop("type", None)
        shots.append(entry_sh)

    # Ensure dialogue/action beats have a clean listener reaction cut (~1.8s) only when helpful
    if len(shots) == 1 and len(words) >= 8:
        shots.append({
            "on": actor_names[-1],
            "size": "close" if shots[0].get("size") != "close" else "medium",
            "height": "chest",
            "az": -18.0 if shots[0].get("az", 0) >= 0 else 18.0,
            "world_az": False,
            "move": "push",
            "amount": 0.14,
            "at": "w6" if len(words) >= 7 else 1.8,
        })

    props = []
    for p in (b.get("props") or []):
        if not isinstance(p, dict):
            continue
        pname = str(p.get("prop", "")).strip()
        if pname in VALID_PROPS:
            label = str(p.get("name", pname)).strip() or pname
            props.append({
                "prop": pname,
                "pos": p.get("pos", [0.0, 1.0, 0.15]),
                "scale": float(p.get("scale", 1.2)),
                "name": label,
            })
            # If the prop name is mentioned in dialogue, give it a dedicated close-up shot
            if label.lower() in text.lower() or pname.lower() in text.lower():
                shots.append({
                    "on": f"prop:{label}",
                    "size": "close",
                    "height": "ground",
                    "az": -15.0,
                    "move": "push",
                    "at": 1.2,
                })

    _crowd_sets = ("sunny_town", "school_front", "playground", "ocean_island", "golden_farm", "vault_plaza")
    default_life = [18, 12] if s_name in _crowd_sets else ([4, 2] if s_name in ("school_hall", "cafeteria", "driveway") else [0, 0])
    out: dict[str, Any] = {
        "text": text,
        "hi": hi,
        "speaker": b.get("speaker", "narrator"),
        "emotion": b.get("emotion", "hook" if idx == 0 else ("shock" if idx == int(total * 0.78) else "excited")),
        "set": s_name,
        "place": place,
        "do": do_list,
        "shots": shots,
        "life": b.get("life", default_life),
        "sfx": b.get("sfx", [["whoosh", "w0", 0.65], ["boing", "w4", 0.55]] if idx == 0 else []),
    }
    if look:
        out["look"] = look
    if weather:
        out["weather"] = weather
    if props:
        out["props"] = props
    if b.get("music_drop"):
        out["music_drop"] = True
    return out


def _normalize_story_payload(parsed: Any) -> dict[str, Any]:
    if isinstance(parsed, list):
        if len(parsed) == 1 and isinstance(parsed[0], dict) and "beats" in parsed[0]:
            parsed = parsed[0]
        elif parsed and all(isinstance(x, dict) and ("text" in x or "hi" in x) for x in parsed):
            parsed = {"beats": parsed}
        elif parsed and isinstance(parsed[0], dict):
            # Take first dict that contains beats or fallback to wrapping beat-like dicts
            for item in parsed:
                if isinstance(item, dict) and isinstance(item.get("beats"), list):
                    parsed = item
                    break
            else:
                beat_items = [x for x in parsed if isinstance(x, dict) and ("text" in x or "hi" in x)]
                if beat_items:
                    parsed = {"beats": beat_items}
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object from Gemini, got {type(parsed).__name__}")
    beats = parsed.get("beats")
    if not isinstance(beats, list) or not beats:
        raise ValueError("Gemini JSON response missing non-empty 'beats' list")
    parsed["beats"] = [b for b in beats if isinstance(b, dict)]
    if not parsed["beats"]:
        raise ValueError("Gemini JSON 'beats' contained no dict items")
    return parsed


def _call_gemini_json(client, types, prompt_text: str, script_id: int) -> dict[str, Any]:
    models_to_try = ("gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-3.5-flash")
    last_err = None
    for idx_m, m_name in enumerate(models_to_try):
        try:
            resp = client.models.generate_content(
                model=m_name,
                contents=prompt_text,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            raw_txt = (resp.text or "").strip()
            if raw_txt.startswith("```"):
                raw_txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_txt, flags=re.I)
            data = _normalize_story_payload(json.loads(raw_txt))
            print(f"[pdf_director] Storyboarded script #{script_id} with {m_name} ({len(data['beats'])} beats)")
            return data
        except Exception as exc:
            last_err = exc
            print(f"[pdf_director] Model {m_name} failed ({exc}); trying fallback...")
            if idx_m < len(models_to_try) - 1:
                import time as _t
                _t.sleep(2)
    raise last_err


def direct_pdf_script(script_id: int) -> dict[str, Any]:
    """Convert an exact PDF script from pdf_scripts_40.json via Gemini into a 10/10 Bounce 3D production story dict."""
    from google import genai
    from google.genai import types

    entry = load_pdf_script(script_id)
    api_key = _resolve_gemini_key()
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=50_000))

    rules_file = ROOT.parent / "telegram_creative_rules.txt"
    extra_rules = ""
    if rules_file.exists():
        raw_rules = "\n".join(
            ln for ln in rules_file.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ).strip()
        if raw_rules:
            extra_rules = f"\nUSER FEEDBACK & CREATIVE RULES FROM TELEGRAM (apply strongly):\n{raw_rules}\n"

    sid_i = int(entry["id"])
    assigned_hero = HERO_ROTATION_POOL[(sid_i - 1) % len(HERO_ROTATION_POOL)]
    if assigned_hero not in VALID_AVATARS:
        assigned_hero = VALID_AVATARS[(sid_i - 1) % len(VALID_AVATARS)]
    sup_choices = [
        SUPPORT_ROTATION_POOL[(sid_i + k) % len(SUPPORT_ROTATION_POOL)]
        for k in range(1, 5)
        if SUPPORT_ROTATION_POOL[(sid_i + k) % len(SUPPORT_ROTATION_POOL)] in VALID_AVATARS
        and SUPPORT_ROTATION_POOL[(sid_i + k) % len(SUPPORT_ROTATION_POOL)] != assigned_hero
    ]

    system_prompt = f"""You are an elite Roblox 3D animated Shorts director & Hindi/English storyteller.
{extra_rules}
TASK: Adapt ONLY the exact PDF script provided below into a structured JSON production plan for our Bounce 3D engine (33-38 beats, STRICTLY 385-430 spoken English words AND STRICTLY 305-350 crisp conversational Hindi words so BOTH versions finish cleanly in 95-115 seconds at 1.0x speed without slow/stretched scenes).
CRITICAL WORD-COUNT RULE: Keep each beat <= 14 English words. English total must be 385-430 words. Hindi ('hi') MUST be punchy, natural spoken Hindi totaling ONLY 305-350 words (roughly 9-10 Hindi words per beat, never 440+ word essays!).
STRICT RULES:
1. DO NOT invent a different story or change the plot/names/ending! Keep the EXACT rule, hero name/age, jokes, planted clue, climax twist (~75-80%), and 'Follow for more' ending from the PDF script.
2. CHARACTER VARIETY (CRITICAL): You MUST use '{assigned_hero}' as the lead character avatar in 'cast' (DO NOT reuse 'jax' on every video!) and pick fresh distinct supporting avatars from {sup_choices} + role specialists ('mayor', 'doctor_suit', 'principal', 'lunchlady', 'pizza_guy', 'dad_rain', 'grandma', 'teacher') from {VALID_AVATARS}.
3. Each beat's 'hi' MUST be natural, fluent conversational spoken Hindi (never broken mixed words like 'रोblox' — use 'रोब्लॉक्स' or 'Roblox').
4. FIRST 10-20 SECONDS (beats 0-4): 0-2s starts on the rule + clear early action at 'at':'w0'. Match camera shots purposefully to each narration line (wide to establish location, medium for action, close for emotions/listener reactions, ground for low-angle power, type='ots' for two-person dialogue, follow=true for moving characters, slow push for suspense). Avoid random camera shake on calm scenes.
5. Vary facial expressions thoughtfully across scenes from ('shock', 'scream', 'angry', 'sus', 'smug', 'grin', 'worried', 'dizzy', 'joy', 'sad', 'talk') + natural hand gestures and listener reactions.
6. REUSABLE TOWN CONTINUITY & LIGHTING: Keep connected beats in the SAME cohesive location from {VALID_SETS} (4-6 town locations per story, rather than switching sets every single line!). Use balanced lighting: "dusk" for golden-hour outdoor, "day" for clean daylight, soft indoor lights ("hall"/"room"/"interior"), cool blue "night"/"hall_night" only for night scenes, "fog" for misty scenes, and optional "weather": "rain"|"snow" where the story fits. Max 2 spaced "look":"aerial" establishing shots.
7. PHYSICAL ACTION SYNCHRONISATION: If a sentence uses a verb (run, jump, fall, hold, give, hug, sit, kick, pull, push, high_five, wave, hop, eat, ride), put matching 'do' action from {VALID_DO} with signature props from {VALID_PROPS} / {HAND_PROPS} where appropriate.
8. Set "music_drop": true ONLY on the 1 beat right before the ~78% twist beat. Include "highlight_yellow" (8-14 key story rule/twist/danger words to emphasize in clean yellow captions).
9. Clean click-worthy titles ONLY (no "(Script Progress ...)" text, no mixed "रोblox" typos!).

PDF SCRIPT #{entry['id']}: "{entry['title']}"
TEXT:
{entry['script_en']}

Return pure JSON matching:
{{
  "slug": "pdf_{entry['id']:02d}_...",
  "title": "...",
  "hi_title": "...",
  "description": "...",
  "hi_description": "...",
  "tags": ["shorts", "roblox", ...],
  "cast": {{"character_key": "avatar_from_list"}},
  "beats": [
    {{
      "text": "<=14 words English",
      "hi": "Natural spoken Hindi",
      "speaker": "narrator|mom|mayor|doctor|friend|kid",
      "emotion": "hook|excited|shock|panic|whisper|sad|question|normal",
      "set": "set_name",
      "look": null or "aerial",
      "place": {{"char_key": [x, y, yaw]}},
      "props": [{{"prop": "prop_name", "pos": [x, y, z], "scale": 1.3, "name": "label"}}],
      "do": [{{"who": "char_key", "do": "action", "face": "face_name", "at": "w0"}}],
      "shots": [{{"on": "char_key", "size": "wide|medium|close|xclose", "height": "ground|chest|high", "az": -25, "move": "push|pull|orbit|hold", "follow": false, "at": 0}}],
      "music_drop": false,
      "sfx": [["whoosh", "w0", 0.6]]
    }}
  ]
}}"""

    raw = _call_gemini_json(client, types, system_prompt, script_id)

    # Guarantee >= 355 spoken EN words and balanced 280-385 HI words (~95-115s at 1.0x speed)
    for _pass in range(3):
        beats_chk = raw.get("beats") or []
        en_wc = sum(len(str(b.get("text", "")).split()) for b in beats_chk)
        hi_wc = sum(len(str(b.get("hi", "")).split()) for b in beats_chk)
        if en_wc >= 355 and 275 <= hi_wc <= 390 and len(beats_chk) >= 28:
            break
        print(f"[pdf_director] Adjusting pace/word count (en={en_wc}, hi={hi_wc}, beats={len(beats_chk)})...", flush=True)
        extra_note = (
            "\nNOTE: This source script is short — expand the characters' physical reactions, "
            "bystander gasps, suspenseful build-up around the town rule, and twist reveal across "
            "35-38 beats so spoken English reaches 365-420 words (~95-115s) WITHOUT filler.\n"
            if en_wc < 355 else ""
        )
        expand_prompt = f"""Your previous JSON for PDF script #{entry['id']} ("{entry['title']}") had {en_wc} English words and {hi_wc} Hindi words across {len(beats_chk)} beats.
Keep ALL exact story events, planted clue, twist, and ending from the PDF script.{extra_note}
TARGET: 34-38 beats, 365-420 English words (<= 14 words per beat), and STRICTLY 300-355 punchy conversational Hindi words (so both English and Hindi finish smoothly in ~95-115 seconds at 1.0x speed).
Return the complete updated JSON in the exact same schema.

ORIGINAL PDF SCRIPT:
{entry['script_en']}

PREVIOUS JSON TO ADJUST:
{json.dumps(raw, ensure_ascii=False)}"""
        try:
            expanded = _call_gemini_json(client, types, expand_prompt, script_id)
            for meta_k in ("slug", "title", "hi_title", "description", "hi_description", "tags", "cast"):
                if not expanded.get(meta_k) and raw.get(meta_k):
                    expanded[meta_k] = raw[meta_k]
            new_en_wc = sum(len(str(b.get("text", "")).split()) for b in (expanded.get("beats") or []))
            if new_en_wc > en_wc or (new_en_wc >= 340 and len(expanded.get("beats") or []) >= 28):
                raw = expanded
        except Exception as exc:
            print(f"[pdf_director] Adjustment pass {_pass + 1} failed ({exc}); keeping current beats.", flush=True)
            break

    # Normalize cast avatars AND strictly rotate lead hero so consecutive videos never look identical
    cast = {}
    used_avatars: set[str] = set()
    role_defaults = {"mayor": "mayor", "doctor": "doctor_suit", "teacher": "teacher", "principal": "principal", "dad": "dad", "mom": "mom", "grandma": "grandma"}
    for idx_c, (ck, av) in enumerate((raw.get("cast") or {}).items()):
        ck_l = str(ck).lower()
        av_l = str(av).lower()
        if idx_c == 0:
            # Force rotated hero avatar for this script_id
            pick = assigned_hero
        elif ck_l in role_defaults and role_defaults[ck_l] not in used_avatars:
            pick = role_defaults[ck_l]
        elif av_l in VALID_AVATARS and av_l not in used_avatars:
            pick = av_l
        else:
            pool = [a for a in VALID_AVATARS if a not in used_avatars] or list(VALID_AVATARS)
            pick = pool[(sid_i + idx_c) % len(pool)]
        used_avatars.add(pick)
        cast[ck_l] = pick
    if not cast:
        cast = {"hero": assigned_hero, "friend": sup_choices[0] if sup_choices else "zoe", "mayor": "mayor"}

    raw_beats = raw.get("beats") or []
    aerial_cnt = [0]
    cleaned = []
    prev_s = None
    prev_l = None
    for i, b in enumerate(raw_beats):
        cb = _clean_beat(b, i, prev_s, len(raw_beats), aerial_cnt, prev_l)
        # Remap beat character keys cleanly against normalized cast
        first_c = next(iter(cast.keys()))
        remapped_place = {}
        for k, v in cb["place"].items():
            rk = k if k in cast else first_c
            remapped_place[rk] = v
        if not remapped_place:
            remapped_place[first_c] = [0.0, 0.5, 0.0]
        cb["place"] = remapped_place
        remapped_actors = list(remapped_place.keys())
        for d in cb["do"]:
            if d["who"] not in remapped_place:
                d["who"] = first_c
            if d["do"] in ("give", "hug", "high_five"):
                others_r = [a for a in remapped_actors if a != d["who"]]
                if not others_r:
                    d["do"] = "shock"
                    d.pop("to", None)
                elif d.get("to") not in remapped_place or d.get("to") == d["who"]:
                    d["to"] = others_r[0]
        for sh in cb["shots"]:
            if isinstance(sh.get("on"), str) and not sh["on"].startswith("prop:") and sh["on"] not in remapped_place:
                sh["on"] = first_c
        prev_s = cb["set"]
        prev_l = cb.get("look")
        cleaned.append(cb)

    slug = re.sub(r"[^a-z0-9_]", "_", raw.get("slug") or f"pdf_{entry['id']:02d}_{entry['title'].lower()}").strip("_")[:36]
    hl_red = [str(w).strip().lower() for w in (raw.get("highlight_red") or []) if str(w).strip()]
    hl_yellow = [str(w).strip().lower() for w in (raw.get("highlight_yellow") or []) if str(w).strip()]
    return {
        "pdf_script_id": int(entry["id"]),
        "slug": slug,
        "title": sanitize_title(str(raw.get("title") or entry["title"]), entry["title"], "en"),
        "hi_title": sanitize_title(str(raw.get("hi_title") or entry["title"]), entry["title"], "hi"),
        "description": sanitize_title(str(raw.get("description") or entry["title"]), entry["title"], "en"),
        "hi_description": sanitize_title(str(raw.get("hi_description") or entry["title"]), entry["title"], "hi"),
        "tags": list(raw.get("tags") or ["shorts", "roblox", "storytime", "hypevault"]),
        "cast": cast,
        "highlight_red": hl_red[:16],
        "highlight_yellow": hl_yellow[:20],
        "beats": cleaned,
    }
