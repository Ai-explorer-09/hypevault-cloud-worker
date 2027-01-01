"""Make the narration for a video: <clip>/audio/vo_raw.(mp3|wav), from the clip's script.txt.

    python audio_tools/make_voice.py <clip_dir>                 use the voice picked in settings.json
    python audio_tools/make_voice.py <clip_dir> --provider kokoro --voice am_puck
    python audio_tools/make_voice.py --list [provider]          show some voices you can pick

Three ways to make the voice (pick one in settings.json -> "voice" -> "provider"):

    edge        FREE. Microsoft's online voices (no account, no key). Needs internet.     (default)
    kokoro      FREE. Runs on your own computer, works offline. Downloads ~340 MB the first time.
    elevenlabs  The best voices. Needs an ElevenLabs key in keys.env (free plan: about 10 minutes a month).

If the picked one fails, the free ones are tried next, so you always get a voice.
"""
import argparse
import asyncio
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import settings  # noqa: E402

DEFAULT_VOICE = {"edge": "en-US-AndrewNeural", "kokoro": "am_puck", "elevenlabs": "TX3LPaxmHKxFdv7VOQHJ"}
SOME_VOICES = {
    "edge": ["en-US-AndrewNeural (young man, default)", "en-US-BrianNeural (relaxed man)",
             "en-US-ChristopherNeural (deep man)", "en-US-EricNeural (bright man)", "en-US-AvaNeural (young woman)",
             "en-US-JennyNeural (friendly woman)", "en-US-AnaNeural (kid girl)", "en-GB-RyanNeural (British man)",
             "...all of them: python -m edge_tts --list-voices"],
    "kokoro": ["am_puck (young man, default)", "am_michael (man)", "am_adam (deep man)", "am_echo (man)",
               "af_heart (woman)", "af_bella (woman)", "af_nicole (soft woman)", "bm_george (British man)"],
    "elevenlabs": ["TX3LPaxmHKxFdv7VOQHJ (Liam, default)", "pNInz6obpgDQGcFmaJgB (Adam)",
                   "ErXwobaYiN019PkySvjV (Antoni)", "...or paste any voice id from elevenlabs.io/app/voice-library"],
}
KOKORO_DIR = os.path.join(os.path.expanduser("~"), ".cache", "kokoro")
KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}


SPEAKER_VOICES_EN = {
    "narrator": ("en-US-GuyNeural", 0.0, 2),
    "friend": ("en-US-JennyNeural", 0.0, 2),
    "girl": ("en-US-AvaNeural", 0.0, 3),
    "kid": ("en-US-AnaNeural", 0.0, 4),
    "mom": ("en-US-AvaNeural", 0.0, 1),
    "mayor": ("en-US-ChristopherNeural", 0.0, -4),
    "dad": ("en-US-ChristopherNeural", 0.0, -3),
    "doctor": ("en-US-RogerNeural", 0.0, 0),
    "dog": ("en-GB-RyanNeural", 0.0, -9),
    "villain": ("en-US-ChristopherNeural", 0.0, -6),
}
SPEAKER_VOICES_HI = {
    "narrator": ("hi-IN-MadhurNeural", 0.0, 2),
    "friend": ("hi-IN-SwaraNeural", 0.0, 2),
    "girl": ("hi-IN-SwaraNeural", 0.0, 3),
    "kid": ("hi-IN-SwaraNeural", 0.0, 5),
    "mom": ("hi-IN-SwaraNeural", 0.0, 1),
    "mayor": ("hi-IN-MadhurNeural", 0.0, -5),
    "dad": ("hi-IN-MadhurNeural", 0.0, -4),
    "doctor": ("hi-IN-MadhurNeural", 0.0, -2),
    "dog": ("hi-IN-MadhurNeural", 0.0, -9),
    "villain": ("hi-IN-MadhurNeural", 0.0, -6),
}
EMOTION_MOD = {
    "hook": (0.0, 2, 0.10),
    "excited": (0.0, 3, 0.11),
    "shock": (0.0, 3, 0.13),
    "panic": (0.0, 4, 0.10),
    "whisper": (0.0, -3, 0.18),
    "sad": (0.0, -3, 0.18),
    "question": (0.0, 2, 0.15),
    "normal": (0.0, 0, 0.12),
}


def _split_expressive_clauses(text):
    """Split text into expressive chunks so !, ?, and ... get human pauses, pitch, and speed."""
    import re
    raw_chunks = [c.strip() for c in re.split(r"(?<=[.!?])\s+|(?<=\.\.\.)\s*", text) if c.strip()]
    out = []
    for ch in raw_chunks:
        pause_after = 0.22 if ("..." in ch or ch.endswith("?")) else (0.14 if ch.endswith("!") else 0.10)
        if "..." in ch or any(k in ch.lower() for k in ("secret", "whisper", "quietly", "chupke", "raaz")):
            emo = "whisper"
        elif ch.endswith("!"):
            emo = "excited"
        elif ch.endswith("?"):
            emo = "question"
        else:
            emo = "normal"
        out.append({"text": ch.replace("...", ""), "speaker": "narrator", "emotion": emo, "pause": pause_after})
    return out or [{"text": text, "speaker": "narrator", "emotion": "normal", "pause": 0.0}]


def edge(text, voice, speed, out_dir, segments=None):
    import edge_tts
    import numpy as np
    import subprocess
    import time
    import wave

    is_hi = any("\u0900" <= c <= "\u097f" for c in text)
    if is_hi and not voice.startswith("hi-"):
        voice = "hi-IN-MadhurNeural"

    def _run_edge_save(txt, use_voice, rate_s, pitch_s, dst):
        async def _save():
            kw = {"rate": rate_s}
            if pitch_s:
                kw["pitch"] = pitch_s
            await asyncio.wait_for(edge_tts.Communicate(txt, use_voice, **kw).save(dst), timeout=25.0)

        last_err = None
        for attempt in range(3):
            try:
                asyncio.run(_save())
                if os.path.exists(dst) and os.path.getsize(dst) >= 500:
                    return
                last_err = RuntimeError("empty audio chunk")
            except Exception as exc:
                last_err = exc
            time.sleep(0.8 * (attempt + 1))
        raise last_err

    def _decode_chunk(wav_path):
        with wave.open(wav_path, "rb") as wf:
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        nz = np.where(np.abs(pcm) > 0.005)[0]
        if len(nz) > 0:
            pad_lead = int(0.025 * sr)
            pad_tail = int(0.060 * sr)
            pcm = pcm[max(0, nz[0] - pad_lead):min(len(pcm), nz[-1] + pad_tail)]
        rms_val = float(np.sqrt(np.mean(pcm * pcm)) + 1e-9)
        if rms_val < 0.005:
            raise RuntimeError(f"silent/corrupt audio chunk: rms={rms_val:.5f}")
        pcm = np.clip(pcm * (0.14 / rms_val), -0.95, 0.95)
        f_len = min(len(pcm) // 4, int(0.008 * sr))
        if f_len > 1:
            pcm[:f_len] *= np.linspace(0.0, 1.0, f_len)
            pcm[-f_len:] *= np.linspace(1.0, 0.0, f_len)
        return pcm

    def _text_tokens(s):
        import re as _re
        return [w for w in _re.findall(r"[^\s\".,!?;:¿¡।]+", s.lower()) if w]

    def _char_recall(expected, heard):
        import difflib
        e = "".join(_text_tokens(expected))
        h = "".join(_text_tokens(heard))
        if not e:
            return 1.0
        return difflib.SequenceMatcher(None, e, h).ratio()

    segs = segments if segments else _split_expressive_clauses(text)
    if len(segs) <= 1 and not segments:
        rate = "%+d%%" % round((speed - 1.0) * 100)
        path = os.path.join(out_dir, "vo_raw.mp3")
        _run_edge_save(text, voice, rate, None, path)
        if os.path.getsize(path) < 2000:
            raise RuntimeError("Microsoft sent back an empty voice file")
        return path

    parts = []
    sr = 24000
    spk_map = SPEAKER_VOICES_HI if is_hi else SPEAKER_VOICES_EN

    async def _run_edge_batch(jobs):
        sem = asyncio.Semaphore(4)

        async def _one(txt, use_voice, rate_s, pitch_s, dst):
            async with sem:
                last_err = None
                for attempt in range(3):
                    try:
                        kw = {"rate": rate_s}
                        if pitch_s:
                            kw["pitch"] = pitch_s
                        await asyncio.wait_for(edge_tts.Communicate(txt, use_voice, **kw).save(dst), timeout=25.0)
                        if os.path.exists(dst) and os.path.getsize(dst) >= 500:
                            return
                        last_err = RuntimeError("empty audio chunk")
                    except Exception as exc:
                        last_err = exc
                    await asyncio.sleep(0.6 * (attempt + 1))
                raise last_err

        await asyncio.gather(*(_one(*j) for j in jobs))

    asr_model = None
    try:
        from faster_whisper import WhisperModel
        asr_model = WhisperModel("base", device="cpu", compute_type="int8")
    except Exception:
        asr_model = None
    qc_rows = []
    try:
        from scipy.signal import resample_poly

        chunk_meta = []
        tts_jobs = []
        for idx, seg in enumerate(segs):
            chunk_txt = seg["text"].strip()
            if not chunk_txt:
                continue
            spk = seg.get("speaker", "narrator")
            emo = seg.get("emotion", "normal")
            base_v, spk_r, spk_hz = spk_map.get(spk, (voice, 0.0, 0))
            if spk == "narrator" and not segments:
                base_v = voice
            emo_r, emo_hz, default_p = EMOTION_MOD.get(emo, (0.0, 0, 0.12))
            pause_s = float(seg.get("pause", default_p))
            c_rate = "%+d%%" % max(-25, min(25, round(((speed + spk_r + emo_r) - 1.0) * 100)))
            pitch_val = int(round(spk_hz + emo_hz))
            pitch = f"{pitch_val:+d}Hz"

            tmp_mp3 = os.path.join(out_dir, "_chunk_%d.mp3" % idx)
            tmp_wav = os.path.join(out_dir, "_chunk_%d.wav" % idx)
            tts_jobs.append((chunk_txt, base_v, c_rate, pitch, tmp_mp3))
            chunk_meta.append((idx, chunk_txt, spk, base_v, spk_hz, pause_s, tmp_mp3, tmp_wav))

        if tts_jobs:
            asyncio.run(_run_edge_batch(tts_jobs))

        chunk_pcms = []
        chunk_windows = []
        cur_sec = 0.0
        for row_i, (idx, chunk_txt, spk, base_v, spk_hz, pause_s, tmp_mp3, tmp_wav) in enumerate(chunk_meta):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", tmp_mp3, "-ar", str(sr), "-ac", "1", tmp_wav], check=True)
            pcm = _decode_chunk(tmp_wav)
            dur_c = len(pcm) / float(sr)
            chunk_pcms.append(pcm)
            chunk_windows.append((cur_sec, cur_sec + dur_c))
            cur_sec += dur_c
            if pause_s > 0 and row_i < len(chunk_meta) - 1:
                cur_sec += pause_s

        # Single-pass ASR QC over merged audio (~8x faster than per-chunk calls) with targeted per-chunk retry
        heard_spans = []
        if asr_model is not None and chunk_pcms:
            combined_parts = []
            for row_i, pcm in enumerate(chunk_pcms):
                combined_parts.append(pcm)
                pause_s = chunk_meta[row_i][5]
                if pause_s > 0 and row_i < len(chunk_meta) - 1:
                    combined_parts.append(np.zeros(int(pause_s * sr), dtype=np.float32))
            full_16k = resample_poly(np.concatenate(combined_parts), 2, 3).astype(np.float32)
            s_iter, _ = asr_model.transcribe(
                full_16k,
                language=("hi" if is_hi else "en"),
                beam_size=1,
                word_timestamps=True,
                condition_on_previous_text=False,
            )
            for s in s_iter:
                w_list = getattr(s, "words", None) or []
                if w_list:
                    for w in w_list:
                        wt = (w.word or "").strip()
                        if wt:
                            heard_spans.append((w.start, w.end, wt))
                elif (s.text or "").strip():
                    heard_spans.append((s.start, s.end, s.text.strip()))

        for row_i, (idx, chunk_txt, spk, base_v, spk_hz, pause_s, tmp_mp3, tmp_wav) in enumerate(chunk_meta):
            pcm = chunk_pcms[row_i]
            t0_w, t1_w = chunk_windows[row_i]
            asr_ratio = 1.0
            regenerated = False
            if asr_model is not None and len(_text_tokens(chunk_txt)) >= 4:
                win_txt = " ".join(
                    wt for (ws, we, wt) in heard_spans if we >= (t0_w - 0.06) and ws <= (t1_w + 0.06)
                ).strip()
                asr_ratio = _char_recall(chunk_txt, win_txt) if heard_spans else 1.0
                if asr_ratio < 0.55:
                    # Retry once with completely clean steady baseline prosody
                    _run_edge_save(chunk_txt, base_v, "+0%", f"{int(round(spk_hz)):+d}Hz" if spk_hz else "+0Hz", tmp_mp3)
                    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", tmp_mp3, "-ar", str(sr), "-ac", "1", tmp_wav], check=True)
                    pcm2 = _decode_chunk(tmp_wav)
                    p16_2 = resample_poly(pcm2, 2, 3).astype(np.float32)
                    s_iter2, _ = asr_model.transcribe(
                        p16_2, language=("hi" if is_hi else "en"), beam_size=1,
                        without_timestamps=True, condition_on_previous_text=False, initial_prompt=chunk_txt[:200],
                    )
                    heard2 = " ".join(s.text.strip() for s in s_iter2).strip()
                    r2 = _char_recall(chunk_txt, heard2)
                    if r2 >= asr_ratio:
                        pcm, asr_ratio = pcm2, r2
                    regenerated = True
            qc_rows.append({"idx": idx, "speaker": spk, "dur": round(len(pcm) / sr, 2), "asr_ratio": round(asr_ratio, 3), "regenerated": regenerated})
            parts.append(pcm)
            if pause_s > 0 and row_i < len(chunk_meta) - 1:
                parts.append(np.zeros(int(pause_s * sr), dtype=np.float32))
            for fp in (tmp_mp3, tmp_wav):
                if os.path.exists(fp):
                    os.remove(fp)
        if qc_rows:
            json.dump({"lang": "hi" if is_hi else "en", "chunks": qc_rows, "mean_asr_ratio": round(sum(r["asr_ratio"] for r in qc_rows) / len(qc_rows), 3)}, open(os.path.join(out_dir, "vo_qc.json"), "w", encoding="utf8"), indent=2, ensure_ascii=False)
    except Exception:
        for idx in range(len(segs)):
            for ext in ("mp3", "wav"):
                fp = os.path.join(out_dir, f"_chunk_{idx}.{ext}")
                if os.path.exists(fp):
                    os.remove(fp)
        rate = "%+d%%" % round((speed - 1.0) * 100)
        path = os.path.join(out_dir, "vo_raw.mp3")
        _run_edge_save(text, voice, rate, None, path)
        if os.path.getsize(path) < 2000:
            raise RuntimeError("Microsoft sent back an empty voice file")
        return path

    merged = np.concatenate(parts) if parts else np.zeros(sr, dtype=np.float32)
    out_wav = os.path.join(out_dir, "vo_raw.wav")
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((np.clip(merged, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())
    return out_wav


def kokoro_ready():
    return all(os.path.exists(os.path.join(KOKORO_DIR, f)) for f in KOKORO_FILES)


def kokoro_download():
    os.makedirs(KOKORO_DIR, exist_ok=True)
    for name, url in KOKORO_FILES.items():
        dst = os.path.join(KOKORO_DIR, name)
        if not os.path.exists(dst):
            print("downloading the free Kokoro voice model (%s, one time only)..." % name)
            urllib.request.urlretrieve(url, dst + ".part")
            os.replace(dst + ".part", dst)


def kokoro(text, voice, speed, out_dir):
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro
    kokoro_download()
    tts = Kokoro(os.path.join(KOKORO_DIR, "kokoro-v1.0.onnx"), os.path.join(KOKORO_DIR, "voices-v1.0.bin"))
    samples, sr = tts.create(text, voice=voice, speed=float(speed), lang="en-us")
    path = os.path.join(out_dir, "vo_raw.wav")
    sf.write(path, np.asarray(samples, dtype=np.float32), sr)
    return path


def elevenlabs(text, voice, speed, out_dir):
    key = settings.key("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("no ELEVENLABS_API_KEY in keys.env")
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/text-to-speech/%s" % voice,
        data=json.dumps(dict(text=text, model_id="eleven_multilingual_v2",
                             voice_settings=dict(stability=0.45, similarity_boost=0.8,
                                                 speed=max(0.7, min(1.2, speed))))).encode(),
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    path = os.path.join(out_dir, "vo_raw.mp3")
    try:
        data = urllib.request.urlopen(req, timeout=300).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError("ElevenLabs said no (HTTP %d): %s" % (e.code, e.read()[:300].decode("utf8", "replace")))
    open(path, "wb").write(data)
    return path


PROVIDERS = dict(edge=edge, kokoro=kokoro, elevenlabs=elevenlabs)


def make(clip, provider=None, voice=None, speed=None):
    cfg = settings.load()["voice"]
    provider = provider or cfg.get("provider", "edge")
    speed = float(speed or cfg.get("speed", 1.1))
    text = open(os.path.join(clip, "script.txt"), encoding="utf8").read().strip()
    seg_path = os.path.join(clip, "voice_segments.json")
    segments = json.load(open(seg_path, encoding="utf8")) if os.path.exists(seg_path) else None
    out_dir = os.path.join(clip, "audio")
    os.makedirs(out_dir, exist_ok=True)
    for old in ("vo_raw.mp3", "vo_raw.wav"):
        if os.path.exists(os.path.join(out_dir, old)):
            os.remove(os.path.join(out_dir, old))
    order = [provider] + [p for p in ("edge", "kokoro") if p != provider]
    for i, p in enumerate(order):
        v = (voice or cfg.get(p + "_voice")) if i == 0 else cfg.get(p + "_voice")
        v = (v or DEFAULT_VOICE[p]).split(" ")[0]
        try:
            if p == "edge":
                path = edge(text, v, speed, out_dir, segments=segments)
            else:
                path = PROVIDERS[p](text, v, speed, out_dir)
            print("voice made with %s (%s) -> %s" % (p, v, path))
            return path
        except Exception as e:  # noqa: BLE001  (try the next free one)
            print("the %s voice did not work: %s" % (p, e))
    sys.exit("No voice could be made. Check your internet, or record yourself and save it as "
             + os.path.join(out_dir, "vo_raw.mp3"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip", nargs="?")
    ap.add_argument("--provider", choices=list(PROVIDERS))
    ap.add_argument("--voice")
    ap.add_argument("--speed", type=float)
    ap.add_argument("--list", nargs="?", const="all")
    a = ap.parse_args()
    if a.list:
        for p, vs in SOME_VOICES.items():
            if a.list in ("all", p):
                print(p + ":")
                for v in vs:
                    print("   " + v)
        return
    if not a.clip:
        ap.error("give the clip folder, e.g. bounce/clips/my_video")
    make(a.clip, a.provider, a.voice, a.speed)


if __name__ == "__main__":
    main()
