"""Generate reusable local SFX, 3D .cube Color Grading LUTs, and 9:16 VFX/Overlay textures."""

from __future__ import annotations

from pathlib import Path
import wave

import numpy as np
from PIL import Image, ImageDraw
from scipy.signal import butter, lfilter

from config import PROJECT_DIR, get_ffmpeg_exe

ASSETS = PROJECT_DIR / "assets"
SFX_DIR = ASSETS / "sfx"
LUTS_DIR = ASSETS / "luts"
OV_DIR = ASSETS / "overlays"
SR = 44100


def _write_wav(path: Path, samples: np.ndarray) -> None:
    peak = np.max(np.abs(samples)) or 1.0
    norm = np.clip(samples / peak * 0.88, -1.0, 1.0)
    pcm = (norm * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def _bandpass(data: np.ndarray, low: float, high: float) -> np.ndarray:
    b, a = butter(2, [low / (SR / 2), min(0.98, high / (SR / 2))], btype="band")
    return lfilter(b, a, data)


def build_sfx() -> list[str]:
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)

    # 1. Fast transition whoosh (0.45s)
    t = np.linspace(0, 0.45, int(SR * 0.45), endpoint=False)
    noise = rng.normal(0, 1, len(t))
    env = np.sin(np.pi * (t / 0.45)) ** 1.6
    _write_wav(SFX_DIR / "whoosh_fast.wav", _bandpass(noise, 280, 2600) * env)

    # 2. Pop bubble (0.14s)
    t = np.linspace(0, 0.14, int(SR * 0.14), endpoint=False)
    freq = 280 + 720 * (t / 0.14) ** 0.7
    phase = 2 * np.pi * np.cumsum(freq) / SR
    _write_wav(SFX_DIR / "pop_bubble.wav", np.sin(phase) * np.exp(-t * 26))

    # 3. Comic spring boing (0.42s)
    t = np.linspace(0, 0.42, int(SR * 0.42), endpoint=False)
    freq = 220 + 180 * np.exp(-t * 4) + 38 * np.sin(2 * np.pi * 16 * t)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    _write_wav(SFX_DIR / "boing_comic.wav", np.sin(phase) * np.exp(-t * 5.5))

    # 4. Angry steam hiss (0.55s)
    t = np.linspace(0, 0.55, int(SR * 0.55), endpoint=False)
    noise = rng.normal(0, 1, len(t))
    env = np.exp(-t * 4.5) * np.minimum(1.0, t / 0.03)
    _write_wav(SFX_DIR / "steam_hiss.wav", _bandpass(noise, 2200, 9500) * env)

    # 5. Dramatic reveal thud (0.60s)
    t = np.linspace(0, 0.60, int(SR * 0.60), endpoint=False)
    sub = np.sin(2 * np.pi * (95 * np.exp(-t * 7) + 42) * t) * np.exp(-t * 5.2)
    crack = _bandpass(rng.normal(0, 1, len(t)), 250, 2000) * np.exp(-t * 35) * 0.5
    _write_wav(SFX_DIR / "dramatic_thud.wav", sub + crack)

    # 6. Idea / Twist bell ding (0.65s)
    t = np.linspace(0, 0.65, int(SR * 0.65), endpoint=False)
    ding = (np.sin(2 * np.pi * 1046.5 * t) + 0.45 * np.sin(2 * np.pi * 2093 * t)) * np.exp(-t * 5.5)
    _write_wav(SFX_DIR / "ding_idea.wav", ding)

    # 7. Crisp percussive clack / tick (0.09s)
    t = np.linspace(0, 0.09, int(SR * 0.09), endpoint=False)
    clack = _bandpass(rng.normal(0, 1, len(t)), 1400, 5200) * np.exp(-t * 55)
    _write_wav(SFX_DIR / "clack_tick.wav", clack)

    return sorted(p.name for p in SFX_DIR.glob("*.wav"))


def build_luts() -> list[str]:
    """Create 17x17x17 .cube 3D LUT files usable directly via FFmpeg lut3d filter."""
    LUTS_DIR.mkdir(parents=True, exist_ok=True)
    n = 17

    def write_cube(name: str, transform) -> None:
        lines = [f"TITLE \"{name}\"", f"LUT_3D_SIZE {n}"]
        for b in range(n):
            for g in range(n):
                for r in range(n):
                    rr, gg, bb = transform(r / (n - 1), g / (n - 1), b / (n - 1))
                    lines.append(f"{rr:.5f} {gg:.5f} {bb:.5f}")
        (LUTS_DIR / f"{name}.cube").write_text("\n".join(lines), encoding="utf-8")

    # Warm storybook glow (slightly lifted warm highlights, rich darks)
    write_cube(
        "storybook_warm",
        lambda r, g, b: (
            min(1.0, max(0.0, (r ** 0.92) * 1.04)),
            min(1.0, max(0.0, (g ** 0.97) * 1.00)),
            min(1.0, max(0.0, (b ** 1.06) * 0.94)),
        ),
    )
    # Mystery teal-amber cinema look
    write_cube(
        "mystery_noir",
        lambda r, g, b: (
            min(1.0, max(0.0, r * (0.90 + 0.14 * r))),
            min(1.0, max(0.0, g * 0.98)),
            min(1.0, max(0.0, b * (1.12 - 0.14 * b))),
        ),
    )
    # Punchy S-curve vibrant Short look
    def _scurve(v: float) -> float:
        return v * v * (3.0 - 2.0 * v)

    write_cube(
        "vibrant_pop",
        lambda r, g, b: (
            min(1.0, max(0.0, 0.35 * r + 0.65 * _scurve(r))),
            min(1.0, max(0.0, 0.35 * g + 0.65 * _scurve(g))),
            min(1.0, max(0.0, 0.35 * b + 0.65 * _scurve(b))),
        ),
    )
    return sorted(p.name for p in LUTS_DIR.glob("*.cube"))


def build_overlays(w: int = 720, h: int = 1280) -> list[str]:
    OV_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)

    # 1. Soft radial cinema vignette
    yy, xx = np.mgrid[0:h, 0:w]
    nx = (xx - w / 2) / (w / 2)
    ny = (yy - h / 2) / (h / 2)
    dist = np.sqrt(nx**2 + ny**2)
    alpha = np.clip((dist - 0.55) / 0.85, 0, 1) ** 1.6 * 155
    vig = np.zeros((h, w, 4), dtype=np.uint8)
    vig[:, :, 3] = alpha.astype(np.uint8)
    Image.fromarray(vig, "RGBA").save(OV_DIR / "vignette_soft.png")

    # 2. Optical film grain texture
    grain_val = rng.integers(105, 155, (h, w), dtype=np.uint8)
    grain_rgba = np.zeros((h, w, 4), dtype=np.uint8)
    grain_rgba[:, :, 0] = grain_val
    grain_rgba[:, :, 1] = grain_val
    grain_rgba[:, :, 2] = grain_val
    grain_rgba[:, :, 3] = 28
    Image.fromarray(grain_rgba, "RGBA").save(OV_DIR / "film_grain.png")

    # 3. Comic action speed lines
    burst = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(burst)
    cx, cy = w // 2, int(h * 0.46)
    for deg in range(0, 360, 9):
        rad = np.deg2rad(deg)
        r0 = 270 + int(rng.integers(20, 95))
        r1 = 920
        x0, y0 = cx + r0 * np.cos(rad), cy + r0 * np.sin(rad)
        x1, y1 = cx + r1 * np.cos(rad), cy + r1 * np.sin(rad)
        bd.line([(x0, y0), (x1, y1)], fill=(255, 255, 255, 135), width=3)
    burst.save(OV_DIR / "comic_burst.png")
    return sorted(p.name for p in OV_DIR.glob("*.png"))


def build_intense_bgm() -> list[str]:
    """Synthesize intense minor-key thriller/suspense BGM scores for engaging storytelling."""
    import subprocess

    music_dir = ASSETS / "music"
    music_dir.mkdir(parents=True, exist_ok=True)
    ff = get_ffmpeg_exe()
    rng = np.random.default_rng(99)

    specs = [
        ("intense_thriller_pulse.mp3", 122, [55.0, 65.41, 73.42, 61.74]),
        ("intense_mystery_tension.mp3", 112, [49.0, 58.27, 65.41, 55.0]),
        ("intense_epic_build.mp3", 128, [65.41, 77.78, 87.31, 73.42]),
    ]
    created: list[str] = []
    dur = 32.0
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)

    for fname, bpm, bass_seq in specs:
        beat_sec = 60.0 / bpm
        # Driving minor sub-bass + octave harmonic pulse
        sig = np.zeros_like(t)
        total_beats = int(dur / beat_sec)
        for b in range(total_beats):
            f0 = bass_seq[(b // 4) % len(bass_seq)]
            b_start = b * beat_sec
            mask = (t >= b_start) & (t < b_start + beat_sec)
            lt = t[mask] - b_start
            env = np.exp(-lt * 4.8) * np.minimum(1.0, lt / 0.01)
            sig[mask] += (
                0.55 * np.sin(2 * np.pi * f0 * lt)
                + 0.25 * np.sin(2 * np.pi * f0 * 2.0 * lt)
                + 0.12 * np.sin(2 * np.pi * f0 * 3.0 * lt)
            ) * env

            # Tension 16th/8th clockwork tick + low kick on beats 0 & 2
            if b % 4 in (0, 2):
                k_env = np.exp(-lt * 22.0)
                k_freq = 120.0 * np.exp(-lt * 28.0) + 45.0
                sig[mask] += 0.55 * np.sin(2 * np.pi * k_freq * lt) * k_env
            tick_mask = mask & ((t - b_start) < 0.05)
            sig[tick_mask] += _bandpass(rng.normal(0, 1, int(np.sum(tick_mask))), 3500, 8500) * 0.22

        # Evolving dark fifth pad shimmer
        for mult, amp in ((2.0, 0.14), (3.0, 0.11), (3.58, 0.08)):
            f_pad = bass_seq[0] * mult
            sig += amp * np.sin(2 * np.pi * f_pad * t) * (0.65 + 0.35 * np.sin(2 * np.pi * 0.12 * t))

        wav_tmp = music_dir / f"_{fname}.wav"
        mp3_out = music_dir / fname
        _write_wav(wav_tmp, sig)
        subprocess.run(
            [ff, "-y", "-i", str(wav_tmp), "-c:a", "libmp3lame", "-b:a", "192k", str(mp3_out)],
            capture_output=True,
        )
        wav_tmp.unlink(missing_ok=True)
        if mp3_out.exists():
            created.append(fname)
    return created


if __name__ == "__main__":
    print("SFX:", build_sfx())
    print("LUTS:", build_luts())
    print("OVERLAYS:", build_overlays())
    print("INTENSE_BGM:", build_intense_bgm())
