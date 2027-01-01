"""Silent background top-up: keeps 1-2 days of Shorts queued whenever laptop is on."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

from config import IST, LOGS_DIR, PROJECT_DIR, ensure_dirs, load_history
from telegram_notifier import is_paused, process_telegram_commands

MAX_DAILY_UPLOADS = 6
TARGET_QUEUE_DEPTH = 12
LOCK_PATH = LOGS_DIR / "auto_topup.lock"
LOG_PATH = LOGS_DIR / "auto_topup.log"


def _log(msg: str) -> None:
    ensure_dirs()
    ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    line = f"[{ts}] {msg}"
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        proc = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True,
            text=True,
        )
        return str(pid) in (proc.stdout or "")
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _acquire_lock() -> bool:
    ensure_dirs()
    if LOCK_PATH.exists():
        try:
            age_sec = time.time() - LOCK_PATH.stat().st_mtime
            old_pid = int(LOCK_PATH.read_text(encoding="utf-8").strip() or "0")
            if age_sec < 5400 and _pid_alive(old_pid):
                return False
        except Exception:
            pass
    LOCK_PATH.write_text(str(os.getpid()), encoding="utf-8")
    return True


def _release_lock() -> None:
    try:
        LOCK_PATH.unlink(missing_ok=True)
    except Exception:
        pass


def _wait_for_internet(max_wait_sec: int = 120) -> bool:
    deadline = time.time() + max_wait_sec
    while time.time() < deadline:
        try:
            with socket.create_connection(("youtube.googleapis.com", 443), timeout=5):
                return True
        except OSError:
            time.sleep(5)
    return False


def _last_quota_reset_utc(now_ist: datetime) -> datetime:
    # Conservative 13:30 IST reset (covers midnight PST/PDT cleanly)
    reset_today = now_ist.replace(hour=13, minute=30, second=0, microsecond=0)
    if now_ist < reset_today:
        reset_today -= timedelta(days=1)
    return reset_today.astimezone(timezone.utc)


def compute_topup_plan() -> dict[str, int]:
    """Compute upcoming queued Shorts and remaining safe daily upload quota."""
    now_ist = datetime.now(IST)
    reset_utc = _last_quota_reset_utc(now_ist)
    history = load_history(limit=150)

    uploads_since_reset = 0
    upcoming_scheduled = 0

    for item in history:
        status = item.get("status")
        ts_raw = item.get("timestamp")
        if status in ("published", "scheduled") and ts_raw:
            try:
                ts = datetime.fromisoformat(ts_raw)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts.astimezone(timezone.utc) >= reset_utc:
                    uploads_since_reset += 1
            except ValueError:
                pass

        pub_raw = item.get("publish_at")
        if status == "scheduled" and pub_raw:
            try:
                pub_dt = datetime.fromisoformat(pub_raw)
                if pub_dt > now_ist + timedelta(minutes=10):
                    upcoming_scheduled += 1
            except ValueError:
                pass

    remaining_quota = max(0, MAX_DAILY_UPLOADS - uploads_since_reset)
    needed_for_buffer = max(0, TARGET_QUEUE_DEPTH - upcoming_scheduled)
    to_schedule = min(remaining_quota, needed_for_buffer)
    return {
        "uploads_since_reset": uploads_since_reset,
        "upcoming_scheduled": upcoming_scheduled,
        "remaining_quota": remaining_quota,
        "needed_for_buffer": needed_for_buffer,
        "to_schedule": to_schedule,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto top-up upcoming YouTube Shorts.")
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Print queue and quota status without generating or uploading.",
    )
    args = parser.parse_args()

    plan = compute_topup_plan()
    if args.check_only:
        print(plan)
        return 0

    if _wait_for_internet(30):
        process_telegram_commands()
        # Complete any queued documentary thumbnail updates once daily quota refreshes
        try:
            pending_thumbs = PROJECT_DIR / "pending_thumbnails.json"
            if pending_thumbs.exists() and pending_thumbs.read_text(encoding="utf-8").strip() not in ("", "[]"):
                from backfill_thumbnails import upload_pending
                res = upload_pending(None)
                _log(f"Pending thumbnails flush: {res}")
        except Exception as exc:
            _log(f"Pending thumbnails error: {exc}")

    if is_paused():
        _log("Skip: paused via Telegram command.")
        return 0

    if plan["to_schedule"] <= 0:
        _log(
            f"Skip: upcoming={plan['upcoming_scheduled']}/{TARGET_QUEUE_DEPTH}, "
            f"uploads_today={plan['uploads_since_reset']}/{MAX_DAILY_UPLOADS}"
        )
        return 0

    if not _acquire_lock():
        _log("Skip: another auto_topup instance is already running.")
        return 0

    try:
        if not _wait_for_internet(120):
            _log("Skip: no internet connectivity within 120s.")
            return 0

        # Re-check after lock + wait
        plan = compute_topup_plan()
        count = plan["to_schedule"]
        if count <= 0:
            return 0

        _log(
            f"Starting top-up: scheduling {count} Short(s) "
            f"(upcoming={plan['upcoming_scheduled']}, quota_left={plan['remaining_quota']})."
        )
        with LOG_PATH.open("a", encoding="utf-8") as log_fh:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-u",
                    str(PROJECT_DIR / "schedule_batch.py"),
                    "--count",
                    str(count),
                ],
                cwd=str(PROJECT_DIR),
                stdout=log_fh,
                stderr=log_fh,
                creationflags=creation_flags,
            )
        _log(f"Top-up finished with exit code {proc.returncode}.")
        return proc.returncode
    finally:
        _release_lock()


if __name__ == "__main__":
    raise SystemExit(main())
