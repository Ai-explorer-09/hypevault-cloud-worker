"""Generate & upload 100% distinct, eye-catching thumbnails for HypeVault Shorts & ready queue."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image

from config import PROJECT_DIR, ensure_dirs
from media_producer import _fetch_wikimedia_image, generate_thumbnail
from telegram_notifier import send_telegram
from youtube_uploader import get_youtube_service, set_video_thumbnail

PENDING_PATH = PROJECT_DIR / "pending_thumbnails.json"
READY_QUEUE_PATH = PROJECT_DIR / "ready_queue.json"
ARTIFACT_DIR = Path(
    r"C:\Users\PRACHIT SHAH\.gemini\antigravity\brain\3d041f27-13d7-42db-96a5-3e6d91e648e1"
)

# Priority order: 8 videos that haven't received a custom thumbnail yet FIRST, then 6 style upgrades.
CHANNEL_THUMBS: list[dict[str, str]] = [
    {
        "video_id": "JQ6Q1oBjFdM",
        "video_path": r"output\20261214_162349_hero-dog-rescue-86_try2\final_short.mp4",
        "nano_asset": "frozen_rescue_thumbnail_1797319550963.jpg",
        "thumb_text": "14 HOURS|FROZEN|RESCUE",
        "title": "Loyal Dog Saves 86-Year-Old Lost in Freezing Woods!",
        "subtitle": "14 HOURS IN SUBZERO WOODS.",
        "style": "widescreen_cinema",
    },
    {
        "video_id": "MP0I1_HjZGE",
        "video_path": r"output\backfill_thumbs\MP0I1_HjZGE\clip.mp4",
        "nano_asset": "youtube_shorts_mystery_thriller_thumbnail_1797319703478.jpg",
        "thumb_text": "STREET TWIST|WHO IS|HE?!",
        "title": "Wait Who Is This Guy",
        "subtitle": "A RANDOM STREET ENCOUNTER TURNED INTO A SHOCKING TWIST.",
        "style": "polaroid_evidence",
    },
    {
        "video_id": "0wvN9Zrf-Y8",
        "video_path": r"output\backfill_thumbs\0wvN9Zrf-Y8\clip.mp4",
        "nano_asset": "streamer_reaction_too_funny_shorts_thumbnail_1797319707416.jpg",
        "thumb_text": "LIVE CLIP|TOO|FUNNY",
        "title": "The Streamer's Reaction Is Too Funny",
        "subtitle": "UNSCRIPTED LIVE STREAMER REACTION MOMENT.",
        "style": "neon_vice",
    },
    {
        "video_id": "tCNoubGhI8M",
        "video_path": r"output\backfill_thumbs\tCNoubGhI8M\clip.mp4",
        "photo_query": "neon alley night rain street",
        "thumb_text": "WRONG MOVE|INSTANT|REGRET",
        "title": "Bro You Are Going To Regret That",
        "subtitle": "ONE WRONG MOVE SPARKED INSTANT CHAOS ON STREAM.",
        "style": "polaroid_evidence",
    },
    {
        "video_id": "lIIl_a6scKA",
        "video_path": r"output\backfill_thumbs\lIIl_a6scKA\clip.mp4",
        "photo_query": "aircraft hangar fighter jet",
        "thumb_text": "HIDDEN SPOT|SECRET|HANGAR",
        "title": "Wait This Is Actually A Hangar",
        "subtitle": "STEPPING INSIDE THIS HIDDEN HANGAR CHANGED EVERYTHING.",
        "style": "tactical_hud",
    },
    {
        "video_id": "93Ddj1qQ_cQ",
        "video_path": r"output\backfill_thumbs\93Ddj1qQ_cQ\clip.mp4",
        "photo_query": "esports gaming arena lights",
        "thumb_text": "61 HOURS|STILL|GOING?!",
        "title": "61 Hours And They Are Still Going",
        "subtitle": "NONSTOP ENDURANCE CHALLENGE PAST SIXTY-ONE HOURS.",
        "style": "highlighter_swipe",
    },
    {
        "video_id": "0eoeMIptzrI",
        "video_path": r"output\backfill_thumbs\0eoeMIptzrI\clip.mp4",
        "photo_query": "fighter jet runway airplane",
        "thumb_text": "INSANE FIND|PLANE|SECRET",
        "title": "Bro Just Discovered Something Insane",
        "subtitle": "AN UNEXPECTED AIRFIELD DISCOVERY IN SECONDS.",
        "style": "emerald_radar",
    },
    {
        "video_id": "4cKMoXqnbgA",
        "video_path": r"output\backfill_thumbs\4cKMoXqnbgA\clip.mp4",
        "photo_query": "sports car sunset highway",
        "thumb_text": "BRO LEFT|LEFT|BEHIND",
        "title": "Bro Said Get Off Here And Just Left",
        "subtitle": "ONE NORMAL DRIVE ENDED IN INSTANT BETRAYAL.",
        "style": "widescreen_cinema",
    },
    {
        "video_id": "C1P8aqY_h04",
        "video_path": r"output\20261214_160234_kareena-kapoor-khan-box-office_try1\final_short.mp4",
        "nano_asset": "kareena_25_years_shorts_thumbnail_1797319639429.jpg",
        "thumb_text": "BOLLYWOOD ICON|25|YEARS",
        "title": "Inside Kareena Kapoor Khan's 25-Year Acting Career",
        "subtitle": "25 YEARS DEFINING BOLLYWOOD BOX OFFICE HISTORY.",
        "style": "stadium_sapphire",
    },
    {
        "video_id": "9rZeMc3ov3M",
        "video_path": r"output\20261214_155601_walmart-stock-strategy_try1\final_short.mp4",
        "nano_asset": "walmart_stock_45_surge_thumbnail_1797319646755.jpg",
        "thumb_text": "ROBOT WAREHOUSE|45%|SURGE",
        "title": "Why Walmart stock jumped 45% in 2026",
        "subtitle": "INSIDE THE AUTOMATED ROBOT WAREHOUSE SURGE.",
        "style": "emerald_radar",
    },
    {
        "video_id": "o8Gm3DcMcs4",
        "video_path": r"output\20261214_160503_ss-rajamouli-blockbuster-legacy_try2\final_short.mp4",
        "nano_asset": "rajamouli_practical_sets_thumbnail_1797319653567.jpg",
        "thumb_text": "PRACTICAL SETS|ZERO|CGI",
        "title": "The 2026 Reality of SS Rajamouli Blockbusters",
        "subtitle": "MASSIVE PRACTICAL SETS INSTEAD OF FAKE CGI.",
        "style": "widescreen_cinema",
    },
    {
        "video_id": "AmuRzHFzUlU",
        "video_path": r"output\20261214_162159_miles-teller-stunt-secret_try1\final_short.mp4",
        "nano_asset": "miles_teller_flight_sim_thumbnail_1797319642158.jpg",
        "thumb_text": "NO STUNT DOUBLE|LIVING IN A|JET",
        "title": "Why Miles Teller Secretly Lived In A Flight Simulator",
        "subtitle": "REAL COCKPIT TRAINING FOR HIS WILDEST STUNT.",
        "style": "tactical_hud",
    },
    {
        "video_id": "N8q8WZd_FvE",
        "video_path": r"output\20261214_160848_virat-kohli-record_try1\final_short.mp4",
        "photo_query": "cricket stadium floodlights",
        "thumb_text": "KING CHASE|UNBREAKABLE|RECORD",
        "title": "Virat Kohli's Impossible ODI Record!",
        "subtitle": "WHY VIRAT KOHLI'S ODI RUN CHASES STAND ALONE.",
        "style": "stadium_sapphire",
    },
    {
        "video_id": "GFP2m52ZZVo",
        "video_path": r"output\backfill_thumbs\GFP2m52ZZVo\clip.mp4",
        "nano_asset": "bank_heist_out_of_control_thumb_1797319714964.jpg",
        "thumb_text": "HEIST CHAOS|OUT OF|CONTROL",
        "title": "The Bank Scene Got Out Of Control",
        "subtitle": "HEIST GONE WILD IN SECONDS.",
        "style": "crimson_arena",
    },
]

READY_THUMB_OVERRIDES: dict[str, dict[str, str]] = {
    "mrbeast-hidden-pricing-strategy": {
        "nano_asset": "feastables_store_hack_shorts_thumbnail_v2_1797319715324.jpg",
        "thumb_text": "STORE HACK|FEASTABLES|SOLD OUT",
        "subtitle": "HOW MRBEAST TOOK OVER RETAIL SHELVES.",
        "style": "highlighter_swipe",
    },
    "gta-6-march-2027": {
        "photo_query": "Miami neon palm skyline night",
        "thumb_text": "MARCH 2027|DELAYED|AGAIN?",
        "subtitle": "ROCKSTAR SCHEDULING SHIFT BEHIND THE DELAY.",
        "style": "neon_vice",
    },
    "mrbeast-finger-on-app-challenge": {
        "thumb_text": "100 HOURS|DON'T|LET GO",
        "subtitle": "THE BRUTAL PSYCHOLOGY BEHIND THE CHALLENGE.",
        "style": "crimson_arena",
    },
    "gta-6-2027": {
        "photo_query": "Miami beach sunset palm",
        "thumb_text": "GTA VI|WHY|2027",
        "subtitle": "THE REAL REASON ROCKSTAR TARGETED 2027.",
        "style": "tactical_hud",
    },
}


def _install_nano_asset(asset_name: str, dest_jpg: Path) -> bool:
    src = ARTIFACT_DIR / asset_name
    if not src.exists():
        return False
    dest_jpg.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        rgb = im.convert("RGB")
        if rgb.size != (720, 1280):
            rgb = rgb.resize((720, 1280), Image.Resampling.LANCZOS)
        rgb.save(dest_jpg, format="JPEG", quality=92)
    return True


def _ensure_remote_frames(video_id: str, work_dir: Path) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    src_imgs = [work_dir / f"thumb_src_{i}.jpg" for i in (1, 2, 3)]
    if all(p.exists() and p.stat().st_size > 2000 for p in src_imgs):
        return

    clip_path = work_dir / "clip.mp4"
    url = f"https://www.youtube.com/shorts/{video_id}"
    if not clip_path.exists():
        subprocess.run(
            [
                sys.executable,
                "-m",
                "yt_dlp",
                "-f",
                "best[height<=720][ext=mp4]/best[ext=mp4]/best",
                "--no-playlist",
                "-o",
                str(clip_path),
                url,
            ],
            capture_output=True,
            text=True,
            timeout=90,
        )

    if clip_path.exists() and clip_path.stat().st_size > 10_000:
        ffmpeg_exe = get_ffmpeg_exe()
        for idx, ts in enumerate((0.8, 4.0, 8.0), start=1):
            subprocess.run(
                [
                    ffmpeg_exe,
                    "-y",
                    "-ss",
                    f"{ts:.1f}",
                    "-i",
                    str(clip_path),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "2",
                    str(work_dir / f"thumb_src_{idx}.jpg"),
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
        return

    for idx in (1, 2, 3):
        dest = work_dir / f"thumb_src_{idx}.jpg"
        try:
            req = urllib.request.Request(
                f"https://i.ytimg.com/vi/{video_id}/{idx}.jpg",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                dest.write_bytes(resp.read())
        except Exception:
            pass


def generate_all_thumbnails() -> list[dict[str, str]]:
    """Build distinct aesthetic thumbnails for ready_queue + all 14 channel videos."""
    ensure_dirs()
    if READY_QUEUE_PATH.exists():
        try:
            rq = json.loads(READY_QUEUE_PATH.read_text(encoding="utf-8"))
        except Exception:
            rq = []
        for item in rq:
            slug = item.get("topic_slug", "")
            vpath = Path(item.get("video_path", ""))
            if vpath.exists():
                ov = READY_THUMB_OVERRIDES.get(slug, {})
                dest = vpath.parent / "thumbnail.jpg"
                nano = ov.get("nano_asset", "")
                if nano and _install_nano_asset(nano, dest):
                    print(f"[READY NANO] {slug} -> {dest.name}")
                else:
                    if ov.get("photo_query"):
                        p_hd = vpath.parent / "thumb_src_1.jpg"
                        if _fetch_wikimedia_image(ov["photo_query"], p_hd) and p_hd.exists() and p_hd.stat().st_size > 15_000:
                            raw_hd = p_hd.read_bytes()
                            for dup_i in (2, 3):
                                (vpath.parent / f"thumb_src_{dup_i}.jpg").write_bytes(raw_hd)
                    out = generate_thumbnail(
                        vpath,
                        ov.get("thumb_text", "HYPEVAULT|VIRAL|SHORT"),
                        out_jpg=dest,
                        title=item.get("title", ""),
                        subtitle=ov.get("subtitle", item.get("description", "")),
                        style=ov.get("style", ""),
                    )
                    print(f"[READY GEN:{ov.get('style','auto')}] {slug} -> {out.name}")

    entries: list[dict[str, str]] = []
    for spec in CHANNEL_THUMBS:
        vid = spec["video_id"]
        vpath = PROJECT_DIR / spec["video_path"]
        thumb_path = vpath.parent / "thumbnail.jpg"
        nano = spec.get("nano_asset", "")
        if nano and _install_nano_asset(nano, thumb_path):
            print(f"[NANO] {vid} ({spec['title']})")
        else:
            got_hd = False
            if spec.get("photo_query"):
                vpath.parent.mkdir(parents=True, exist_ok=True)
                p_hd = vpath.parent / "thumb_src_1.jpg"
                if _fetch_wikimedia_image(spec["photo_query"], p_hd) and p_hd.exists() and p_hd.stat().st_size > 15_000:
                    got_hd = True
                    # Populate 2 & 3 with same sharp HD photo so generate_thumbnail never picks a blurry 360p grab
                    raw_hd = p_hd.read_bytes()
                    for dup_i in (2, 3):
                        (vpath.parent / f"thumb_src_{dup_i}.jpg").write_bytes(raw_hd)
            if not got_hd and (not vpath.parent.exists() or "backfill_thumbs" in spec["video_path"]):
                _ensure_remote_frames(vid, vpath.parent)
            generate_thumbnail(
                vpath,
                spec["thumb_text"],
                out_jpg=thumb_path,
                title=spec["title"],
                subtitle=spec["subtitle"],
                style=spec.get("style", ""),
            )
            print(f"[GEN:{spec.get('style','auto')}] {vid} ({spec['title']})")
        entries.append({"video_id": vid, "thumbnail_path": str(thumb_path), "title": spec["title"]})
    return entries


def upload_pending(entries: list[dict[str, str]] | None = None) -> dict[str, int]:
    """Upload thumbnails to YouTube, stopping early on 429 burst/quota so auto_topup finishes cleanly."""
    if entries is None:
        if not PENDING_PATH.exists():
            return {"uploaded": 0, "pending": 0}
        entries = json.loads(PENDING_PATH.read_text(encoding="utf-8"))
        if not entries:
            return {"uploaded": 0, "pending": 0}

    yt = get_youtube_service()
    uploaded = 0
    remaining: list[dict[str, str]] = []
    rate_limited = False

    for item in entries:
        vid = item["video_id"]
        if rate_limited:
            remaining.append(item)
            continue
        tpath = Path(item["thumbnail_path"])
        ok, msg = set_video_thumbnail(yt, vid, tpath)
        if ok:
            uploaded += 1
            print(f"[UPLOADED] {vid} ({item.get('title', '')})")
            time.sleep(5)
        else:
            print(f"[FAIL] {vid}: {msg}")
            remaining.append(item)
            low = msg.lower()
            if "quota" in low or "429" in low or "too many" in low:
                rate_limited = True

    PENDING_PATH.write_text(json.dumps(remaining, indent=2), encoding="utf-8")
    if uploaded and not remaining:
        send_telegram(f"HypeVault custom thumbnails updated on YouTube ({uploaded} uploaded, 0 remaining).")
    return {"uploaded": uploaded, "pending": len(remaining)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate-only", action="store_true")
    parser.add_argument("--upload-pending", action="store_true")
    args = parser.parse_args()

    if args.upload_pending:
        res = upload_pending(None)
        print("UPLOAD_PENDING_RESULT:", res)
        return 0

    entries = generate_all_thumbnails()
    if args.generate_only:
        PENDING_PATH.write_text(json.dumps(entries, indent=2), encoding="utf-8")
        return 0

    res = upload_pending(entries)
    print("BACKFILL_RESULT:", res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
