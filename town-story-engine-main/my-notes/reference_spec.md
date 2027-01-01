# HypeVault — Reference Video Analysis & Production Specification

Generated from direct frame + audio inspection of the 4 reference videos (`ig_reels/`) and `town_fast_01/out.mp4`.

## 1. Benchmark Properties Measured on the 4 Reference Reels
- **Specs**: `720x1280` vertical 9:16, `30 fps`, H.264 MP4, AAC Stereo `44.1 kHz`, durations `112.9s – 128.8s`.
- **Subjects**:
  1. `ref1`: First-person narrator **Eli** + dog **Ben** living in a coastal town built on a giant swimming turtle's shell, attacked by orcas (`112.9s`).
  2. `ref2`: Town built inside a giant shark's mouth with tooth-houses, tide rushing to the green stomach acid, and a giant clock tower (`126.4s`).
  3. `ref3`: Town next to a 1,000-ft golden haystack mountain with "COW'S HAY SHOP", "COW BANK", "X TOOL SHOP X", dynamite/blower escalation, grandma's hairpin payoff (`115.9s`).
  4. `ref4`: Underground 60-floor spiral town + classroom + "DO NOT OPEN" vault door leading out to flower meadows and a rollercoaster (`124.8s`).
- **Storytelling Rhythm**:
  - **0–3s Hook**: Dramatic wide/aerial spectacle shot establishing an impossible world + rule/consequence immediately.
  - **3–25s World Examples + Humor + Secondary Character Voice**: e.g., Eli introduces dog Ben (`"Ben."` spoken in a deep funny voice).
  - **25–65s Crisis & Action Escalation**: Tangible props, signs (`JUNE`, `NET LOST`, `DO NOT OPEN`, `FLOOR 100`), failed helpers, physical contact actions (pulling, swimming, blowing hay, opening vault).
  - **65–115s Climax & Loophole Payoff**: Visually solved with concrete action and a punchline callback.
- **Cinematography & Visuals**:
  - Varied framing: aerial orbit, high overlook, low hero up-angles, close-up eye/reaction shots, OTS dialogue, vignette binoculars, first-person POVs.
  - Vivid saturated colors, grounded character contact, crisp environmental props/signs, atmospheric particles & sky gradients.
- **Audio & Captions**:
  - Upbeat playful chiptune/marimba-synth BGM (`user_theme.mp3`) continuously driving tempo, ducking smoothly under conversational voiceover and swelling on gaps.
  - Multi-speaker character voices + punchy sound effects synced to physical actions.
  - Clean single/two-word captions in mobile-safe lower action area (thick dark outline, drop shadow, never hiding faces).

## 2. Defects Diagnosed in `town_fast_01/out.mp4` & Root Causes
1. **Wrong BGM**: `mix.py` picked random `output004.mp3` instead of the user's attached synth loop `user_theme.mp3`.
2. **Flat / Disconnected Script**: `pigeon_per_step` jumped randomly across 27 3-second unrelated mini-scenes on stock school/park sets with 3rd-person voice and weak climax.
3. **Mono Audio**: `mix.py` wrote 1-channel mono WAV (`48 kHz`) instead of 2-channel stereo (`48 kHz`), and `edge()` hit 1006 disconnect on rapid Hindi bursts.
4. **Caption Overlap & Single-Thread Bottleneck**: `post.py` placed captions at `y = 61%` (crossing character torsos/necks) and lacked word-emphasis coloring.
5. **Visual Flatness & 15fps**: `--quality fast` dropped shadows, glow/bloom, and FPS (`15fps`, `540p -> 720p`) instead of full `1080x1920 @ 30fps` master delivery with contact grounding, highlight bloom, rich custom spectacle sets, and multi-angle cameras (`ots`, `whip`, `ground`, `xclose`).
