"""
HypeVault Hourly Progress Telegram Reporter
Runs every hour in GitHub Actions (cron: "0 * * * *") and sends a simple,
easy-to-read progress update to Telegram even when the user's laptop is OFF.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any
import urllib.error
import urllib.parse
import urllib.request


def _send_telegram_direct(text: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    creds_path = Path(__file__).resolve().parent / "credentials" / "telegram.json"
    if (not token or not chat_id) and creds_path.exists():
        try:
            creds = json.loads(creds_path.read_text(encoding="utf-8"))
            token = token or str(creds.get("bot_token", "")).strip()
            chat_id = chat_id or str(creds.get("chat_id", "")).strip()
        except Exception:
            pass
    if not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text[:4000],
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return bool(data.get("ok"))
    except Exception as exc:
        print(f"[hourly-report] Telegram API error: {exc}")
        return False

PROJECT_DIR = Path(__file__).resolve().parent
SCRIPTS_PATH = PROJECT_DIR / "pdf_scripts_40.json"
STATE_PATH = PROJECT_DIR / "pdf_scripts_state.json"

IST = timezone(timedelta(hours=5, minutes=30))


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _parse_iso_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def _progress_bar(done: int, total: int, width: int = 12) -> str:
    if total <= 0:
        return "[" + ("." * width) + "]"
    filled = max(0, min(width, round((done / total) * width)))
    return "[" + ("#" * filled) + ("-" * (width - filled)) + "]"


def _format_upcoming_slots(
    now_ist: datetime,
    next_hi_id: int,
    next_en_id: int,
    titles: dict[int, str],
    max_id: int,
) -> list[str]:
    if (now_ist.month, now_ist.day) == (12, 25):
        today_schedule = [
            (14, 30, "hi", "02:30 PM IST"),
            (15, 30, "en", "03:30 PM IST"),
            (18, 0, "hi", "06:00 PM IST"),
            (19, 0, "en", "07:00 PM IST"),
        ]
    else:
        today_schedule = [
            (8, 0, "hi", "08:00 AM IST"),
            (9, 0, "en", "09:00 AM IST"),
            (18, 0, "hi", "06:00 PM IST"),
            (19, 0, "en", "07:00 PM IST"),
        ]

    hi_cursor = next_hi_id
    en_cursor = next_en_id
    lines: list[str] = []

    for hour, minute, lang, label in today_schedule:
        slot_dt = now_ist.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if slot_dt <= now_ist:
            continue
        if lang == "hi":
            if hi_cursor > max_id:
                continue
            sid = hi_cursor
            hi_cursor += 2
            tag = "Hindi"
        else:
            if en_cursor > max_id:
                continue
            sid = en_cursor
            en_cursor += 2
            tag = "English"
        title = titles.get(sid, f"Script #{sid}")
        lines.append(f"- {label}: {tag} #{sid} - {title}")

    if not lines:
        tomorrow_slots = [
            ("Tomorrow 08:00 AM IST", "hi"),
            ("Tomorrow 09:00 AM IST", "en"),
        ]
        for label, lang in tomorrow_slots:
            if lang == "hi" and hi_cursor <= max_id:
                lines.append(f"- {label}: Hindi #{hi_cursor} - {titles.get(hi_cursor, f'Script #{hi_cursor}')}")
            elif lang == "en" and en_cursor <= max_id:
                lines.append(f"- {label}: English #{en_cursor} - {titles.get(en_cursor, f'Script #{en_cursor}')}")

    return lines


def build_report(
    now_ist: datetime | None = None,
    runs_json_path: Path | None = None,
    artifacts_json_path: Path | None = None,
) -> str:
    now_ist = now_ist or datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")

    scripts_data = _load_json(SCRIPTS_PATH, {"scripts": []})
    scripts_list = scripts_data.get("scripts", [])
    titles: dict[int, str] = {int(s["id"]): str(s["title"]) for s in scripts_list}
    total_scripts = len(scripts_list)
    max_id = max(titles.keys()) if titles else 0

    state = _load_json(STATE_PATH, {"next_hi_id": 1, "next_en_id": 2, "completed": []})
    next_hi_id = int(state.get("next_hi_id", 1))
    next_en_id = int(state.get("next_en_id", 2))
    completed: list[dict[str, Any]] = state.get("completed", [])

    done_today = [
        item for item in completed
        if str(item.get("published_at_ist", "")).startswith(today_str)
    ]

    # Inspect live GitHub Actions runs & prepared bundles if supplied
    runs_raw = _load_json(runs_json_path, []) if runs_json_path else []
    artifacts_raw = _load_json(artifacts_json_path, {}) if artifacts_json_path else {}
    artifacts_list = artifacts_raw.get("artifacts", []) if isinstance(artifacts_raw, dict) else []

    active_prep = False
    active_pub = False
    recent_failure: str | None = None
    now_utc = now_ist.astimezone(timezone.utc)

    for r in runs_raw if isinstance(runs_raw, list) else []:
        wf = str(r.get("workflowName", ""))
        status = str(r.get("status", ""))
        conclusion = str(r.get("conclusion", "") or "")
        created = _parse_iso_utc(r.get("createdAt"))
        if status in ("in_progress", "queued", "waiting"):
            if "Buffer Builder" in wf or "Prepare" in wf:
                active_prep = True
            elif "Poster" in wf:
                active_pub = True
        elif conclusion == "failure" and created and (now_utc - created) <= timedelta(minutes=75):
            if "Buffer Builder" in wf or "Prepare" in wf or "Poster" in wf:
                recent_failure = f"{wf} failed recently"

    ready_bundles: list[str] = []
    seen_names: set[str] = set()
    for art in artifacts_list:
        if art.get("expired"):
            continue
        name = str(art.get("name", ""))
        created = _parse_iso_utc(art.get("created_at"))
        if name in ("bundle-hi", "bundle-en") and name not in seen_names:
            if not created or (now_utc - created) <= timedelta(hours=18):
                seen_names.add(name)
                if name == "bundle-hi" and next_hi_id <= max_id:
                    ready_bundles.append(f"Hindi #{next_hi_id} ({titles.get(next_hi_id, '')})")
                elif name == "bundle-en" and next_en_id <= max_id:
                    ready_bundles.append(f"English #{next_en_id} ({titles.get(next_en_id, '')})")

    lines: list[str] = [
        "HYPEVAULT HOURLY UPDATE",
        f"Time: {now_ist.strftime('%d %b %Y, %I:%M %p IST')}",
        "",
        f"1. Uploaded Today ({len(done_today)}):",
    ]

    if done_today:
        for item in done_today:
            lang_label = "Hindi" if item.get("lang") == "hi" else "English"
            sid = item.get("script_id", "?")
            title = item.get("title") or titles.get(int(sid), "")
            yt = item.get("youtube_url") or "pending"
            ig = "Uploaded" if item.get("instagram_ok") else "Skipped/Not sent"
            lines.append(f"- {lang_label} #{sid}: {title}")
            lines.append(f"  YouTube: {yt} | Instagram: {ig}")
    else:
        lines.append("- None yet today (waiting for next upload time)")

    lines.append("")
    lines.append("2. Happening Right Now:")
    if active_pub:
        lines.append("- Uploading finished video to YouTube & Instagram right now")
    elif active_prep:
        lines.append(f"- Creating & rendering video in cloud right now (HI #{next_hi_id} / EN #{next_en_id})")
    else:
        lines.append("- Standing by cleanly until the next scheduled slot")

    if ready_bundles:
        lines.append("- Ready & waiting to post: " + ", ".join(ready_bundles))
    buf_count = state.get("buffer_count")
    if isinstance(buf_count, int):
        days_ahead = buf_count / 4.0
        warn = " (LOW — refill 12+ soon!)" if buf_count <= 8 else ""
        lines.append(f"- Google Drive Queue: {buf_count} ready videos (~{days_ahead:.1f} days ahead){warn}")
    if recent_failure:
        lines.append(f"- Alert: {recent_failure}")

    lines.append("")
    lines.append("3. Next Scheduled Uploads:")
    upcoming = _format_upcoming_slots(now_ist, next_hi_id, next_en_id, titles, max_id)
    if upcoming:
        lines.extend(upcoming)
    else:
        lines.append(f"- All {total_scripts} scripts finished!")

    done_count = len(completed)
    left_count = max(0, total_scripts - done_count)
    pct = round((done_count / total_scripts) * 100) if total_scripts else 0
    lines.extend([
        "",
        "4. Overall Script Progress:",
        f"{_progress_bar(done_count, total_scripts)} {done_count} / {total_scripts} done ({pct}% | {left_count} left)",
        f"- Next Hindi (odd IDs): #{next_hi_id}" if next_hi_id <= max_id else "- Next Hindi: All done!",
        f"- Next English (even IDs): #{next_en_id}" if next_en_id <= max_id else "- Next English: All done!",
        "- Laptop-Off Cloud Automation: ON (you can keep laptop OFF)",
    ])

    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Send hourly readable progress report to Telegram")
    ap.add_argument("--dry-run", action="store_true", help="Print message without sending to Telegram")
    ap.add_argument("--urgent", default="", help="Send an urgent alert message directly to Telegram")
    ap.add_argument("--runs-json", default=os.environ.get("ACTIONS_RUNS_JSON", ""))
    ap.add_argument("--artifacts-json", default=os.environ.get("ACTIONS_ARTIFACTS_JSON", ""))
    args = ap.parse_args()

    if args.urgent:
        ok_u = _send_telegram_direct(args.urgent)
        if not ok_u:
            print("[hourly-report] Failed to send urgent Telegram alert")
            return 1
        print("[hourly-report] Sent urgent Telegram alert.")
        return 0

    runs_path = Path(args.runs_json) if args.runs_json else None
    artifacts_path = Path(args.artifacts_json) if args.artifacts_json else None

    msg = build_report(runs_json_path=runs_path, artifacts_json_path=artifacts_path)
    if args.dry_run:
        sys.stdout.buffer.write((msg + "\n").encode("utf-8"))
        return 0

    ok = _send_telegram_direct(msg)
    if not ok:
        print("[hourly-report] Failed to send Telegram update (missing TG creds or network error)")
        return 1
    print("[hourly-report] Sent hourly progress report to Telegram successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
