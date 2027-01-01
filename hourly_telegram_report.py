"""HypeVault Enhanced Hourly Telegram Reporter & 8 AM / 9 AM Publishing Verifier.

Strictly read-only against Google Drive, YouTube, Meta IG, and GitHub Actions snapshots.
Zero interference with rendering or publishing pipelines; includes deduplicated alerts,
concurrent-safe state updates, API rate-limit retries, and dynamic schedule parsing.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

PROJECT_DIR = Path(__file__).resolve().parent
SCRIPTS_PATH = PROJECT_DIR / "pdf_scripts_40.json"
STATE_PATH = PROJECT_DIR / "pdf_scripts_state.json"
HISTORY_PATH = PROJECT_DIR / "history.json"
TG_STATE_PATH = PROJECT_DIR / "telegram_cloud_state.json"
PUBLISH_WF_PATH = PROJECT_DIR / ".github" / "workflows" / "daily-publish.yml"
OUTPUT_DIR = PROJECT_DIR / "output"

IST = timezone(timedelta(hours=5, minutes=30))


def _load_json(path: Path | None, default: Any) -> Any:
    if not path or not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _atomic_merge_tg_state(updates: dict[str, Any]) -> dict[str, Any]:
    """Merge updates safely into telegram_cloud_state.json without overwriting inbox offsets."""
    cur = _load_json(TG_STATE_PATH, {"offset": 0, "last_processed_ist": None})
    if not isinstance(cur, dict):
        cur = {"offset": 0}
    merged = dict(cur)
    if "sent_alerts" in updates and isinstance(updates["sent_alerts"], dict):
        sa = dict(cur.get("sent_alerts") or {})
        sa.update(updates["sent_alerts"])
        merged["sent_alerts"] = sa
    for k, v in updates.items():
        if k != "sent_alerts":
            merged[k] = v
    tmp = TG_STATE_PATH.with_suffix(f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, TG_STATE_PATH)
    return merged


def _send_telegram_direct(text: str) -> bool:
    """Send Telegram message with HTTP 429 / 5xx exponential backoff (respecting Retry-After)."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    creds_path = PROJECT_DIR / "credentials" / "telegram.json"
    if (not token or not chat_id) and creds_path.exists():
        creds = _load_json(creds_path, {})
        token = token or str(creds.get("bot_token", "")).strip()
        chat_id = chat_id or str(creds.get("chat_id", "")).strip()
    if not token or not chat_id:
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text[:4000],
        "disable_web_page_preview": "true",
    }).encode("utf-8")

    for attempt in range(4):
        req = urllib.request.Request(url, data=payload, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return bool(data.get("ok"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                wait = 5.0
                try:
                    body = json.loads(exc.read().decode("utf-8"))
                    wait = float((body.get("parameters") or {}).get("retry_after", 5.0))
                except Exception:
                    pass
                time.sleep(min(30.0, max(1.0, wait)))
                continue
            if exc.code >= 500 and attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            print(f"[hourly-report] Telegram HTTP {exc.code}: {exc}")
            return False
        except Exception as exc:
            if attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            print(f"[hourly-report] Telegram API error: {exc}")
            return False
    return False


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def parse_daily_schedule_ist(wf_path: Path | None = None) -> list[dict[str, Any]]:
    """Derive actual daily IST publishing slots & languages directly from daily-publish.yml cron."""
    path = wf_path or PUBLISH_WF_PATH
    fallback = [
        {"hour_ist": 8, "min_ist": 0, "lang": "hi", "slot": "morning_hi", "label": "08:00 AM IST"},
        {"hour_ist": 9, "min_ist": 0, "lang": "en", "slot": "morning_en", "label": "09:00 AM IST"},
        {"hour_ist": 18, "min_ist": 0, "lang": "hi", "slot": "evening_hi", "label": "06:00 PM IST"},
        {"hour_ist": 19, "min_ist": 0, "lang": "en", "slot": "evening_en", "label": "07:00 PM IST"},
    ]
    if not path.exists():
        return fallback
    txt = path.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r'cron:\s*["\'](\d+)\s+([0-9,]+)\s+\*\s+\*\s+\*["\']', txt)
    if not m:
        return fallback
    utc_min = int(m.group(1))
    utc_hours = [int(h) for h in m.group(2).split(",") if h.strip().isdigit()]
    if not utc_hours:
        return fallback

    slots: list[dict[str, Any]] = []
    for idx, uh in enumerate(sorted(utc_hours)):
        base_utc = datetime(2027, 1, 1, uh, utc_min, tzinfo=timezone.utc)
        ist_dt = base_utc.astimezone(IST)
        # Morning HI (<12h) / Evening HI (16-18h); alternates HI/EN as configured in _detect_slot
        hr = ist_dt.hour
        if (6 <= hr < 9) or (16 <= hr < 19):
            lang = "hi"
            slot_name = "morning_hi" if hr < 12 else "evening_hi"
        else:
            lang = "en"
            slot_name = "morning_en" if hr < 12 else "evening_en"
        slots.append({
            "hour_ist": hr,
            "min_ist": ist_dt.minute,
            "lang": lang,
            "slot": slot_name if idx < 4 else f"slot_{idx}_{lang}",
            "label": ist_dt.strftime("%I:%M %p IST"),
        })
    slots.sort(key=lambda s: (s["hour_ist"], s["min_ist"]))
    return slots


def _progress_bar(done: int, total: int, width: int = 12) -> str:
    if total <= 0:
        return "[" + ("." * width) + "]"
    filled = max(0, min(width, round((done / total) * width)))
    return "[" + ("#" * filled) + ("-" * (width - filled)) + "]"


def _extract_yt_id(item: dict[str, Any]) -> str:
    vid = str(item.get("youtube_id") or "").strip()
    if vid:
        return vid
    url = str(item.get("youtube_url") or "").strip()
    m = re.search(r"(?:shorts/|v=)([A-Za-z0-9_-]{6,})", url)
    return m.group(1) if m else ""


def _parse_render_breakdown(runs_raw: list[dict[str, Any]], active_jobs: dict[str, Any]) -> dict[str, Any]:
    """Summarize active or latest Buffer Builder run across staging, 8 shards, stitching, audio/visual QA."""
    buf_runs = [r for r in runs_raw if "Buffer Builder" in str(r.get("workflowName", "")) or "Prepare" in str(r.get("workflowName", ""))]
    latest_buf = buf_runs[0] if buf_runs else None
    active_run = next((r for r in buf_runs if str(r.get("status", "")) in ("in_progress", "queued", "waiting")), None)

    jobs = active_jobs.get("jobs") or [] if isinstance(active_jobs, dict) else []
    stage_st = "idle"
    shards_done = 0
    shards_total = 8
    shards_running = 0
    shards_failed = 0
    stitch_st = "idle"
    audio_qa_st = "idle"
    visual_qa_st = "idle"
    active_err = ""
    target_label = str(active_jobs.get("clip_name") or "") if isinstance(active_jobs, dict) else ""

    for j in jobs:
        jname = str(j.get("name", ""))
        jst = str(j.get("status", ""))
        jcon = str(j.get("conclusion") or "")
        if jname == "stage":
            stage_st = jcon if jst == "completed" else jst
            for stp in j.get("steps") or []:
                sn = str(stp.get("name", ""))
                if not target_label and "Staging" in sn:
                    target_label = sn
            if jcon == "failure":
                failed_stp = next((s.get("name") for s in (j.get("steps") or []) if s.get("conclusion") == "failure"), "stage failed")
                active_err = f"stage: {failed_stp}"
        elif jname.startswith("render-shard"):
            if jst == "completed":
                if jcon == "success":
                    shards_done += 1
                elif jcon == "failure":
                    shards_failed += 1
                    active_err = active_err or f"{jname} failed"
            elif jst in ("in_progress", "queued"):
                shards_running += 1
        elif jname == "finalize":
            if jst != "completed":
                stitch_st = jst
            elif jcon == "success":
                stitch_st = "passed"
                audio_qa_st = "passed"
                visual_qa_st = "passed"
            else:
                stitch_st = jcon
                for stp in j.get("steps") or []:
                    if stp.get("conclusion") == "failure":
                        sn = str(stp.get("name", ""))
                        if "QA" in sn or "Post-Mix" in sn:
                            audio_qa_st = "failed"
                            visual_qa_st = "failed"
                        active_err = active_err or f"finalize: {sn}"

    if not jobs and latest_buf and str(latest_buf.get("conclusion") or "") == "failure":
        active_err = f"Latest buffer run {latest_buf.get('databaseId', '?')} failed"

    # Check if latest buffer run was chained automatically after previous one
    auto_chained = False
    if len(buf_runs) >= 2:
        newest = buf_runs[0]
        prev = buf_runs[1]
        t_new = _parse_iso_dt(newest.get("createdAt"))
        t_prev = _parse_iso_dt(prev.get("updatedAt") or prev.get("createdAt"))
        if newest.get("event") == "workflow_dispatch" and prev.get("conclusion") == "success" and t_new and t_prev:
            if abs((t_new - t_prev).total_seconds()) <= 180:
                auto_chained = True

    last_success_ist = None
    for r in buf_runs:
        if r.get("conclusion") == "success":
            dt = _parse_iso_dt(r.get("updatedAt") or r.get("createdAt"))
            if dt:
                last_success_ist = dt.astimezone(IST).strftime("%d %b %I:%M %p IST")
            break

    return {
        "active": active_run is not None,
        "latest_run": latest_buf,
        "target_label": target_label or "unverified",
        "stage": stage_st,
        "shards_done": shards_done,
        "shards_total": shards_total,
        "shards_running": shards_running,
        "shards_failed": shards_failed,
        "stitch": stitch_st,
        "audio_qa": audio_qa_st,
        "visual_qa": visual_qa_st,
        "error": active_err,
        "auto_chained": auto_chained,
        "last_success_ist": last_success_ist,
    }


def _ig_status_label(item: dict[str, Any], ig_meta_feed: dict[str, Any]) -> str:
    """Strictly avoid reporting Confirmed Live unless verified by Meta API."""
    if item.get("instagram_media_id") and item.get("instagram_via") == "meta_direct":
        return f"Confirmed Live (ID {item['instagram_media_id']})"
    if isinstance(ig_meta_feed, dict) and ig_meta_feed.get("ok"):
        title = str(item.get("title") or "").strip().lower()
        for post in ig_meta_feed.get("media") or []:
            cap = str(post.get("caption") or "").lower()
            if title and title[:28] in cap:
                perm = post.get("permalink") or post.get("id")
                return f"Confirmed Live ({perm})"
    if item.get("instagram_ok"):
        return "Webhook Sent (Unconfirmed on IG)"
    return "Failed / Not Sent"


def _evaluate_and_dispatch_alerts(
    now_ist: datetime,
    schedule: list[dict[str, Any]],
    drive_inv: dict[str, Any],
    yt_info: dict[str, Any],
    runs_raw: list[dict[str, Any]],
    state: dict[str, Any],
    send_alerts: bool,
) -> list[str]:
    """Identify urgent issues, deduplicate via telegram_cloud_state.json, and notify once."""
    tg_state = _load_json(TG_STATE_PATH, {"sent_alerts": {}})
    sent_map: dict[str, str] = dict(tg_state.get("sent_alerts") or {})
    new_marks: dict[str, str] = {}
    alerts_to_send: list[str] = []

    def _can_send(key: str, cooldown_hours: float) -> bool:
        prev_iso = sent_map.get(key)
        if not prev_iso:
            return True
        if cooldown_hours <= 0:
            return False
        prev_dt = _parse_iso_dt(prev_iso)
        return not prev_dt or (now_ist - prev_dt).total_seconds() >= cooldown_hours * 3600.0

    # 1. OAuth / Auth Expiration Errors
    if drive_inv and not drive_inv.get("ok") and drive_inv.get("oauth_error"):
        k = "oauth_drive_expired"
        if _can_send(k, 2.0):
            alerts_to_send.append(
                f"🔐 URGENT OAUTH ERROR ({now_ist.strftime('%I:%M %p IST')}): Google Drive token expired/revoked.\n"
                f"Detail: {drive_inv.get('error', '')}\nRun `python sync_google_auth.py` to restore automation."
            )
            new_marks[k] = now_ist.isoformat()
    if yt_info and not yt_info.get("ok") and yt_info.get("oauth_error"):
        k = "oauth_yt_expired"
        if _can_send(k, 2.0):
            alerts_to_send.append(
                f"🔐 URGENT OAUTH ERROR ({now_ist.strftime('%I:%M %p IST')}): YouTube token expired/revoked.\n"
                f"Detail: {yt_info.get('error', '')}\nRun `python sync_google_auth.py`."
            )
            new_marks[k] = now_ist.isoformat()

    # 2. Verified Low Buffer (< 5 approved videos)
    if drive_inv.get("ok"):
        app_cnt = int(drive_inv.get("approved_count", 0))
        if app_cnt < 5:
            k = "low_buffer_under_5"
            if _can_send(k, 4.0):
                alerts_to_send.append(
                    f"⚠️ LOW BACKUP ALERT ({now_ist.strftime('%I:%M %p IST')}): Only {app_cnt} verified approved video(s) in Google Drive (min target: 5–7)."
                )
                new_marks[k] = now_ist.isoformat()

        # 3. Upcoming Scheduled Slot At Risk (< 90m away without ready target)
        ready_keys = {(int(a["script_id"]), str(a["lang"])) for a in (drive_inv.get("approved") or [])}
        next_hi = int(state.get("next_hi_id", 1))
        next_en = int(state.get("next_en_id", 2))
        for sl in schedule:
            sl_dt = now_ist.replace(hour=sl["hour_ist"], minute=sl["min_ist"], second=0, microsecond=0)
            mins_left = (sl_dt - now_ist).total_seconds() / 60.0
            if 0 < mins_left <= 90:
                target_sid = next_hi if sl["lang"] == "hi" else next_en
                has_ready = (target_sid, sl["lang"]) in ready_keys or any(
                    lg == sl["lang"] and sid >= target_sid for sid, lg in ready_keys
                )
                if not has_ready:
                    k = f"slot_risk_{now_ist.strftime('%Y-%m-%d')}_{sl['slot']}"
                    if _can_send(k, 0):
                        alerts_to_send.append(
                            f"⏰ SLOT AT RISK ({sl['label']} in {int(mins_left)}m): No verified {sl['lang'].upper()} backup ready in Drive for PDF #{target_sid}!"
                        )
                        new_marks[k] = now_ist.isoformat()

    # 4. Failed GitHub Runs (deduplicated once per run ID)
    for r in runs_raw[:8]:
        if str(r.get("conclusion") or "") == "failure":
            rid = str(r.get("databaseId") or r.get("url") or "")
            if not rid:
                continue
            k = f"gh_fail_{rid}"
            if _can_send(k, 0):
                wf = r.get("workflowName", "Workflow")
                rurl = r.get("url") or ""
                alerts_to_send.append(f"❌ WORKFLOW FAILED: {wf}\n{rurl}")
                new_marks[k] = now_ist.isoformat()

    if send_alerts and alerts_to_send:
        combined = "\n\n".join(alerts_to_send)
        if _send_telegram_direct(combined):
            _atomic_merge_tg_state({"sent_alerts": new_marks, "last_alert_ist": now_ist.isoformat()})
    return alerts_to_send


def build_report(
    now_ist: datetime | None = None,
    runs_json_path: Path | None = None,
    artifacts_json_path: Path | None = None,
    drive_inv_path: Path | None = None,
    active_jobs_path: Path | None = None,
    yt_status_path: Path | None = None,
    ig_status_path: Path | None = None,
    morning_verify: bool = False,
    dispatch_alerts: bool = False,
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
    completed = list(state.get("completed") or [])
    skipped = list(state.get("skipped_scripts") or [])
    done_today = [c for c in completed if str(c.get("published_at_ist", "")).startswith(today_str)]

    schedule = parse_daily_schedule_ist()
    slots_per_day = max(1, len(schedule))
    hi_target = sum(1 for s in schedule if s["lang"] == "hi")
    en_target = sum(1 for s in schedule if s["lang"] == "en")

    runs_raw = _load_json(runs_json_path, []) if runs_json_path else []
    if not isinstance(runs_raw, list):
        runs_raw = []
    drive_inv = _load_json(drive_inv_path, {}) if drive_inv_path else {}
    active_jobs = _load_json(active_jobs_path, {}) if active_jobs_path else {}
    yt_info = _load_json(yt_status_path, {}) if yt_status_path else {}
    ig_info = _load_json(ig_status_path, {}) if ig_status_path else {}
    render_info = _parse_render_breakdown(runs_raw, active_jobs)

    if dispatch_alerts:
        _evaluate_and_dispatch_alerts(now_ist, schedule, drive_inv, yt_info, runs_raw, state, send_alerts=True)

    yt_statuses = yt_info.get("statuses") or {} if isinstance(yt_info, dict) and yt_info.get("ok") else {}

    if morning_verify:
        slot_target = "morning_hi" if now_ist.hour < 9 else "morning_en"
        slot_label = next((s["label"] for s in schedule if s["slot"] == slot_target), "Morning Slot")
        slot_lang = "HI" if slot_target.endswith("hi") else "EN"
        matched = [c for c in reversed(done_today) if c.get("slot") == slot_target or str(c.get("lang", "")).upper() == slot_lang]
        lines = [
            f"🌅 HYPEVAULT MORNING VERIFY ({slot_label})",
            f"Checked: {now_ist.strftime('%d %b %Y, %I:%M %p IST')}",
            "",
        ]
        if matched:
            it = matched[0]
            vid = _extract_yt_id(it)
            yt_st = (yt_statuses.get(vid) or {}).get("state", "unverified (no YT API check)")
            ig_st = _ig_status_label(it, ig_info)
            lines.extend([
                f"📜 PDF #{it.get('script_id', '?')} ({slot_lang}): {it.get('title', '')}",
                f"▶️ YouTube [{yt_st}]: {it.get('youtube_url') or 'none'}",
                f"📸 Instagram: {ig_st}",
            ])
        else:
            lines.append(f"❌ {slot_label} ({slot_lang}) has NOT published today!")
        if drive_inv.get("ok"):
            lines.append(f"📦 Verified Drive Backups: {drive_inv.get('approved_count', 0)} (min 5-7 | target 10-12)")
        else:
            lines.append(f"📦 Drive Inventory: unverified ({drive_inv.get('error', 'not polled')})")
        return "\n".join(lines)

    # Local output/ MP4s kept clearly distinct from verified Drive inventory
    local_mp4_cnt = len(list(OUTPUT_DIR.rglob("final_short.mp4"))) if OUTPUT_DIR.exists() else 0

    lines: list[str] = [
        "HYPEVAULT STATUS UPDATE",
        f"Time: {now_ist.strftime('%d %b %Y, %I:%M %p IST')}",
        "",
        "1. Google Drive Queue:",
    ]
    if drive_inv.get("ok"):
        app_list = drive_inv.get("approved") or []
        app_cnt = int(drive_inv.get("approved_count", 0))
        unapp_cnt = int(drive_inv.get("unapproved_count", 0))
        cov_hrs = round((app_cnt / slots_per_day) * 24.0, 1)
        cov_days = round(app_cnt / slots_per_day, 2)
        lines.append(
            f"- Approved Ready: {app_cnt} (min 5-7 | target 10-12) | Incomplete/Unapproved: {unapp_cnt} | "
            f"Rendering: {1 if render_info['active'] else 0} | Quarantined: {len(skipped)}"
        )
        lines.append(f"- Coverage: {cov_hrs}h ({cov_days}d @ {slots_per_day} slots/day) | Local-only clips (not in Drive): {local_mp4_cnt}")
        if app_list:
            previews = [f"#{a['script_id']}({a['lang'].upper()}): {a['title'][:36]}" for a in app_list[:6]]
            more = f" (+{len(app_list) - 6} more)" if len(app_list) > 6 else ""
            lines.append("- Ready IDs: " + " | ".join(previews) + more)
        else:
            lines.append("- Ready IDs: None in verified Drive storage")
    else:
        lines.append(
            f"- Drive Verification: UNVERIFIED ({drive_inv.get('error', 'no snapshot')}) | "
            f"Cached state count: {state.get('buffer_count', 'unknown')} | Local-only clips: {local_mp4_cnt}"
        )

    lines.extend([
        "",
        "2. Rendering Status:",
        f"- Active Target: {render_info['target_label']} | Stage: {render_info['stage']} | Shards: {render_info['shards_done']}/{render_info['shards_total']} ({render_info['shards_running']} running)",
        f"- Stitch: {render_info['stitch']} | Audio QA: {render_info['audio_qa']} | Visual QA: {render_info['visual_qa']}",
    ])
    if render_info["error"]:
        lines.append(f"- Latest Render Error: {render_info['error']}")

    lines.extend([
        "",
        f"3. Publishing Status Today ({len(done_today)}/{slots_per_day}):",
    ])
    if done_today:
        for item in done_today:
            vid = _extract_yt_id(item)
            yt_st = (yt_statuses.get(vid) or {}).get("state", "unverified") if yt_statuses else "unverified"
            ig_st = _ig_status_label(item, ig_info)
            lines.append(f"- #{item.get('script_id', '?')} ({str(item.get('lang', '')).upper()}): {str(item.get('title', ''))[:42]}")
            lines.append(f"  YT [{yt_st}]: {item.get('youtube_url') or 'none'}")
            lines.append(f"  IG: {ig_st}")
    else:
        lines.append("- None published today yet")

    latest_gh = runs_raw[0] if runs_raw else {}
    gh_summary = f"{latest_gh.get('workflowName', 'unknown')} -> {latest_gh.get('status', '?')}/{latest_gh.get('conclusion') or 'running'}" if latest_gh else "unverified (no snapshot)"
    failed_links = [
        f"{r.get('workflowName', 'Run')}: {r.get('url', '')}"
        for r in runs_raw[:6]
        if str(r.get("conclusion") or "") == "failure" and r.get("url")
    ]
    last_ok_time = (drive_inv.get("last_upload_ist") and _parse_iso_dt(drive_inv["last_upload_ist"]).astimezone(IST).strftime("%d %b %I:%M %p IST")) or render_info["last_success_ist"] or "unverified"

    lines.extend([
        "",
        "4. Automation Health:",
        f"- Latest Actions Run: {gh_summary}",
        f"- Auto-Chain Triggered Next: {'Yes' if render_info['auto_chained'] else 'No / Not observed yet'} | Last Cloud Buffer Success: {last_ok_time}",
    ])
    if failed_links:
        lines.append("- Failed Runs: " + " ; ".join(failed_links[:3]))

    hi_done_today = sum(1 for c in done_today if c.get("lang") == "hi")
    en_done_today = sum(1 for c in done_today if c.get("lang") == "en")
    app_cnt_now = drive_inv.get("approved_count") if drive_inv.get("ok") else None
    lines.extend([
        "",
        "5. Daily & Overall Production:",
        f"- Today Published: HI {hi_done_today}/{hi_target}, EN {en_done_today}/{en_target}, Total {len(done_today)}/{slots_per_day} (from daily-publish.yml)",
        f"- Verified Approved in Drive: {app_cnt_now if app_cnt_now is not None else 'unverified'} | Scripts Done Total: {len(completed)}/{total_scripts} {_progress_bar(len(completed), total_scripts)}",
        f"- Next Scripts: HI #{next_hi_id} | EN #{next_en_id}",
    ])
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Send enhanced concise status report to Telegram")
    ap.add_argument("--dry-run", action="store_true", help="Print message without sending to Telegram")
    ap.add_argument("--morning-verify", action="store_true", help="Send 8 AM / 9 AM slot verification summary")
    ap.add_argument("--urgent", default="", help="Send an urgent alert message directly to Telegram")
    ap.add_argument("--runs-json", default=os.environ.get("ACTIONS_RUNS_JSON", ""))
    ap.add_argument("--artifacts-json", default=os.environ.get("ACTIONS_ARTIFACTS_JSON", ""))
    ap.add_argument("--drive-inv-json", default=os.environ.get("DRIVE_INVENTORY_JSON", ""))
    ap.add_argument("--active-jobs-json", default=os.environ.get("ACTIVE_BUILD_JOBS_JSON", ""))
    ap.add_argument("--yt-status-json", default=os.environ.get("YT_STATUS_JSON", ""))
    ap.add_argument("--ig-status-json", default=os.environ.get("IG_STATUS_JSON", ""))
    args = ap.parse_args()

    if args.urgent:
        ok_u = _send_telegram_direct(args.urgent)
        if not ok_u:
            print("[hourly-report] Failed to send urgent Telegram alert")
            return 1
        print("[hourly-report] Sent urgent Telegram alert.")
        return 0

    msg = build_report(
        runs_json_path=Path(args.runs_json) if args.runs_json else None,
        artifacts_json_path=Path(args.artifacts_json) if args.artifacts_json else None,
        drive_inv_path=Path(args.drive_inv_json) if args.drive_inv_json else None,
        active_jobs_path=Path(args.active_jobs_json) if args.active_jobs_json else None,
        yt_status_path=Path(args.yt_status_json) if args.yt_status_json else None,
        ig_status_path=Path(args.ig_status_json) if args.ig_status_json else None,
        morning_verify=args.morning_verify,
        dispatch_alerts=not args.dry_run,
    )
    if args.dry_run:
        sys.stdout.buffer.write((msg + "\n").encode("utf-8"))
        return 0

    ok = _send_telegram_direct(msg)
    if not ok:
        print("[hourly-report] Failed to send Telegram update (missing TG creds or network error)")
        return 1
    print("[hourly-report] Sent enhanced Telegram report successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
