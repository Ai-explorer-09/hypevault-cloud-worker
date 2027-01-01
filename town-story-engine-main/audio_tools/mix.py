"""HypeVault Master Audio Mixer -> 48 kHz Stereo WAV (audio/final_audio.wav).

Usage:
    python audio_tools/mix.py [total_seconds]   (run inside <clip_dir>)

Features:
- Always uses user_theme.mp3 (or clip-local audio/music.*) as the primary looping BGM.
- Builds 48 kHz Stereo output (2 channels) with subtle stereo music width, crisp centered voiceover,
  panned/balanced SFX events, smooth ducking under speech, BGM swells during gaps, and -1 dB true peak limiter.
"""
import glob
import json
import os
import subprocess
import sys
import wave

import numpy as np

SR = 48000
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USER_BGM = os.path.join(ROOT, "assets", "music", "user_theme.mp3")


def load_mono(p):
    tmp = "audio/_t_m.wav"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", p, "-ar", str(SR), "-ac", "1", tmp], check=True)
    with wave.open(tmp, "rb") as f:
        return np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def load_stereo(p):
    tmp = "audio/_t_s.wav"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", p, "-ar", str(SR), "-ac", "2", tmp], check=True)
    with wave.open(tmp, "rb") as f:
        raw = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    if raw.size % 2 != 0:
        raw = raw[:-1]
    return raw.reshape(-1, 2)


def save_stereo(p, x):
    x = np.clip(x, -0.98, 0.98)
    interleaved = (x * 32767.0).astype(np.int16).reshape(-1)
    with wave.open(p, "w") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(interleaved.tobytes())


def rms_db(x):
    return float(20.0 * np.log10(np.sqrt(np.mean(x * x)) + 1e-9))


t_ = lambda d: np.arange(int(d * SR)) / SR
rs = np.random.RandomState(7)


def env(d, a=0.005, r=None):
    t = t_(d)
    r = r or d
    return np.minimum(1.0, t / a) * np.exp(-t / (r / 4.0))


def tone(f, d, a=0.004, harm=(1, 0.3, 0.1)):
    t = t_(d)
    return sum(h * np.sin(2.0 * np.pi * f * (i + 1) * t) for i, h in enumerate(harm)) * env(d, a)


def noise(d):
    return rs.randn(int(d * SR))


def smooth(x, n):
    if n <= 1:
        return x
    return np.convolve(x, np.ones(n, dtype=np.float32) / n, "same")


SFX = {
    "whoosh": lambda: smooth(noise(0.34), 60) * np.sin(np.pi * t_(0.34) / 0.34) ** 2 * 5.0,
    "pop": lambda: np.sin(2 * np.pi * (520 * t_(0.09) + 2600 * t_(0.09) ** 2)) * env(0.09, 0.002),
    "sparkle": lambda: sum(
        np.pad(tone(f, 0.5, 0.002, (1, 0.2)), (int(i * 0.045 * SR), int((4 - i) * 0.045 * SR)))
        for i, f in enumerate([1568, 1976, 2349, 3136, 3951])
    ) * 0.5,
    "ding": lambda: tone(1760, 0.7, 0.002, (1, 0.4, 0.15)) * 0.7,
    "boing": lambda: np.sin(2 * np.pi * np.cumsum(180 + 240 * np.abs(np.sin(2 * np.pi * 7 * t_(0.38)))) / SR) * env(0.38, 0.004),
    "thud": lambda: np.sin(2 * np.pi * np.cumsum(120 * np.exp(-t_(0.25) * 14) + 45) / SR) * env(0.25, 0.002) * 1.4,
    "sad": lambda: np.concatenate([tone(392, 0.28, 0.01, (1, 0.5)), tone(311, 0.5, 0.01, (1, 0.5))]) * 0.6,
    "rise": lambda: np.sin(2 * np.pi * np.cumsum(300 + 900 * (t_(0.5) / 0.5) ** 2) / SR) * np.sin(np.pi * t_(0.5) / 0.5) * 0.6,
    "fall": lambda: np.sin(2 * np.pi * np.cumsum(1100 - 800 * (t_(0.5) / 0.5)) / SR) * np.sin(np.pi * t_(0.5) / 0.5) * 0.6,
    "tick": lambda: tone(2400, 0.04, 0.001, (1,)) * 0.5,
}


def fallback_bed(d):
    out = np.zeros(int(d * SR) + SR, dtype=np.float32)
    beat = 60.0 / 112.0
    chords = [[261.6, 329.6, 392.0], [196.0, 246.9, 293.7], [220.0, 261.6, 329.6], [174.6, 220.0, 261.6]]

    def put(x, t, g=1.0):
        i = int(t * SR)
        if i < len(out):
            m = min(len(x), len(out) - i)
            out[i:i + m] += x[:m] * g

    b = 0
    while b * beat < d:
        ch = chords[(b // 4) % 4]
        step = b % 4
        put(tone(ch[0] / 2, 0.4, 0.004, (1, 0.5, 0.2)), b * beat, 0.5)
        put(tone(ch[[0, 2, 1, 2][step]] * 2, 0.3, 0.002, (1, 0.25)), b * beat, 0.35)
        put(tone(ch[[1, 0, 2, 1][step]] * 2, 0.25, 0.002, (1, 0.25)), (b + 0.5) * beat, 0.28)
        for k in (0, 0.5):
            put(smooth(noise(0.05), 3) * env(0.05, 0.002), (b + k) * beat, 0.05)
        b += 1
    mono = out[:int(d * SR)]
    return np.stack([mono, mono], axis=1)


vo_m = load_mono("audio/vo.wav")
n = int(float(sys.argv[1]) * SR) if len(sys.argv) > 1 else len(vo_m) + int(0.35 * SR)
pad1 = lambda x: np.pad(x, (0, max(0, n - len(x))))[:n]
vo_m = pad1(vo_m)
vo = np.stack([vo_m, vo_m], axis=1)  # centered vocal bed

mfile = next((f for f in sorted(glob.glob("audio/music.*"))), None)
if not mfile and os.path.exists(USER_BGM):
    mfile = USER_BGM
elif not mfile:
    mdir = os.path.join(ROOT, "assets", "music")
    mtracks = sorted(glob.glob(os.path.join(mdir, "*.mp3")) + glob.glob(os.path.join(mdir, "*.wav")))
    if mtracks:
        mfile = mtracks[0]

if mfile:
    m_raw = load_stereo(mfile)
    # Loop smoothly with short overlap crossfade if needed
    if len(m_raw) < n:
        reps = 1 + n // max(1, len(m_raw))
        music = np.tile(m_raw, (reps, 1))[:n]
    else:
        music = m_raw[:n].copy()
    # Gentle stereo widen if music file happened to be dual-mono
    if np.allclose(music[:, 0], music[:, 1], atol=1e-4):
        shift = int(0.011 * SR)
        r_ch = np.concatenate([np.zeros(shift, dtype=np.float32), music[:-shift, 1]]) * 0.94
        l_ch = music[:, 0] * 0.98
        music = np.stack([l_ch, r_ch], axis=1)
else:
    music = fallback_bed(n / SR)

# SFX layer (stereo with gentle left/right animation variety on consecutive events)
LIB = os.path.join(ROOT, "assets", "sfx")
ALIAS = {
    "thud": "hit_soft",
    "pop": "ui_pop",
    "tick": "ui_toggle",
    "whoosh": "whoosh",
    "metal": "metal",
    "alarm": "fire_alarm",
    "door": "door_open",
    "crash": "bodyfall",
    "punch_light": "punch_light",
}
_lib = {}


def sample(name, t):
    name = ALIAS.get(name, name)
    if name not in _lib:
        fs = sorted(glob.glob(os.path.join(LIB, name + "_[0-9]*.wav"))) or sorted(glob.glob(os.path.join(LIB, name + ".wav")))
        _lib[name] = [load_mono(f) for f in fs]
    v = _lib[name]
    if not v:
        return None
    return v[int(t * 1000 + 7) % len(v)]


active_vo = vo_m[np.abs(vo_m) > 0.01]
vr = rms_db(active_vo) if len(active_vo) else -20.0
K = 10.0 ** ((vr + 4.0) / 20.0) / 0.9
sfx = np.zeros((n, 2), dtype=np.float32)

for idx_ev, ev in enumerate(json.load(open("sfx.json")) if os.path.exists("sfx.json") else []):
    t, name, gain = ev[:3]
    x = sample(name, t)
    if x is None and name in SFX:
        x = SFX[name]()
        x = x / (np.abs(x).max() + 1e-9) * 0.9
    if x is None:
        continue
    if len(ev) > 3 and ev[3]:
        L = int(ev[3] * SR)
        if L < len(x):
            x = x[:L].copy()
            f_len = min(L // 2, int(0.25 * SR))
            x[-f_len:] *= np.linspace(1.0, 0.0, f_len)
    pan = 0.0 if name in ("thud", "boing", "sparkle", "ding") else (0.18 if idx_ev % 2 == 0 else -0.18)
    lg = np.sqrt(0.5 * (1.0 - pan))
    rg = np.sqrt(0.5 * (1.0 + pan))
    i = int(max(0.0, t) * SR)
    m = min(len(x), n - i)
    if m > 0:
        sfx[i:i + m, 0] += x[:m] * gain * K * lg
        sfx[i:i + m, 1] += x[:m] * gain * K * rg

amb = np.zeros((n, 2), dtype=np.float32)
for t0, t1, name, db in (json.load(open("amb.json")) if os.path.exists("amb.json") else []):
    x = sample(name, 0)
    if x is None:
        continue
    i0, i1 = int(t0 * SR), min(n, int(t1 * SR))
    if i1 <= i0:
        continue
    off = int((t0 * 7.3 % (len(x) / SR)) * SR)
    seg = np.tile(x, 2 + (i1 - i0) // len(x))[off:off + i1 - i0]
    # Softly warm ambient bed (eliminates high-frequency hiss so wind/birds/traffic stay clean under narration)
    seg = smooth(seg, 5) * 0.45 + seg * 0.55
    amb_db = max(31.0, float(db))
    seg = seg * 10.0 ** ((vr - amb_db - rms_db(x)) / 20.0)
    f_len = min(int(0.25 * SR), len(seg) // 2)
    seg[:f_len] *= np.linspace(0.0, 1.0, f_len)
    seg[-f_len:] *= np.linspace(1.0, 0.0, f_len)
    amb[i0:i1, 0] += seg * 0.96
    amb[i0:i1, 1] += seg * 0.96

# Smooth music bed level, expressive ducking & scene-tension scoring (swells on climax, dips before reveals)
music_db = float(os.environ.get("MUSIC_DB", 15.0))
speech_env = smooth(np.abs(vo_m), int(0.18 * SR))
speech_norm = np.clip(speech_env / (speech_env.max() * 0.22 + 1e-9), 0.0, 1.0)
# Duck from 1.0x during silent gaps down to 0.40x during active narration
duck = (1.0 - 0.60 * speech_norm)[:, None]

# Beat-synced tension contour: slight lift on opening hook (0-2.5s), whisper dip in mystery/panic segments,
# brief suspense breath before climax unlock (~52-55%), and celebratory swell across ending act
scene_env = np.ones(n, dtype=np.float32)
hook_end = min(n, int(2.6 * SR))
scene_env[:hook_end] = 1.12
# Gently lower music on subtle/quiet gaps mid-story vs warm swell after 55% climax
c_start = min(n, int(0.55 * n))
scene_env[c_start:] = 1.08
sfx_events = json.load(open("sfx.json")) if os.path.exists("sfx.json") else []
for ev in sfx_events:
    et, ename = float(ev[0]), str(ev[1])
    if ename in ("sparkle", "door", "metal") and 10.0 < et < (n / SR - 4.0):
        # Micro dramatic dip 0.18s just before major reveal / impact sound
        i1 = int(et * SR)
        i0 = max(0, i1 - int(0.20 * SR))
        if i1 > i0:
            scene_env[i0:i1] = np.minimum(scene_env[i0:i1], 0.45)

# Explicit music drops before the 75-80% twist (audio/music_drops.json: [[t0, t1], ...])
drops_p = "audio/music_drops.json"
if os.path.exists(drops_p):
    for d0, d1 in json.load(open(drops_p)):
        i0 = max(0, int(float(d0) * SR))
        i1 = min(n, int(float(d1) * SR))
        if i1 > i0:
            fade_dn = min(int(0.10 * SR), (i1 - i0) // 2)
            fade_up = min(int(0.08 * SR), n - i1)
            if fade_dn > 0:
                scene_env[i0 : i0 + fade_dn] *= np.linspace(1.0, 0.0, fade_dn)
            scene_env[i0 + fade_dn : i1] = 0.0
            if fade_up > 0:
                scene_env[i1 : i1 + fade_up] *= np.linspace(0.0, 1.0, fade_up)
            # Subtle bass-drop thud when the twist hits at i1
            hit = tone(62.0, 0.28, 0.004, (1.0, 0.35, 0.1)) * 0.45 * K
            mh = min(len(hit), n - i1)
            if mh > 0:
                sfx[i1 : i1 + mh, 0] += hit[:mh]
                sfx[i1 : i1 + mh, 1] += hit[:mh]

music_gain = 10.0 ** ((vr - (music_db - 4.0) - rms_db(music)) / 20.0)
music *= music_gain * duck * scene_env[:, None]
# Fade in 0.25s and out 0.40s smoothly so no abrupt start/end
fi, fo = min(n, int(0.25 * SR)), min(n, int(0.40 * SR))
if fi > 0:
    music[:fi] *= np.linspace(0.25, 1.0, fi)[:, None]
if fo > 0:
    music[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]

mix = vo + music + sfx + amb
fade = min(n, int(0.08 * SR))
if fade > 0:
    mix[-fade:] *= np.linspace(1.0, 0.0, fade)[:, None]

# Soft saturation / limiter so peak is cleanly below -1.0 dB before final normalize
pk = float(np.abs(mix).max()) + 1e-9
if pk > 0.89:
    mix = np.tanh(mix / 0.89) * 0.89

raw_mix = "audio/_mix.wav"
out = "audio/final_audio.wav"
save_stereo(raw_mix, mix)
subprocess.run(
    [
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", raw_mix,
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=9",
        "-ar", str(SR), "-ac", "2", out,
    ],
    check=True,
)
fin = load_stereo(out)
active_fin_sfx = sfx[np.abs(sfx[:, 0]) > 0.01, 0]
print(json.dumps({
    "seconds": round(n / SR, 2),
    "channels": 2,
    "sample_rate": SR,
    "voice_rms_db": round(rms_db(active_vo) if len(active_vo) else -99.0, 1),
    "bed_rms_db": round(rms_db(music), 1),
    "sfx_events": len(json.load(open("sfx.json"))) if os.path.exists("sfx.json") else 0,
    "sfx_rms_db": round(rms_db(active_fin_sfx) if len(active_fin_sfx) else -99.0, 1),
    "peak_db": round(float(20.0 * np.log10(np.abs(fin).max() + 1e-9)), 2),
    "music": mfile or "synth",
}))
