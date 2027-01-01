"""Pulls HypeVault channel video stats (youtube.readonly) to guide future Shorts topics & hooks."""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time

from config import LOGS_DIR, YT_SKILL_DIR, ensure_dirs
from youtube_uploader import get_youtube_service

NICHE_CACHE_PATH = LOGS_DIR / "niche_viral_cache.json"

sys.path.insert(0, str(YT_SKILL_DIR / "yt-viral"))
import swipe  # noqa: E402


def get_channel_insights(max_videos: int = 25) -> str:
    """Return a concise summary of top-performing HypeVault videos using existing OAuth."""
    try:
        youtube = get_youtube_service(allow_interactive=False)
        ch_resp = youtube.channels().list(part="contentDetails,statistics", mine=True).execute()
        items = ch_resp.get("items", [])
        if not items:
            return ""

        uploads_id = (
            items[0]
            .get("contentDetails", {})
            .get("relatedPlaylists", {})
            .get("uploads")
        )
        if not uploads_id:
            return ""

        pl_resp = (
            youtube.playlistItems()
            .list(part="contentDetails", playlistId=uploads_id, maxResults=max_videos)
            .execute()
        )
        vid_ids = [
            it["contentDetails"]["videoId"]
            for it in pl_resp.get("items", [])
            if it.get("contentDetails", {}).get("videoId")
        ]
        if not vid_ids:
            return ""

        vids_resp = (
            youtube.videos()
            .list(part="snippet,statistics", id=",".join(vid_ids[:25]))
            .execute()
        )
        rows = []
        for v in vids_resp.get("items", []):
            stats = v.get("statistics", {})
            title = (v.get("snippet", {}).get("title") or "").strip()
            views = int(stats.get("viewCount", 0) or 0)
            likes = int(stats.get("likeCount", 0) or 0)
            comments = int(stats.get("commentCount", 0) or 0)
            rows.append(
                {
                    "title": title,
                    "views": views,
                    "likes": likes,
                    "comments": comments,
                    "formula": swipe.classify(title),
                }
            )

        if not rows:
            return ""

        views_list = [r["views"] for r in rows]
        median_views = statistics.median(views_list) if views_list else 0
        rows.sort(key=lambda r: (-r["views"], -r["likes"]))
        top = [r for r in rows[:5] if r["views"] > 0]
        if not top:
            return f"Channel currently has {len(rows)} uploaded videos; focus on punchy viral hooks and comment-provoking endings."

        lines = [
            f"Channel performance ({len(rows)} videos analyzed, median={int(median_views)} views):"
        ]
        for r in top:
            mult = (r["views"] / median_views) if median_views > 0 else 1.0
            lines.append(
                f"- {r['views']} views ({mult:.1f}x median, {r['likes']} likes, {r['comments']} comments) "
                f"[{r['formula']}]: {r['title']}"
            )
        lines.append("Lean toward topics, pacing, and hook styles similar to the top performers above.")
        return "\n".join(lines)
    except Exception:
        return ""


def get_viral_niche_patterns(max_age_sec: int = 21_600) -> str:
    """Use yt-dlp + swipe.py to sample current high-performing viral Shorts titles in our niche."""
    ensure_dirs()
    if NICHE_CACHE_PATH.exists():
        try:
            cached = json.loads(NICHE_CACHE_PATH.read_text(encoding="utf-8"))
            if time.time() - float(cached.get("ts", 0)) < max_age_sec and cached.get("summary"):
                return cached["summary"]
        except Exception:
            pass

    entries = []
    for query in ("ytsearch8:ricksclips3000 shorts", "ytsearch8:crazy true history engineering facts shorts"):
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "yt_dlp", "--flat-playlist", "-J", query],
                capture_output=True,
                text=True,
                timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0 and proc.stdout:
                data = json.loads(proc.stdout)
                entries.extend(data.get("entries", []))
        except Exception:
            pass

    if not entries:
        return ""

    entries.sort(key=lambda e: int(e.get("view_count") or 0), reverse=True)
    lines = ["Top-performing YouTube Shorts titles & opening hooks in niche right now (via yt-dlp + transcript API):"]
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        tr_api = YouTubeTranscriptApi()
    except Exception:
        tr_api = None

    hook_samples = 0
    for e in entries[:6]:
        title = (e.get("title") or "").strip()
        views = int(e.get("view_count") or 0)
        vid_id = (e.get("id") or "").strip()
        formula = swipe.classify(title)
        if title:
            hook_note = ""
            if tr_api and vid_id and hook_samples < 3:
                try:
                    snippets = tr_api.fetch(vid_id)
                    opening = " ".join(s.text for s in snippets[:4]).strip()
                    if opening:
                        hook_note = f' | Opening spoken hook: "{opening[:110]}"'
                        hook_samples += 1
                except Exception:
                    pass
            lines.append(f"- {views:,} views [{formula}]: {title}{hook_note}")

    summary = "\n".join(lines)
    NICHE_CACHE_PATH.write_text(
        json.dumps({"ts": time.time(), "summary": summary}, indent=2),
        encoding="utf-8",
    )
    return summary


if __name__ == "__main__":
    print(get_channel_insights() or "No channel insights yet.")
