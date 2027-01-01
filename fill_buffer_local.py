"""
Resume-Safe Fast Buffer Seeder (runs on your Windows laptop or Colab/Kaggle GPU)
to pre-fill 12-24 ready videos straight into Google Drive without burning GitHub Actions minutes.
Features:
  - Prevents Windows idle sleep while rendering (SetThreadExecutionState).
  - Resumes partially-rendered local clips (e.g. pdf_01_hi) instead of starting over.
  - Cleans local intermediate clip folders after each Google Drive upload.
  - Sends a brief Telegram progress update as each video enters the Drive buffer.
Usage: python fill_buffer_local.py --count 16
"""

from __future__ import annotations

import argparse
import ctypes
from datetime import datetime
import json
from pathlib import Path
import shutil
import subprocess
import sys

from cloud_publish_slot import _load_state, _save_state, cmd_prepare, get_max_script_id
from config import IST
from drive_queue import compute_missing_buffer_targets, list_ready_slots, upload_slot
from telegram_notifier import send_telegram

ENGINE_DIR = Path(__file__).resolve().parent / "town-story-engine-main"


def _set_keep_awake(enable: bool) -> None:
    if sys.platform != "win32":
        return
    try:
        # ES_CONTINUOUS (0x80000000) | ES_SYSTEM_REQUIRED (0x00000001)
        flags = 0x80000001 if enable else 0x80000000
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:
        pass


def _try_resume_existing(sid: int, lang: str, out_dir: Path) -> bool:
    """Finish an already-voiced/partially-rendered clip on disk instead of wiping it."""
    clip_name = f"pdf_{sid:02d}"
    target_name = f"{clip_name}_hi" if lang == "hi" else clip_name
    clip_dir = ENGINE_DIR / "bounce" / "clips" / target_name
    en_dir = ENGINE_DIR / "bounce" / "clips" / clip_name

    needed = [clip_dir / "plan.json", clip_dir / "timings.json", clip_dir / "story.py", clip_dir / "audio" / "vo.wav"]
    if not all(p.exists() for p in needed):
        return False

    print(f"[local-buffer] Resuming interrupted local clip '{target_name}' (preserving audio & cached segments)...", flush=True)
    if not (clip_dir / "out.mp4").exists():
        subprocess.run(
            [sys.executable, "-u", str(ENGINE_DIR / "make_video.py"), "final", target_name, "--fps", "30", "--jobs", "1"],
            cwd=str(ENGINE_DIR),
            check=True,
        )

    sys.path.insert(0, str(ENGINE_DIR))
    sys.path.insert(0, str(ENGINE_DIR / "bounce" / "tools"))
    import qa_audit  # type: ignore
    import pdf_director  # type: ignore

    qa_res = qa_audit.audit_clip(str(clip_dir), lang=lang, min_sec=90.0, expect_res="1080x1920", expect_fps=30)
    raw_row = next((s for s in json.loads((ENGINE_DIR / "pdf_scripts_40.json").read_text(encoding="utf8")).get("scripts", []) if int(s["id"]) == sid), {})
    title = raw_row.get("title", f"Town Rule #{sid}")
    meta = {
        "language": lang,
        "title": raw_row.get("hi_title", title) if lang == "hi" else title,
        "description": raw_row.get("description", title),
        "tags": raw_row.get("tags", ["shorts", "roblox", "storytime", "hypevault"]),
        "video_path": str(clip_dir / "out.mp4"),
        "qa_report_path": str(clip_dir / "qa_report.json"),
        "overall_score": qa_res.get("overall_score", 0.0),
        "approved_automated": qa_res.get("approved_automated", False),
        "human_review_required": True,
        "public_posting_enabled": False,
        "generated_at": datetime.now().isoformat(),
    }
    meta_name = "hindi_metadata.json" if lang == "hi" else "english_metadata.json"
    mp4_name = "hindi.mp4" if lang == "hi" else "english.mp4"
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(clip_dir / "out.mp4", out_dir / mp4_name)
    (out_dir / meta_name).write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf8")
    (out_dir / f"script_id_{lang}.txt").write_text(str(sid), encoding="utf8")
    (out_dir / "script_id.txt").write_text(str(sid), encoding="utf8")

    upload_slot(sid, lang, out_dir / mp4_name, out_dir / meta_name)
    for d in (en_dir, clip_dir):
        shutil.rmtree(d, ignore_errors=True)
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="Pre-render up to N videos locally into Google Drive cloud queue")
    ap.add_argument("--count", type=int, default=16, help="Target ahead buffer count (default 16 = 4 days)")
    args = ap.parse_args()

    _set_keep_awake(True)
    try:
        state = _load_state()
        ready = list_ready_slots()
        missing = compute_missing_buffer_targets(
            int(state.get("next_hi_id", 1)),
            int(state.get("next_en_id", 2)),
            get_max_script_id(),
            ready,
            buffer_size=args.count,
        )
        print(f"[local-buffer] Already ready on Google Drive: {len(ready)} | To render now: {len(missing)}", flush=True)
        out_dir = Path("release_bundle")
        for idx, (sid, lang) in enumerate(missing, 1):
            print(f"\n=== [{idx}/{len(missing)}] Rendering PDF #{sid} ({lang.upper()}) -> Google Drive ===", flush=True)
            ok_slot = False
            last_err = ""
            for attempt in (1, 2):
                try:
                    if not _try_resume_existing(sid, lang, out_dir):
                        cmd_prepare(lang, out_dir, script_id=sid)
                    ok_slot = True
                    break
                except Exception as exc:
                    last_err = str(exc)
                    print(f"[local-buffer] Attempt {attempt}/2 failed for PDF #{sid} ({lang.upper()}): {last_err}", flush=True)
            if not ok_slot:
                try:
                    send_telegram(f"⚠️ Skipped PDF #{sid} ({lang.upper()}) in buffer run after 2 attempts: {last_err[:300]}")
                except Exception:
                    pass
                continue
            buf_now = len(list_ready_slots())
            st_now = _load_state()
            st_now["buffer_count"] = buf_now
            st_now["buffer_updated_ist"] = datetime.now(IST).isoformat()
            _save_state(st_now)
            try:
                send_telegram(
                    f"📦 HypeVault Buffer Update ({buf_now}/{args.count} ready)\n"
                    f"✅ Pre-rendered PDF #{sid} ({lang.upper()}) -> Google Drive (~{buf_now / 4:.1f} days ahead)"
                )
            except Exception:
                pass
        print("[local-buffer] Done! All requested buffer videos uploaded to Google Drive.", flush=True)
        return 0
    finally:
        _set_keep_awake(False)


if __name__ == "__main__":
    raise SystemExit(main())
