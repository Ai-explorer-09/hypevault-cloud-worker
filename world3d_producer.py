"""Render 3D surreal 'What-If' World Shorts via Gemini 3D image generation + Remotion + expressive TTS."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import random
import shutil
import subprocess
from typing import Any

from google.genai import types

from config import (
    OUTPUT_DIR,
    PROJECT_DIR,
    ensure_dirs,
    get_ffmpeg_exe,
    get_genai_client,
    sanitize_error,
)
from media_producer import generate_thumbnail
from ricks_producer import (
    LUTS_DIR,
    MUSIC_DIR,
    REMOTION_DIR,
    REMOTION_PUBLIC_DIR,
    _build_sfx_track,
    _probe_duration,
    _synthesize_human_voice,
)
from world3d_scripter import World3DPlan


def _generate_3d_scene_image(prompt: str, out_path: Path, width: int, height: int) -> None:
    """Generate a vibrant 9:16 3D stylized cartoon image via Gemini Nano Banana Interactions API."""
    import threading
    from PIL import Image, ImageOps

    full_prompt = (
        f"Generate a 9:16 vertical portrait image (aspect ratio 9:16). {prompt}. "
        "Vibrant saturated 3D stylized Roblox/Pixar cartoon world, "
        "crisp global illumination, playful vivid colors, NO text, NO captions, NO watermarks."
    )

    last_err: Exception | None = None
    for model in ("gemini-3.1-flash-lite-image", "gemini-3.1-flash-image", "gemini-nano-banana-2.1"):
        box: dict[str, Any] = {}

        def _call(m: str = model) -> None:
            try:
                c = get_genai_client(timeout_ms=22_000)
                box["res"] = c.interactions.create(model=m, input=full_prompt)
            except Exception as e:
                box["err"] = e

        th = threading.Thread(target=_call, daemon=True)
        th.start()
        th.join(timeout=25.0)
        if th.is_alive():
            print(f"[WORLD3D] {model} timed out (>25s) for {out_path.name}, trying next...", flush=True)
            last_err = TimeoutError(f"{model} timed out")
            continue
        if "err" in box:
            print(f"[WORLD3D] {model} error ({str(box['err'])[:90]}) for {out_path.name}", flush=True)
            last_err = box["err"]
            continue
        try:
            interaction = box["res"]
            img = getattr(interaction, "output_image", None)
            if img and getattr(img, "data", None):
                raw = base64.b64decode(img.data) if isinstance(img.data, str) else img.data
                tmp = out_path.with_suffix(".raw.png")
                tmp.write_bytes(raw)
                with Image.open(tmp) as im:
                    fitted = ImageOps.fit(im.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
                    fitted.save(out_path, format="PNG")
                tmp.unlink(missing_ok=True)
                return
        except Exception as exc:
            last_err = exc

    raise RuntimeError(f"All image generation models failed ({last_err}) for prompt: {prompt[:80]}")


def _align_world3d_beats(
    plan: World3DPlan,
    words: list[dict[str, Any]],
    audio_sec: float,
    beat_assets: list[dict[str, str]],
) -> list[dict[str, Any]]:
    word_idx = 0
    total_words = len(words)
    aligned: list[dict[str, Any]] = []
    world_theme = getattr(plan, "world_theme", "vehicle_town")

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
                end_sec = max(start_sec + 1.8, float(words[next_w]["startSec"]))
            word_idx = min(total_words, word_idx + chunk_words)
        else:
            step = (audio_sec + 0.6) / len(plan.beats)
            start_sec = b_idx * step
            end_sec = (b_idx + 1) * step

        asset = beat_assets[b_idx] if b_idx < len(beat_assets) else {"renderMode": "three3d", "imageFile": "", "videoFile": ""}
        aligned.append(
            {
                "startSec": round(start_sec, 3),
                "endSec": round(end_sec, 3),
                "renderMode": asset["renderMode"],
                "worldTheme": world_theme,
                "imageFile": asset.get("imageFile", ""),
                "videoFile": asset.get("videoFile", ""),
                "cameraMotion": beat.camera_motion,
                "transition": beat.transition,
                "sfx": beat.sfx,
            }
        )
    return aligned


def produce_world3d_short(
    plan: World3DPlan,
    width: int = 720,
    height: int = 1280,
    fps: int = 30,
    tag: str = "world3d",
) -> Path:
    """Generate 3D scene images, expressive voiceover, SFX/BGM, and render World3DShort MP4."""
    ensure_dirs()
    ff = get_ffmpeg_exe()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work_dir = OUTPUT_DIR / f"{stamp}_{plan.topic_slug}_{tag}"
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")

    public_sub = f"world3d_run/{stamp}_{tag}"
    public_dir = REMOTION_PUBLIC_DIR / public_sub
    public_dir.mkdir(parents=True, exist_ok=True)

    try:
        # 1. Hybrid 3-Tier Visuals: (1) Kling/local MP4 clips -> (2) Nano Banana AI 3D image -> (3) Three.js 3D world fallback
        print(f"[WORLD3D 1/4] Preparing {len(plan.beats)} 3D scenes (theme={getattr(plan, 'world_theme', 'vehicle_town')})...", flush=True)
        kling_dir = PROJECT_DIR / "assets" / "kling_clips"
        kling_clips = sorted(kling_dir.glob("*.mp4")) if kling_dir.exists() else []
        beat_assets: list[dict[str, str]] = [{"renderMode": "three3d", "imageFile": "", "videoFile": ""} for _ in plan.beats]

        # Try Nano Banana image gen on Beat 1 first as a fast quota probe (if it fails, skip directly to Three.js 3D!)
        img_paths = [public_dir / f"beat_{i + 1:02d}.png" for i in range(len(plan.beats))]
        ai_images_available = False
        try:
            _generate_3d_scene_image(plan.beats[0].image_prompt, img_paths[0], width, height)
            beat_assets[0] = {"renderMode": "image", "imageFile": f"{public_sub}/beat_01.png", "videoFile": ""}
            ai_images_available = True
            print("[WORLD3D 1/4] Nano Banana AI 3D scene 1 ready!", flush=True)
        except Exception as exc:
            print(f"[WORLD3D 1/4] Nano Banana unavailable ({str(exc)[:80]}); using local Three.js 3D engine!", flush=True)

        if ai_images_available and len(plan.beats) > 1:
            with ThreadPoolExecutor(max_workers=2) as pool:
                futs = [
                    (i, pool.submit(_generate_3d_scene_image, b.image_prompt, img_paths[i], width, height))
                    for i, b in enumerate(plan.beats[1:], start=1)
                ]
                for idx_b, fut in futs:
                    try:
                        fut.result(timeout=40)
                        beat_assets[idx_b] = {"renderMode": "image", "imageFile": f"{public_sub}/beat_{idx_b + 1:02d}.png", "videoFile": ""}
                        print(f"[WORLD3D 1/4] AI Scene {idx_b + 1}/{len(plan.beats)} ready", flush=True)
                    except Exception:
                        beat_assets[idx_b] = {"renderMode": "three3d", "imageFile": "", "videoFile": ""}

        # If Kling clips exist in assets/kling_clips, mix them into hook/key beats
        if kling_clips and beat_assets[0]["renderMode"] == "three3d":
            clip_dst = public_dir / "kling_hook.mp4"
            shutil.copy2(kling_clips[0], clip_dst)
            beat_assets[0] = {"renderMode": "video", "imageFile": "", "videoFile": f"{public_sub}/kling_hook.mp4"}

        # 2. Expressive human Voiceover + exact Word timestamps
        voice_wav = work_dir / "voice.wav"
        words, tts_used = _synthesize_human_voice(plan.narration, voice_wav, lang=getattr(plan, "lang", "en"))
        voice_sec = _probe_duration(ff, voice_wav)
        total_sec = round(voice_sec + 0.75, 2)
        print(f"[WORLD3D 2/4] Voice synthesized via {tts_used}: {voice_sec:.1f}s ({len(words)} words)", flush=True)

        # 3. Synced SFX + viral BGM mix
        beats_timed = _align_world3d_beats(plan, words, voice_sec, beat_assets)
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
        props_path = work_dir / "remotion_props.json"
        props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")

        # 4. Render World3DShort in Remotion
        remotion_mp4 = work_dir / "remotion_raw.mp4"
        cmd = [
            "npx.cmd", "remotion", "render", "src/index.ts", "World3DShort",
            str(remotion_mp4), f"--props={props_path}",
            f"--width={width}", f"--height={height}",
            "--gl=swiftshader", "--concurrency=4", "--timeout=90000", "--log=error",
        ]
        print(f"[WORLD3D 3/4] Rendering Remotion World3D {width}x{height} ({total_sec:.1f}s @ {fps}fps)...", flush=True)
        proc = subprocess.run(cmd, cwd=str(REMOTION_DIR), capture_output=True, text=True)
        if proc.returncode != 0 or not remotion_mp4.exists():
            err_txt = (proc.stderr or "") + "\n" + (proc.stdout or "")
            raise RuntimeError(f"Remotion World3D render failed: {sanitize_error(err_txt[:600])}")

        # 5. Mux audio + LUT color grade + Thumbnail
        final_mp4 = work_dir / "final_short.mp4"
        lut_file = LUTS_DIR / "storybook_warm.cube"
        vf_args = []
        if lut_file.exists():
            lut_esc = str(lut_file).replace("\\", "/").replace(":", r"\:")
            vf_args = ["-vf", f"lut3d=file='{lut_esc}'"]

        mux_cmd = [
            ff, "-y", "-i", str(remotion_mp4), "-i", str(master_mp3),
            "-map", "0:v:0", "-map", "1:a:0", *vf_args,
            "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(final_mp4),
        ]
        grade_proc = subprocess.run(mux_cmd, capture_output=True, text=True)
        if grade_proc.returncode != 0 or not final_mp4.exists():
            raise RuntimeError(f"FFmpeg final mux failed: {sanitize_error(grade_proc.stderr[-400:])}")

        print("[WORLD3D 4/4] Generating thumbnail...", flush=True)
        generate_thumbnail(
            final_mp4,
            plan.thumbnail_text,
            title=plan.title or plan.title_candidates[0],
            subtitle=plan.description,
        )
        return final_mp4
    finally:
        shutil.rmtree(public_dir, ignore_errors=True)
