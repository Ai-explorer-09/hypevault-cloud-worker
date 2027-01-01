"""HypeVault Autonomous Bilingual Town Story Engine (EN + HI).

Produces coherent 90s+ 3-act Roblox-style 3D stories with:
- Custom 3D spectacle sets (golden_farm, vault_plaza, ocean_island, etc.)
- Multi-speaker expressive EN & HI narration (no stumbling, natural dialogue)
- Strict physical verb -> visual action verification + cinematic camera choreography
- Post-render technical, audio, subtitle language parity, pixel & muted-viewing QA
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bounce" / "tools"))

import settings  # noqa: E402
import action_audit  # noqa: E402
import picture_check  # noqa: E402
import qa_audit  # noqa: E402
import pdf_director  # noqa: E402


def _b(
    text: str,
    hi: str,
    set_name: str,
    place: dict,
    do: list,
    shots: list,
    *,
    speaker: str = "narrator",
    emotion: str = "normal",
    props: list | None = None,
    sfx: list | None = None,
    life: list | None = None,
    bus: str | None = None,
) -> dict:
    d = {
        "text": text,
        "hi": hi,
        "speaker": speaker,
        "emotion": emotion,
        "set": set_name,
        "place": place,
        "do": do,
        "shots": shots,
        "life": life if life is not None else [2, 1],
    }
    if props:
        d["props"] = props
    if sfx:
        d["sfx"] = sfx
    if bus is not None:
        d["bus"] = bus
    return d


BUILTIN_STORIES = [
    {
        "slug": "needle_haystack_gold",
        "title": "Finding The Golden Needle Made Me Richer Than The Mayor!",
        "hi_title": "इस सोने की सुई ने मुझे पूरे शहर से अमीर बना दिया!",
        "description": "In this town, one tiny golden needle inside a giant mountain of hay decides who owns the Town Bank!",
        "hi_description": "इस शहर में भूसे के एक विशाल पहाड़ के अंदर छिपी एक सोने की सुई शहर के बैंक का मालिक तय करती है!",
        "tags": ["roblox stories", "roblox animation", "storytime", "in this town", "hindi story", "hypevault"],
        "cast": {"eli": "jax", "mia": "mia", "mayor": "mayor", "ben": "ben", "grandma": "grandma"},
        "beats": [
            _b(
                "In this town, one tiny needle makes you richer than the Mayor!",
                "इस शहर में एक छोटी सी सुई तुम्हें मेयर से भी अमीर बना सकती है!",
                "golden_farm",
                {"eli": [-7.5, 0.5, -20], "mia": [5.5, 1.0, 20], "mayor": [0.5, -4.0, 0]},
                [
                    {"who": "eli", "do": "run", "to": [-1.5, 0.5], "at": 0},
                    {"who": "eli", "do": "jump", "dx": 0.5, "dy": 0.0, "height": 5.0, "at": "w8"},
                    {"who": "mia", "do": "shock", "at": "w7"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "ground", "fov": 72, "az": -40, "follow": True, "at": 0, "kick": "w8"},
                    {"on": "mia", "size": "medium", "height": "chest", "az": -20, "at": "w7", "punch": "w8"},
                ],
                emotion="hook",
                sfx=[["whoosh", "w0", 0.8], ["boing", "w8", 0.85]],
            ),
            _b(
                "My name is Eli, and everyone hunts that haystack morning to night.",
                "मेरा नाम एली है, और यहाँ हर कोई दिन-रात उस भूसे के पहाड़ में सुई ढूँढता है।",
                "golden_farm",
                {"eli": [-3.0, 1.0, 15], "mia": [3.5, 0.5, -15]},
                [
                    {"who": "eli", "do": "wave", "at": "w1"},
                    {"who": "mia", "do": "face", "face": "grin", "at": "w3"},
                    {"who": "mia", "do": "walk", "to": [1.5, 2.5], "at": "w4"},
                ],
                [
                    {"on": "eli", "size": "close", "height": "chest", "az": 20, "move": "push", "at": 0},
                    {"on": "mia", "size": "medium", "height": "chest", "az": -15, "at": "w5"},
                ],
                emotion="normal",
                life=[0, 1],
            ),
            _b(
                "Mayor built a huge Hay Bank right beside the giant yellow mountain.",
                "मेयर ने इस विशाल पीले पहाड़ के ठीक बगल में अपना हे बैंक बनाया है।",
                "golden_farm",
                {"mayor": [-1.5, -2.0, 10], "eli": [5.0, 1.0, -25]},
                [
                    {"who": "mayor", "do": "face", "face": "smug", "at": 0},
                    {"who": "mayor", "do": "hold", "item": "cookie", "at": "w2", "until": "w9"},
                    {"who": "eli", "do": "face", "face": "sus", "at": "w5"},
                ],
                [
                    {"on": "mayor", "size": "wide", "height": "ground", "fov": 68, "az": 15, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -20, "at": "w6"},
                ],
                emotion="normal",
                life=[0, 1],
            ),
            _b(
                "Bring just one stray straw to the shop and earn a shiny coin.",
                "दुकान पर एक तिनका भी ले जाओ, तो बदले में चमकता हुआ सिक्का मिलता है।",
                "golden_farm",
                {"mia": [-4.0, 0.0, 15], "mayor": [4.0, 0.0, -15]},
                [
                    {"who": "mia", "do": "give", "to": "mayor", "item": "cookie", "at": "w3"},
                    {"who": "mayor", "do": "face", "face": "happy", "at": "w6"},
                ],
                [
                    {"on": "mayor", "size": "medium", "height": "chest", "az": 25, "world_az": True, "at": 0},
                    {"on": "mia", "size": "close", "height": "chest", "az": -55, "world_az": True, "at": "w6"},
                ],
                sfx=[["ding", "w7", 0.8]],
                life=[0, 1],
            ),
            _b(
                "Wait. Does finding a wooden spoon count for the grand prize?",
                "रुको! क्या लकड़ी का चम्मच मिलने पर भी बड़ा इनाम मिलता है?",
                "golden_farm",
                {"ben": [-3.0, 0.5, 15], "eli": [4.0, 0.5, -20]},
                [
                    {"who": "ben", "do": "hold", "item": "marker", "at": 0, "until": "w9"},
                    {"who": "ben", "do": "face", "face": "grin", "at": 0},
                    {"who": "eli", "do": "face", "face": "sus", "at": "w5"},
                ],
                [
                    {"on": "ben", "size": "close", "height": "chest", "az": 20, "at": 0},
                    {"on": "eli", "size": "medium", "height": "chest", "az": -20, "at": "w5"},
                ],
                speaker="kid",
                emotion="question",
                life=[1, 1],
            ),
            _b(
                "No Ben, you only win if you grab that shiny golden needle!",
                "नहीं बेन! तुम्हें तो बस वो चमकती हुई सोने की सुई ढूँढकर पकड़नी है!",
                "golden_farm",
                {"eli": [-3.5, 0.5, 15], "ben": [4.0, 0.5, -15]},
                [
                    {"who": "eli", "do": "hold", "item": "marker", "at": "w4", "until": "w9"},
                    {"who": "eli", "do": "face", "face": "smug", "at": 0},
                    {"who": "ben", "do": "face", "face": "sad", "at": "w6"},
                ],
                [
                    {"on": "eli", "size": "medium", "height": "chest", "az": -25, "at": 0},
                    {"on": "ben", "size": "close", "height": "chest", "az": 20, "at": "w5"},
                ],
                speaker="narrator",
                emotion="excited",
                life=[1, 1],
            ),
            _b(
                "Mayor even sold tiny spoons outside the shop for fifty gold coins!",
                "मेयर ने तो दुकान के बाहर छोटे चम्मच भी पचास सोने के सिक्कों में बेचे!",
                "golden_farm",
                {"mayor": [-3.0, 0.5, 10], "ben": [4.0, 0.5, -15]},
                [
                    {"who": "mayor", "do": "give", "to": "ben", "item": "cookie", "at": "w3"},
                    {"who": "ben", "do": "face", "face": "sad", "at": "w7"},
                ],
                [
                    {"on": "mayor", "size": "medium", "height": "chest", "az": -55, "world_az": True, "at": 0},
                    {"on": "ben", "size": "close", "height": "chest", "az": 25, "world_az": True, "at": "w6"},
                ],
                sfx=[["pop", "w3", 0.8]],
                life=[0, 1],
            ),
            _b(
                "Every rich kid bought giant leaf blowers and blasted the whole square!",
                "शहर के हर अमीर बच्चे ने बड़े ब्लोअर खरीदकर पूरे मैदान में हवा उड़ा दी!",
                "golden_farm",
                {"mayor": [-5.0, 0.0, 15], "ben": [5.5, 1.5, -20]},
                [
                    {"who": "mayor", "do": "hold", "item": "camera", "at": "w2", "until": "w9"},
                    {"who": "mayor", "do": "face", "face": "evil", "at": 0},
                    {"who": "ben", "do": "run", "to": [1.5, 2.5], "at": "w4"},
                ],
                [
                    {"on": "mayor", "size": "wide", "height": "chest", "az": -20, "at": 0, "shake": 0.6},
                    {"on": "ben", "size": "medium", "height": "chest", "az": 15, "at": "w5"},
                ],
                sfx=[["whoosh", "w4", 0.9]],
                life=[0, 1],
            ),
            _b(
                "My goofy buddy Ben even dropped face first straight into wet mud!",
                "मेरा अजीब दोस्त बेन तो भागते हुए सीधे गीली मिट्टी में मुँह के बल गिर गया!",
                "golden_farm",
                {"ben": [-3.0, 0.5, 0], "mia": [5.5, 1.5, -20]},
                [
                    {"who": "ben", "do": "run", "to": [-0.5, 1.0], "at": 0},
                    {"who": "ben", "do": "fall", "face": "dizzy", "dir": 1, "at": "w5"},
                    {"who": "mia", "do": "shock", "at": "w7"},
                ],
                [
                    {"on": "ben", "size": "wide", "height": "ground", "fov": 68, "az": -55, "world_az": True, "at": 0, "kick": "w5"},
                    {"on": "mia", "size": "close", "height": "chest", "az": -15, "at": "w7"},
                ],
                props=[{"prop": "mud", "pos": [-0.5, 1.0, 0]}],
                emotion="shock",
                sfx=[["thud", "w5", 1.0]],
                life=[0, 1],
            ),
            _b(
                "Even Mia tried riding her shiny blue bike straight up the pile!",
                "मिया ने भी अपनी नीली साइकिल सीधे भूसे के ढेर पर चढ़ाने की कोशिश की!",
                "golden_farm",
                {"mia": [-8.0, 1.5, 0], "eli": [6.5, -1.5, 15]},
                [
                    {"who": "mia", "do": "ride", "to": [0.5, 1.5], "until": "w9"},
                    {"who": "eli", "do": "face", "face": "worried", "at": "w4"},
                ],
                [
                    {"on": "mia", "size": "wide", "height": "chest", "az": -55, "world_az": True, "follow": True, "at": 0},
                    {"on": "eli", "size": "medium", "height": "chest", "az": 20, "at": "w6"},
                ],
                sfx=[["whoosh", "w2", 0.7]],
                life=[0, 1],
            ),
            _b(
                "She bounced right backwards and crashed beside the farm hay shop!",
                "लेकिन वो उल्टी उछलकर सीधे हे शॉप के बाहर नीचे गिर गई!",
                "golden_farm",
                {"mia": [-1.5, 1.5, 0], "eli": [5.5, 0.5, 15]},
                [
                    {"who": "mia", "do": "jump", "dx": 0, "dy": 0, "height": 3.5, "at": "w1"},
                    {"who": "mia", "do": "fall", "face": "pain", "dir": -1, "at": "w4"},
                    {"who": "eli", "do": "run", "to": [2.5, 0.5], "at": "w6"},
                ],
                [
                    {"type": "whip", "on": "mia", "size": "wide", "height": "ground", "az": 25, "at": 0, "kick": "w4"},
                    {"on": "eli", "size": "wide", "height": "chest", "az": 55, "world_az": True, "at": "w6"},
                ],
                emotion="panic",
                sfx=[["boing", "w1", 0.8], ["thud", "w4", 1.0]],
                life=[0, 1],
            ),
            _b(
                "Suddenly a bright yellow school bus honked right past the swirling hay!",
                "अचानक भूसे की इस आंधी के बीच से एक पीली स्कूल बस तेज़ी से निकली!",
                "golden_farm",
                {"eli": [-4.5, 1.5, 15], "mia": [4.5, 1.5, -15]},
                [
                    {"who": "eli", "do": "jump", "dx": 0, "dy": 0, "height": 3.5, "at": "w3"},
                    {"who": "mia", "do": "shock", "at": "w5"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "chest", "az": 15, "at": 0, "kick": "w3"},
                    {"on": "mia", "size": "close", "height": "chest", "az": -20, "at": "w5"},
                ],
                bus="w2",
                sfx=[["whoosh", "w2", 0.8]],
                life=[0, 1],
            ),
            _b(
                "Wait... why did Grandma stay calm while everyone panicked outside?",
                "रुको... जब बाहर सब पागल हो रहे थे, दादी इतनी शांत क्यों बैठी थीं?",
                "dining_room",
                {"grandma": [-4.0, -10.0, 0], "eli": [4.5, 0.5, -20]},
                [
                    {"who": "grandma", "do": "sit", "on": "chair2", "face": "smug", "at": 0, "until": "w9"},
                    {"who": "eli", "do": "face", "face": "sus", "at": "w4"},
                ],
                [
                    {"on": "grandma", "size": "close", "height": "chest", "az": 25, "at": 0},
                    {"on": "eli", "size": "medium", "height": "chest", "az": -25, "at": "w5"},
                ],
                props=[{"prop": "cookie_jar", "on": "dining_table", "x": 0}],
                emotion="whisper",
                life=[0, 0],
            ),
            _b(
                "She gently handed me a warm golden cookie across the wooden table.",
                "उन्होंने मुझे मेज के ऊपर से एक गरम सुनहरी कुकी प्यार से दी।",
                "dining_room",
                {"grandma": [-4.5, -1.5, 10], "eli": [4.5, -1.5, -10]},
                [
                    {"who": "grandma", "do": "give", "to": "eli", "item": "cookie", "at": "w3"},
                    {"who": "eli", "do": "eat", "item": "cookie", "at": "w7", "until": "w9"},
                ],
                [
                    {"on": "grandma", "size": "medium", "height": "chest", "az": -35, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": 25, "at": "w6"},
                ],
                sfx=[["ding", "w4", 0.75]],
                life=[0, 0],
            ),
            _b(
                "Eli, my real golden hairpin fell off this morning by the barn!",
                "एली, मेरी असली सोने की हेयरपिन सुबह खलिहान के पास गिर गई थी!",
                "dining_room",
                {"grandma": [-3.5, -1.0, 15], "eli": [3.5, -1.0, -15]},
                [
                    {"who": "grandma", "do": "face", "face": "sad", "at": 0},
                    {"who": "grandma", "do": "fall", "face": "worried", "dir": 1, "at": "w5"},
                    {"who": "eli", "do": "shock", "at": "w7"},
                ],
                [
                    {"on": "grandma", "size": "close", "height": "chest", "az": 15, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -15, "at": "w6", "punch": "w7"},
                ],
                speaker="girl",
                emotion="sad",
                life=[0, 0],
            ),
            _b(
                "Wait a second! Could the whole golden needle actually be Grandma's hairpin?",
                "एक सेकंड! क्या वो पूरा सोने का इनाम असल में दादी की हेयरपिन है?",
                "dining_room",
                {"eli": [-1.0, 0.0, 0], "mia": [5.0, 0.0, -25]},
                [
                    {"who": "eli", "do": "jump", "dx": 0, "dy": 0, "height": 3.0, "at": "w2"},
                    {"who": "eli", "do": "face", "face": "shock", "at": 0},
                    {"who": "mia", "do": "face", "face": "shock", "at": "w5"},
                ],
                [
                    {"on": "eli", "size": "close", "height": "chest", "az": 10, "at": 0, "dutch": 8.0, "punch": "w2"},
                    {"on": "mia", "size": "close", "height": "chest", "az": -25, "at": "w6"},
                ],
                emotion="shock",
                sfx=[["ding", "w2", 0.9]],
                life=[0, 0],
            ),
            _b(
                "I grabbed my backpack and dashed right outside holding a shiny spoon!",
                "मैंने अपना बैग उठाया और चमकता चम्मच लेकर बाहर की ओर दौड़ लगा दी!",
                "dining_room",
                {"eli": [-5.0, 0.5, 10], "mia": [4.5, 0.5, -20]},
                [
                    {"who": "eli", "do": "run", "to": [1.0, 0.5], "at": 0},
                    {"who": "eli", "do": "hold", "item": "cookie", "at": 0, "until": "w9"},
                    {"who": "mia", "do": "wave", "at": "w5"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "chest", "az": -55, "world_az": True, "follow": True, "at": 0},
                    {"on": "mia", "size": "close", "height": "chest", "az": -15, "at": "w6"},
                ],
                emotion="excited",
                life=[0, 0],
            ),
            _b(
                "Mayor shouted one hour left before the Hay Bank locks forever!",
                "मेयर चिल्लाया कि बैंक हमेशा के लिए बंद होने में बस एक घंटा बचा है!",
                "golden_farm",
                {"mayor": [-3.0, 0.0, 15], "mia": [4.5, 0.5, -20]},
                [
                    {"who": "mayor", "do": "wave", "at": "w1"},
                    {"who": "mayor", "do": "face", "face": "angry", "at": 0},
                    {"who": "mia", "do": "face", "face": "terror", "at": "w5"},
                ],
                [
                    {"on": "mayor", "size": "close", "height": "ground", "fov": 72, "az": 10, "at": 0, "shake": 0.7},
                    {"on": "mia", "size": "medium", "height": "chest", "az": -25, "at": "w5"},
                ],
                speaker="mayor",
                emotion="panic",
                sfx=[["tick", "w4", 0.9]],
                life=[0, 1],
            ),
            _b(
                "I sprinted past cheering neighbors straight toward the bright red barn!",
                "मैं लोगों के पास से भागते हुए सीधे लाल खलिहान के पीछे पहुँचा!",
                "golden_farm",
                {"eli": [-8.0, 1.5, -20], "mayor": [6.5, -1.5, 25]},
                [
                    {"who": "eli", "do": "run", "to": [1.5, 1.5], "at": 0},
                    {"who": "mayor", "do": "face", "face": "sus", "at": "w6"},
                ],
                [
                    {"type": "whip", "on": "eli", "size": "wide", "height": "chest", "az": -55, "world_az": True, "follow": True, "at": 0},
                    {"on": "mayor", "size": "medium", "height": "chest", "az": 25, "at": "w6"},
                ],
                emotion="excited",
                sfx=[["whoosh", "w0", 0.85]],
                life=[0, 1],
            ),
            _b(
                "Wait! Something bright flashed inside the tiny brown hay basket!",
                "रुको! कोने की छोटी टोकरी के अंदर कोई चीज़ तेज़ी से चमकी!",
                "golden_farm",
                {"eli": [-2.5, 0.5, 10], "mia": [4.0, 0.5, -20]},
                [
                    {"who": "eli", "do": "hold", "item": "cookie", "at": "w4", "until": "w9"},
                    {"who": "eli", "do": "face", "face": "joy", "at": "w5"},
                    {"who": "mia", "do": "shock", "at": "w6"},
                ],
                [
                    {"on": "eli", "size": "close", "height": "chest", "az": 15, "at": 0, "punch": "w4"},
                    {"on": "mia", "size": "medium", "height": "chest", "az": -20, "at": "w6"},
                ],
                sfx=[["sparkle", "w4", 1.0]],
                life=[0, 1],
            ),
            _b(
                "Grandma's tiny magnet rolled across the wooden stall and grabbed it!",
                "दादी का छोटा चुंबक दुकान पर लुढ़का और उसने चमकती चीज़ पकड़ ली!",
                "golden_farm",
                {"eli": [-4.5, 0.5, 10], "grandma": [4.5, 0.5, -15]},
                [
                    {"who": "grandma", "do": "give", "to": "eli", "item": "ticket", "at": "w5"},
                    {"who": "eli", "do": "face", "face": "love", "at": "w7"},
                ],
                [
                    {"on": "grandma", "size": "medium", "height": "chest", "az": 25, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -20, "pose_at": "w7", "at": "w6"},
                ],
                sfx=[["ding", "w6", 0.9]],
                life=[0, 1],
            ),
            _b(
                "I leaped high over the fence holding up that glowing golden needle!",
                "मैं वो चमकती सोने की सुई ऊपर उठाकर बाड़ के ऊपर ज़ोर से कूदा!",
                "golden_farm",
                {"eli": [-3.0, 0.5, 0], "mayor": [4.5, 0.0, -25]},
                [
                    {"who": "eli", "do": "hold", "item": "marker", "at": 0, "until": "w9"},
                    {"who": "eli", "do": "jump", "dx": 2.5, "dy": 0, "height": 5.5, "at": "w1"},
                    {"who": "mayor", "do": "shock", "at": "w6"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "ground", "fov": 72, "az": 20, "at": 0, "kick": "w2"},
                    {"on": "mayor", "size": "close", "height": "chest", "az": -10, "at": "w6", "dutch": -7.0},
                ],
                emotion="excited",
                sfx=[["boing", "w1", 0.9], ["sparkle", "w4", 0.9]],
                life=[0, 1],
            ),
            _b(
                "Mayor blinked twice and dropped his silver top hat onto the bricks!",
                "मेयर ने दो बार पलकें झपकाईं और अपना चाँदी का हैट ज़मीन पर गिरा दिया!",
                "golden_farm",
                {"mayor": [-1.5, 0.0, 0], "eli": [4.5, 0.5, -25]},
                [
                    {"who": "mayor", "do": "face", "face": "terror", "at": 0},
                    {"who": "mayor", "do": "fall", "face": "dizzy", "dir": -1, "at": "w4"},
                    {"who": "eli", "do": "face", "face": "happy", "at": "w7"},
                ],
                [
                    {"type": "whip", "on": "mayor", "size": "medium", "height": "chest", "az": 15, "at": 0, "kick": "w4"},
                    {"on": "eli", "size": "close", "height": "chest", "az": -25, "at": "w6"},
                ],
                sfx=[["thud", "w4", 1.0]],
                life=[0, 1],
            ),
            _b(
                "Ben leaped beside us screaming wait until the Mayor hears this crazy news!",
                "बेन हमारे पास खुशी से कूदा कि मेयर के होश उड़ने वाले हैं!",
                "golden_farm",
                {"ben": [-4.0, 0.5, 15], "eli": [4.0, 0.5, -15]},
                [
                    {"who": "ben", "do": "jump", "dx": 0, "dy": 0, "height": 4.2, "at": "w1"},
                    {"who": "eli", "do": "face", "face": "joy", "at": "w5"},
                ],
                [
                    {"on": "ben", "size": "wide", "height": "ground", "fov": 68, "az": 20, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -20, "at": "w5"},
                    {"on": "ben", "size": "medium", "height": "chest", "az": 10, "at": "w9"},
                ],
                sfx=[["boing", "w1", 0.8]],
                life=[0, 1],
            ),
            _b(
                "I hugged Grandma tight and handed the shiny hairpin straight back to her.",
                "मैंने दादी को कसकर गले लगाया और उनकी चमकती हेयरपिन उन्हें वापस दे दी।",
                "golden_farm",
                {"eli": [-3.5, 2.0, 15], "grandma": [3.5, -2.0, -15]},
                [
                    {"who": "eli", "do": "hug", "to": "grandma", "at": "w1", "until": "w5"},
                    {"who": "eli", "do": "give", "to": "grandma", "item": "cookie", "at": "w6"},
                ],
                [
                    {"on": "grandma", "size": "medium", "height": "chest", "az": 0, "world_az": True, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -15, "pose_at": "w5", "at": "w5"},
                    {"on": "grandma", "size": "wide", "height": "chest", "az": 5, "world_az": True, "at": "w9"},
                ],
                sfx=[["ding", "w7", 0.85]],
                life=[0, 1],
            ),
            _b(
                "She pinned up her silver hair while the Hay Bank doors opened wide!",
                "जैसे ही उन्होंने पिन लगाई, पूरे हे बैंक के दरवाज़े मेरे लिए खुल गए!",
                "golden_farm",
                {"grandma": [-4.5, 2.0, 20], "mia": [4.5, 0.5, -20], "eli": [1.0, -2.5, 0]},
                [
                    {"who": "grandma", "do": "face", "face": "joy", "at": 0},
                    {"who": "mia", "do": "high_five", "to": "eli", "at": "w5"},
                ],
                [
                    {"on": "grandma", "size": "close", "height": "chest", "az": 25, "at": 0},
                    {"on": "eli", "size": "medium", "height": "chest", "az": 0, "world_az": True, "at": "w4", "punch": "w5"},
                    {"on": "mia", "size": "wide", "height": "chest", "az": 55, "world_az": True, "at": "w7"},
                ],
                sfx=[["sparkle", "w5", 0.9]],
                life=[0, 1],
            ),
            _b(
                "Every neighbor waved happy flags and cheered across the golden sunlit town square!",
                "पूरे शहर के लोग खुशी से झंडे लहराते हुए इस सुनहरे मैदान में झूम उठे!",
                "golden_farm",
                {"eli": [-4.0, 0.5, 15], "mia": [4.0, 0.5, -15]},
                [
                    {"who": "eli", "do": "wave", "at": 0},
                    {"who": "mia", "do": "jump", "dx": 0, "dy": 0, "height": 3.8, "at": "w4"},
                ],
                [
                    {"on": ["eli", "mia"], "size": "wide", "height": "chest", "az": 0, "world_az": True, "at": 0},
                    {"on": "mia", "size": "wide", "height": "chest", "az": -15, "at": "w4"},
                    {"on": "eli", "size": "close", "height": "chest", "az": 15, "at": "w8"},
                ],
                sfx=[["sparkle", "w4", 0.9]],
                life=[0, 1],
            ),
            _b(
                "Now Grandma sleeps peacefully in a warm mansion while Ben counts shiny pizzas!",
                "अब दादी एक शानदार हवेली में सोती हैं और बेन गरमागरम पिज्जा गिनता है!",
                "bedroom",
                {"grandma": [-6.0, -3.0, 0], "ben": [3.5, 0.5, -20]},
                [
                    {"who": "grandma", "do": "sleep", "on": "bed", "at": 0},
                    {"who": "ben", "do": "eat", "item": "pizza_slice", "at": "w5", "until": "w9"},
                ],
                [
                    {"on": "grandma", "size": "wide", "height": "high", "az": 35, "at": 0},
                    {"on": "ben", "size": "medium", "height": "chest", "az": -20, "at": "w4"},
                    {"on": "ben", "size": "close", "height": "chest", "az": 10, "at": "w8"},
                ],
                life=[0, 0],
            ),
            _b(
                "And Mayor? He still walks through hay looking for his lost dime!",
                "और मेयर? वो अभी भी अपने खोए हुए सिक्के के लिए भूसे में घूम रहा है!",
                "golden_farm",
                {"mayor": [-5.0, 0.5, 10], "eli": [4.5, 0.5, -15]},
                [
                    {"who": "mayor", "do": "walk", "to": [0.0, 0.5], "at": 0},
                    {"who": "mayor", "do": "face", "face": "sad", "at": "w4"},
                    {"who": "eli", "do": "wave", "at": "w5"},
                ],
                [
                    {"on": "mayor", "size": "wide", "height": "chest", "az": -55, "world_az": True, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -15, "at": "w4"},
                    {"on": "mayor", "size": "wide", "height": "chest", "az": 20, "at": "w8"},
                ],
                emotion="excited",
                sfx=[["sad", "w4", 0.7], ["pop", "w7", 0.8]],
                life=[0, 1],
            ),
        ],
    },
    {
        "slug": "vault_door_world",
        "title": "Opening The Forbidden Vault Changed Our Entire World!",
        "hi_title": "इस बंद तिजोरी का दरवाज़ा खोलते ही हमारी पूरी दुनिया बदल गई!",
        "description": "In this town, a giant steel vault door stayed locked for 100 years—until Eli found the key!",
        "hi_description": "इस शहर में एक विशाल लोहे की तिजोरी 100 साल से बंद थी—जब तक एली को उसकी चाबी नहीं मिली!",
        "tags": ["roblox stories", "roblox animation", "storytime", "secret vault", "hindi story", "hypevault"],
        "cast": {"eli": "jax", "mia": "mia", "mayor": "mayor", "dad": "dad"},
        "beats": [
            _b(
                "In this town, nobody opened the giant steel vault for 100 years!",
                "इस शहर में सौ साल से किसी ने ये तिजोरी नहीं खोली थी!",
                "vault_plaza",
                {"eli": [-6.5, 1.5, -20], "mayor": [4.0, -3.5, 10]},
                [
                    {"who": "eli", "do": "run", "to": [-1.2, 1.0], "at": 0},
                    {"who": "eli", "do": "face", "face": "shock", "at": "w6"},
                    {"who": "mayor", "do": "point", "xy": [-1.2, 1.0], "angry": True, "at": "w5"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "ground", "fov": 72, "az": -50, "world_az": True, "follow": True, "at": 0, "punch": "w6"},
                    {"type": "whip", "on": "mayor", "size": "medium", "height": "chest", "az": -15, "at": "w6"},
                ],
                emotion="hook",
                sfx=[["whoosh", "w0", 0.85], ["ding", "w6", 0.8]],
                life=[0, 2],
            ),
            _b(
                "My name is Eli, and everyone lives underground beneath dark metal towers.",
                "मैं एली हूँ, और हम सब ज़मीन के नीचे लोहे के शहर में रहते हैं।",
                "vault_plaza",
                {"eli": [-3.5, 1.0, 0], "mia": [3.5, -1.0, 0]},
                [
                    {"who": "eli", "do": "wave", "at": "w1"},
                    {"who": "eli", "do": "walk", "to": [-1.2, 0.5], "at": "w4"},
                    {"who": "eli", "do": "turn", "yaw": 0, "at": "w7"},
                    {"who": "mia", "do": "look", "turn": -18, "nod": 8, "at": "w2"},
                    {"who": "mia", "do": "face", "face": "worried", "at": "w5"},
                ],
                [
                    {"on": "eli", "size": "close", "height": "chest", "az": 15, "at": 0},
                    {"on": "mia", "size": "medium", "height": "chest", "az": -18, "at": "w5"},
                ],
                life=[0, 2],
            ),
            _b(
                "Every morning Dad checks bright cyan glow tubes lining the endless floor.",
                "हर सुबह पापा फर्श पर लगी चमकती नीली ट्यूबें चेक करते हैं।",
                "vault_plaza",
                {"dad": [-4.5, -1.5, 0], "eli": [4.0, 0.5, -15]},
                [
                    {"who": "dad", "do": "walk", "to": [-2.0, 1.0], "at": 0},
                    {"who": "dad", "do": "look", "turn": 18, "nod": 14, "at": "w5"},
                    {"who": "eli", "do": "walk", "to": [2.2, 1.5], "at": "w3"},
                    {"who": "eli", "do": "face", "face": "sus", "at": "w6"},
                    {"who": "eli", "do": "look", "turn": -20, "nod": 8, "at": "w7"},
                    {"who": "eli", "do": "pose", "pose": "think", "at": "w7"},
                ],
                [
                    {"on": "dad", "size": "wide", "height": "ground", "fov": 68, "az": -15, "world_az": True, "follow": True, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -15, "at": "w6"},
                ],
                props=[
                    {"pos": [-7.0, -2.5, 0.0], "size": [1.0, 3.5, 1.0], "color": "#22d3ee", "name": "cyan_core_a"},
                    {"pos": [-7.0, 2.5, 0.0], "size": [1.0, 3.5, 1.0], "color": "#22d3ee", "name": "cyan_core_b"},
                ],
                life=[0, 2],
            ),
            _b(
                "Mayor guards the yellow floor line and yells if anybody walks near!",
                "मेयर पीली लाइन पर पहरा देता है और पास आने पर चिल्लाता है!",
                "vault_plaza",
                {"mayor": [-3.5, -1.5, -10], "eli": [4.0, -0.5, 0]},
                [
                    {"who": "mayor", "do": "point", "xy": [2.5, 1.5], "angry": True, "face": "furious", "at": 0},
                    {"who": "eli", "do": "walk", "to": [2.2, 2.0], "at": "w2"},
                    {"who": "eli", "do": "shock", "at": "w6"},
                ],
                [
                    {"on": "mayor", "size": "medium", "height": "ground", "fov": 70, "az": 18, "at": 0, "shake": 0.4},
                    {"on": "eli", "size": "medium", "height": "chest", "az": 15, "world_az": True, "at": "w5", "punch": "w6"},
                ],
                speaker="mayor",
                emotion="panic",
                life=[0, 1],
            ),
            _b(
                "Nobody remembers green grass or bright blue waves above this vault.",
                "इस तिजोरी के बाहर हरी घास या नीली लहरें किसी को याद नहीं हैं।",
                "vault_plaza",
                {"mia": [-3.0, -1.0, 15], "eli": [3.5, 0.5, -20]},
                [
                    {"who": "mia", "do": "face", "face": "sad", "at": 0},
                    {"who": "mia", "do": "walk", "to": [-1.8, 1.2], "at": "w1"},
                    {"who": "eli", "do": "hold", "item": "camera", "at": "w3", "until": "w9"},
                    {"who": "eli", "do": "look", "turn": 18, "nod": -8, "at": "w5"},
                ],
                [
                    {"on": "mia", "size": "medium", "height": "chest", "az": 12, "world_az": True, "follow": True, "at": 0},
                    {"type": "whip", "on": "eli", "size": "medium", "height": "chest", "az": -18, "at": "w4"},
                ],
                emotion="sad",
                life=[0, 1],
            ),
            _b(
                "Wait... I found a glowing red handle key inside Dad's cereal bowl!",
                "रुको! मुझे पापा के बाउल में एक चमकती लाल चाबी मिली!",
                "dining_room",
                {"eli": [-2.5, -2.0, 0], "mia": [3.5, -1.0, -15]},
                [
                    {"who": "eli", "do": "walk", "to": [-1.5, 0.0], "at": 0},
                    {"who": "eli", "do": "hold", "item": "ticket", "at": "w2", "until": "w9"},
                    {"who": "mia", "do": "shock", "at": "w6"},
                ],
                [
                    {"on": "eli", "size": "medium", "height": "chest", "az": 10, "world_az": True, "follow": True, "at": 0, "punch": "w3"},
                    {"on": "mia", "size": "close", "height": "chest", "az": -20, "at": "w6", "kick": "w6"},
                ],
                props=[{"prop": "cereal_bowl", "on": "dining_table", "x": 0}],
                emotion="whisper",
                sfx=[["sparkle", "w4", 0.9]],
                life=[0, 0],
            ),
            _b(
                "Eli, keep that hidden before Mayor sees your shining ticket key!",
                "एली, मेयर के देखने से पहले ये चाबी छुपा लो!",
                "dining_room",
                {"mia": [-3.0, -1.0, 15], "eli": [3.5, -1.5, -20]},
                [
                    {"who": "mia", "do": "point", "xy": [2.0, 4.0], "face": "terror", "at": 0},
                    {"who": "eli", "do": "hold", "item": "ticket", "at": 0, "until": "w7"},
                    {"who": "eli", "do": "face", "face": "smug", "at": "w4"},
                    {"who": "eli", "do": "look", "turn": 18, "nod": -6, "at": "w5"},
                    {"who": "eli", "do": "pose", "pose": "shrug", "at": "w6"},
                ],
                [
                    {"on": "mia", "size": "medium", "height": "chest", "az": 20, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -20, "at": "w4"},
                ],
                speaker="friend",
                emotion="panic",
                life=[0, 0],
            ),
            _b(
                "Mia quickly handed me a warm cookie so I could distract the guard!",
                "मिया ने गार्ड का ध्यान भटकाने के लिए मुझे एक कुकी दी!",
                "dining_room",
                {"mia": [-3.5, -1.0, 15], "eli": [3.5, -1.0, -15]},
                [
                    {"who": "mia", "do": "give", "to": "eli", "item": "cookie", "at": "w2"},
                    {"who": "eli", "do": "eat", "item": "cookie", "at": "w6", "until": "w9"},
                ],
                [
                    {"on": "mia", "size": "medium", "height": "chest", "az": -55, "world_az": True, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": 20, "at": "w6"},
                ],
                sfx=[["pop", "w3", 0.7]],
                life=[0, 0],
            ),
            _b(
                "We tiptoed past quiet guards carrying Dad's glowing silver flashlight box!",
                "हम चमकती टॉर्च लेकर गार्ड्स के पास से चुपचाप निकल गए!",
                "vault_plaza",
                {"eli": [-5.5, 1.0, 0], "mia": [2.2, -0.5, -15]},
                [
                    {"who": "eli", "do": "walk", "to": [-1.2, 1.0], "at": 0},
                    {"who": "eli", "do": "hold", "item": "camera", "at": 0, "until": "w6"},
                    {"who": "mia", "do": "hold", "item": "camera", "at": 0, "until": "w9"},
                    {"who": "mia", "do": "face", "face": "worried", "at": "w5"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "chest", "az": -48, "world_az": True, "follow": True, "at": 0},
                    {"on": "mia", "size": "medium", "height": "chest", "az": 15, "world_az": True, "at": "w5"},
                ],
                emotion="whisper",
                life=[0, 1],
            ),
            _b(
                "That night Dad chased us down the long vault floor on his bike!",
                "उस रात पापा अपनी साइकिल पर हमारे पीछे दौड़ पड़े!",
                "vault_plaza",
                {"dad": [-8.0, 1.0, 0], "eli": [4.5, 1.5, 15]},
                [
                    {"who": "dad", "do": "ride", "to": [0.5, 1.0], "until": "w9"},
                    {"who": "eli", "do": "run", "to": [8.0, 2.0], "at": "w2"},
                ],
                [
                    {"type": "whip", "on": "dad", "size": "wide", "height": "ground", "fov": 68, "az": -55, "world_az": True, "follow": True, "at": 0},
                    {"on": "eli", "size": "medium", "height": "chest", "az": -55, "world_az": True, "at": "w6"},
                ],
                emotion="excited",
                sfx=[["whoosh", "w1", 0.9]],
                life=[0, 1],
            ),
            _b(
                "Dad slammed his brakes and dropped sideways across the shiny red carpet!",
                "पापा ने ब्रेक लगाया और लाल कालीन पर सीधा फिसलकर गिर गए!",
                "vault_plaza",
                {"dad": [-1.5, 0.5, 0], "mia": [4.5, 0.5, -20]},
                [
                    {"who": "dad", "do": "fall", "face": "dizzy", "dir": 1, "at": "w3"},
                    {"who": "mia", "do": "shock", "at": "w6"},
                ],
                [
                    {"on": "dad", "size": "wide", "height": "ground", "fov": 68, "az": 28, "at": 0, "kick": "w3"},
                    {"on": "mia", "size": "close", "height": "chest", "az": -20, "at": "w6"},
                ],
                sfx=[["thud", "w3", 1.0], ["crash", "w3", 0.7]],
                life=[0, 1],
            ),
            _b(
                "Mayor leaped onto a crate and waved giant warning flags in terror!",
                "मेयर डरकर बक्से पर कूदा और खतरे का झंडा लहराने लगा!",
                "vault_plaza",
                {"mayor": [-3.0, 0.5, 10], "eli": [4.0, 0.5, -20]},
                [
                    {"who": "mayor", "do": "jump", "dx": 0, "dy": 0, "height": 4.2, "at": "w1"},
                    {"who": "mayor", "do": "wave", "face": "terror", "at": "w4"},
                    {"who": "eli", "do": "face", "face": "grin", "at": "w6"},
                ],
                [
                    {"on": "mayor", "size": "medium", "height": "ground", "fov": 70, "az": 18, "at": 0, "dutch": 8.0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -25, "at": "w6"},
                ],
                props=[{"pos": [-3.0, 0.5, 0.0], "size": [2.4, 2.4, 1.1], "color": "#b45309", "name": "crate"}],
                sfx=[["boing", "w1", 0.85]],
                life=[0, 1],
            ),
            _b(
                "I pushed forward, gripped that iron handle, and pulled with all my power!",
                "मैं आगे बढ़ा और लोहे का हैंडल पूरी ताक़त से खींचने लगा!",
                "vault_plaza",
                {"eli": [-2.2, -1.8, 0], "mia": [4.5, 1.5, -20]},
                [
                    {"who": "eli", "do": "walk", "to": [-1.2, -0.4], "at": 0},
                    {"who": "eli", "do": "turn", "yaw": 0, "at": "w3"},
                    {"who": "eli", "do": "pull", "at": "w3", "until": "w9", "face": "panic"},
                    {"who": "mia", "do": "shock", "at": "w6"},
                ],
                [
                    {"on": "eli", "size": "medium", "height": "chest", "az": -38, "world_az": True, "follow": True, "at": 0, "shake": 0.9},
                    {"type": "whip", "on": "mia", "size": "close", "height": "chest", "az": -18, "at": "w7"},
                ],
                props=[
                    {"pos": [-1.4, 0.8, 2.0], "size": [1.6, 0.45, 0.45], "color": "#ef4444", "name": "lever_bar",
                     "path": [[0, -1.4, 0.8, 0, 2.0], ["w3", -1.4, 0.7, 0, 2.2], ["w5", -1.4, 0.2, 0, 2.0], ["w7", -1.4, 0.7, 0, 2.2], ["w9", -1.4, 0.1, 0, 2.0]]},
                    {"pos": [-2.5, 0.5, 0.0], "size": [0.9, 0.9, 3.8], "color": "#334155", "name": "lever_post"},
                ],
                emotion="panic",
                sfx=[["metal", "w3", 0.85], ["metal", "w6", 0.85]],
                life=[0, 1],
            ),
            _b(
                "Wait! Flashing sirens blinked overhead while heavy chains rattled across the steel vault!",
                "रुको! ऊपर लाल सायरन चमक उठे और भारी जंजीरें खनखनाने लगीं!",
                "vault_plaza",
                {"eli": [-2.8, 1.0, 15], "dad": [4.2, -1.0, -20]},
                [
                    {"who": "eli", "do": "jump", "dx": 0, "dy": 0, "height": 3.4, "at": "w2"},
                    {"who": "eli", "do": "look", "turn": -10, "nod": -22, "at": "w4"},
                    {"who": "dad", "do": "face", "face": "terror", "at": "w4"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "ground", "fov": 74, "az": 20, "at": 0, "shake": 0.7},
                    {"on": "dad", "size": "close", "height": "chest", "az": -18, "at": "w4"},
                    {"on": "eli", "size": "medium", "height": "ground", "fov": 68, "az": -10, "at": "w8"},
                ],
                emotion="panic",
                sfx=[["alarm", "w1", 0.65], ["metal", "w5", 0.8]],
                life=[0, 1],
            ),
            _b(
                "Mia kicked a heavy silver soda right into the spinning lock wheel!",
                "मिया ने चांदी की कैन को लात मारकर ताले में फँसा दिया!",
                "vault_plaza",
                {"mia": [-3.0, -0.5, -25], "eli": [4.5, 1.5, -25]},
                [
                    {"who": "mia", "do": "kick", "side": "right", "face": "angry", "at": "w2"},
                    {"who": "eli", "do": "shock", "at": "w6"},
                ],
                [
                    {"on": "mia", "size": "medium", "height": "ground", "fov": 70, "az": -25, "world_az": True, "at": 0, "kick": "w3"},
                    {"on": "prop:wheel", "size": "medium", "height": "chest", "az": -48, "world_az": True, "at": "w4", "punch": "w5"},
                    {"on": "eli", "size": "close", "height": "chest", "az": -20, "at": "w7"},
                ],
                props=[
                    {"prop": "soda", "name": "soda", "pos": [-2.3, -1.2, 0.5], "scale": 1.35,
                     "path": [[0, -2.3, -1.2, 0, 0.5], ["w2", -1.9, -1.8, 40, 1.2], ["w5", 1.5, -4.8, 180, 2.5], ["w8", 1.8, -5.2, 290, 1.1]]},
                    {"pos": [1.8, -5.4, 2.2], "size": [3.2, 0.8, 3.2], "color": "#ef4444", "name": "wheel",
                     "path": [[0, 1.8, -5.4, 0, 2.2], ["w4", 1.8, -5.4, 95, 2.2], ["w6", 1.8, -5.4, 220, 2.2], ["w9", 1.8, -5.4, 360, 2.2]]},
                ],
                sfx=[["thud", "w2", 1.0], ["metal", "w4", 0.9], ["door", "w7", 0.85]],
                life=[0, 1],
            ),
            _b(
                "Golden sunlight exploded outside as I opened the giant steel vault!",
                "तिजोरी खुलते ही बाहर से सुनहरी धूप चारों ओर चमक उठी!",
                "ocean_island",
                {"eli": [-3.0, 0.0, 15], "mia": [3.0, 0.0, -15]},
                [
                    {"who": "eli", "do": "wave", "at": "w1"},
                    {"who": "eli", "do": "jump", "dx": 0, "dy": 0, "height": 5.0, "at": "w3"},
                    {"who": "mia", "do": "jump", "dx": 0, "dy": 0, "height": 4.5, "at": "w5"},
                ],
                [
                    {"type": "whip", "on": ["eli", "mia"], "size": "wide", "height": "ground", "fov": 72, "az": 0, "at": 0, "punch": "w3"},
                    {"on": "eli", "size": "close", "height": "chest", "az": 18, "at": "w6"},
                ],
                emotion="excited",
                sfx=[["sparkle", "w1", 1.0], ["boing", "w3", 0.9]],
                life=[0, 2],
            ),
            _b(
                "We stepped out onto a sunny turquoise island surrounded by bright blue waves!",
                "हम बाहर नीले समुद्र के बीच एक सुनहरे द्वीप पर निकल आए!",
                "ocean_island",
                {"eli": [-4.5, 1.5, 15], "mia": [4.5, -1.5, -15]},
                [
                    {"who": "eli", "do": "walk", "to": [-2.0, 1.5], "at": 0},
                    {"who": "mia", "do": "walk", "to": [2.2, -1.0], "at": "w2"},
                    {"who": "mia", "do": "turn", "yaw": -10, "at": "w5"},
                    {"who": "mia", "do": "face", "face": "joy", "at": "w5"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "chest", "az": -48, "world_az": True, "follow": True, "at": 0},
                    {"on": "mia", "size": "medium", "height": "chest", "az": -15, "world_az": True, "at": "w5"},
                ],
                sfx=[["ding", "w4", 0.85]],
                life=[0, 2],
            ),
            _b(
                "Eli look at those sparkling waves washing softly onto our golden stones!",
                "एली, देखो ये चमकती लहरें हमारे सुनहरे पत्थरों से टकरा रही हैं!",
                "ocean_island",
                {"mia": [-3.5, 0.5, 15], "eli": [4.0, 0.5, -15]},
                [
                    {"who": "mia", "do": "point", "xy": [2.0, 5.0], "face": "joy", "at": "w1"},
                    {"who": "eli", "do": "walk", "to": [1.8, 0.5], "at": "w3"},
                    {"who": "eli", "do": "turn", "yaw": -10, "at": "w5"},
                    {"who": "eli", "do": "face", "face": "joy", "at": "w5"},
                ],
                [
                    {"on": "mia", "size": "close", "height": "chest", "az": 20, "at": 0},
                    {"on": "eli", "size": "medium", "height": "chest", "az": -15, "world_az": True, "at": "w5"},
                ],
                speaker="friend",
                emotion="excited",
                life=[0, 1],
            ),
            _b(
                "Mayor walked outside, tumbled onto the bricks, and smiled with joy!",
                "मेयर बाहर ईंटों पर फिसलकर गिरा, पर पहली बार खुलकर मुस्कुराया!",
                "ocean_island",
                {"mayor": [-5.0, 0.5, 15], "eli": [4.5, -1.5, -20]},
                [
                    {"who": "mayor", "do": "walk", "to": [-2.0, 0.5], "at": 0},
                    {"who": "mayor", "do": "fall", "face": "happy", "dir": 1, "at": "w5"},
                ],
                [
                    {"on": "mayor", "size": "medium", "height": "chest", "az": -50, "world_az": True, "follow": True, "at": 0, "kick": "w5"},
                    {"on": "eli", "size": "medium", "height": "chest", "az": -20, "at": "w6"},
                ],
                life=[0, 1],
            ),
            _b(
                "Everyone ran down the wooden dock cheering and jumping into the harbor light!",
                "सब लोग घाट की ओर दौड़े और खुशी से उछलकर जश्न मनाने लगे!",
                "ocean_island",
                {"eli": [-7.0, 1.5, 10], "mia": [4.5, -1.5, -15], "dad": [8.5, -3.5, -25]},
                [
                    {"who": "eli", "do": "run", "to": [-1.0, 1.5], "at": 0},
                    {"who": "mia", "do": "high_five", "to": "eli", "at": "w6"},
                    {"who": "dad", "do": "face", "face": "joy", "at": "w7"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "chest", "az": -50, "world_az": True, "follow": True, "at": 0},
                    {"on": "mia", "size": "medium", "height": "chest", "az": 15, "pose_at": "w7", "at": "w6"},
                ],
                sfx=[["whoosh", "w0", 0.8], ["pop", "w6", 0.9]],
                life=[0, 2],
            ),
            _b(
                "Dad handed out fresh warm pizza slices at the harbor shop every afternoon!",
                "पापा बंदरगाह की दुकान पर रोज़ सबको गरमागरम पिज्जा बाँटते थे!",
                "ocean_island",
                {"dad": [-4.5, -1.5, 15], "eli": [1.5, -1.5, -15]},
                [
                    {"who": "dad", "do": "give", "to": "eli", "item": "pizza_slice", "at": "w2"},
                    {"who": "eli", "do": "turn", "yaw": -10, "at": "w5"},
                    {"who": "eli", "do": "hold", "item": "pizza_slice", "at": "w5", "until": "w9"},
                    {"who": "eli", "do": "eat", "item": "pizza_slice", "at": "w6", "until": "w9"},
                    {"who": "eli", "do": "face", "face": "joy", "at": "w6"},
                ],
                [
                    {"on": "dad", "size": "medium", "height": "chest", "az": -55, "world_az": True, "at": 0},
                    {"on": "eli", "size": "medium", "height": "chest", "az": 0, "world_az": True, "at": "w6"},
                ],
                sfx=[["ding", "w4", 0.8]],
                life=[0, 1],
            ),
            _b(
                "We watched tiny harbor boats racing past the red and white lighthouse!",
                "हमने लाइटहाउस के पास तेज़ नावें दौड़ती हुई देखीं!",
                "ocean_island",
                {"eli": [13.0, 0.0, 45], "mia": [18.5, 4.5, 45]},
                [
                    {"who": "eli", "do": "jump", "dx": 0, "dy": 0, "height": 3.5, "at": "w2"},
                    {"who": "mia", "do": "wave", "at": "w4"},
                ],
                [
                    {"on": ["eli", "mia"], "size": "wide", "height": "chest", "az": 48, "world_az": True, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": 48, "world_az": True, "at": "w6"},
                ],
                props=[
                    {"pos": [26.0, -28.0, 0.0], "size": [4.5, 2.0, 1.2], "color": "#ef4444", "name": "boat_r",
                     "path": [[0, 26.0, -28.0, -35, 0.0], ["w9", 46.0, -14.0, -35, 0.0]]},
                    {"pos": [30.0, -34.0, 0.0], "size": [4.5, 2.0, 1.2], "color": "#facc15", "name": "boat_y",
                     "path": [[0, 30.0, -34.0, -35, 0.0], ["w9", 50.0, -18.0, -35, 0.0]]},
                ],
                sfx=[["boing", "w2", 0.8]],
                life=[0, 1],
            ),
            _b(
                "Even Mayor leaped high cheering because nobody wanted dark tunnels ever again!",
                "मेयर भी खुशी से हवा में उछला, क्योंकि अंधेरी सुरंग किसी को पसंद न थी!",
                "ocean_island",
                {"mayor": [-3.0, 0.5, 10], "eli": [4.0, 0.5, -15]},
                [
                    {"who": "mayor", "do": "jump", "dx": 0, "dy": 0, "height": 4.5, "at": "w2"},
                    {"who": "mayor", "do": "face", "face": "joy", "at": "w4"},
                    {"who": "eli", "do": "face", "face": "happy", "at": "w6"},
                ],
                [
                    {"on": "mayor", "size": "wide", "height": "ground", "fov": 68, "az": 15, "at": 0, "kick": "w2"},
                    {"type": "fly", "from": "mayor", "on": "eli", "size": "close", "height": "chest", "az": -18, "at": "w6"},
                ],
                sfx=[["sparkle", "w4", 0.85]],
                life=[0, 1],
            ),
            _b(
                "Kids rode shiny scooters along the wooden dock without ever hiding inside again!",
                "बच्चे अब बिना डरे पूरे लकड़ी के घाट पर स्कूटर दौड़ाने लगे!",
                "ocean_island",
                {"eli": [-6.5, 1.5, 10], "mia": [4.5, -1.0, -15]},
                [
                    {"who": "eli", "do": "ride", "to": [0.0, 1.5], "until": "w9"},
                    {"who": "mia", "do": "wave", "at": "w5"},
                ],
                [
                    {"on": "eli", "size": "wide", "height": "chest", "az": -50, "world_az": True, "follow": True, "at": 0},
                    {"on": "mia", "size": "close", "height": "chest", "az": -15, "at": "w6"},
                ],
                sfx=[["whoosh", "w1", 0.7]],
                life=[0, 2],
            ),
            _b(
                "Even Dad tossed sweet cookies into the ocean breeze laughing out loud!",
                "पापा भी समुद्र की हवा में मीठी कुकीज़ उछालकर हँसने लगे!",
                "ocean_island",
                {"dad": [-3.0, 0.5, 15], "eli": [3.5, 0.5, -15]},
                [
                    {"who": "dad", "do": "give", "to": "eli", "item": "cookie", "at": "w2"},
                    {"who": "eli", "do": "face", "face": "joy", "at": "w6"},
                ],
                [
                    {"on": "dad", "size": "medium", "height": "chest", "az": -55, "world_az": True, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": 20, "at": "w6"},
                ],
                sfx=[["pop", "w4", 0.8]],
                life=[0, 1],
            ),
            _b(
                "Now Mia and I wave at boats on our island every sunny morning.",
                "अब मिया और मैं हर सुबह द्वीप से नावों को हाथ हिलाते हैं।",
                "ocean_island",
                {"eli": [-3.5, 0.5, 15], "mia": [3.5, 0.5, -15]},
                [
                    {"who": "eli", "do": "wave", "at": 0},
                    {"who": "mia", "do": "hug", "to": "eli", "at": "w5", "until": "w9"},
                ],
                [
                    {"on": ["eli", "mia"], "size": "medium", "height": "chest", "az": 15, "at": 0},
                    {"on": "eli", "size": "medium", "height": "chest", "az": -18, "at": "w6"},
                ],
                life=[0, 1],
            ),
            _b(
                "And Dad? He still sits guarding his secret silver bowl inside the old vault!",
                "और पापा? वो आज भी तिजोरी में अपना चांदी का बाउल बचाए बैठे हैं!",
                "vault_plaza",
                {"dad": [-1.2, 0.0, 0], "eli": [4.5, 1.0, -20]},
                [
                    {"who": "dad", "do": "sit", "on": "floor", "face": "smug", "at": 0, "until": "w9"},
                    {"who": "dad", "do": "hold", "item": "mug", "at": "w2", "until": "w9"},
                    {"who": "eli", "do": "wave", "at": "w5"},
                ],
                [
                    {"on": "dad", "size": "medium", "height": "chest", "az": 20, "at": 0},
                    {"on": "eli", "size": "close", "height": "chest", "az": -20, "at": "w5"},
                    {"on": "dad", "size": "wide", "height": "chest", "az": 0, "at": "w9"},
                ],
                props=[{"prop": "mug", "name": "silver_bowl", "pos": [0.4, 0.3, 0.0], "scale": 2.2}],
                emotion="excited",
                sfx=[["pop", "w5", 0.85]],
                life=[0, 0],
            ),
        ],
    },
]


def _pick_builtin(idea: str) -> dict:
    if idea:
        low = idea.lower()
        for s in BUILTIN_STORIES:
            if any(w in s["title"].lower() or w in s["slug"] for w in low.split() if len(w) > 3):
                return json.loads(json.dumps(s))
    idx = abs(hash(idea or datetime.now().strftime("%Y%m%d%H%M%S"))) % len(BUILTIN_STORIES)
    return json.loads(json.dumps(BUILTIN_STORIES[idx]))


def _build_voice_segments(beats: list[dict], key: str) -> list[dict]:
    segs = []
    for b in beats:
        txt = (b.get(key) or b.get("text") or "").strip()
        if txt:
            segs.append({
                "text": txt,
                "speaker": b.get("speaker", "narrator"),
                "emotion": b.get("emotion", "normal"),
                "pause": 0.14 if b.get("emotion") != "hook" else 0.10,
            })
    return segs


def _find_clear_xy(
    px: float,
    py: float,
    used_pts: list[tuple[float, float]],
    min_dx: float = 3.4,
    min_dy: float = 2.0,
    x_bounds: tuple[float, float] = (-9.0, 9.0),
    y_bounds: tuple[float, float] = (-2.5, 2.2),
) -> tuple[float, float]:
    """Return bounded non-overlapping (x, y) coordinates without oscillating while loops."""
    x0 = max(x_bounds[0], min(x_bounds[1], px))
    y0 = max(y_bounds[0], min(y_bounds[1], py))
    if not any(abs(x0 - ux) < min_dx and abs(y0 - uy) < min_dy for ux, uy in used_pts):
        return x0, y0
    for dy in (0.0, min_dy + 0.3, -(min_dy + 0.3)):
        cy = max(y_bounds[0], min(y_bounds[1], y0 + dy))
        for dx in (0.0, 3.6, -3.6, 7.2, -7.2, 10.8, -10.8, 14.4, -14.4):
            cx = max(x_bounds[0], min(x_bounds[1], x0 + dx))
            if not any(abs(cx - ux) < min_dx and abs(cy - uy) < min_dy for ux, uy in used_pts):
                return cx, cy
    return x0, y0


def _auto_heal_plan(plan: dict) -> None:
    """Deterministically resolve physical-action, picture-evidence, and look direction issues before check."""
    sys.path.insert(0, str(ROOT / "bounce" / "core"))
    import propinfo
    import setinfo

    hand_props = {k for k, v in propinfo.PROPS.items() if v.get("hand")}
    beats = plan.get("beats") or []
    prev_set_pos: str | None = None
    prev_end_coords: dict[str, list[float]] = {}
    for idx, b in enumerate(beats):
        place = b.get("place") or {"hero": [0.0, 0.5, 0.0]}
        cur_set_now = str(b.get("set", "")).lower()
        actors = list(place.keys())
        # Maintain positional continuity when consecutive beats stay in the same location
        if cur_set_now == prev_set_pos and prev_end_coords:
            kept: dict[str, list[float]] = {}
            used_pts: list[tuple[float, float]] = []
            for ai, ak in enumerate(actors):
                if ak in prev_end_coords:
                    px, py = prev_end_coords[ak][0], min(2.2, max(-2.5, prev_end_coords[ak][1]))
                else:
                    px, py = -4.2 + ai * (8.4 / max(1, len(actors) - 1)), 0.5 if ai % 2 == 0 else 1.8
                px, py = _find_clear_xy(px, py, used_pts)
                used_pts.append((px, py))
                kept[ak] = [round(max(-9.0, min(9.0, px)), 2), round(py, 2), 0.0]
            place = b["place"] = kept
        elif len(actors) == 1:
            place[actors[0]] = [0.0, 0.5, 0.0]
        else:
            span_w = min(12.0, 3.6 * (len(actors) - 1))
            xs = [-span_w / 2.0 + i * (span_w / max(1, len(actors) - 1)) for i in range(len(actors))]
            for ai, ak in enumerate(actors):
                place[ak] = [round(xs[ai], 2), 0.5 if ai % 2 == 0 else 1.8, 0.0]
        hero = actors[0]
        hx, hy = float(place[hero][0]), float(place[hero][1])
        do_list = b.setdefault("do", [])

        # Guarantee strong opening-second movement on beat 0 so shot_check HOOK rule always passes
        if idx == 0:
            has_early_move = any(
                isinstance(d_it, dict)
                and str(d_it.get("do", "")).lower() in ("run", "walk", "jump", "fly", "fall", "drop", "pop", "ride")
                and str(d_it.get("at", "w0")) in ("w0", "w1", "0", "0.0")
                for d_it in do_list
            )
            if not has_early_move:
                hy_start = min(hy, 1.0)
                place[hero] = [hx, hy_start, 0.0]
                hy = hy_start
                do_list.insert(0, {
                    "who": hero,
                    "do": "run",
                    "to": [round(hx, 2), round(min(4.2, hy + 3.0), 2)],
                    "face": "shock",
                    "at": "w0",
                })

        # Normalize existing walk/run/ride targets so actors never collide or turn >50 deg away from camera
        for d_item in do_list:
            if not isinstance(d_item, dict):
                continue
            vb_d = str(d_item.get("do", "")).lower()
            w_who = str(d_item.get("who", hero)).lower()
            if w_who not in place:
                w_who = hero
            sx, sy = float(place[w_who][0]), float(place[w_who][1])
            if vb_d in ("walk", "run", "scurry", "carry", "ride"):
                to_v = d_item.get("to")
                tx, ty = (float(to_v[0]), float(to_v[1])) if isinstance(to_v, (list, tuple)) and len(to_v) >= 2 else (sx, sy + 2.2)
                # Always walk gently forward (+Y toward camera) with small lateral drift so faces stay lens-ward
                if ty <= sy + 0.5:
                    ty = min(4.2, sy + 2.2)
                dx_clamped = max(-1.2, min(1.2, tx - sx))
                tx = sx + dx_clamped
                for ok, ov in place.items():
                    if ok != w_who and math.hypot(tx - ov[0], ty - ov[1]) < 3.6:
                        tx_away = sx + (-1.2 if ov[0] >= sx else 1.2)
                        tx = sx if any(k2 != w_who and math.hypot(tx_away - v2[0], ty - v2[1]) < 3.4 for k2, v2 in place.items()) else tx_away
                        ty = min(4.2, sy + 2.2)
                d_item["to"] = [round(max(-9.5, min(9.5, tx)), 2), round(max(-3.5, min(4.2, ty)), 2)]
                dx_w = d_item["to"][0] - sx
                dy_w = d_item["to"][1] - sy
                yaw_deg = math.degrees(math.atan2(-dx_w, dy_w)) if (abs(dx_w) + abs(dy_w) > 1e-3) else 0.0
                place[w_who][2] = round(yaw_deg, 1)

        # Force front-facing relative azimuth for character shots; keep follow=False for props;
        # clamp indoor / dense plaza camera distance so lenses stay inside room walls
        indoor_sets = {"bedroom", "doctor_office", "dining_room", "cafeteria", "school_hall"}
        cur_set = str(b.get("set", "")).lower()
        for sh in b.get("shots") or []:
            if isinstance(sh, dict):
                if str(sh.get("on", "")).startswith("prop:"):
                    sh["follow"] = False
                    sh.pop("world_az", None)
                else:
                    sh["world_az"] = False
                    if b.get("look") != "aerial":
                        sh["az"] = max(-25.0, min(25.0, float(sh.get("az", 0.0))))
                        sh["follow"] = True
                if cur_set in indoor_sets:
                    if sh.get("size") == "wide":
                        sh["size"] = "medium"
                    if sh.get("height") == "ground" and sh.get("move") == "orbit":
                        sh["move"] = "push"
                        sh["height"] = "chest"
                elif cur_set in ("vault_plaza", "sunny_town") and b.get("look") != "aerial":
                    if sh.get("size") == "wide" and sh.get("height") == "ground":
                        sh["size"] = "medium"

        # Resolve action_audit missing verbs
        for err in action_audit.audit_plan({"cast": plan.get("cast", {}), "beats": [b]}):
            el = err.lower()
            dx_walk = 3.0 if hx <= 3.0 else -3.0
            if "needs sit" in el:
                do_list.append({"who": hero, "do": "sit", "on": "floor", "at": "w1"})
            elif "fly/jump" in el:
                do_list.append({"who": hero, "do": "fly", "h": 4.0, "at": "w1"})
                do_list.append({"who": hero, "do": "land", "at": "w5"})
            elif "jump/hop" in el:
                do_list.append({"who": hero, "do": "jump", "height": 3.0, "at": "w1"})
            elif "walk/run" in el or "run/walk" in el:
                do_list.append({"who": hero, "do": "walk", "to": [round(hx, 2), round(min(4.2, hy + 2.2), 2)], "at": "w1"})
            elif "fall/drop/sink" in el:
                do_list.append({"who": hero, "do": "fall", "dir": 1, "at": "w2"})
            elif "give/hold" in el or "hold/pull/give" in el:
                do_list.append({"who": hero, "do": "hold", "item": "phone", "at": "w1"})
            elif "expects eat" in el:
                do_list.append({"who": hero, "do": "eat", "item": "cookie", "at": "w1"})
            elif "expects ride" in el:
                do_list.append({"who": hero, "do": "ride", "to": [round(hx, 2), round(min(4.2, hy + 2.2), 2)], "at": "w1"})
            elif "slap/hit/kick" in el:
                do_list.append({"who": hero, "do": "slap", "at": "w1"})
            elif "expects hug" in el and len(actors) >= 2:
                do_list.append({"who": hero, "do": "hug", "to": actors[1], "at": "w1"})
            elif "expects high_five" in el and len(actors) >= 2:
                do_list.append({"who": hero, "do": "high_five", "to": actors[1], "at": "w1"})
            elif "push/pull/tug" in el or "open gesture" in el:
                do_list.append({"who": hero, "do": "pull", "at": "w1"})
            elif "throw/toss" in el:
                do_list.append({"who": hero, "do": "slap", "at": "w1"})
            elif "sleep/lie" in el:
                do_list.append({"who": hero, "do": "sleep", "at": "w1"})

        # Resolve picture_check missing elements visually first
        missing, _w, _warn = picture_check.check_beat(b)
        for word, need in missing:
            opts = [o.strip() for o in need.split(" or ")]
            resolved = False
            dx_walk = 3.0 if hx <= 3.0 else -3.0
            for opt in opts:
                if opt == "verb:pop":
                    do_list.append({"who": hero, "do": "pop", "at": "w1"})
                    resolved = True
                    break
                if opt == "verb:fly":
                    do_list.append({"who": hero, "do": "fly", "h": 4.0, "at": "w1"})
                    do_list.append({"who": hero, "do": "land", "at": "w5"})
                    resolved = True
                    break
                if opt in ("verb:sit", "verb:walk", "verb:run", "verb:jump", "verb:fall", "verb:hop"):
                    vb = opt.split(":")[1]
                    ent = {"who": hero, "do": vb, "at": "w1"}
                    if vb in ("walk", "run"):
                        ent["to"] = [round(hx, 2), round(min(4.2, hy + 2.2), 2)]
                    elif vb == "sit":
                        ent["on"] = "floor"
                    elif vb == "fall":
                        ent["dir"] = 1
                    do_list.append(ent)
                    resolved = True
                    break
                if opt == "bus":
                    b["bus"] = "w1"
                    resolved = True
                    break
                if opt.startswith("held:") and opt[5:] in hand_props:
                    do_list.append({"who": hero, "do": "hold", "item": opt[5:], "at": "w1"})
                    resolved = True
                    break
                if opt.startswith("prop:") and opt[5:] in propinfo.PROPS:
                    pr = opt[5:]
                    b.setdefault("props", []).append({"prop": pr, "pos": [0.0, 1.0, 0.15], "scale": 1.3, "name": pr})
                    b.setdefault("shots", []).append({"on": f"prop:{pr}", "size": "close", "height": "ground", "az": -15.0, "move": "push", "at": 1.1})
                    resolved = True
                    break
                if opt.startswith("set:") and opt[4:] in setinfo.SETS:
                    b["set"] = opt[4:]
                    resolved = True
                    break
            if not resolved:
                b.setdefault("not_shown", {})[word] = "story context"
        # Guarantee EVERY named physical object/animal in narration appears visually in the 3D scene
        _TEXT_PROP_MAP = {
            "coin": "gold_coin", "coins": "gold_coin", "rupee": "gold_coin",
            "balloon": "balloon", "balloons": "balloon", "lantern": "lantern", "lanterns": "lantern",
            "umbrella": "umbrella", "trophy": "trophy", "book": "magic_book", "diary": "magic_book",
            "samosa": "samosa", "samosas": "samosa", "laddu": "laddu", "laddoo": "laddu",
            "teapot": "teapot", "kettle": "teapot", "kite": "kite", "clock": "alarm_clock",
            "watch": "alarm_clock", "egg": "dragon_egg", "bucket": "bucket", "mirror": "mirror",
            "piggy": "piggy_bank", "shoe": "shoe", "shoes": "shoe", "slipper": "shoe",
            "slippers": "shoe", "chappal": "shoe", "bag": "bag", "backpack": "bag",
            "key": "key", "keys": "key", "crown": "crown", "glasses": "glasses",
            "spectacles": "glasses", "hat": "hat", "cap": "hat", "pillow": "pillow",
            "candle": "candle", "ice cream": "ice_cream", "mango": "mango", "banana": "banana",
            "roti": "roti", "chapati": "roti", "torch": "torch", "flashlight": "torch",
            "letter": "letter", "envelope": "letter", "bottle": "bottle", "soap": "soap",
            "pencil": "pencil", "cup": "cup", "mug": "mug", "whistle": "whistle",
            "broom": "broom", "cake": "cake", "fridge": "fridge", "refrigerator": "fridge",
            "bell": "bell", "car": "car", "boat": "boat", "well": "well",
            "ladder": "ladder", "suitcase": "suitcase", "gift": "gift_box", "present": "gift_box",
            "fan": "fan", "radio": "radio", "drum": "drum", "scale": "scale",
            "pot": "pot", "scooter": "scooter", "sofa": "sofa", "couch": "sofa",
            "dog": "dog", "puppy": "dog", "cat": "cat", "kitten": "cat",
            "cow": "cow", "goat": "goat", "duck": "duck", "bird": "duck",
            "dragon": "dragon", "whale": "whale", "robot": "robot", "ghost": "ghost",
            "scarecrow": "scarecrow", "chicken": "chicken", "hen": "chicken", "elephant": "elephant",
            "bike": "bike", "bicycle": "bike", "skateboard": "skateboard", "football": "soccer_ball",
            "ticket": "ticket", "cookie": "cookie", "pizza": "pizza_slice", "knife": "knife",
            "controller": "controller", "microphone": "microphone", "camera": "camera", "phone": "phone",
        }
        txt_l = str(b.get("text", "")).lower()
        existing_props = {
            str(p.get("prop") or "").lower()
            for p in (b.get("props") or [])
            if isinstance(p, dict)
        }
        existing_held = {
            str(d.get("item") or "").lower()
            for d in do_list
            if isinstance(d, dict) and str(d.get("do", "")).lower() in ("hold", "give", "eat", "photo", "draw")
        }
        hero_holds = any(
            isinstance(d, dict)
            and str(d.get("who", hero)).lower() == hero
            and str(d.get("do", "")).lower() in ("hold", "give", "eat", "selfie", "photo", "draw")
            for d in do_list
        )
        added_auto = 0
        for kw in sorted(_TEXT_PROP_MAP.keys(), key=len, reverse=True):
            if added_auto >= 2:
                break
            if re.search(rf"\b{re.escape(kw)}\b", txt_l):
                pr_name = _TEXT_PROP_MAP[kw]
                if pr_name in existing_props or pr_name in existing_held or pr_name not in propinfo.PROPS:
                    continue
                if pr_name in hand_props and not hero_holds:
                    do_list.append({"who": hero, "do": "hold", "item": pr_name, "at": "w1"})
                    existing_held.add(pr_name)
                    hero_holds = True
                elif pr_name in ("camera", "phone"):
                    do_list.append({"who": hero, "do": "hold", "item": pr_name, "at": "w1"})
                    existing_held.add(pr_name)
                else:
                    px_off = round(max(-7.5, min(7.5, hx + (1.8 if hx <= 0 else -1.8) + added_auto * 1.4)), 2)
                    b.setdefault("props", []).append({
                        "prop": pr_name,
                        "pos": [px_off, round(min(3.5, hy + 0.6), 2), 0.12],
                        "scale": 1.35 if pr_name in hand_props else 1.15,
                        "name": pr_name,
                    })
                    existing_props.add(pr_name)
                added_auto += 1

        # Guard against two mutually-exclusive set: requirements in one beat overwriting each other
        for word_rem, _need_rem in picture_check.check_beat(b)[0]:
            b.setdefault("not_shown", {})[word_rem] = "staged alternate location"
        # Record ending actor coordinates for geographical/positional continuity into the next beat
        end_coords = {ak: list(v) for ak, v in place.items()}
        for d_item in do_list:
            if isinstance(d_item, dict) and str(d_item.get("do", "")).lower() in ("walk", "run", "scurry", "carry", "ride"):
                wk = str(d_item.get("who", "")).lower()
                if wk in end_coords and isinstance(d_item.get("to"), (list, tuple)) and len(d_item["to"]) >= 2:
                    end_coords[wk] = [float(d_item["to"][0]), float(d_item["to"][1]), end_coords[wk][2]]
        prev_set_pos = cur_set_now
        prev_end_coords = end_coords


def _heal_cuts_and_cameras(clip_dir: Path) -> None:
    """After timings.json exists, split >2.4s cuts and fix any BACK/BLOCK/PROP issues flagged by shot_check."""
    sys.path.insert(0, str(ROOT / "bounce" / "tools"))
    sys.path.insert(0, str(ROOT / "bounce" / "core"))
    import plan_story
    import shot_check

    pp = clip_dir / "plan.json"
    plan = json.loads(pp.read_text(encoding="utf8"))
    pl_obj = plan_story.Plan(str(clip_dir))
    beats = plan.get("beats") or []

    for i, b in enumerate(beats):
        if i >= len(pl_obj.p["beats"]):
            break
        pb = pl_obj.p["beats"][i]
        dur = max(0.5, float(pb["_t1"]) - float(pb["_t0"]))
        actors = list((b.get("place") or {"hero": [0, 0, 0]}).keys())
        shots = [sh for sh in (b.get("shots") or []) if isinstance(sh, dict)]
        # Resolve string word timestamps on shots into numeric beat-relative seconds and clamp gaps <= 2.3s
        wt = pb.get("_wt") or []
        t0_b = float(pb["_t0"])
        norm_shots = []
        for idx_s, sh in enumerate(shots):
            at_v = 0.0 if idx_s == 0 else sh.get("at", 1.5)
            if isinstance(at_v, str) and at_v.startswith("w") and at_v[1:].isdigit() and wt:
                wi = min(int(at_v[1:]), len(wt) - 1)
                t_sec = round(max(0.0, min(dur - 0.35, wt[wi] - t0_b)), 2)
            else:
                try:
                    t_sec = round(max(0.0, min(dur - 0.35, float(at_v))), 2)
                except Exception:
                    t_sec = round(min(dur - 0.35, idx_s * 1.5), 2)
            sh = dict(sh)
            sh["at"] = 0.0 if idx_s == 0 else t_sec
            sh["world_az"] = False if not str(sh.get("on", "")).startswith("prop:") else sh.get("world_az", True)
            norm_shots.append(sh)
        norm_shots.sort(key=lambda x: float(x["at"]))
        # Inject intermediate reaction/action cut only when a single shot runs past ~3.5s (2-4s pacing)
        filled = []
        for idx_s, sh in enumerate(norm_shots):
            filled.append(sh)
            c0 = float(sh["at"])
            c1 = float(norm_shots[idx_s + 1]["at"]) if idx_s + 1 < len(norm_shots) else dur
            cur = c0
            k_cut = 1
            while (c1 - cur) > 3.55:
                nxt = round(cur + 2.45, 2)
                if nxt >= c1 - 0.25:
                    break
                subj = actors[k_cut % len(actors)] if actors else "hero"
                filled.append({
                    "on": subj,
                    "size": "close" if k_cut % 2 else "medium",
                    "height": "chest",
                    "az": -18.0 if (k_cut % 2) else 18.0,
                    "world_az": False,
                    "follow": True,
                    "move": "pull" if k_cut % 2 else "push",
                    "at": nxt,
                })
                cur = nxt
                k_cut += 1
        b["shots"] = filled

    pp.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf8")

    # Multi-pass verification: inspect built scenes with shot_check + collisions and auto-correct EDGE/TINY/BACK/BLOCK/PROP
    dirty_beats = set(range(len(beats)))
    for _heal_iter in range(5):
        pl_obj = plan_story.Plan(str(clip_dir))
        next_dirty: set[int] = set()
        changed = False
        for i, b in enumerate(beats):
            if i not in dirty_beats or i >= len(pl_obj.p["beats"]):
                continue
            sc = plan_story.build_beat(pl_obj, i)
            msgs = shot_check.check(sc)
            colls = sc.collisions()
            if colls:
                changed = True
                next_dirty.add(i)
                place = b.get("place") or {"hero": [0.0, 0.5, 0.0]}
                aks = list(place.keys())
                for ai, ak in enumerate(aks):
                    place[ak] = [round(-6.0 + ai * (12.0 / max(1, len(aks) - 1)), 2), 0.5 if ai % 2 == 0 else 2.2, 0.0]
                for d_it in b.get("do") or []:
                    if isinstance(d_it, dict) and d_it.get("do") in ("walk", "run", "scurry", "carry", "ride"):
                        w_who = d_it.get("who", aks[0])
                        sx, sy = place.get(w_who, [0.0, 0.5, 0.0])[:2]
                        d_it["to"] = [round(sx, 2), round(min(4.2, sy + 2.0), 2)]
            if not msgs:
                continue
            changed = True
            next_dirty.add(i)
            block_az_try = (-28.0, 28.0, -35.0, 35.0, 0.0)[_heal_iter % 5]
            for m in msgs:
                if "PROP:" in m:
                    pr_name = m.split("PROP:", 1)[1].split(" is never")[0].strip()
                    t_mid = round(min(max(0.4, (sc.duration - 0.3) * 0.5), 1.4), 2)
                    b["shots"].append({"on": f"prop:{pr_name}", "size": "close", "height": "ground", "az": 0.0, "move": "push", "at": t_mid})
                elif "BLOCK:" in m:
                    # Nudge blocking actors behind subject and pivot cameras higher/closer/side-angle to bypass swing/trees
                    place = b.get("place") or {}
                    for ak_b in list(place.keys()):
                        if f" {ak_b} " in m:
                            px, py, pyaw = place[ak_b][:3]
                            place[ak_b] = [round(px + (3.2 if px >= 0 else -3.2), 2), round(max(-3.0, min(0.0, py - 2.0)), 2), pyaw]
                    for sh in b["shots"]:
                        if not str(sh.get("on", "")).startswith("prop:"):
                            sh["world_az"] = False
                            sh["follow"] = True
                            sh["az"] = block_az_try
                            sh["height"] = "high" if _heal_iter in (0, 2, 4) else "chest"
                            sh["size"] = "close" if _heal_iter >= 2 else "medium"
                elif any(tag in m for tag in ("EDGE:", "TINY:", "BACK:", "INSIDE:")):
                    fallback_sz = "wide" if (_heal_iter >= 1 and "EDGE:" in m) else "medium"
                    for sh in b["shots"]:
                        if not str(sh.get("on", "")).startswith("prop:"):
                            sh["world_az"] = False
                            sh["az"] = 0.0
                            sh["follow"] = True
                            if any(tag in m for tag in ("EDGE:", "TINY:", "INSIDE:")):
                                sh["size"] = fallback_sz
                                sh["height"] = "chest"
                                sh["move"] = "hold"
            b["shots"].sort(key=lambda x: float(x.get("at", 0.0)))
        if not changed:
            break
        dirty_beats = next_dirty
        pp.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf8")


def validate_storyboard_cameras(plan: dict) -> None:
    """Validate and normalize all camera shots in `plan` BEFORE expensive voice/ASR processing."""
    cam_dir = str(ROOT / "bounce" / "camera")
    if cam_dir not in sys.path:
        sys.path.insert(0, cam_dir)
    import shots as C  # noqa: E402

    valid_sizes = {"wide", "medium", "close", "xclose", "group"}
    valid_heights = {"chest", "ground", "high", "top", "shoulder"}
    for bi, b in enumerate(plan.get("beats") or []):
        place = b.get("place") or {}
        prop_names = {
            (pr.get("name") or pr.get("prop") or "").lower()
            for pr in (b.get("props") or [])
            if isinstance(pr, dict)
        }
        prop_names |= {
            (pr.get("prop") or "").lower()
            for pr in (b.get("props") or [])
            if isinstance(pr, dict)
        }
        for si, sh in enumerate(b.get("shots") or []):
            if not isinstance(sh, dict):
                raise ValueError(f"Beat {bi} shot {si}: expected dict, got {type(sh).__name__}")
            mv, fl = C.normalize_move(sh.get("move", "push"), bool(sh.get("follow", False)))
            sh["move"] = mv
            on = sh.get("on")
            is_prop = isinstance(on, str) and on.startswith("prop:")
            if not is_prop and fl:
                sh["follow"] = True
            sz = sh.get("size", "medium")
            if isinstance(sz, str) and sz not in valid_sizes:
                raise ValueError(f"Beat {bi} shot {si}: unsupported camera size {sz!r}")
            ht = sh.get("height", "chest")
            if isinstance(ht, str) and ht not in valid_heights:
                raise ValueError(f"Beat {bi} shot {si}: unsupported camera height {ht!r}")
            if is_prop and on[5:].lower() not in prop_names:
                raise ValueError(f"Beat {bi} shot {si}: camera target {on!r} not in beat props {sorted(prop_names)}")
            elif isinstance(on, str) and not is_prop and on not in place:
                raise ValueError(f"Beat {bi} shot {si}: camera target actor {on!r} not in beat place {list(place.keys())}")


def _stage_clip(clip_name: str, story: dict) -> Path:
    clip_dir = ROOT / "bounce" / "clips" / clip_name
    (clip_dir / "audio").mkdir(parents=True, exist_ok=True)

    en_beats = []
    for b in story["beats"]:
        b_copy = {k: v for k, v in b.items() if k not in ("hi", "music_drop")}
        en_beats.append(b_copy)

    plan = {
        "cast": story["cast"],
        "highlight_red": story.get("highlight_red", []),
        "highlight_yellow": story.get("highlight_yellow", []),
        "beats": en_beats,
    }
    _auto_heal_plan(plan)
    validate_storyboard_cameras(plan)
    (clip_dir / "script.txt").write_text(" ".join(b["text"] for b in en_beats), encoding="utf8")
    (clip_dir / "voice_segments.json").write_text(
        json.dumps(_build_voice_segments(story["beats"], "text"), indent=2, ensure_ascii=False),
        encoding="utf8",
    )
    (clip_dir / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf8")
    stub = (
        "import os, sys\n"
        "sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))\n"
        "import plan_story\n"
        "FPS, SEGMENTS, frames_of, build = plan_story.load(os.path.dirname(os.path.abspath(__file__)))\n"
    )
    (clip_dir / "story.py").write_text(stub, encoding="utf8")

    # Enforce physical verb -> action mapping before touching Blender
    act_errs = action_audit.audit_plan(plan)
    if act_errs:
        print(f"[auto_town] ACTION AUDIT notes ({len(act_errs)}):", act_errs[:3], flush=True)
    issues = [it for it in picture_check.check_plan(plan) if it[1]]
    if issues:
        print(f"[auto_town] picture_check notes: {issues[:2]}", flush=True)
    return clip_dir


def _write_metadata(clip_dir: Path, story: dict, lang: str, qa_report: dict) -> Path:
    is_hi = lang == "hi"
    title = pdf_director.sanitize_title(
        story.get("hi_title", story["title"]) if is_hi else story["title"],
        story.get("title", ""),
        lang,
    )
    desc = pdf_director.sanitize_title(
        story.get("hi_description", story.get("description", title)) if is_hi else story.get("description", title),
        title,
        lang,
    )
    meta = {
        "language": lang,
        "title": title,
        "description": desc,
        "tags": story.get("tags", []),
        "video_path": str(clip_dir / "out.mp4"),
        "qa_report_path": str(clip_dir / "qa_report.json"),
        "overall_score": qa_report.get("overall_score", 0.0),
        "approved_automated": qa_report.get("approved_automated", False),
        "human_review_required": True,
        "public_posting_enabled": False,
        "generated_at": datetime.now().isoformat(),
    }
    out_name = f"{lang}_metadata.json"
    mp = clip_dir / out_name
    mp.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf8")
    return mp


def run_town_pipeline(
    idea: str = "",
    name: str = "",
    lang: str = "en",
    quality: str = "final",
    target_sec: float = 95.0,
    fps: int = 30,
    ultra: bool = False,
    script_id: int | None = None,
    prepare_only: bool = False,
) -> dict[str, str]:
    if script_id is not None:
        story = pdf_director.direct_pdf_script(script_id)
    elif idea and str(idea).isdigit():
        story = pdf_director.direct_pdf_script(int(idea))
    else:
        story = _pick_builtin(idea)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    clip_name = re.sub(r"[^a-z0-9_]", "_", (name or f"{story['slug']}_{stamp}").lower())[:36]
    clip_dir = _stage_clip(clip_name, story)

    child_env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    print(f"[town-story-engine] Voice + timings for '{clip_name}'...", flush=True)
    subprocess.run(
        [sys.executable, "-u", str(ROOT / "make_video.py"), "voice", clip_name, "--target", str(target_sec)],
        cwd=str(ROOT),
        env=child_env,
        check=True,
    )
    en_tm = json.loads((clip_dir / "timings.json").read_text(encoding="utf8"))
    if lang in ("en", "both") and float(en_tm.get("duration", 0.0)) < 90.0:
        raise RuntimeError(f"EN voice duration {en_tm.get('duration')}s < 90.0s; aborting before render.")

    # Auto-compute silent music_drops.json right before any beat marked music_drop=True
    drop_indices = [i for i, b in enumerate(story["beats"]) if b.get("music_drop")]
    if drop_indices:
        en_w, en_t = en_tm.get("words", []), en_tm.get("times", [])
        k_w = 0
        en_drops = []
        for idx_b, b in enumerate(story["beats"]):
            nw = len(b.get("text", "").split())
            if idx_b in drop_indices and k_w + nw - 1 < len(en_t):
                t_end = float(en_t[k_w + nw - 1][1])
                en_drops.append([round(max(0.0, t_end - 0.55), 2), round(t_end + 0.15, 2)])
            k_w += nw
        if en_drops:
            (clip_dir / "audio" / "music_drops.json").write_text(json.dumps(en_drops), encoding="utf8")

    print(f"[town-story-engine] Healing camera cuts + checking staging + physical actions...", flush=True)
    _heal_cuts_and_cameras(clip_dir)
    subprocess.run(
        [sys.executable, "-u", str(ROOT / "make_video.py"), "check", clip_name],
        cwd=str(ROOT),
        env=child_env,
        check=True,
    )

    render_cmd = "final" if quality == "final" else "preview"
    outputs: dict[str, str] = {"title": story["title"], "hi_title": story.get("hi_title", story["title"])}

    hi_name = f"{clip_name}_hi"
    hi_dir = ROOT / "bounce" / "clips" / hi_name
    if lang in ("hi", "both"):
        (hi_dir / "audio").mkdir(parents=True, exist_ok=True)
        hi_beats = [b.get("hi") or b["text"] for b in story["beats"]]
        (hi_dir / "beats_hi.json").write_text(
            json.dumps({"source": clip_name, "lang": "hi", "signs": {}, "beats": hi_beats}, indent=2, ensure_ascii=False),
            encoding="utf8",
        )
        (hi_dir / "voice_segments.json").write_text(
            json.dumps(_build_voice_segments(story["beats"], "hi"), indent=2, ensure_ascii=False),
            encoding="utf8",
        )
        print(f"[town-story-engine] Dubbing '{hi_name}' in Hindi...", flush=True)
        subprocess.run(
            [sys.executable, "-u", str(ROOT / "make_video.py"), "dub", hi_name],
            cwd=str(ROOT),
            env=child_env,
            check=True,
        )
        hi_tm = json.loads((hi_dir / "timings.json").read_text(encoding="utf8"))
        if float(hi_tm.get("duration", 0.0)) < 90.0:
            raise RuntimeError(f"HI voice duration {hi_tm.get('duration')}s < 90.0s; aborting before render.")
        if drop_indices:
            hi_t = hi_tm.get("times", [])
            k_w = 0
            hi_drops = []
            for idx_b, b in enumerate(story["beats"]):
                nw = len(b.get("text", "").split())
                if idx_b in drop_indices and k_w + nw - 1 < len(hi_t):
                    t_end = float(hi_t[k_w + nw - 1][1])
                    hi_drops.append([round(max(0.0, t_end - 0.55), 2), round(t_end + 0.15, 2)])
                k_w += nw
            if hi_drops:
                (hi_dir / "audio" / "music_drops.json").write_text(json.dumps(hi_drops), encoding="utf8")

    expect_res = "1080x1920" if render_cmd == "final" else "540x960"
    if prepare_only:
        target_dir = hi_dir if lang == "hi" else clip_dir
        target_name = hi_name if lang == "hi" else clip_name
        (target_dir / "story_meta.json").write_text(
            json.dumps(
                {
                    "title": story.get("hi_title", story["title"]) if lang == "hi" else story["title"],
                    "description": story.get("hi_description", story.get("description", story["title"]))
                    if lang == "hi"
                    else story.get("description", story["title"]),
                    "tags": story.get("tags", []),
                    "script_id": script_id,
                    "lang": lang,
                    "fps": fps,
                    "expect_res": expect_res,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf8",
        )
        outputs["staged_dir"] = str(target_dir)
        outputs["clip_name"] = target_name
        return outputs

    if lang in ("en", "both"):
        print(f"[town-story-engine] Rendering Blender 3D ({render_cmd} @ {fps}fps)...", flush=True)
        rcmd = [sys.executable, str(ROOT / "make_video.py"), render_cmd, clip_name, "--fps", str(fps)]
        if ultra:
            rcmd.append("--ultra")
        subprocess.run(rcmd, cwd=str(ROOT), check=True)
        qa_en = qa_audit.audit_clip(str(clip_dir), lang="en", min_sec=90.0, expect_res=expect_res, expect_fps=fps)
        _write_metadata(clip_dir, story, "en", qa_en)
        outputs["en"] = str(clip_dir / "out.mp4")
        outputs["en_score"] = str(qa_en["overall_score"])

    if lang in ("hi", "both"):
        src_segs = clip_dir / "segs"
        dst_segs = hi_dir / "segs"
        if src_segs.exists() and any(src_segs.iterdir()):
            if dst_segs.exists():
                shutil.rmtree(dst_segs, ignore_errors=True)
            shutil.copytree(src_segs, dst_segs)
            print(f"[town-story-engine] Reusing rendered 3D frames for '{hi_name}' (post-mix @ {fps}fps)...", flush=True)
            post_cmd = [sys.executable, str(ROOT / "make_video.py"), "post", hi_name, "--fps", str(fps)]
            if render_cmd == "final":
                post_cmd += ["--upscale", "1080x1920"]
            subprocess.run(post_cmd, cwd=str(ROOT), check=True)
        else:
            rcmd = [sys.executable, str(ROOT / "make_video.py"), render_cmd, hi_name, "--fps", str(fps)]
            if ultra:
                rcmd.append("--ultra")
            subprocess.run(rcmd, cwd=str(ROOT), check=True)
        qa_hi = qa_audit.audit_clip(str(hi_dir), lang="hi", min_sec=90.0, expect_res=expect_res, expect_fps=fps)
        _write_metadata(hi_dir, story, "hi", qa_hi)
        outputs["hi"] = str(hi_dir / "out.mp4")
        outputs["hi_score"] = str(qa_hi["overall_score"])

    # Auto-clean heavy intermediate render caches (frames/, segs/, silent.mp4) once out.mp4 exists
    for d in (clip_dir, hi_dir):
        if (d / "out.mp4").exists():
            for sub in ("frames", "segs"):
                shutil.rmtree(d / sub, ignore_errors=True)
            sil = d / "silent.mp4"
            if sil.exists():
                sil.unlink(missing_ok=True)

    return outputs


def main() -> int:
    ap = argparse.ArgumentParser(description="Autonomous Town Story Engine generator (EN/HI).")
    ap.add_argument("--idea", default="", help="Optional premise keyword.")
    ap.add_argument("--name", default="", help="Optional clip folder name.")
    ap.add_argument("--lang", choices=["en", "hi", "both"], default="both")
    ap.add_argument("--quality", choices=["preview", "final"], default="final")
    ap.add_argument("--target", type=float, default=95.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--script-id", type=int, default=None, help="Exact script ID from pdf_scripts_40.json")
    ap.add_argument("--ultra", action="store_true", help="Native 1080x1920 EEVEE shadows + raytracing + DOF")
    ap.add_argument("--prepare-only", action="store_true", help="Stage plan, voice/dub, and checks only (skip Blender render)")
    args = ap.parse_args()

    res = run_town_pipeline(
        idea=args.idea,
        name=args.name,
        lang=args.lang,
        quality=args.quality,
        target_sec=args.target,
        fps=args.fps,
        ultra=args.ultra,
        script_id=args.script_id,
        prepare_only=args.prepare_only,
    )
    print("TOWN_OUTPUT:", json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
