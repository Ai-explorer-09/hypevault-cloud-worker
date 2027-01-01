"""Render 720p/1080p Ricks-Clips animated Shorts via Remotion + edge-tts + SFX + 3D LUTs."""

from __future__ import annotations

import asyncio
import base64
import json
import random
import shutil
import subprocess
from pathlib import Path
from typing import Any

import edge_tts
import numpy as np
from scipy.io import wavfile

from config import (
    DEFAULT_TTS_MODEL,
    OUTPUT_DIR,
    PROJECT_DIR,
    ensure_dirs,
    get_ffmpeg_exe,
    get_genai_client,
    sanitize_error,
)
from media_producer import generate_thumbnail
from ricks_scripter import RicksStoryPlan

REMOTION_DIR = PROJECT_DIR / "remotion_studio"
REMOTION_PUBLIC_DIR = REMOTION_DIR / "public"
SFX_DIR = PROJECT_DIR / "assets" / "sfx"
MUSIC_DIR = PROJECT_DIR / "assets" / "music"
LUTS_DIR = PROJECT_DIR / "assets" / "luts"

SFX_FILES = {
    "whoosh": SFX_DIR / "whoosh_fast.wav",
    "pop": SFX_DIR / "pop_bubble.wav",
    "boing": SFX_DIR / "boing_comic.wav",
    "steam": SFX_DIR / "steam_hiss.wav",
    "thud": SFX_DIR / "dramatic_thud.wav",
    "ding": SFX_DIR / "ding_idea.wav",
    "clack": SFX_DIR / "clack_tick.wav",
}


def _find_browser_exe() -> str:
    for candidate in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ):
        if Path(candidate).exists():
            return candidate
    return ""


def _align_audio_words_whisper(wav_path: Path, lang: str = "en") -> list[dict[str, Any]]:
    """Extract accurate word-level timestamps from Gemini human TTS WAV using faster-whisper."""
    from faster_whisper import WhisperModel
    from scipy.signal import resample_poly
    import math

    sr, data = wavfile.read(str(wav_path))
    arr = data.astype(np.float32) / 32768.0
    if arr.ndim > 1:
        arr = arr.mean(axis=1)
    if sr != 16000:
        g = math.gcd(sr, 16000)
        arr = resample_poly(arr, 16000 // g, sr // g).astype(np.float32)

    model_name = "base" if lang == "hi" else "tiny.en"
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(arr, language=lang, word_timestamps=True, vad_filter=True)
    words: list[dict[str, Any]] = []
    for seg in segments:
        for w in seg.words or []:
            tok = str(w.word).strip()
            if tok:
                words.append(
                    {
                        "word": tok,
                        "startSec": round(float(w.start), 3),
                        "endSec": round(max(float(w.start) + 0.08, float(w.end)), 3),
                    }
                )
    return words


def _synthesize_human_voice(
    text: str, out_wav: Path, lang: str = "en"
) -> tuple[list[dict[str, Any]], str]:
    """Use Gemini 3.8 Flash TTS (natural expressive human voice) + faster-whisper alignment, fallback edge-tts."""
    lang = "hi" if (lang or "en").lower().startswith("hi") else "en"
    style_prompt = (
        "Act like an ultra-expressive human storyteller talking to a close friend: "
        "take natural dramatic pauses at '...', drop into a hushed, softer secret-sharing voice "
        "when revealing a secret or sneaky twist, burst into an exaggerated shocked/surprised voice "
        "on '!' moments, and sound warm, funny, and alive — never robotic or newsreader-like."
    )
    if lang == "hi":
        style_prompt += " Speak natural, expressive conversational Hindi with authentic Indian intonation."

    try:
        import threading

        res_box: dict[str, Any] = {}

        def _call_gemini_tts() -> None:
            try:
                client = get_genai_client(api_version="v1beta", timeout_ms=45_000)
                res_box["res"] = client.interactions.create(
                    model=DEFAULT_TTS_MODEL,
                    input=[
                        {
                            "type": "user_input",
                            "content": [
                                {
                                    "type": "text",
                                    "text": text,
                                    "annotations": [
                                        {
                                            "type": "speech_metadata",
                                            "style": style_prompt,
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                    response_format={"type": "audio"},
                    generation_config={"speech_config": [{"voice": "Puck"}]},
                )
            except Exception as exc:
                res_box["err"] = exc

        th = threading.Thread(target=_call_gemini_tts, daemon=True)
        th.start()
        th.join(timeout=50.0)
        if th.is_alive():
            raise TimeoutError("Gemini TTS timed out after 50s")
        if "err" in res_box:
            raise res_box["err"]
        interaction = res_box["res"]
        audio = interaction.output_audio
        if audio and audio.data:
            raw_wav = out_wav.with_suffix(".raw.wav")
            raw_wav.write_bytes(base64.b64decode(audio.data))
            ff = get_ffmpeg_exe()
            subprocess.run(
                [ff, "-y", "-i", str(raw_wav), "-ar", "44100", "-ac", "1", str(out_wav)],
                capture_output=True,
                check=True,
            )
            raw_wav.unlink(missing_ok=True)
            words = _align_audio_words_whisper(out_wav, lang=lang)
            if words:
                return words, f"gemini-3.8-flash-tts (Puck, {lang})"
    except Exception as exc:
        print(f"Gemini TTS fallback to edge-tts: {sanitize_error(exc)[:140]}")

    out_mp3 = out_wav.with_suffix(".mp3")
    edge_voices = (
        ("hi-IN-MadhurNeural", "hi-IN-SwaraNeural")
        if lang == "hi"
        else ("en-US-AndrewMultilingualNeural", "en-US-GuyNeural", "en-US-ChristopherNeural")
    )
    words = []
    last_edge_err: Exception | None = None
    for idx_v, ev in enumerate(edge_voices):
        try:
            words = asyncio.run(_synthesize_edge_voice_words(text, out_mp3, voice=ev, rate="+3%"))
            if words:
                break
        except Exception as exc:
            last_edge_err = exc
            print(f"edge-tts retry ({idx_v + 1}/3, {ev}): {sanitize_error(exc)[:100]}")
            import time as _t
            _t.sleep(2.0)
    if not words:
        raise RuntimeError(f"All edge-tts voices failed: {last_edge_err}")
    ff = get_ffmpeg_exe()
    subprocess.run(
        [ff, "-y", "-i", str(out_mp3), "-ar", "44100", "-ac", "1", str(out_wav)],
        capture_output=True,
        check=True,
    )
    out_mp3.unlink(missing_ok=True)
    return words, "edge-tts"


async def _synthesize_edge_voice_words(
    text: str, out_mp3: Path, voice: str = "en-US-AndrewMultilingualNeural", rate: str = "+3%"
) -> list[dict[str, Any]]:
    comm = edge_tts.Communicate(text, voice=voice, rate=rate, boundary="WordBoundary")
    words: list[dict[str, Any]] = []
    with out_mp3.open("wb") as fh:
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                fh.write(chunk["data"])
            elif ctype == "WordBoundary":
                start_sec = chunk["offset"] / 10_000_000.0
                dur_sec = chunk["duration"] / 10_000_000.0
                words.append(
                    {
                        "word": str(chunk["text"]).strip(),
                        "startSec": round(start_sec, 3),
                        "endSec": round(start_sec + max(0.08, dur_sec), 3),
                    }
                )
    return words


def _probe_duration(ffmpeg_exe: str, media_path: Path) -> float:
    import re

    proc = subprocess.run([ffmpeg_exe, "-i", str(media_path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return 60.0


def _build_sfx_track(
    beats_timed: list[dict[str, Any]], total_sec: float, out_wav: Path
) -> None:
    """Place synced SFX WAV hits on a mono 44.1kHz timeline aligned with each story beat."""
    sr = 44100
    buf = np.zeros(int((total_sec + 1.0) * sr), dtype=np.float32)

    for idx, b in enumerate(beats_timed):
        sfx_name = b.get("sfx", "none")
        if idx > 0 and sfx_name == "none":
            sfx_name = "whoosh"
        wav_path = SFX_FILES.get(sfx_name)
        if not wav_path or not wav_path.exists():
            continue
        try:
            src_sr, data = wavfile.read(str(wav_path))
            arr = data.astype(np.float32) / 32768.0
            if arr.ndim > 1:
                arr = arr.mean(axis=1)
            start_idx = max(0, int(b["startSec"] * sr))
            end_idx = min(len(buf), start_idx + len(arr))
            gain = 0.28 if sfx_name in ("whoosh", "pop", "clack") else 0.36
            if end_idx > start_idx:
                buf[start_idx:end_idx] += arr[: end_idx - start_idx] * gain
        except Exception:
            pass

    peak = float(np.max(np.abs(buf)))
    if peak > 0.95:
        buf = buf / peak * 0.9
    pcm = (np.clip(buf, -1.0, 1.0) * 32767.0).astype(np.int16)
    wavfile.write(str(out_wav), sr, pcm)


def _align_beats_to_words(
    plan: RicksStoryPlan, words: list[dict[str, Any]], audio_sec: float
) -> list[dict[str, Any]]:
    """Map every beat's narration_chunk word count cleanly onto exact Edge-TTS timestamps."""
    word_idx = 0
    total_words = len(words)
    aligned: list[dict[str, Any]] = []
    accents = ["#FFD400", "#38BDF8", "#FF4A3D", "#34D399", "#FB923C"]

    for b_idx, beat in enumerate(plan.beats):
        chunk_words = max(1, len(beat.narration_chunk.split()))
        if total_words > 0:
            start_w = min(word_idx, total_words - 1)
            end_w = min(word_idx + chunk_words - 1, total_words - 1)
            start_sec = 0.0 if b_idx == 0 else float(words[start_w]["startSec"])
            if b_idx == len(plan.beats) - 1:
                end_sec = audio_sec + 0.65
            else:
                next_w = min(end_w + 1, total_words - 1)
                end_sec = max(start_sec + 1.2, float(words[next_w]["startSec"]))
            word_idx = min(total_words, word_idx + chunk_words)
        else:
            step = (audio_sec + 0.6) / len(plan.beats)
            start_sec = b_idx * step
            end_sec = (b_idx + 1) * step

        chars = []
        for ch in beat.characters:
            chars.append(
                {
                    "role": ch.role,
                    "outfit": ch.outfit,
                    "mood": ch.mood,
                    "action": ch.action,
                    "prop": ch.prop,
                    "xPercent": ch.x_percent,
                    "flip": ch.flip,
                    "hairStyle": getattr(ch, "hair_style", "swoop"),
                    "sweat": bool(getattr(ch, "sweat", False)),
                }
            )

        aligned.append(
            {
                "startSec": round(start_sec, 3),
                "endSec": round(end_sec, 3),
                "backdrop": beat.backdrop,
                "sceneObject": beat.scene_object,
                "shotAngle": getattr(beat, "shot_angle", "confrontation_mid"),
                "cameraMotion": beat.camera_motion,
                "transition": beat.transition,
                "sfx": beat.sfx,
                "narrationChunk": beat.narration_chunk,
                "visualMetaphor": beat.visual_metaphor,
                "headlineChip": getattr(beat, "headline_chip", ""),
                "backgroundGag": getattr(beat, "background_gag", "none"),
                "customSvg": getattr(beat, "custom_svg", ""),
                "newspaperTitle": beat.newspaper_title,
                "signText": getattr(beat, "sign_text", ""),
                "crowdCount": int(getattr(beat, "crowd_count", 0)),
                "accentHex": accents[b_idx % len(accents)],
                "characters": chars,
            }
        )
    return aligned


def produce_ricks_short(
    plan: RicksStoryPlan,
    width: int = 720,
    height: int = 1280,
    fps: int = 30,
    tag: str = "ricks",
) -> Path:
    """Render full animated 720p/1080p Ricks-Clips Short + mixed audio + LUT + thumbnail."""
    ensure_dirs()
    ff = get_ffmpeg_exe()
    from datetime import datetime

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work_dir = OUTPUT_DIR / f"{stamp}_{plan.topic_slug}_{tag}"
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")

    # 1. Expressive human Voiceover + exact Word timestamps
    voice_wav = work_dir / "voice.wav"
    words, tts_used = _synthesize_human_voice(plan.narration, voice_wav, lang=getattr(plan, "lang", "en"))
    voice_sec = _probe_duration(ff, voice_wav)
    total_sec = round(voice_sec + 0.75, 2)
    print(f"[RICKS 1/4] Voice synthesized via {tts_used}: {voice_sec:.1f}s ({len(words)} words)", flush=True)

    # 2. Synced SFX timeline + intense sidechain-ducked BGM + Master Audio
    beats_timed = _align_beats_to_words(plan, words, voice_sec)
    sfx_wav = work_dir / "sfx_track.wav"
    _build_sfx_track(beats_timed, total_sec, sfx_wav)

    master_mp3 = work_dir / "master_audio.mp3"
    bgm_tracks = sorted(MUSIC_DIR.glob("*.mp3")) if MUSIC_DIR.exists() else []
    if bgm_tracks:
        bgm = random.choice(bgm_tracks)
        mix_cmd = [
            ff, "-y",
            "-i", str(voice_wav),
            "-i", str(sfx_wav),
            "-stream_loop", "-1", "-i", str(bgm),
            "-filter_complex",
            f"[0:a]loudnorm=I=-15:TP=-1.5,asplit=2[vo][vo_sc];"
            f"[1:a]volume=0.88[sf];"
            f"[2:a]volume=0.30,atrim=0:{total_sec:.2f}[bg_raw];"
            f"[bg_raw][vo_sc]sidechaincompress=threshold=0.025:ratio=5:attack=15:release=260[bg_duck];"
            f"[vo][sf][bg_duck]amix=inputs=3:duration=first:normalize=0[aout]",
            "-map", "[aout]",
            "-c:a", "libmp3lame", "-b:a", "192k", "-t", f"{total_sec:.2f}",
            str(master_mp3),
        ]
    else:
        mix_cmd = [
            ff, "-y", "-i", str(voice_wav), "-i", str(sfx_wav),
            "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first[aout]",
            "-map", "[aout]", "-c:a", "libmp3lame", "-b:a", "192k",
            str(master_mp3),
        ]
    subprocess.run(mix_cmd, capture_output=True, text=True)

    props = {
        "title": plan.title,
        "durationSec": total_sec,
        "width": width,
        "height": height,
        "fps": fps,
        "hideCaptions": False,
        "beats": beats_timed,
        "words": words,
    }
    return _render_and_finalize(
        work_dir=work_dir,
        plan=plan,
        props=props,
        width=width,
        height=height,
        fps=fps,
    )


def _render_and_finalize(
    work_dir: Path,
    plan: RicksStoryPlan,
    props: dict[str, Any],
    width: int = 720,
    height: int = 1280,
    fps: int = 30,
) -> Path:
    """Render stills, Remotion 3D MP4 (silent), FFmpeg audio mux + LUT grade, and final thumbnail."""
    ff = get_ffmpeg_exe()
    total_sec = float(props.get("durationSec", 60.0))
    props.pop("audioFile", None)
    props_path = work_dir / "remotion_props.json"
    props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")

    # Render caption-free Remotion stills FIRST so thumbnails never get captions behind headlines
    still_props = dict(props)
    still_props["hideCaptions"] = True
    still_props_path = work_dir / "still_props.json"
    still_props_path.write_text(json.dumps(still_props, indent=2), encoding="utf-8")
    for idx, frac in enumerate((0.04, 0.35, 0.86), start=1):
        f_num = max(12, int(total_sec * fps * frac))
        scmd = [
            "npx.cmd", "remotion", "still", "src/index.ts", "RicksShort",
            str(work_dir / f"thumb_src_{idx}.jpg"),
            f"--frame={f_num}", f"--props={still_props_path}",
            f"--width={width}", f"--height={height}", "--gl=swiftshader",
            "--timeout=90000", "--log=error",
        ]
        subprocess.run(scmd, cwd=str(REMOTION_DIR), capture_output=True, text=True)

    # 3. Render animated 3D composition with Remotion (audio muxed faster in FFmpeg below)
    remotion_mp4 = work_dir / "remotion_raw.mp4"
    cmd = [
        "npx.cmd",
        "remotion",
        "render",
        "src/index.ts",
        "RicksShort",
        str(remotion_mp4),
        f"--props={props_path}",
        f"--width={width}",
        f"--height={height}",
        "--gl=swiftshader",
        "--concurrency=4",
        "--timeout=90000",
        "--log=error",
    ]

    print(f"[RICKS 2/4] Audio mixed -> rendering Remotion 3D {width}x{height} ({total_sec:.1f}s @ {fps}fps)...", flush=True)
    proc = subprocess.run(cmd, cwd=str(REMOTION_DIR), capture_output=True, text=True)
    if proc.returncode != 0 or not remotion_mp4.exists():
        err_txt = (proc.stderr or "") + "\n" + (proc.stdout or "")
        raise RuntimeError(
            f"Remotion render failed: {sanitize_error(err_txt[:600] + ' ... ' + err_txt[-400:])}"
        )
    print(f"[RICKS 3/4] Remotion 3D complete -> muxing audio + LUT color grade...", flush=True)

    # 4. Mux master_audio.mp3 + apply 3D Storybook LUT color grade & faststart MP4 finalize
    final_mp4 = work_dir / "final_short.mp4"
    master_mp3 = work_dir / "master_audio.mp3"
    lut_file = LUTS_DIR / "storybook_warm.cube"
    vf_args = []
    if lut_file.exists():
        lut_esc = str(lut_file).replace("\\", "/").replace(":", r"\:")
        vf_args = ["-vf", f"lut3d=file='{lut_esc}'"]

    mux_cmd = [
        ff, "-y",
        "-i", str(remotion_mp4),
        "-i", str(master_mp3),
        "-map", "0:v:0",
        "-map", "1:a:0",
        *vf_args,
        "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        str(final_mp4),
    ]
    grade_proc = subprocess.run(mux_cmd, capture_output=True, text=True)
    if grade_proc.returncode != 0 or not final_mp4.exists():
        raise RuntimeError(f"FFmpeg final mux failed: {sanitize_error(grade_proc.stderr[-400:])}")

    # 5. Generate unique eye-catchy thumbnail from clean stills
    generate_thumbnail(
        final_mp4,
        plan.thumbnail_text,
        title=plan.title or plan.title_candidates[0],
        subtitle=plan.description,
    )
    return final_mp4


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--resume-dir", type=Path, required=True)
    args = parser.parse_args()
    wdir = args.resume_dir.resolve()
    plan_obj = RicksStoryPlan.model_validate_json((wdir / "plan.json").read_text(encoding="utf-8"))
    props_obj = json.loads((wdir / "remotion_props.json").read_text(encoding="utf-8"))
    out = _render_and_finalize(
        wdir,
        plan_obj,
        props_obj,
        width=int(props_obj.get("width", 720)),
        height=int(props_obj.get("height", 1280)),
        fps=int(props_obj.get("fps", 30)),
    )
    print("RESUME_DONE:", out, out.stat().st_size)
