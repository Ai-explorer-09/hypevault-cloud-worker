"""Cloud / Laptop-Off Automation Driver for HypeVault's 40 PDF Scripts.

STRICT NON-OVERLAPPING RULE:
  - Hindi slots ALWAYS use ODD PDF script IDs (1, 3, 5, ..., 39 -> 20 unique HI videos).
  - English slots ALWAYS use EVEN PDF script IDs (2, 4, 6, ..., 40 -> 20 unique EN videos).
  - English and Hindi NEVER share the same script!

Schedule (IST):
  - 08:00 AM IST (02:30 UTC) -> Hindi   (next_hi_id: 1, 3, 5...)
  - 09:00 AM IST (03:30 UTC) -> English (next_en_id: 2, 4, 6...)
  - 06:00 PM IST (12:30 UTC) -> Hindi   (next_hi_id)
  - 07:00 PM IST (13:30 UTC) -> English (next_en_id)
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import shutil
import subprocess
import sys

from config import IST, PROJECT_DIR, append_history, ensure_dirs, sanitize_error
from telegram_notifier import send_telegram

SCRIPTS_PATH = PROJECT_DIR / "pdf_scripts_40.json"


def get_max_script_id() -> int:
    try:
        data = json.loads(SCRIPTS_PATH.read_text(encoding="utf-8"))
        scripts = data.get("scripts", [])
        return max(int(s["id"]) for s in scripts) if scripts else 40
    except Exception:
        return 40
STATE_PATH = PROJECT_DIR / "pdf_scripts_state.json"
ENGINE_DIR = PROJECT_DIR / "town-story-engine-main"


def _load_state() -> dict:
    if STATE_PATH.exists():
        st = json.loads(STATE_PATH.read_text(encoding="utf8"))
    else:
        st = {}
    st.setdefault("next_hi_id", 1)
    st.setdefault("next_en_id", 2)
    st.setdefault("completed", [])
    return st


def _save_state(st: dict) -> None:
    STATE_PATH.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf8")


def _detect_lang_for_prepare() -> str:
    now_ist = datetime.now(IST)
    # 6:xx AM (1 UTC) & 4:xx PM (11 UTC) prepare HI; 7:xx AM (2 UTC), 2:xx PM (8 UTC today), 5:xx PM (12 UTC) prepare EN
    hr = now_ist.hour
    if hr in (6, 16):
        return "hi"
    return "en"


def _detect_slot(state: dict) -> str:
    now_ist = datetime.now(IST)
    hr = now_ist.hour
    if 6 <= hr < 9:
        return "morning_hi"
    if 9 <= hr < 12:
        return "morning_en"
    if 16 <= hr < 19:
        return "evening_hi"
    if hr >= 19:
        return "evening_en"
    # Outside standard IST windows (e.g., Dec 25 afternoon catch-up slots):
    # 2:xx PM -> #1 HI ("morning_hi"); 3:xx PM -> #2 EN ("morning_en").
    if hr == 15:
        return "morning_en"
    done_today_hi = any(int(c.get("script_id", 0)) == int(state["next_hi_id"]) for c in state.get("completed", []))
    return "morning_en" if done_today_hi or int(state["next_hi_id"]) > 1 else "morning_hi"


def _slot_target(state: dict, slot: str) -> tuple[int, str]:
    """Return disjoint (script_id, lang): ODD IDs for HI, EVEN IDs for EN."""
    if slot.endswith("_hi"):
        return int(state["next_hi_id"]), "hi"
    return int(state["next_en_id"]), "en"


def cmd_prepare(lang: str, out_dir: Path, script_id: int | None = None) -> int:
    ensure_dirs()
    state = _load_state()
    if state.get("paused"):
        print("[cloud prepare] Auto-posting is PAUSED via Telegram ('resume' to restart). Skipping.")
        return 0
    if lang == "both":
        lang = _detect_lang_for_prepare()

    sid = int(script_id) if script_id is not None else int(state["next_hi_id"] if lang == "hi" else state["next_en_id"])
    if sid > get_max_script_id():
        print(f"[cloud prepare] All {lang.upper()} PDF scripts already published! Stopping cleanly.")
        return 0

    clip_name = f"pdf_{sid:02d}"
    cmd = [
        sys.executable,
        "-u",
        str(ENGINE_DIR / "auto_town.py"),
        "--script-id",
        str(sid),
        "--lang",
        lang,
        "--quality",
        "final",
        "--fps",
        "30",
        "--name",
        clip_name,
    ]
    print(f"[cloud prepare] Rendering PDF script #{sid} ({lang.upper()}) -> {clip_name}...", flush=True)
    subprocess.run(cmd, cwd=str(ENGINE_DIR), check=True)

    en_dir = ENGINE_DIR / "bounce" / "clips" / clip_name
    hi_dir = ENGINE_DIR / "bounce" / "clips" / f"{clip_name}_hi"
    out_dir.mkdir(parents=True, exist_ok=True)

    if lang == "hi":
        shutil.copyfile(hi_dir / "out.mp4", out_dir / "hindi.mp4")
        shutil.copyfile(hi_dir / "hi_metadata.json", out_dir / "hindi_metadata.json")
        shutil.copyfile(hi_dir / "qa_report.json", out_dir / "hindi_qa_report.json")
    else:
        shutil.copyfile(en_dir / "out.mp4", out_dir / "english.mp4")
        shutil.copyfile(en_dir / "en_metadata.json", out_dir / "english_metadata.json")
        shutil.copyfile(en_dir / "qa_report.json", out_dir / "english_qa_report.json")

    (out_dir / f"script_id_{lang}.txt").write_text(str(sid), encoding="utf8")
    (out_dir / "script_id.txt").write_text(str(sid), encoding="utf8")

    # Upload to persistent 12-24 video Google Drive buffer so scheduled publish posts in ~45s
    try:
        from drive_queue import list_ready_slots, upload_slot
        out_mp4 = out_dir / ("hindi.mp4" if lang == "hi" else "english.mp4")
        out_meta = out_dir / ("hindi_metadata.json" if lang == "hi" else "english_metadata.json")
        upload_slot(sid, lang, out_mp4, out_meta)
        try:
            st_now = _load_state()
            st_now["buffer_count"] = len(list_ready_slots())
            st_now["buffer_updated_ist"] = datetime.now(IST).isoformat()
            _save_state(st_now)
        except Exception:
            pass
    except Exception as exc:
        print(f"[cloud prepare] Google Drive buffer upload skipped/warn ({exc})", flush=True)

    for d in (en_dir, hi_dir):
        shutil.rmtree(d, ignore_errors=True)

    print(f"[cloud prepare] {lang.upper()} bundle ready in {out_dir} for PDF script #{sid}", flush=True)
    return 0


def cmd_prepare_buffer(buffer_size: int, buffer_index: int, out_dir: Path) -> int:
    ensure_dirs()
    state = _load_state()
    if state.get("paused"):
        print("[cloud buffer] Auto-posting is PAUSED via Telegram. Skipping buffer fill.")
        return 0
    max_id = get_max_script_id()
    try:
        from drive_queue import compute_missing_buffer_targets, list_ready_slots
        ready = list_ready_slots()
    except Exception as exc:
        print(f"[cloud buffer] Drive queue unavailable ({exc}); falling back to next HI slot.")
        ready = {}
        from drive_queue import compute_missing_buffer_targets
    missing = compute_missing_buffer_targets(
        int(state.get("next_hi_id", 1)),
        int(state.get("next_en_id", 2)),
        max_id,
        ready,
        buffer_size=buffer_size,
    )
    print(f"[cloud buffer] Ready in Drive: {len(ready)} | Missing to reach {buffer_size}: {len(missing)}", flush=True)
    if buffer_index >= len(missing):
        print(f"[cloud buffer] Buffer slot {buffer_index} not needed (already {len(ready)} ready >= target {buffer_size}).")
        return 0
    sid, lang = missing[buffer_index]
    return cmd_prepare(lang, out_dir, script_id=sid)


def cmd_stage_next(buffer_size: int, out_dir: Path, gh_output: str = "") -> int:
    """Stage the next missing buffer slot (Gemini storyboard + voice/dub + check, NO Blender)."""
    ensure_dirs()
    state = _load_state()
    if state.get("paused"):
        print("[cloud stage] Auto-posting is PAUSED via Telegram. Skipping.")
        if gh_output:
            Path(gh_output).open("a", encoding="utf8").write("needed=false\n")
        return 0
    max_id = get_max_script_id()
    from drive_queue import compute_missing_buffer_targets, list_ready_slots
    ready = list_ready_slots()
    missing = compute_missing_buffer_targets(
        int(state.get("next_hi_id", 1)),
        int(state.get("next_en_id", 2)),
        max_id,
        ready,
        buffer_size=buffer_size,
    )
    print(f"[cloud stage] Ready in Drive: {len(ready)}/{buffer_size} | Missing: {len(missing)}", flush=True)
    if not missing:
        if gh_output:
            Path(gh_output).open("a", encoding="utf8").write("needed=false\n")
        return 0

    chosen = None
    last_err = ""
    for sid, lang in missing[:3]:
        clip_base = f"pdf_{sid:02d}"
        target_name = f"{clip_base}_hi" if lang == "hi" else clip_base
        cmd = [
            sys.executable,
            "-u",
            str(ENGINE_DIR / "auto_town.py"),
            "--script-id",
            str(sid),
            "--lang",
            lang,
            "--quality",
            "final",
            "--fps",
            "30",
            "--name",
            clip_base,
            "--prepare-only",
        ]
        print(f"[cloud stage] Staging PDF #{sid} ({lang.upper()}) -> {target_name}", flush=True)
        try:
            subprocess.run(cmd, cwd=str(ENGINE_DIR), check=True)
            chosen = (sid, lang, clip_base, target_name)
            break
        except Exception as exc:
            last_err = str(exc)
            print(f"[cloud stage] Staging PDF #{sid} ({lang.upper()}) failed ({last_err}); trying next candidate...", flush=True)
            shutil.rmtree(ENGINE_DIR / "bounce" / "clips" / clip_base, ignore_errors=True)
            shutil.rmtree(ENGINE_DIR / "bounce" / "clips" / target_name, ignore_errors=True)

    if chosen is None:
        raise RuntimeError(f"All top staging candidates failed: {last_err}")
    sid, lang, clip_base, target_name = chosen

    src_dir = ENGINE_DIR / "bounce" / "clips" / target_name
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    (out_dir / "clip").mkdir(parents=True, exist_ok=True)
    for item in ("plan.json", "story.py", "timings.json", "captions.json", "story_meta.json", "beats_hi.json", "voice_segments.json"):
        p = src_dir / item
        if p.exists():
            shutil.copy2(p, out_dir / "clip" / item)
    if (src_dir / "audio").exists():
        shutil.copytree(src_dir / "audio", out_dir / "clip" / "audio", dirs_exist_ok=True)

    slot_info = {"script_id": sid, "lang": lang, "clip_name": target_name}
    (out_dir / "slot.json").write_text(json.dumps(slot_info, indent=2), encoding="utf8")
    shutil.rmtree(ENGINE_DIR / "bounce" / "clips" / clip_base, ignore_errors=True)
    shutil.rmtree(src_dir, ignore_errors=True)
    if gh_output:
        with Path(gh_output).open("a", encoding="utf8") as fh:
            fh.write(f"needed=true\nscript_id={sid}\nlang={lang}\nclip_name={target_name}\n")
    return 0


def cmd_finalize_staged(staged_dir: Path, segs_root: Path, buffer_size: int = 12) -> int:
    """Combine parallel rendered segments, run post/QA, and upload to Google Drive buffer."""
    ensure_dirs()
    slot_info = json.loads((staged_dir / "slot.json").read_text(encoding="utf8"))
    sid = int(slot_info["script_id"])
    lang = str(slot_info["lang"])
    clip_name = str(slot_info["clip_name"])

    clip_dir = ENGINE_DIR / "bounce" / "clips" / clip_name
    shutil.rmtree(clip_dir, ignore_errors=True)
    shutil.copytree(staged_dir / "clip", clip_dir, dirs_exist_ok=True)

    segs_dest = clip_dir / "segs"
    segs_dest.mkdir(parents=True, exist_ok=True)
    for seg_dir in segs_root.rglob("segs/*"):
        if seg_dir.is_dir() and seg_dir.name.isdigit():
            shutil.copytree(seg_dir, segs_dest / seg_dir.name, dirs_exist_ok=True)

    subprocess.run(
        [sys.executable, "-u", str(ENGINE_DIR / "make_video.py"), "post", clip_name, "--fps", "30", "--upscale", "1080x1920"],
        cwd=str(ENGINE_DIR),
        check=True,
    )

    sys.path.insert(0, str(ENGINE_DIR))
    sys.path.insert(0, str(ENGINE_DIR / "bounce" / "tools"))
    import qa_audit  # type: ignore

    meta_in = json.loads((clip_dir / "story_meta.json").read_text(encoding="utf8"))
    qa_rep = qa_audit.audit_clip(str(clip_dir), lang=lang, min_sec=90.0, expect_res="1080x1920", expect_fps=30)
    if qa_rep.get("verdict") == "REJECTED" or qa_rep.get("hard_rejections"):
        reasons = qa_rep.get("hard_rejections") or [f"score {qa_rep.get('score_100', 0)}/100 < threshold"]
        shutil.rmtree(clip_dir, ignore_errors=True)
        try:
            send_telegram(
                f"🚫 QA REJECTED PDF #{sid} ({lang.upper()}) — NOT uploaded to Drive!\n"
                f"Score: {qa_rep.get('score_100', 0)}/100\nReasons: {reasons[:3]}"
            )
        except Exception:
            pass
        raise RuntimeError(f"QA rejected PDF #{sid} ({lang}): {reasons}")

    import re as _re
    clean_title = _re.sub(r"\(\s*Script\s+Progress[^)]*\)", "", meta_in["title"], flags=_re.I).strip()
    out_meta = {
        "language": lang,
        "title": clean_title,
        "description": meta_in["description"],
        "tags": meta_in.get("tags", []),
        "video_path": str(clip_dir / "out.mp4"),
        "qa_report_path": str(clip_dir / "qa_report.json"),
        "overall_score": qa_rep.get("overall_score", 0.0),
        "approved_automated": qa_rep.get("approved_automated", False),
        "human_review_required": True,
        "public_posting_enabled": False,
        "generated_at": datetime.now(IST).isoformat(),
    }
    meta_file = clip_dir / ("hindi_metadata.json" if lang == "hi" else "english_metadata.json")
    meta_file.write_text(json.dumps(out_meta, indent=2, ensure_ascii=False), encoding="utf8")

    from drive_queue import list_ready_slots, upload_slot
    upload_slot(sid, lang, clip_dir / "out.mp4", meta_file)
    buf_now = len(list_ready_slots())
    st = _load_state()
    st["buffer_count"] = buf_now
    st["buffer_updated_ist"] = datetime.now(IST).isoformat()
    _save_state(st)
    shutil.rmtree(clip_dir, ignore_errors=True)

    try:
        send_telegram(
            f"📦 HypeVault Cloud Buffer Ready ({buf_now}/{buffer_size})\n"
            f"✅ Pre-rendered PDF #{sid} ({lang.upper()}): {meta_in['title']}\n"
            f"📊 QA Score: {qa_rep.get('score_100', 0)}/100 (~{buf_now / 4:.1f} days ahead)"
        )
    except Exception:
        pass
    return 0


def cmd_fetch(slot: str, bundle_dir: Path) -> int:
    """Try pulling pre-rendered MP4 + metadata for the active slot from Google Drive."""
    ensure_dirs()
    state = _load_state()
    if state.get("paused"):
        print("[cloud fetch] Auto-posting is PAUSED via Telegram.")
        return 0
    sid, lang = _slot_target(state, slot)
    if sid > get_max_script_id():
        print(f"[cloud fetch] All {lang.upper()} PDF scripts completed.")
        return 0
    from drive_queue import download_slot, list_ready_slots
    try:
        state["buffer_count"] = len(list_ready_slots())
        state["buffer_updated_ist"] = datetime.now(IST).isoformat()
        _save_state(state)
    except Exception:
        pass
    if download_slot(sid, lang, bundle_dir):
        (bundle_dir / f"script_id_{lang}.txt").write_text(str(sid), encoding="utf8")
        (bundle_dir / "script_id.txt").write_text(str(sid), encoding="utf8")
        return 0
    print(f"[cloud fetch] PDF #{sid} ({lang.upper()}) is NOT yet in Google Drive buffer.")
    return 1


def cmd_publish(slot: str, bundle_dir: Path, no_cpu_render: bool = False) -> int:
    ensure_dirs()
    state = _load_state()
    if state.get("paused"):
        print("[cloud publish] Auto-posting is PAUSED via Telegram ('resume' to restart). Skipping.")
        return 0
    sid, lang = _slot_target(state, slot)
    if sid > get_max_script_id():
        print(f"[cloud publish] All {lang.upper()} PDF scripts completed. Exiting.")
        return 0

    meta_file = bundle_dir / ("hindi_metadata.json" if lang == "hi" else "english_metadata.json")
    mp4_file = bundle_dir / ("hindi.mp4" if lang == "hi" else "english.mp4")
    id_marker = bundle_dir / f"script_id_{lang}.txt"
    fallback_id = bundle_dir / "script_id.txt"

    ready_sid = None
    if id_marker.exists():
        ready_sid = int(id_marker.read_text(encoding="utf8").strip())
    elif fallback_id.exists():
        ready_sid = int(fallback_id.read_text(encoding="utf8").strip())

    if not meta_file.exists() or not mp4_file.exists() or ready_sid != sid:
        try:
            from drive_queue import download_slot
            if download_slot(sid, lang, bundle_dir):
                ready_sid = sid
        except Exception as exc:
            print(f"[cloud publish] Drive buffer check warn ({exc})", flush=True)

    if not meta_file.exists() or not mp4_file.exists() or ready_sid != sid:
        if no_cpu_render:
            msg = (
                f"⚠️ HypeVault Buffer Empty for [{slot}] (PDF #{sid} {lang.upper()})\n"
                f"Skipped slow CPU render to protect your 2,000 GitHub min limit.\n"
                f"Please run colab_kaggle_buffer.ipynb (Free GPU) or fill_buffer_local.py to pre-fill 12–24 videos!"
            )
            print(msg, file=sys.stderr)
            try:
                send_telegram(msg)
            except Exception:
                pass
            return 1
        print(f"[cloud publish] Bundle missing/mismatched ({ready_sid} != {sid}) for {lang.upper()}; preparing PDF script #{sid} now...")
        cmd_prepare(lang, bundle_dir, script_id=sid)

    if not meta_file.exists() or not mp4_file.exists():
        raise FileNotFoundError(f"Missing prepared files in {bundle_dir} ({mp4_file.name}, {meta_file.name})")

    meta = json.loads(meta_file.read_text(encoding="utf8"))
    title = meta["title"]
    desc = meta["description"]
    tags = meta.get("tags", ["shorts", "roblox", "storytime", "hypevault"])

    print(f"[cloud publish] Slot={slot} | PDF Script #{sid} ({lang.upper()}) -> YouTube Shorts + Instagram Reels")
    from instagram_uploader import crosspost_reel
    from youtube_uploader import upload_short

    yt_res = upload_short(
        video_path=mp4_file,
        title=title,
        description=desc,
        tags=tags,
        privacy_status="public",
        allow_interactive=False,
    )
    try:
        ig_res = crosspost_reel(
            video_path=mp4_file,
            title=title,
            description=desc,
        )
    except Exception as exc:
        print(f"[cloud publish] Warning: Instagram crosspost error (YouTube succeeded): {exc}")
        ig_res = {"ok": False, "error": str(exc)}

    entry = {
        "slot": slot,
        "script_id": sid,
        "lang": lang,
        "title": title,
        "youtube_url": yt_res.get("url", ""),
        "instagram_ok": bool(ig_res.get("ok")),
        "published_at_ist": datetime.now(IST).isoformat(),
    }
    state.setdefault("completed", []).append(entry)
    if lang == "hi":
        state["next_hi_id"] = sid + 2
    else:
        state["next_en_id"] = sid + 2

    remaining_buf = None
    try:
        from drive_queue import delete_slot, list_ready_slots
        delete_slot(sid, lang)
        remaining_buf = len(list_ready_slots())
        state["buffer_count"] = remaining_buf
        state["buffer_updated_ist"] = datetime.now(IST).isoformat()
    except Exception:
        pass
    _save_state(state)
    append_history(entry)

    buf_line = ""
    if remaining_buf is not None:
        days_left = remaining_buf / 4.0
        if remaining_buf <= 8:
            buf_line = (
                f"\n⚠️ LOW BUFFER ALERT: Only {remaining_buf} videos (~{days_left:.1f} days) left in Google Drive! "
                f"Run colab_kaggle_buffer.ipynb or fill_buffer_local.py soon."
            )
        else:
            buf_line = f"\n📦 Drive Buffer: {remaining_buf} videos ready (~{days_left:.1f} days ahead)"

    msg = (
        f"✅ HypeVault Auto-Published [{slot}]\n"
        f"📜 PDF Script #{sid} ({lang.upper()} — unique script)\n"
        f"🎬 {title}\n"
        f"▶️ YouTube: {yt_res.get('url')}\n"
        f"📸 Instagram: {'OK via ' + str(ig_res.get('via')) if ig_res.get('ok') else ig_res.get('error')}"
        f"{buf_line}"
    )
    print(msg)
    try:
        send_telegram(msg)
    except Exception:
        pass
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="HypeVault Laptop-Off PDF Schedule Runner")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prepare", help="Render next unique HI (odd) or EN (even) PDF script.")
    p_prep.add_argument("--lang", choices=["hi", "en", "both"], default="both")
    p_prep.add_argument("--script-id", type=int, default=None)
    p_prep.add_argument("--out-dir", default="release_bundle")

    p_buf = sub.add_parser("prepare-buffer", help="Render next missing slot in the rolling 24-video Drive buffer.")
    p_buf.add_argument("--buffer-size", type=int, default=24)
    p_buf.add_argument("--buffer-index", type=int, default=0)
    p_buf.add_argument("--out-dir", default="release_bundle")

    p_stage = sub.add_parser("stage-next", help="Stage next missing buffer video without Blender render.")
    p_stage.add_argument("--buffer-size", type=int, default=12)
    p_stage.add_argument("--out-dir", default="staged_bundle")
    p_stage.add_argument("--gh-output", default="")

    p_fin = sub.add_parser("finalize-staged", help="Mix shards, run QA, and upload staged video to Drive.")
    p_fin.add_argument("--staged-dir", default="staged_bundle")
    p_fin.add_argument("--segs-root", default="shard_outputs")
    p_fin.add_argument("--buffer-size", type=int, default=12)

    p_fetch = sub.add_parser("fetch", help="Download active slot from Google Drive buffer only (no render).")
    p_fetch.add_argument("--slot", choices=["morning_hi", "morning_en", "evening_hi", "evening_en"], default=None)
    p_fetch.add_argument("--bundle-dir", default="release_bundle")

    p_pub = sub.add_parser("publish", help="Publish active IST slot to YouTube Shorts + Instagram Reels.")
    p_pub.add_argument("--slot", choices=["morning_hi", "morning_en", "evening_hi", "evening_en"], default=None)
    p_pub.add_argument("--bundle-dir", default="release_bundle")
    p_pub.add_argument("--no-cpu-render", action="store_true", help="Fail fast instead of burning GitHub CPU minutes if buffer missing")

    args = ap.parse_args()
    try:
        if args.cmd == "prepare":
            return cmd_prepare(args.lang, Path(args.out_dir), script_id=args.script_id)
        if args.cmd == "prepare-buffer":
            return cmd_prepare_buffer(args.buffer_size, args.buffer_index, Path(args.out_dir))
        if args.cmd == "stage-next":
            return cmd_stage_next(args.buffer_size, Path(args.out_dir), gh_output=args.gh_output)
        if args.cmd == "finalize-staged":
            return cmd_finalize_staged(Path(args.staged_dir), Path(args.segs_root), buffer_size=args.buffer_size)
        state_now = _load_state()
        slot = args.slot or _detect_slot(state_now)
        if args.cmd == "fetch":
            return cmd_fetch(slot, Path(args.bundle_dir))
        return cmd_publish(slot, Path(args.bundle_dir), no_cpu_render=args.no_cpu_render)
    except Exception as exc:
        err = sanitize_error(exc)
        print("ERROR:", err, file=sys.stderr)
        try:
            send_telegram(f"❌ HypeVault Cloud Error ({args.cmd}): {err}")
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
