"""End-to-end autonomous pipeline: trend -> script -> video -> viral review -> YouTube upload."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import shutil
import sys

from config import IST, OUTPUT_DIR, append_history, enqueue_ready_short, ensure_dirs, sanitize_error
from instagram_uploader import crosspost_reel
from media_producer import produce_short_video
from ricks_producer import produce_ricks_short
from ricks_scripter import generate_ricks_story
from telegram_notifier import send_telegram
from trend_scripter import generate_short_plan
from viral_reviewer import review_short_video
from world3d_producer import produce_world3d_short
from world3d_scripter import generate_world3d_story
from youtube_uploader import upload_short


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one autonomous HypeVault YouTube Short cycle.")
    parser.add_argument(
        "--privacy",
        choices=["public", "unlisted", "private"],
        default="public",
        help="YouTube privacy status (default: public).",
    )
    parser.add_argument(
        "--publish-at",
        default=None,
        help="Schedule future auto-publish on YouTube servers (ISO-8601, e.g. 2026-12-15T09:00:00+05:30).",
    )
    parser.add_argument(
        "--resolution",
        choices=["720p", "1080p"],
        default="720p",
        help="Video resolution (default: 720p for fast Shorts rendering).",
    )
    parser.add_argument(
        "--style",
        choices=["town", "world3d", "ricks", "news"],
        default="town",
        help="Video format style: 'town' (Blender 3D Roblox-style Town Story Engine), 'world3d', 'ricks', or 'news'.",
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=85,
        help="Minimum virality score (0-100) required before auto-publishing (default: 85).",
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=3,
        help="Maximum generation/review attempts per scheduled run (default: 3).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate and review the Short locally without uploading to YouTube.",
    )
    parser.add_argument(
        "--prepare-only",
        action="store_true",
        help="Generate, review, and save the finished Short into ready_queue.json for instant upload later.",
    )
    parser.add_argument(
        "--instagram-only",
        action="store_true",
        help="Post the generated Short only to Instagram Reels (@hypevaultclips.360) without consuming YouTube quota.",
    )
    parser.add_argument(
        "--topic",
        default=None,
        help="Optional explicit topic override passed to generate_ricks_story().",
    )
    parser.add_argument(
        "--lang",
        choices=["en", "hi"],
        default="en",
        help="Narration language: 'en' (English) or 'hi' (Hindi) (default: en).",
    )
    parser.add_argument(
        "--script-only",
        action="store_true",
        help="Only research trends and print the generated Short script JSON (fast test).",
    )
    args = parser.parse_args()

    ensure_dirs()
    stamp = datetime.now(IST).strftime("%Y%m%d_%H%M%S")

    revision_feedback: str | None = None
    best_candidate: dict | None = None

    try:
        if args.style == "town":
            import subprocess as _sp
            from pathlib import Path as _Path
            from ricks_scripter import VIRAL_STORY_HASHTAGS

            town_root = _Path(r"C:\Users\PRACHIT SHAH\.gemini\antigravity\scratch\town-story-engine\town-story-engine-main")
            town_script = town_root / "auto_town.py"
            if not town_script.exists():
                raise RuntimeError(f"Town Story Engine not found at {town_script}")

            q_mode = "final" if args.resolution == "1080p" else "preview"
            cmd = [
                sys.executable,
                "-u",
                str(town_script),
                "--lang",
                args.lang,
                "--quality",
                q_mode,
                "--fps",
                "30",
            ]
            if args.topic:
                cmd += ["--idea", args.topic]
            proc = _sp.run(cmd, cwd=str(town_root), capture_output=True, text=True)
            if proc.stdout:
                print(proc.stdout)
            if proc.returncode != 0:
                raise RuntimeError(f"Town Story Engine failed: {(proc.stderr or '')[-400:]}")
            m = None
            for line in (proc.stdout or "").splitlines():
                if line.startswith("TOWN_OUTPUT:"):
                    m = json.loads(line.split("TOWN_OUTPUT:", 1)[1].strip())
            if not m:
                raise RuntimeError("Town Story Engine did not emit TOWN_OUTPUT JSON.")
            out_key = "hi" if args.lang == "hi" else "en"
            chosen_video = _Path(m[out_key])
            qa_path = chosen_video.parent / "qa_report.json"
            if qa_path.exists():
                qa_data = json.loads(qa_path.read_text(encoding="utf-8"))
                if not qa_data.get("approved_automated"):
                    raise RuntimeError(f"Automated QA failed: {qa_data.get('failed_checks')}")
                virality_score = int(round(float(qa_data.get("overall_score", 0.0)) * 10))
            else:
                virality_score = int(round(float(m.get(f"{out_key}_score", 8.5)) * 10))
            final_title = m.get("hi_title" if args.lang == "hi" else "title", "In This Town...")
            tags_block = " ".join(VIRAL_STORY_HASHTAGS[:40])
            final_desc = f"Would you survive 24 hours in this town? YES or NO?\n\nFollow @hypevaultclips.360!\n\n{tags_block}"
            final_tags = [t.lstrip("#") for t in VIRAL_STORY_HASHTAGS[:30]]
            chosen_plan = type("TownPlan", (), {"topic_slug": chosen_video.parent.name, "title": final_title})()
        elif args.style == "world3d":
            w, h = (1080, 1920) if args.resolution == "1080p" else (720, 1280)
            chosen_plan = None
            chosen_video = None
            virality_score = 0
            best_critique = ""
            for attempt in range(1, args.max_attempts + 1):
                print(f"[World3D {attempt}/{args.max_attempts}] Writing surreal 3D world script ({args.lang})...")
                plan = generate_world3d_story(custom_topic=args.topic, revision_feedback=revision_feedback, lang=args.lang)
                print(f"Topic: {plan.title} (hook={plan.hook_score}, title={plan.title_score}, words={len(plan.narration.split())})")
                if args.script_only:
                    print(json.dumps(plan.model_dump(), indent=2))
                    return 0
                cand_video = produce_world3d_short(plan, width=w, height=h, fps=30, tag=f"try{attempt}")
                print(f"[World3D {attempt}] Auditing full MP4 for {args.min_score}+ virality...")
                review = review_short_video(cand_video, plan, min_score=args.min_score)
                print(f"[World3D {attempt}] Virality Score: {review.virality_score}/100 | Approved: {review.approved} | {review.critique}")
                if review.virality_score >= args.min_score and review.approved:
                    chosen_plan = plan
                    chosen_video = cand_video
                    virality_score = review.virality_score
                    final_title = review.improved_title or plan.title
                    final_desc = plan.description
                    final_tags = plan.tags
                    break
                best_critique = review.critique
                revision_feedback = (
                    f"Score was {review.virality_score}/100 (<{args.min_score}). Fix: {review.critique} | {review.revision_notes}"
                )
                if cand_video.parent.exists() and cand_video.parent.parent == OUTPUT_DIR:
                    shutil.rmtree(cand_video.parent, ignore_errors=True)
            if chosen_plan is None or chosen_video is None or virality_score < args.min_score:
                append_history(
                    {
                        "status": f"rejected_below_{args.min_score}",
                        "source_topic": getattr(plan, "source_topic", ""),
                        "title": getattr(plan, "title", ""),
                        "virality_score": virality_score,
                        "critique": best_critique,
                    }
                )
                print(f"Aborted upload: virality score below required {args.min_score}/100 floor.", file=sys.stderr)
                return 1
        elif args.style == "ricks":
            w, h = (1080, 1920) if args.resolution == "1080p" else (720, 1280)
            chosen_plan = None
            chosen_video = None
            virality_score = 0
            best_critique = ""
            for attempt in range(1, args.max_attempts + 1):
                print(f"[Ricks Clips {attempt}/{args.max_attempts}] Writing 60s story script ({args.lang})...")
                plan = generate_ricks_story(custom_topic=args.topic, revision_feedback=revision_feedback, lang=args.lang)
                print(f"Topic: {plan.title} (hook={plan.hook_score}, title={plan.title_score}, words={len(plan.narration.split())})")
                if args.script_only:
                    print(json.dumps(plan.model_dump(), indent=2))
                    return 0
                cand_video = produce_ricks_short(plan, width=w, height=h, fps=30, tag=f"try{attempt}")
                print(f"[Ricks Clips {attempt}] Auditing full MP4 for {args.min_score}+ virality & non-looping story flow...")
                review = review_short_video(cand_video, plan, min_score=args.min_score)
                print(f"[Ricks Clips {attempt}] Virality Score: {review.virality_score}/100 | Approved: {review.approved} | {review.critique}")
                if review.virality_score >= args.min_score and review.approved:
                    chosen_plan = plan
                    chosen_video = cand_video
                    virality_score = review.virality_score
                    final_title = review.improved_title or plan.title
                    final_desc = plan.description
                    final_tags = plan.tags
                    break
                best_critique = review.critique
                revision_feedback = (
                    f"Score was {review.virality_score}/100 (<{args.min_score}). Fix: {review.critique} | {review.revision_notes}"
                )
                if cand_video.parent.exists() and cand_video.parent.parent == OUTPUT_DIR:
                    shutil.rmtree(cand_video.parent, ignore_errors=True)
            if chosen_plan is None or chosen_video is None or virality_score < args.min_score:
                append_history(
                    {
                        "status": f"rejected_below_{args.min_score}",
                        "source_topic": getattr(plan, "source_topic", ""),
                        "title": getattr(plan, "title", ""),
                        "virality_score": virality_score,
                        "critique": best_critique,
                    }
                )
                print(f"Aborted upload: virality score below required {args.min_score}/100 floor.", file=sys.stderr)
                return 1
        else:
            for attempt in range(1, args.max_attempts + 1):
                print(f"[Attempt {attempt}/{args.max_attempts}] Researching trends & writing script...")
                plan = generate_short_plan(revision_feedback=revision_feedback)
                print(
                    f"Topic: {plan.title} (title_score={plan.title_score}, "
                    f"hook_score={plan.hook_score} [{plan.hook_formula}]) | Trend: {plan.trend_source}"
                )

                if args.script_only:
                    print(json.dumps(plan.model_dump(), indent=2))
                    return 0

                work_dir = OUTPUT_DIR / f"{stamp}_{plan.topic_slug}_try{attempt}"
                work_dir.mkdir(parents=True, exist_ok=True)
                (work_dir / "plan.json").write_text(
                    json.dumps(plan.model_dump(), indent=2),
                    encoding="utf-8",
                )

                print(f"[Attempt {attempt}] Generating voiceover + 9:16 video clips ({args.resolution})...")
                final_mp4 = produce_short_video(plan, work_dir, resolution=args.resolution)
                print(f"[Attempt {attempt}] Assembled: {final_mp4}")

                print(f"[Attempt {attempt}] Running multimodal viral review...")
                review = review_short_video(final_mp4, plan, min_score=args.min_score)
                (work_dir / "review.json").write_text(
                    json.dumps(review.model_dump(), indent=2),
                    encoding="utf-8",
                )
                print(
                    f"[Attempt {attempt}] Virality Score: {review.virality_score}/100 | "
                    f"Approved: {review.approved} | Critique: {review.critique}"
                )

                candidate = {
                    "plan": plan,
                    "review": review,
                    "video_path": final_mp4,
                }
                if best_candidate is None or review.virality_score > best_candidate["review"].virality_score:
                    best_candidate = candidate

                if review.approved:
                    break

                revision_feedback = (
                    f"Previous score: {review.virality_score}/100. Critique: {review.critique}. "
                    f"Required fixes: {review.revision_notes}"
                )

            assert best_candidate is not None
            chosen_plan = best_candidate["plan"]
            chosen_review = best_candidate["review"]
            chosen_video = best_candidate["video_path"]
            virality_score = chosen_review.virality_score

            if not chosen_review.approved and chosen_review.virality_score < 60:
                append_history(
                    {
                        "status": "rejected_low_virality",
                        "topic_slug": chosen_plan.topic_slug,
                        "title": chosen_review.improved_title,
                        "virality_score": chosen_review.virality_score,
                        "video_path": str(chosen_video),
                    }
                )
                print(
                    f"Aborted upload: best virality score ({chosen_review.virality_score}/100) "
                    "was below safety floor (60).",
                    file=sys.stderr,
                )
                return 1

            final_title = chosen_review.improved_title or chosen_plan.title
            final_desc = chosen_review.improved_description or chosen_plan.description
            final_tags = chosen_review.improved_tags or chosen_plan.tags

        if args.prepare_only:
            thumb_file = chosen_video.parent / "thumbnail.jpg"
            enqueue_ready_short(
                {
                    "topic_slug": chosen_plan.topic_slug,
                    "title": final_title,
                    "description": final_desc,
                    "tags": final_tags,
                    "virality_score": virality_score,
                    "video_path": str(chosen_video),
                    "thumbnail_path": str(thumb_file) if thumb_file.exists() else "",
                }
            )
            append_history(
                {
                    "status": "prepared",
                    "topic_slug": chosen_plan.topic_slug,
                    "title": final_title,
                    "virality_score": virality_score,
                    "video_path": str(chosen_video),
                }
            )
            print(f"[PREPARED] Queued for instant upload: {final_title} ({chosen_video})")
            return 0

        if args.dry_run:
            append_history(
                {
                    "status": "dry_run",
                    "topic_slug": chosen_plan.topic_slug,
                    "title": final_title,
                    "virality_score": virality_score,
                    "video_path": str(chosen_video),
                }
            )
            print(f"[DRY RUN] Ready to publish: {final_title} ({chosen_video})")
            return 0

        if args.instagram_only:
            print(f"Posting directly to Instagram Reels (@hypevaultclips.360): {final_title}")
            ig_res = crosspost_reel(chosen_video, final_title, final_desc)
            if chosen_video.parent.exists() and chosen_video.parent.parent == OUTPUT_DIR:
                shutil.rmtree(chosen_video.parent, ignore_errors=True)
                print(f"Cleaned temporary local folder: {chosen_video.parent.name}")
            if not ig_res.get("ok"):
                raise RuntimeError(f"Instagram Reels post failed: {ig_res.get('error')}")
            append_history(
                {
                    "status": "instagram_only",
                    "topic_slug": chosen_plan.topic_slug,
                    "source_topic": getattr(chosen_plan, "source_topic", ""),
                    "title": final_title,
                    "virality_score": virality_score,
                    "video_path": "(deleted_after_upload)",
                    "instagram_posted": True,
                }
            )
            print(f"INSTAGRAM REEL POSTED (@hypevaultclips.360 via {ig_res.get('via')}): {final_title}")
            send_telegram(
                f"HypeVault Instagram Reel posted!\n"
                f"Title: {final_title}\n"
                f"Account: @hypevaultclips.360"
            )
            return 0

        mode_label = f"scheduled for {args.publish_at}" if args.publish_at else args.privacy
        thumb_file = chosen_video.parent / "thumbnail.jpg"
        print(f"Uploading to YouTube ({mode_label}): {final_title}")
        upload_res = upload_short(
            video_path=chosen_video,
            title=final_title,
            description=final_desc,
            tags=final_tags,
            privacy_status=args.privacy,
            publish_at=args.publish_at,
            thumbnail_path=thumb_file if thumb_file.exists() else None,
            allow_interactive=False,
        )
        if upload_res.get("thumbnail_note"):
            print(f"Thumbnail note: {upload_res['thumbnail_note']}")

        ig_res = crosspost_reel(chosen_video, final_title, final_desc)
        if ig_res.get("ok"):
            print("Instagram Reel posted to @hypevaultclips.360!")
        else:
            print(f"Instagram cross-post skipped/pending: {ig_res.get('error')}")

        # Delete temporary local video folder immediately once uploaded/scheduled
        if chosen_video.parent.exists() and chosen_video.parent.parent == OUTPUT_DIR:
            shutil.rmtree(chosen_video.parent, ignore_errors=True)
            print(f"Cleaned temporary local folder: {chosen_video.parent.name}")

        append_history(
            {
                "status": "scheduled" if args.publish_at else "published",
                "topic_slug": chosen_plan.topic_slug,
                "source_topic": getattr(chosen_plan, "source_topic", ""),
                "title": final_title,
                "virality_score": virality_score,
                "video_path": "(deleted_after_upload)",
                "youtube_video_id": upload_res["video_id"],
                "youtube_url": upload_res["url"],
                "instagram_posted": bool(ig_res.get("ok")),
                "privacy_status": upload_res["privacy_status"],
                "publish_at": upload_res["publish_at"],
                "thumbnail_set": upload_res.get("thumbnail_set", "False"),
            }
        )
        ig_line = "Instagram Reel (@hypevaultclips.360): Posted!" if ig_res.get("ok") else f"Instagram: {ig_res.get('error', 'pending auth')[:90]}"
        print(f"UPLOADED ({mode_label}): {upload_res['url']} | {ig_line} (score {virality_score}/100)")
        send_telegram(
            f"HypeVault Short {mode_label}!\n"
            f"Title: {final_title}\n"
            f"Virality Score: {virality_score}/100\n"
            f"YouTube: {upload_res['url']}\n"
            f"{ig_line}"
        )
        return 0

    except Exception as exc:
        err = sanitize_error(exc)
        append_history({"status": "error", "error": err})
        send_telegram(f"HypeVault automation error: {err[:300]}")
        print(f"Pipeline error: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
