"""Enrich existing and scheduled HypeVault videos with 12-14 hashtags + 20-30 YouTube tags."""

from __future__ import annotations

import argparse
import json
import re
from typing import List

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from pydantic import BaseModel, Field

from config import (
    CLIENT_SECRETS_PATH,
    CREDS_DIR,
    create_structured_interaction,
    ensure_dirs,
)
from youtube_uploader import _pack_youtube_tags, get_youtube_service

MANAGE_SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
MANAGE_TOKEN_PATH = CREDS_DIR / "token_manage.json"


class EnrichedMetadata(BaseModel):
    hashtags: List[str] = Field(min_length=8, max_length=14)
    tags: List[str] = Field(min_length=18, max_length=30)


def get_manage_youtube_service(allow_interactive: bool = True):
    """Authenticate with youtube.force-ssl (separate token so upload token stays untouched)."""
    ensure_dirs()
    creds: Credentials | None = None
    if MANAGE_TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(MANAGE_TOKEN_PATH), MANAGE_SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        MANAGE_TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
    elif not creds or not creds.valid:
        if not allow_interactive:
            raise RuntimeError(
                "Edit permission token not initialized. Run `python update_existing_videos.py` interactively once."
            )
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS_PATH), MANAGE_SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent")
        MANAGE_TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

    return build("youtube", "v3", credentials=creds)


def build_enriched_fields(title: str, desc: str, current_tags: list[str]) -> tuple[str, list[str]]:
    """Generate focused hashtags (<=14 total) and up to 30 metadata tags for one video."""
    prompt = f"""Generate YouTube Shorts discovery metadata for this existing HypeVault (@hypevaultclips.360) video:
Title: {title}
Description: {desc}
Existing tags: {current_tags}

Return:
- `hashtags`: 10-14 highly relevant hashtags starting with # (always include #Shorts, #YouTubeShorts, #HypeVault, #ViralShorts, plus topic-specific hashtags).
- `tags`: 20-30 relevant search keywords/phrases (no #) covering the topic, niche, and Shorts discovery.
"""
    raw = create_structured_interaction(prompt, EnrichedMetadata.model_json_schema(), timeout_ms=45_000)
    enriched = EnrichedMetadata.model_validate_json(raw)

    existing_hash = {h.lower() for h in re.findall(r"#\w+", desc)}
    to_append: list[str] = []
    for raw_tag in [*enriched.hashtags, "#Shorts", "#YouTubeShorts", "#HypeVault", "#ViralShorts"]:
        clean = "#" + re.sub(r"[^A-Za-z0-9_]", "", raw_tag.lstrip("#"))
        if len(clean) > 1 and clean.lower() not in existing_hash and len(existing_hash) + len(to_append) < 14:
            existing_hash.add(clean.lower())
            to_append.append(clean)

    new_desc = f"{desc.rstrip()}\n\n{' '.join(to_append)}" if to_append else desc
    merged_tags = _pack_youtube_tags([*current_tags, *enriched.tags])
    return new_desc[:4900], merged_tags


def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill hashtags and tags on existing & scheduled Shorts.")
    parser.add_argument("--dry-run", action="store_true", help="Preview updates without writing to YouTube.")
    parser.add_argument("--limit", type=int, default=14, help="Max videos to update in this run.")
    args = parser.parse_args()

    yt_read = get_youtube_service(allow_interactive=False)
    ch = yt_read.channels().list(part="contentDetails", mine=True).execute()
    upl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    pl = yt_read.playlistItems().list(part="contentDetails", playlistId=upl, maxResults=25).execute()
    ids = [x["contentDetails"]["videoId"] for x in pl["items"]]
    vids = yt_read.videos().list(part="snippet,status", id=",".join(ids)).execute()["items"]

    yt_write = None if args.dry_run else get_manage_youtube_service(allow_interactive=True)

    updated = 0
    for v in vids:
        if updated >= args.limit:
            break
        sn = v["snippet"]
        cur_tags = sn.get("tags", [])
        cur_hashes = re.findall(r"#\w+", sn.get("description", ""))
        if len(cur_tags) >= 16 and len(cur_hashes) >= 10:
            print(f"SKIP (already enriched): {v['id']} | {sn['title']}")
            continue

        new_desc, new_tags = build_enriched_fields(sn["title"], sn["description"], cur_tags)
        final_hashes = re.findall(r"#\w+", new_desc)
        print(
            f"{'[DRY RUN] ' if args.dry_run else ''}UPDATE {v['id']} "
            f"({v['status'].get('privacyStatus')}): {sn['title']} -> "
            f"{len(final_hashes)} hashtags, {len(new_tags)} tags"
        )
        if not args.dry_run and yt_write is not None:
            yt_write.videos().update(
                part="snippet",
                body={
                    "id": v["id"],
                    "snippet": {
                        "title": sn["title"],
                        "description": new_desc,
                        "tags": new_tags,
                        "categoryId": sn.get("categoryId", "24"),
                    },
                },
            ).execute()
        updated += 1

    print(f"Done. Processed {updated} video(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
