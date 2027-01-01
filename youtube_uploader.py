"""Direct YouTube Data API v3 uploader with persistent OAuth refresh token."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import CLIENT_SECRETS_PATH, TOKEN_PATH, ensure_dirs

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def get_youtube_service(allow_interactive: bool = True) -> Any:
    """Authenticate and return an authorized YouTube Data API v3 service client."""
    ensure_dirs()
    creds: Credentials | None = None

    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
        except Exception:
            if not allow_interactive:
                raise
            creds = None

    if not creds or not creds.valid:
        if not CLIENT_SECRETS_PATH.exists():
            raise FileNotFoundError(
                f"Missing OAuth client secrets file at: {CLIENT_SECRETS_PATH}\n"
                "Download Desktop App OAuth credentials from Google Cloud Console and save them there."
            )
        if not allow_interactive:
            raise RuntimeError(
                "YouTube OAuth token is missing or invalid and interactive browser auth is disabled. "
                "Run `python youtube_uploader.py --auth-only` once to authorize."
            )
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS_PATH), SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent")
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

    return build("youtube", "v3", credentials=creds)


def verify_channel(allow_interactive: bool = True) -> dict[str, str]:
    """Return the authenticated channel's id and title."""
    youtube = get_youtube_service(allow_interactive=allow_interactive)
    resp = youtube.channels().list(part="snippet", mine=True).execute()
    items = resp.get("items", [])
    if not items:
        raise RuntimeError("Authenticated Google account has no YouTube channel.")
    ch = items[0]
    return {
        "id": ch["id"],
        "title": ch["snippet"]["title"],
    }


def _pack_youtube_tags(tags: list[str], max_chars: int = 470) -> list[str]:
    """Deduplicate and pack metadata tags safely inside YouTube's 500-char limit."""
    packed: list[str] = []
    seen: set[str] = set()
    used_chars = 0
    for raw in tags:
        clean = raw.lstrip("#").replace(",", " ").strip()
        if not clean or clean.lower() in seen:
            continue
        cost = len(clean) + (2 if " " in clean else 0) + (1 if packed else 0)
        if used_chars + cost > max_chars:
            continue
        seen.add(clean.lower())
        packed.append(clean)
        used_chars += cost
    return packed


def set_video_thumbnail(youtube: Any, video_id: str, thumbnail_path: Path) -> tuple[bool, str]:
    """Attach a custom JPEG/PNG thumbnail to a video (requires phone-verified YouTube channel)."""
    if not thumbnail_path.exists():
        return False, "Thumbnail file missing"
    try:
        media = MediaFileUpload(str(thumbnail_path), mimetype="image/jpeg", resumable=False)
        youtube.thumbnails().set(videoId=video_id, media_body=media).execute()
        return True, ""
    except Exception as exc:
        return False, str(exc)[:220]


def upload_short(
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    privacy_status: str = "public",
    publish_at: str | None = None,
    thumbnail_path: Path | None = None,
    category_id: str = "24",
    allow_interactive: bool = False,
) -> dict[str, str]:
    """Upload a vertical Short MP4 to YouTube and return video id + watch URL."""
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    if "#shorts" not in description.lower():
        description = f"{description.strip()}\n\n#Shorts"

    youtube = get_youtube_service(allow_interactive=allow_interactive)
    status_obj: dict[str, Any] = {
        "privacyStatus": "private" if publish_at else privacy_status,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at:
        status_obj["publishAt"] = publish_at

    body = {
        "snippet": {
            "title": title[:100].strip(),
            "description": description[:4900].strip(),
            "tags": _pack_youtube_tags(tags),
            "categoryId": category_id,
        },
        "status": status_obj,
    }

    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        chunksize=4 * 1024 * 1024,
        resumable=True,
    )
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        _, response = request.next_chunk()

    video_id = response["id"]
    thumb_ok = False
    thumb_note = ""
    if thumbnail_path and thumbnail_path.exists():
        thumb_ok, thumb_note = set_video_thumbnail(youtube, video_id, thumbnail_path)
    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/shorts/{video_id}",
        "privacy_status": status_obj["privacyStatus"],
        "publish_at": publish_at or "",
        "thumbnail_set": str(thumb_ok),
        "thumbnail_note": thumb_note,
    }


def check_video_statuses(video_ids: list[str]) -> dict[str, Any]:
    """Strictly read-only lookup of live YouTube video upload/processing/publish status."""
    import time

    clean_ids = [str(v).strip() for v in video_ids if str(v).strip()]
    if not clean_ids:
        return {"ok": True, "statuses": {}, "oauth_error": False}
    for attempt in range(3):
        try:
            youtube = get_youtube_service(allow_interactive=False)
            statuses: dict[str, dict[str, str]] = {}
            for i in range(0, len(clean_ids), 50):
                batch = clean_ids[i:i + 50]
                resp = youtube.videos().list(part="status,processingDetails", id=",".join(batch)).execute()
                found = {it["id"]: it for it in resp.get("items", [])}
                for vid in batch:
                    item = found.get(vid)
                    if not item:
                        statuses[vid] = {"state": "missing_on_yt", "privacy": "unknown"}
                        continue
                    st = item.get("status", {})
                    pr = item.get("processingDetails", {})
                    up_st = str(st.get("uploadStatus", ""))
                    priv = str(st.get("privacyStatus", ""))
                    proc_st = str(pr.get("processingStatus", ""))
                    pub_at = str(st.get("publishAt", ""))
                    if up_st in ("failed", "rejected", "deleted") or proc_st == "failed":
                        label = f"failed ({up_st or proc_st})"
                    elif up_st == "uploaded" or proc_st == "processing":
                        label = "processing"
                    elif priv == "private" and pub_at:
                        label = "scheduled"
                    elif priv == "public" and up_st == "processed":
                        label = "published"
                    else:
                        label = f"{priv}/{up_st or 'unknown'}"
                    statuses[vid] = {"state": label, "privacy": priv, "publish_at": pub_at}
            return {"ok": True, "statuses": statuses, "oauth_error": False}
        except Exception as exc:
            msg = str(exc)
            is_oauth = any(k in msg.lower() for k in ("invalid_grant", "refresherror", "expired", "revoked", "missing or invalid"))
            if not is_oauth and attempt < 2 and ("429" in msg or "503" in msg or "quota" not in msg.lower()):
                time.sleep(2 ** (attempt + 1))
                continue
            return {"ok": False, "statuses": {}, "oauth_error": is_oauth, "error": msg[:260]}
    return {"ok": False, "statuses": {}, "oauth_error": False, "error": "YouTube status retry limit reached"}


def main() -> None:
    parser = argparse.ArgumentParser(description="YouTube OAuth & Short uploader.")
    parser.add_argument("--auth-only", action="store_true", help="Run interactive OAuth login and verify channel.")
    args = parser.parse_args()

    if args.auth_only:
        info = verify_channel(allow_interactive=True)
        print(f"Authorized YouTube channel: {info['title']} ({info['id']})")
        print(f"Refresh token saved to: {TOKEN_PATH}")


if __name__ == "__main__":
    main()
