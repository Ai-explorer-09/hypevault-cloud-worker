"""Free 9:16 Shorts producer: edge-tts/Gemini TTS + Pixabay/Wikimedia/local video clips + Ken Burns fallback + captions."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path
import random
import re
import subprocess
import textwrap
import urllib.parse
import urllib.request
import wave

import edge_tts
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from config import (
    DEFAULT_TTS_MODEL,
    PROJECT_DIR,
    get_ffmpeg_exe,
    get_genai_client,
    get_optional_env_var,
    sanitize_error,
)
from trend_scripter import SceneBeat, ShortScript

BROLL_DIR = PROJECT_DIR / "broll"
MUSIC_DIR = PROJECT_DIR / "assets" / "music"


def _run_hidden(
    cmd: list[str], cwd: str | None = None, check: bool = False
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=check,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def generate_voiceover(
    narration: str, out_wav: Path, voice: str = "Puck"
) -> tuple[float, list[tuple[float, float, str]]]:
    """Synthesize Shorts narration via edge-tts (with exact WordBoundary timings) or Gemini TTS fallback."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = get_ffmpeg_exe()
    temp_mp3 = out_wav.with_suffix(".mp3")

    for edge_voice in ("en-US-GuyNeural", "en-US-AriaNeural"):
        try:
            word_timings: list[tuple[float, float, str]] = []

            async def _synth(v: str = edge_voice) -> None:
                comm = edge_tts.Communicate(
                    narration, voice=v, rate="+8%", boundary="WordBoundary"
                )
                with temp_mp3.open("wb") as mp3_fh:
                    async for chunk in comm.stream():
                        ctype = chunk.get("type")
                        if ctype == "audio":
                            mp3_fh.write(chunk["data"])
                        elif ctype == "WordBoundary":
                            start_s = chunk["offset"] / 1e7
                            dur_s = max(0.06, chunk["duration"] / 1e7)
                            txt = (chunk.get("text") or "").strip()
                            if txt:
                                word_timings.append((start_s, start_s + dur_s, txt))

            asyncio.run(_synth())
            _run_hidden(
                [ffmpeg_exe, "-y", "-i", str(temp_mp3), "-ar", "24000", "-ac", "1", str(out_wav)],
                check=True,
            )
            temp_mp3.unlink(missing_ok=True)
            return _wav_duration(out_wav), word_timings
        except Exception as exc:
            temp_mp3.unlink(missing_ok=True)
            print(f"edge-tts ({edge_voice}) failed: {sanitize_error(exc)[:100]}")

    client = get_genai_client(api_version="v1beta", timeout_ms=25_000)
    interaction = client.interactions.create(
        model=DEFAULT_TTS_MODEL,
        input=[
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": narration,
                        "annotations": [
                            {
                                "type": "speech_metadata",
                                "style": "energetic, punchy, fast-paced viral YouTube Shorts narrator",
                            }
                        ],
                    }
                ],
            }
        ],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": voice}]},
    )
    audio = interaction.output_audio
    if not audio or not audio.data:
        raise RuntimeError("All TTS backends failed to return audio.")
    out_wav.write_bytes(base64.b64decode(audio.data))
    return _wav_duration(out_wav), []


def _query_variants(query: str) -> list[str]:
    words = [w for w in query.split() if len(w) > 2]
    variants = [query]
    if len(words) >= 2:
        variants.append(" ".join(words[:2]))
    if words:
        variants.append(words[0])
    return variants


def _fetch_pixabay_video(query: str, dest_video: Path) -> bool:
    """Fetch an HD royalty-free stock MP4 from Pixabay if PIXABAY_API_KEY is configured."""
    api_key = get_optional_env_var("PIXABAY_API_KEY")
    if not api_key:
        return False

    headers = {"User-Agent": "HypeVaultShortsBot/1.0"}
    for q in _query_variants(query):
        params = urllib.parse.urlencode(
            {"key": api_key, "q": q, "per_page": "6", "safesearch": "true"}
        )
        try:
            req = urllib.request.Request(f"https://pixabay.com/api/videos/?{params}", headers=headers)
            data = json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))
            hits = data.get("hits", [])
            random.shuffle(hits)
            for hit in hits:
                vids = hit.get("videos", {})
                cand = vids.get("medium") or vids.get("small") or vids.get("large")
                url = (cand or {}).get("url")
                if url:
                    raw = urllib.request.urlopen(
                        urllib.request.Request(url, headers=headers), timeout=20
                    ).read()
                    if len(raw) > 50_000:
                        dest_video.write_bytes(raw)
                        return True
        except Exception:
            pass
    return False


def _fetch_wikimedia_video(query: str, dest_video: Path) -> bool:
    """Fetch a compact (<20 MB) key-free video clip from Wikimedia Commons."""
    headers = {"User-Agent": "HypeVaultShortsBot/1.0 (https://youtube.com/@hypevaultclips.360)"}
    for q in _query_variants(query):
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": f"{q} filetype:video",
                "gsrlimit": "6",
                "prop": "imageinfo",
                "iiprop": "url|mime|size",
                "format": "json",
            }
        )
        try:
            req = urllib.request.Request(
                f"https://commons.wikimedia.org/w/api.php?{params}", headers=headers
            )
            data = json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))
            pages = list(data.get("query", {}).get("pages", {}).values())
            for page in pages:
                info = (page.get("imageinfo") or [{}])[0]
                mime = (info.get("mime") or "").lower()
                size = int(info.get("size") or 0)
                width_px = int(info.get("width") or 0)
                vid_url = info.get("url")
                if (
                    vid_url
                    and width_px >= 480
                    and size > 40_000
                    and size <= 20_000_000
                    and ("video" in mime or "ogg" in mime)
                ):
                    raw = urllib.request.urlopen(
                        urllib.request.Request(vid_url, headers=headers), timeout=20
                    ).read()
                    if len(raw) > 40_000:
                        dest_video.write_bytes(raw)
                        return True
        except Exception:
            pass
    return False


def _pick_local_broll(dest_video: Path, used_paths: set[str]) -> bool:
    """Use a user-supplied B-roll clip from ./broll/, tightening dead air via auto-editor when possible."""
    if not BROLL_DIR.exists():
        return False
    clips = [
        p
        for p in BROLL_DIR.iterdir()
        if p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv") and str(p) not in used_paths
    ]
    if not clips:
        return False
    chosen = random.choice(clips)
    used_paths.add(str(chosen))
    proc_ae = _run_hidden(
        [
            "auto-editor",
            str(chosen),
            "--edit",
            "audio:threshold=4%",
            "--margin",
            "0.08s",
            "-o",
            str(dest_video),
            "--quiet",
        ]
    )
    if proc_ae.returncode == 0 and dest_video.exists() and dest_video.stat().st_size > 25_000:
        return True
    dest_video.write_bytes(chosen.read_bytes())
    return True


def _fetch_wikimedia_image(query: str, dest_img: Path) -> bool:
    """Search Wikimedia Commons for a clean, free image matching the beat query."""
    headers = {"User-Agent": "HypeVaultShortsBot/1.0 (https://youtube.com/@hypevaultclips.360)"}
    for q in _query_variants(query):
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": q,
                "gsrlimit": "6",
                "prop": "imageinfo",
                "iiprop": "url|mime|size",
                "iiurlwidth": "1080",
                "format": "json",
            }
        )
        try:
            req = urllib.request.Request(
                f"https://commons.wikimedia.org/w/api.php?{params}", headers=headers
            )
            data = json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))
            pages = list(data.get("query", {}).get("pages", {}).values())
            for page in pages:
                info = (page.get("imageinfo") or [{}])[0]
                mime = (info.get("mime") or "").lower()
                img_url = info.get("thumburl") or info.get("url")
                if img_url and mime in ("image/jpeg", "image/png", "image/webp"):
                    raw_bytes = urllib.request.urlopen(
                        urllib.request.Request(img_url, headers=headers), timeout=12
                    ).read()
                    tmp_path = dest_img.with_suffix(".dl")
                    tmp_path.write_bytes(raw_bytes)
                    with Image.open(tmp_path) as im:
                        rgb = im.convert("RGB")
                        if rgb.width >= 300 and rgb.height >= 250:
                            rgb.save(dest_img, format="JPEG", quality=92)
                            tmp_path.unlink(missing_ok=True)
                            return True
                    tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
    return False


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    s = hex_str.strip().lstrip("#")
    if len(s) == 6:
        try:
            return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
        except ValueError:
            pass
    return (0, 229, 255)


def _create_overlay_banner(
    beat: SceneBeat,
    out_png: Path,
    width: int = 720,
    height: int = 1280,
) -> None:
    """Create a transparent 9:16 top/bottom gradient scrim + beat headline badge."""
    accent = _hex_to_rgb(beat.accent_hex)
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ov = ImageDraw.Draw(overlay)
    for y in range(280):
        alpha = int(175 * (1 - y / 280.0))
        ov.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))
    for y in range(height - 420, height):
        alpha = int(195 * ((y - (height - 420)) / 420.0))
        ov.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))

    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 36 if width <= 720 else 52)
    except Exception:
        font = ImageFont.load_default()

    label = beat.beat_headline.upper()[:30]
    bbox = ov.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    px, py = (width - tw) // 2, 118
    pad_x, pad_y = 26, 14
    ov.rounded_rectangle(
        [px - pad_x, py - pad_y, px + tw + pad_x, py + th + pad_y],
        radius=18,
        fill=(15, 18, 28, 215),
        outline=(accent[0], accent[1], accent[2], 240),
        width=3,
    )
    ov.text((px, py), label, font=font, fill=(255, 255, 255, 255))
    overlay.save(out_png, format="PNG")


def _create_stylized_scene_image(
    beat: SceneBeat,
    dest_img: Path,
    overlay_png: Path,
    width: int = 720,
    height: int = 1280,
) -> None:
    """Create or enhance a 9:16 visual frame using Pillow + overlay banner."""
    accent = _hex_to_rgb(beat.accent_hex)
    if dest_img.exists():
        with Image.open(dest_img) as base:
            src = base.convert("RGB")
            scale = max(width / src.width, height / src.height)
            nw, nh = int(src.width * scale), int(src.height * scale)
            resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
            left = (nw - width) // 2
            top = (nh - height) // 2
            canvas = resized.crop((left, top, left + width, top + height))
    else:
        canvas = Image.new("RGB", (width, height), (10, 12, 20))
        draw_bg = ImageDraw.Draw(canvas)
        for y in range(height):
            t = y / float(height)
            r = int(12 + accent[0] * 0.22 * (1 - abs(t - 0.45) * 1.4))
            g = int(14 + accent[1] * 0.22 * (1 - abs(t - 0.45) * 1.4))
            b = int(24 + accent[2] * 0.25 * (1 - abs(t - 0.45) * 1.4))
            draw_bg.line([(0, y), (width, y)], fill=(max(8, r), max(10, g), max(16, b)))

    with Image.open(overlay_png) as ov_im:
        combined = Image.alpha_composite(canvas.convert("RGBA"), ov_im.convert("RGBA")).convert("RGB")
    combined.save(dest_img, format="JPEG", quality=93)


def _pick_scene_start_sec(src_video: Path, clip_sec: float) -> float:
    """Use PySceneDetect to skip opening fade-ins/slates and start on an active shot."""
    try:
        from scenedetect import ContentDetector, detect

        scenes = detect(str(src_video), ContentDetector(threshold=27.0), show_progress=False)
        for start_tc, end_tc in scenes:
            dur = end_tc.get_seconds() - start_tc.get_seconds()
            if dur >= clip_sec + 0.3:
                return round(start_tc.get_seconds() + 0.15, 2)
        if scenes:
            longest = max(scenes, key=lambda pair: pair[1].get_seconds() - pair[0].get_seconds())
            return round(longest[0].get_seconds(), 2)
    except Exception:
        pass
    return 0.0


def _render_video_scene_clip(
    ffmpeg_exe: str,
    src_video: Path,
    overlay_png: Path,
    dst_mp4: Path,
    clip_sec: float,
    width: int,
    height: int,
) -> bool:
    """Loop/trim a downloaded video clip into a crisp 9:16 30fps segment with headline overlay."""
    start_sec = _pick_scene_start_sec(src_video, clip_sec)
    fc = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps=30,setsar=1[bg];"
        f"[bg][1:v]overlay=0:0,format=yuv420p[vout]"
    )
    cmd = [
        ffmpeg_exe,
        "-y",
        "-stream_loop",
        "-1",
    ]
    if start_sec > 0.0:
        cmd.extend(["-ss", f"{start_sec:.2f}"])
    cmd.extend(
        [
            "-i",
            str(src_video),
            "-i",
            str(overlay_png),
            "-filter_complex",
            fc,
            "-map",
            "[vout]",
            "-an",
            "-t",
            f"{clip_sec:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            str(dst_mp4),
        ]
    )
    proc = _run_hidden(cmd)
    return proc.returncode == 0 and dst_mp4.exists() and dst_mp4.stat().st_size > 25_000


def _format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hrs}:{mins:02d}:{secs:05.2f}"


def write_ass_captions(
    narration: str,
    duration_sec: float,
    out_ass: Path,
    width: int = 720,
    height: int = 1280,
    word_timings: list[tuple[float, float, str]] | None = None,
) -> None:
    """Create claude-shorts Bold-style word-synced captions (white + active #FFD700 gold highlight)."""
    margin_v = int(height * 0.23)
    font_size = 56 if width <= 720 else 80

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{font_size},&H00FFFFFF,&H0000D7FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4,2,2,48,48,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    if word_timings:
        # Group into 2-3 word pages, highlighting the active word in gold (#FFD700 -> ASS &H0000D7FF&)
        for i in range(0, len(word_timings), 3):
            group = word_timings[i : i + 3]
            for active_idx, (w_start, w_end, _) in enumerate(group):
                next_start = (
                    group[active_idx + 1][0]
                    if active_idx + 1 < len(group)
                    else (word_timings[i + 3][0] if i + 3 < len(word_timings) else max(w_end, duration_sec))
                )
                seg_end = max(w_end, min(next_start, w_end + 0.35))
                parts = []
                for j, (_, _, w_txt) in enumerate(group):
                    clean_w = w_txt.upper().replace("{", "").replace("}", "")
                    if j == active_idx:
                        parts.append(r"{\c&H0000D7FF&\fscx108\fscy108}" + clean_w + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                    else:
                        parts.append(clean_w)
                events.append(
                    f"Dialogue: 0,{_format_ass_time(w_start)},{_format_ass_time(seg_end)},Default,,0,0,0,,{' '.join(parts)}"
                )
    else:
        words = narration.strip().split()
        chunks = [" ".join(words[i : i + 3]).upper() for i in range(0, len(words), 3)] or ["WATCH UNTIL THE END"]
        weights = [max(len(c), 4) for c in chunks]
        total_weight = float(sum(weights))
        cursor = 0.0
        for chunk, w in zip(chunks, weights):
            seg_dur = (w / total_weight) * duration_sec
            safe_text = chunk.replace("{", "").replace("}", "")
            events.append(
                f"Dialogue: 0,{_format_ass_time(cursor)},{_format_ass_time(cursor + seg_dur)},Default,,0,0,0,,{safe_text}"
            )
            cursor += seg_dur

    out_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def _animate_scene_clip(
    ffmpeg_exe: str,
    src_img: Path,
    dst_mp4: Path,
    clip_sec: float,
    motion_idx: int,
    width: int = 720,
    height: int = 1280,
) -> None:
    """Turn a 9:16 image into a smooth Ken Burns 30fps MP4 clip."""
    fps = 30
    frames = max(30, int(round(clip_sec * fps)))
    if motion_idx % 2 == 0:
        z_expr = "min(zoom+0.0012,1.16)"
        x_expr = "iw/2-(iw/zoom/2)"
    else:
        z_expr = "if(lte(zoom,1.0),1.15,max(1.0,zoom-0.0010))"
        x_expr = "iw/2-(iw/zoom/2)+sin(on/25)*12"

    vf = (
        f"scale={width * 2}:{height * 2},"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps},"
        f"format=yuv420p"
    )
    proc = _run_hidden(
        [
            ffmpeg_exe,
            "-y",
            "-loop",
            "1",
            "-i",
            str(src_img),
            "-vf",
            vf,
            "-t",
            f"{clip_sec:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            str(dst_mp4),
        ]
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg Ken Burns failed: {sanitize_error(proc.stderr[-400:])}")


def produce_short_video(
    plan: ShortScript,
    work_dir: Path,
    resolution: str = "720p",
) -> Path:
    """Generate voiceover, fetch real video clips (with image/Ken Burns fallback), burn captions, mix audio."""
    work_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = get_ffmpeg_exe()
    width, height = (1080, 1920) if resolution == "1080p" else (720, 1280)

    wav_path = work_dir / "voiceover.wav"
    voice_duration, word_timings = generate_voiceover(plan.narration, wav_path)
    total_dur = max(voice_duration + 0.6, 12.0)
    xfade_dur = 0.25
    n_scenes = len(plan.scenes)
    # Add transition overlap so xfade joins cleanly to total_dur
    per_scene_sec = (total_dur + xfade_dur * max(0, n_scenes - 1)) / float(n_scenes)

    used_broll: set[str] = set()
    scene_clips: list[Path] = []
    for i, beat in enumerate(plan.scenes):
        overlay_png = work_dir / f"overlay_{i + 1}.png"
        _create_overlay_banner(beat, overlay_png, width=width, height=height)

        clip_path = work_dir / f"beat_{i + 1}.mp4"
        raw_vid = work_dir / f"raw_beat_{i + 1}.vid"
        rendered_video = False

        if (
            _fetch_pixabay_video(beat.search_query, raw_vid)
            or _pick_local_broll(raw_vid, used_broll)
            or _fetch_wikimedia_video(beat.search_query, raw_vid)
        ):
            rendered_video = _render_video_scene_clip(
                ffmpeg_exe,
                raw_vid,
                overlay_png,
                clip_path,
                clip_sec=per_scene_sec,
                width=width,
                height=height,
            )
            raw_vid.unlink(missing_ok=True)

        if not rendered_video:
            img_path = work_dir / f"beat_{i + 1}.jpg"
            _fetch_wikimedia_image(beat.search_query, img_path)
            _create_stylized_scene_image(beat, img_path, overlay_png, width=width, height=height)
            _animate_scene_clip(
                ffmpeg_exe,
                img_path,
                clip_path,
                clip_sec=per_scene_sec,
                motion_idx=i + random.randint(0, 1),
                width=width,
                height=height,
            )
        scene_clips.append(clip_path)

    merged_video = work_dir / "merged_raw.mp4"
    merged_ok = False
    if len(scene_clips) >= 2:
        transitions = ("wipeleft", "slideup", "fade")
        xf_inputs = []
        for c in scene_clips:
            xf_inputs.extend(["-i", c.name])
        chains = []
        prev_label = "[0:v]"
        offset = per_scene_sec - xfade_dur
        for idx in range(1, len(scene_clips)):
            out_label = "[vmerged]" if idx == len(scene_clips) - 1 else f"[vx{idx}]"
            trans = transitions[(idx - 1) % len(transitions)]
            chains.append(
                f"{prev_label}[{idx}:v]xfade=transition={trans}:duration={xfade_dur:.2f}:offset={offset:.3f}{out_label}"
            )
            prev_label = out_label
            offset += per_scene_sec - xfade_dur
        proc_xf = _run_hidden(
            [
                ffmpeg_exe,
                "-y",
                *xf_inputs,
                "-filter_complex",
                ";".join(chains),
                "-map",
                "[vmerged]",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "19",
                "-pix_fmt",
                "yuv420p",
                merged_video.name,
            ],
            cwd=str(work_dir),
        )
        merged_ok = proc_xf.returncode == 0 and merged_video.exists()

    if not merged_ok:
        concat_txt = work_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{c.name}'" for c in scene_clips) + "\n",
            encoding="utf-8",
        )
        proc_concat = _run_hidden(
            [ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", concat_txt.name, "-c", "copy", merged_video.name],
            cwd=str(work_dir),
        )
        if proc_concat.returncode != 0:
            raise RuntimeError(f"ffmpeg concat failed: {sanitize_error(proc_concat.stderr[-400:])}")

    ass_path = work_dir / "captions.ass"
    write_ass_captions(
        plan.narration,
        voice_duration,
        ass_path,
        width=width,
        height=height,
        word_timings=word_timings,
    )

    final_mp4 = work_dir / "final_short.mp4"
    bgm_tracks = list(MUSIC_DIR.glob("*.mp3")) if MUSIC_DIR.exists() else []
    if bgm_tracks:
        chosen_bgm = random.choice(bgm_tracks)
        bgm_input = ["-stream_loop", "-1", "-i", str(chosen_bgm)]
        fade_start = max(0.5, total_dur - 0.6)
        bed_filter = f"[2:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.14,afade=t=out:st={fade_start:.2f}:d=0.6[bed]"
    else:
        bgm_input = ["-f", "lavfi", "-i", f"sine=frequency=110:sample_rate=48000:duration={total_dur:.2f}"]
        bed_filter = "[2:a]lowpass=f=420,volume=0.055[bed]"

    filter_complex = (
        f"[0:v]ass={ass_path.name},format=yuv420p[vout];"
        f"{bed_filter};"
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=1.40[vo];"
        f"[bed][vo]amix=inputs=2:duration=longest:dropout_transition=2,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    )
    proc_final = _run_hidden(
        [
            ffmpeg_exe,
            "-y",
            "-i",
            merged_video.name,
            "-i",
            wav_path.name,
            *bgm_input,
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-t",
            f"{total_dur:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "19",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            final_mp4.name,
        ],
        cwd=str(work_dir),
    )

    if proc_final.returncode != 0:
        fallback_fc = (
            f"{bed_filter};"
            "[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=1.40[vo];"
            "[bed][vo]amix=inputs=2:duration=longest:dropout_transition=2,dynaudnorm[aout]"
        )
        proc_fb = _run_hidden(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                merged_video.name,
                "-i",
                wav_path.name,
                *bgm_input,
                "-filter_complex",
                fallback_fc,
                "-map",
                "0:v",
                "-map",
                "[aout]",
                "-t",
                f"{total_dur:.2f}",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "19",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                final_mp4.name,
            ],
            cwd=str(work_dir),
        )
        if proc_fb.returncode != 0:
            raise RuntimeError(f"ffmpeg final assembly failed: {sanitize_error(proc_fb.stderr[-400:])}")

    thumb_text = (getattr(plan, "thumbnail_text", "") or plan.scenes[0].beat_headline).strip()
    accent_hex = plan.scenes[0].accent_hex if plan.scenes else "#FFD700"
    generate_thumbnail(
        final_mp4,
        thumb_text,
        accent_hex=accent_hex,
        title=plan.title,
        subtitle=plan.description,
    )
    return final_mp4


THUMB_STYLES = (
    "neon_vice",
    "stadium_sapphire",
    "polaroid_evidence",
    "highlighter_swipe",
    "tactical_hud",
    "emerald_radar",
    "widescreen_cinema",
    "crimson_arena",
)


def _extract_clean_frame(
    video_path: Path, ts: float, out_jpg: Path, crop_top_pct: float = 0.0
) -> Image.Image | None:
    ffmpeg_exe = get_ffmpeg_exe()
    _run_hidden(
        [ffmpeg_exe, "-y", "-ss", f"{ts:.2f}", "-i", str(video_path), "-frames:v", "1", "-q:v", "2", str(out_jpg)]
    )
    if out_jpg.exists():
        with Image.open(out_jpg) as im:
            img = im.convert("RGB")
        out_jpg.unlink(missing_ok=True)
        if crop_top_pct > 0.0 and img.height > img.width:
            img = img.crop((0, int(img.height * crop_top_pct), img.width, img.height))
        return img
    return None


def _fit_cover(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    scale = max(target_w / img.width, target_h / img.height)
    nw, nh = int(img.width * scale), int(img.height * scale)
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - target_w) // 2
    top = max(0, int((nh - target_h) * 0.28))
    return resized.crop((left, top, left + target_w, top + target_h))


def _boost_color(img: Image.Image, sat: float = 1.28, contrast: float = 1.18) -> Image.Image:
    img = ImageEnhance.Color(img).enhance(sat)
    return ImageEnhance.Contrast(img).enhance(contrast)


def _parse_thumb_parts(thumb_text: str, title: str) -> tuple[str, str, str]:
    """Split thumbnail text or title into (kicker_badge, main_headline, sub_tagline)."""
    raw = thumb_text.strip()
    if "|" in raw:
        parts = [p.strip().upper() for p in raw.split("|") if p.strip()]
        if len(parts) >= 3:
            return parts[0][:12], " ".join(parts[1:3])[:20], parts[1][:18]
    words = [w for w in raw.upper().replace("#SHORTS", "").split() if w.strip()]
    if len(words) < 2:
        words = [w for w in title.upper().replace("#SHORTS", "").split() if w.strip()]
    if len(words) >= 3:
        return words[0][:12], " ".join(words[-2:])[:18], " ".join(words[1:-1])[:18]
    if len(words) == 2:
        return "HYPEVAULT", f"{words[0]} {words[1]}"[:18], words[0][:14]
    return "VIRAL", (words[0] if words else "EXPOSED")[:16], "WATCH NOW"


def _fit_font(font_path: str, text: str, max_w: int, start_size: int, min_size: int = 26) -> ImageFont.FreeTypeFont:
    dummy = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for sz in range(start_size, min_size - 1, -4):
        try:
            f = ImageFont.truetype(font_path, sz)
        except Exception:
            return ImageFont.load_default()
        bb = dummy.textbbox((0, 0), text, font=f)
        if (bb[2] - bb[0]) <= max_w:
            return f
    try:
        return ImageFont.truetype(font_path, min_size)
    except Exception:
        return ImageFont.load_default()


def _frame_detail_score(img: Image.Image) -> float:
    from PIL import ImageStat

    g = img.convert("L").resize((120, 120))
    edges = g.filter(ImageFilter.FIND_EDGES)
    return ImageStat.Stat(edges).stddev[0]


def _pick_thumb_style(title: str, thumb_text: str, explicit_style: str = "") -> str:
    if explicit_style in THUMB_STYLES:
        return explicit_style
    h = sum(ord(c) * (i + 1) for i, c in enumerate(title + thumb_text))
    return THUMB_STYLES[h % len(THUMB_STYLES)]


def _draw_gradient_scrim(canvas: Image.Image, start_y: int, top_alpha: int = 0, bottom_alpha: int = 248) -> Image.Image:
    W, H = canvas.size
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    span = max(1, H - start_y)
    for y in range(start_y, H):
        t = (y - start_y) / float(span)
        a = int(top_alpha + (bottom_alpha - top_alpha) * (t ** 1.15))
        sd.line([(0, y), (W, y)], fill=(6, 8, 14, min(255, a)))
    return Image.alpha_composite(canvas, scrim)


def _draw_footer_block(
    canvas: Image.Image,
    kicker: str,
    headline: str,
    subtitle: str,
    title: str,
    pill_bg: tuple[int, int, int, int],
    pill_fg: tuple[int, int, int, int],
    head_fg: tuple[int, int, int, int],
    sub_fg: tuple[int, int, int, int] = (235, 238, 245, 245),
    slant: bool = False,
) -> Image.Image:
    W, H = canvas.size
    ariblk = "C:/Windows/Fonts/ariblk.ttf"
    impact = "C:/Windows/Fonts/impact.ttf"
    arialbd = "C:/Windows/Fonts/arialbd.ttf"

    txt_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(txt_layer)

    # Top pill badge above headline
    f_kicker = _fit_font(ariblk, kicker, 360, 34, 22)
    kb = draw.textbbox((0, 0), kicker, font=f_kicker)
    kw, kh = kb[2] - kb[0], kb[3] - kb[1]
    pw, ph = kw + 40, kh + 20
    px = (W - pw) // 2
    py = 875
    draw.rounded_rectangle([px, py, px + pw, py + ph], radius=14, fill=pill_bg)
    draw.text((px + 20 - kb[0], py + 10 - kb[1]), kicker, font=f_kicker, fill=pill_fg)

    # Big Impact headline
    f_head = _fit_font(impact, headline, 640, 128, 52)
    hb = draw.textbbox((0, 0), headline, font=f_head)
    hw, hh = hb[2] - hb[0], hb[3] - hb[1]
    hx = (W - hw) // 2 - hb[0]
    hy = py + ph + 18 - hb[1]
    draw.text((hx + 4, hy + 5), headline, font=f_head, fill=(0, 0, 0, 235), stroke_width=6, stroke_fill=(0, 0, 0, 240))
    draw.text((hx, hy), headline, font=f_head, fill=head_fg, stroke_width=6, stroke_fill=(10, 12, 18, 245))

    # Crisp 2-line teaser below
    clean_sub = re.sub(r"#\S+", "", subtitle or title).strip()
    clean_sub = re.sub(r"\s+", " ", clean_sub).upper()
    wrapped = textwrap.wrap(clean_sub, width=40)[:2]
    if wrapped:
        f_sub = _fit_font(arialbd, max(wrapped, key=len), 620, 22, 16)
        sy = hy + hb[3] + 22
        for ln in wrapped:
            sb = draw.textbbox((0, 0), ln, font=f_sub)
            sw = sb[2] - sb[0]
            draw.text(((W - sw) // 2, sy), ln, font=f_sub, fill=sub_fg)
            sy += (sb[3] - sb[1]) + 8

    if slant:
        txt_layer = txt_layer.rotate(2.2, resample=Image.Resampling.BICUBIC, center=(W // 2, 1040))
    return Image.alpha_composite(canvas, txt_layer)


def generate_thumbnail(
    video_path: Path,
    thumb_text: str,
    accent_hex: str = "#FFD400",
    out_jpg: Path | None = None,
    title: str = "",
    subtitle: str = "",
    style: str = "",
) -> Path:
    """Create a unique, eye-catching 9:16 thumbnail chosen across 8 distinct designer styles."""
    dest = out_jpg or (video_path.parent / "thumbnail.jpg")
    work_dir = video_path.parent

    # Gather up to 4 crisp source frames (strip top 15% from beat_* clips to drop overlays)
    frames: list[Image.Image] = []
    for idx in (1, 2, 3, 4):
        src_img = work_dir / f"thumb_src_{idx}.jpg"
        if src_img.exists():
            with Image.open(src_img) as im:
                frames.append(im.convert("RGB"))
    if len(frames) < 3:
        for idx, ts in ((1, 1.0), (2, 1.2), (3, 1.2), (4, 1.0)):
            bvid = work_dir / f"beat_{idx}.mp4"
            if bvid.exists():
                fr = _extract_clean_frame(bvid, ts, work_dir / f"_tf_{idx}.jpg", crop_top_pct=0.15)
                if fr is not None:
                    frames.append(fr)
    if len(frames) < 3 and video_path.exists():
        for idx, ts in enumerate((0.6, 4.5, 9.0), start=1):
            fr = _extract_clean_frame(video_path, ts, work_dir / f"_tv_{idx}.jpg", crop_top_pct=0.15)
            if fr is not None:
                frames.append(fr)
    while len(frames) < 3:
        frames.append(frames[0] if frames else Image.new("RGB", (720, 1280), (35, 40, 55)))

    hero_src = max(frames, key=_frame_detail_score)
    others = [f for f in frames if f is not hero_src] or frames
    alt_src = max(others, key=_frame_detail_score)

    chosen = _pick_thumb_style(title, thumb_text, style)
    kicker, headline, _ = _parse_thumb_parts(thumb_text, title)

    W, H = 720, 1280
    canvas = Image.new("RGBA", (W, H), (10, 12, 18, 255))

    if chosen == "neon_vice":
        bg = _boost_color(_fit_cover(alt_src, W, H), 1.3, 1.2).filter(ImageFilter.GaussianBlur(14))
        tint = Image.new("RGBA", (W, H), (45, 10, 80, 140))
        canvas = Image.alpha_composite(bg.convert("RGBA"), tint)
        card = _boost_color(_fit_cover(hero_src, 610, 740), 1.38, 1.22).convert("RGBA")
        mask = Image.new("L", (610, 740), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, 610, 740], radius=36, fill=255)
        card.putalpha(mask)
        frame_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(frame_layer).rounded_rectangle([47, 72, 673, 828], radius=42, outline=(255, 45, 195, 255), width=8)
        frame_layer.paste(card, (55, 80), card)
        frame_layer = frame_layer.rotate(-2.0, resample=Image.Resampling.BICUBIC, center=(W // 2, 450))
        canvas = Image.alpha_composite(canvas, frame_layer)
        canvas = _draw_gradient_scrim(canvas, 680, 0, 245)
        canvas = _draw_footer_block(
            canvas, kicker, headline, subtitle, title,
            pill_bg=(255, 40, 175, 255), pill_fg=(255, 255, 255, 255),
            head_fg=(0, 245, 255, 255),
        )

    elif chosen == "stadium_sapphire":
        bg = _boost_color(_fit_cover(hero_src, W, H), 1.35, 1.25).convert("RGBA")
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse([80, 40, 640, 600], fill=(40, 125, 255, 120))
        glow = glow.filter(ImageFilter.GaussianBlur(60))
        canvas = Image.alpha_composite(bg, glow)
        canvas = _draw_gradient_scrim(canvas, 620, 0, 252)
        canvas = _draw_footer_block(
            canvas, kicker, headline, subtitle, title,
            pill_bg=(255, 210, 0, 255), pill_fg=(14, 18, 28, 255),
            head_fg=(255, 255, 255, 255),
        )

    elif chosen == "polaroid_evidence":
        bg = _boost_color(_fit_cover(hero_src, W, H), 1.38, 1.25).convert("RGBA")
        # Crisp bright spotlight vignette + yellow/red accent border frame
        ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring)
        rd.rounded_rectangle([24, 32, W - 24, H - 32], radius=28, outline=(255, 224, 25, 235), width=8)
        canvas = Image.alpha_composite(bg, ring)
        canvas = _draw_gradient_scrim(canvas, 620, 0, 252)
        canvas = _draw_footer_block(
            canvas, kicker, headline, subtitle, title,
            pill_bg=(255, 224, 25, 255), pill_fg=(15, 15, 18, 255),
            head_fg=(255, 255, 255, 255), slant=False,
        )

    elif chosen == "highlighter_swipe":
        bg = _boost_color(_fit_cover(hero_src, W, H), 1.4, 1.25).convert("RGBA")
        canvas = _draw_gradient_scrim(bg, 610, 0, 250)
        # Top-right glowing red live badge
        top_badge = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        tb = ImageDraw.Draw(top_badge)
        f_top = _fit_font("C:/Windows/Fonts/ariblk.ttf", kicker, 260, 30, 20)
        bb = tb.textbbox((0, 0), kicker, font=f_top)
        bx0 = W - (bb[2] - bb[0]) - 68
        tb.rounded_rectangle([bx0, 44, W - 28, 44 + (bb[3] - bb[1]) + 22], radius=12, fill=(230, 25, 35, 245))
        tb.text((bx0 + 18 - bb[0], 54 - bb[1]), kicker, font=f_top, fill=(255, 255, 255, 255))
        canvas = Image.alpha_composite(canvas, top_badge)
        canvas = _draw_footer_block(
            canvas, "VIRAL CLIP", headline, subtitle, title,
            pill_bg=(255, 232, 0, 255), pill_fg=(12, 12, 16, 255),
            head_fg=(255, 255, 255, 255),
        )

    elif chosen == "tactical_hud":
        base = ImageOps.colorize(
            ImageOps.autocontrast(hero_src.convert("L"), cutoff=2),
            black=(6, 18, 28), white=(205, 238, 255),
        )
        canvas = _fit_cover(base, W, H).convert("RGBA")
        hud = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hud)
        c_hud = (95, 225, 255, 220)
        for (x0, y0, dx, dy) in ((48, 60, 55, 55), (W - 48, 60, -55, 55), (48, 820, 55, -55), (W - 48, 820, -55, -55)):
            hd.line([(x0, y0), (x0 + dx, y0)], fill=c_hud, width=5)
            hd.line([(x0, y0), (x0, y0 + dy)], fill=c_hud, width=5)
        canvas = Image.alpha_composite(canvas, hud)
        canvas = _draw_gradient_scrim(canvas, 650, 0, 252)
        canvas = _draw_footer_block(
            canvas, kicker, headline, subtitle, title,
            pill_bg=(22, 185, 240, 255), pill_fg=(8, 12, 20, 255),
            head_fg=(255, 255, 255, 255),
        )

    elif chosen == "emerald_radar":
        bg = _fit_cover(alt_src, W, H).filter(ImageFilter.GaussianBlur(12)).convert("RGBA")
        canvas = Image.alpha_composite(bg, Image.new("RGBA", (W, H), (4, 24, 16, 175)))
        circ = _boost_color(_fit_cover(hero_src, 520, 520), 1.35, 1.25).convert("RGBA")
        cmask = Image.new("L", (520, 520), 0)
        ImageDraw.Draw(cmask).ellipse([0, 0, 520, 520], fill=255)
        circ.putalpha(cmask)
        ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse([92, 142, 628, 678], outline=(35, 240, 145, 255), width=8)
        ring.paste(circ, (100, 150), circ)
        canvas = Image.alpha_composite(canvas, ring)
        canvas = _draw_gradient_scrim(canvas, 680, 0, 250)
        canvas = _draw_footer_block(
            canvas, kicker, headline, subtitle, title,
            pill_bg=(28, 225, 130, 255), pill_fg=(8, 18, 12, 255),
            head_fg=(255, 224, 65, 255),
        )

    elif chosen == "widescreen_cinema":
        bg = _boost_color(_fit_cover(hero_src, W, H), 1.42, 1.28).convert("RGBA")
        band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bd = ImageDraw.Draw(band)
        bd.ellipse([110, 120, 610, 620], outline=(255, 145, 25, 245), width=10)
        canvas = Image.alpha_composite(bg, band)
        canvas = _draw_gradient_scrim(canvas, 610, 0, 252)
        canvas = _draw_footer_block(
            canvas, kicker, headline, subtitle, title,
            pill_bg=(255, 120, 20, 255), pill_fg=(255, 255, 255, 255),
            head_fg=(255, 224, 55, 255),
        )

    else:  # "crimson_arena"
        bg = _boost_color(_fit_cover(hero_src, W, H), 1.25, 1.3).convert("RGBA")
        canvas = Image.alpha_composite(bg, Image.new("RGBA", (W, H), (18, 6, 10, 130)))
        ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse([85, 115, 635, 665], outline=(245, 25, 55, 245), width=10)
        canvas = Image.alpha_composite(canvas, ring)
        canvas = _draw_gradient_scrim(canvas, 640, 0, 255)
        canvas = _draw_footer_block(
            canvas, kicker, headline, subtitle, title,
            pill_bg=(240, 22, 50, 255), pill_fg=(255, 255, 255, 255),
            head_fg=(255, 255, 255, 255),
        )

    canvas.convert("RGB").save(dest, format="JPEG", quality=93)
    return dest
