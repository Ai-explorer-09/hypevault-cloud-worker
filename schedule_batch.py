"""Pre-generate and schedule upcoming HypeVault Shorts directly on YouTube servers."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path
import shutil
import subprocess
import sys

from config import (
    IST,
    OUTPUT_DIR,
    PROJECT_DIR,
    append_history,
    load_history,
    load_ready_queue,
    sanitize_error,
    save_ready_queue,
)
from instagram_uploader import crosspost_reel
from telegram_notifier import send_telegram
from youtube_uploader import upload_short

DAILY_HOURS = (8, 10, 12, 15, 18, 21)


def next_slots(count: int) -> list[str]:
    """Return the next `count` unscheduled IST slots (9 AM, 1 PM, 5 PM, 9 PM)."""
    now = datetime.now(IST)
    already_scheduled = {
        item.get("publish_at")
        for item in load_history(limit=100)
        if item.get("publish_at")
    }

    slots: list[str] = []
    for day_offset in range(0, 5):
        day = (now + timedelta(days=day_offset)).date()
        for hour in DAILY_HOURS:
            dt = datetime(day.year, day.month, day.day, hour, 0, 0, tzinfo=IST)
            if dt <= now + timedelta(minutes=15):
                continue
            iso = dt.isoformat()
            if iso in already_scheduled:
                continue
            slots.append(iso)
            if len(slots) >= count:
                return slots
    return slots


def _upload_from_ready_queue(slot: str) -> bool:
    """Pop one pre-rendered Short from ready_queue.json and schedule it on YouTube."""
    queue = load_ready_queue()
    while queue:
        item = queue[0]
        vpath = Path(item.get("video_path", ""))
        if not vpath.exists():
            queue.pop(0)
            save_ready_queue(queue)
            continue

        tpath_str = item.get("thumbnail_path", "")
        tpath = Path(tpath_str) if tpath_str and Path(tpath_str).exists() else None
        try:
            res = upload_short(
                video_path=vpath,
                title=item["title"],
                description=item["description"],
                tags=item.get("tags", []),
                privacy_status="private",
                publish_at=slot,
                thumbnail_path=tpath,
                allow_interactive=False,
            )
            ig_res = crosspost_reel(vpath, item["title"], item["description"])
            queue.pop(0)
            save_ready_queue(queue)
            if vpath.parent.exists() and vpath.parent.parent == OUTPUT_DIR:
                shutil.rmtree(vpath.parent, ignore_errors=True)
            append_history(
                {
                    "status": "scheduled",
                    "topic_slug": item.get("topic_slug", ""),
                    "title": item["title"],
                    "virality_score": item.get("virality_score", 0),
                    "video_path": "(deleted_after_upload)",
                    "youtube_video_id": res["video_id"],
                    "youtube_url": res["url"],
                    "instagram_posted": bool(ig_res.get("ok")),
                    "privacy_status": res["privacy_status"],
                    "publish_at": res["publish_at"],
                    "thumbnail_set": res.get("thumbnail_set", "False"),
                }
            )
            print(f"UPLOADED FROM QUEUE (scheduled for {slot}): {res['url']} -> {item['title']}")
            send_telegram(
                f"HypeVault Short scheduled for {slot}!\n"
                f"Title: {item['title']}\n"
                f"Virality Score: {item.get('virality_score', '?')}/100\n"
                f"Link: {res['url']}"
            )
            return True
        except Exception as exc:
            err = sanitize_error(exc)
            print(f"Ready-queue upload failed for {item.get('title')}: {err}")
            send_telegram(f"HypeVault queue upload error: {err[:250]}")
            return False
    return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Batch-upload & schedule Shorts on YouTube so your laptop can stay off."
    )
    parser.add_argument(
        "--count",
        type=int,
        default=4,
        help="How many upcoming slots to generate & schedule right now (max 5/day on free YouTube quota).",
    )
    parser.add_argument(
        "--prepare-only",
        action="store_true",
        help="Pre-generate Shorts into ready_queue.json without uploading yet.",
    )
    args = parser.parse_args()

    count = max(1, min(args.count, 6))
    if args.prepare_only:
        print(f"Pre-generating {count} Shorts into ready_queue.json (no YouTube upload quota used):")
        ok_count = 0
        for idx in range(1, count + 1):
            slot_lang = "en" if idx % 2 == 1 else "hi"
            print(f"\n=== Prepare {idx}/{count} ({slot_lang.upper()}) ===")
            proc = subprocess.run(
                [sys.executable, "-u", str(PROJECT_DIR / "run_short.py"), "--prepare-only", "--lang", slot_lang],
                cwd=str(PROJECT_DIR),
            )
            if proc.returncode == 0:
                ok_count += 1
        print(f"\nPrepare finished: {ok_count}/{count} Shorts ready in queue.")
        return 0 if ok_count > 0 else 1

    slots = next_slots(count)
    print(f"Scheduling {len(slots)} Shorts onto YouTube servers:")
    for s in slots:
        print(f"  - {s}")

    successes = 0
    for idx, slot in enumerate(slots, start=1):
        print(f"\n=== Batch {idx}/{len(slots)} -> publishAt {slot} ===")
        if _upload_from_ready_queue(slot):
            successes += 1
            continue

        slot_lang = "en" if idx % 2 == 1 else "hi"
        proc = subprocess.run(
            [
                sys.executable,
                "-u",
                str(PROJECT_DIR / "run_short.py"),
                "--publish-at",
                slot,
                "--lang",
                slot_lang,
            ],
            cwd=str(PROJECT_DIR),
        )
        if proc.returncode == 0:
            successes += 1
        else:
            print(f"Batch {idx} exited with code {proc.returncode}; continuing to next slot.")

    print(f"\nBatch finished: {successes}/{len(slots)} Shorts scheduled on YouTube.")
    return 0 if successes > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
