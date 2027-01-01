"""Cross-post HypeVault Reels to @hypevaultclips.360 via Zapier Webhook (Drive or Telegram temp bridge)."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import CLIENT_SECRETS_PATH, CREDS_DIR, ensure_dirs, get_ffmpeg_exe, sanitize_error
from telegram_notifier import get_telegram_creds

DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]
DRIVE_TOKEN_PATH = CREDS_DIR / "drive_token.json"
IG_WEBHOOK_PATH = CREDS_DIR / "instagram_webhook.json"
IG_DIRECT_PATH = CREDS_DIR / "instagram_direct.json"
DEFAULT_IG_WEBHOOK = os.environ.get("IG_WEBHOOK_URL", "").strip()
MAX_TG_BYTES = 18_500_000


def _get_webhook_url() -> str:
    if IG_WEBHOOK_PATH.exists():
        try:
            data = json.loads(IG_WEBHOOK_PATH.read_text(encoding="utf-8"))
            url = str(data.get("webhook_url", "")).strip()
            if url:
                return url
        except Exception:
            pass
    return DEFAULT_IG_WEBHOOK


def get_drive_service(allow_interactive: bool = False) -> Any:
    """Authenticate and return Google Drive v3 service using drive.file scope."""
    ensure_dirs()
    creds: Credentials | None = None
    if DRIVE_TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(DRIVE_TOKEN_PATH), DRIVE_SCOPES)

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            DRIVE_TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
        except Exception:
            if not allow_interactive:
                raise
            creds = None

    if not creds or not creds.valid:
        if not CLIENT_SECRETS_PATH.exists():
            raise FileNotFoundError(f"Missing {CLIENT_SECRETS_PATH}")
        if not allow_interactive:
            raise RuntimeError("Drive token missing.")
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS_PATH), DRIVE_SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent")
        DRIVE_TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

    return build("drive", "v3", credentials=creds)


def format_instagram_caption(title: str, description: str) -> str:
    """Format an engaging IG Reels caption with debate hook, clean CTA, and <=28 hashtags."""
    hashtags = re.findall(r"#[A-Za-z0-9_]+", description or "")
    body = re.sub(r"#\S+", "", description or "")
    body = re.sub(r"Follow on Instagram:[^\n]*", "", body, flags=re.I)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    seen: set[str] = set()
    kept_tags: list[str] = []
    for h in hashtags:
        low = h.lower()
        if low not in seen:
            seen.add(low)
            kept_tags.append(h)
        if len(kept_tags) >= 28:
            break
    if "#reels" not in seen:
        kept_tags = ["#Reels", "#InstagramReels"] + kept_tags[:26]

    cta = "Follow @hypevaultclips.360 for crazy true stories every day! Full archive on YouTube: HypeVault"
    caption = f"{title.strip()}\n\n{body}\n\n{cta}\n\n{' '.join(kept_tags)}".strip()
    return caption[:2180]


def _probe_duration_sec(ff: str, video_path: Path) -> float:
    """Read video duration in seconds via ffmpeg stderr (works without separate ffprobe)."""
    proc = subprocess.run([ff, "-i", str(video_path)], capture_output=True, text=True, check=False)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if not m:
        return 115.0
    h, mn, sec = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return max(5.0, h * 3600.0 + mn * 60.0 + sec)


MAX_IG_SECONDS = 88.5


def _atempo_chain(factor: float) -> str:
    """Build valid FFmpeg atempo filter chain (each stage in [0.5, 2.0])."""
    parts: list[str] = []
    rem = max(0.5, factor)
    while rem > 2.0:
        parts.append("atempo=2.0")
        rem /= 2.0
    parts.append(f"atempo={rem:.5f}")
    return ",".join(parts)


def _shrink_if_needed(video_path: Path) -> tuple[Path, bool]:
    """Ensure MP4 stays under Telegram's 20 MB limit AND <= 88.5s for Zapier/Meta Reels API."""
    ff = get_ffmpeg_exe()
    dur_sec = _probe_duration_sec(ff, video_path)
    too_big = video_path.stat().st_size > MAX_TG_BYTES
    too_long = dur_sec > MAX_IG_SECONDS
    if not too_big and not too_long:
        return video_path, False

    out_dur = 88.0 if too_long else dur_sec
    target_kbps = int((16_800_000 * 8) / max(out_dur, 10.0) / 1000)
    v_kbps = max(450, min(1800, target_kbps - 110))
    compact = video_path.with_suffix(".ig.mp4")

    vf_parts: list[str] = []
    if v_kbps < 1200:
        vf_parts.append("scale=720:1280")
    if too_long:
        pts_scale = 88.0 / max(dur_sec, 1.0)
        vf_parts.append(f"setpts={pts_scale:.6f}*PTS")

    af_args = ["-af", _atempo_chain(dur_sec / 88.0)] if too_long else []
    vf_args = ["-vf", ",".join(vf_parts)] if vf_parts else []
    cmd = [
        ff, "-y", "-i", str(video_path),
        *vf_args,
        *af_args,
        "-c:v", "libx264", "-preset", "fast", "-r", "30",
        "-b:v", f"{v_kbps}k", "-maxrate", f"{int(v_kbps * 1.15)}k", "-bufsize", f"{v_kbps * 2}k",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
        str(compact),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return compact, True


def _post_multipart_file(url: str, fields: dict[str, str], file_field: str, file_path: Path) -> dict:
    boundary = f"----HVForm{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for k, v in fields.items():
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
            ).encode("utf-8")
        )
    mime = mimetypes.guess_type(file_path.name)[0] or "video/mp4"
    chunks.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
    )
    chunks.append(file_path.read_bytes())
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _trigger_zapier_webhook(video_url: str, caption: str) -> int:
    payload = json.dumps({"video_url": video_url, "caption": caption}).encode("utf-8")
    req = urllib.request.Request(
        _get_webhook_url(),
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return int(resp.status)


def _ensure_ig_bridge_folder(drive: Any) -> str:
    q = "name='_ig_bridge' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    files = drive.files().list(q=q, fields="files(id)", pageSize=5).execute().get("files", [])
    if files:
        return files[0]["id"]
    return drive.files().create(
        body={"name": "_ig_bridge", "mimeType": "application/vnd.google-apps.folder"},
        fields="id",
    ).execute()["id"]


def _prune_old_ig_bridge(drive: Any, folder_id: str, max_age_minutes: int = 60) -> None:
    """Clean up temporary IG cross-post videos older than 60 min (after Zapier/Meta ingestion)."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    q = f"'{folder_id}' in parents and trashed=false"
    items = drive.files().list(q=q, fields="files(id, createdTime)", pageSize=50).execute().get("files", [])
    for f in items:
        try:
            ct = datetime.fromisoformat(str(f["createdTime"]).replace("Z", "+00:00"))
            if (now - ct).total_seconds() >= max_age_minutes * 60:
                drive.files().delete(fileId=f["id"]).execute()
        except Exception:
            pass


def _crosspost_via_drive(video_path: Path, caption: str, wait_sec: int) -> dict[str, Any]:
    drive = get_drive_service(allow_interactive=False)
    folder_id = _ensure_ig_bridge_folder(drive)
    _prune_old_ig_bridge(drive, folder_id, max_age_minutes=60)
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=4 * 1024 * 1024, resumable=True)
    created = (
        drive.files()
        .create(
            body={"name": f"tmp_hv_{int(time.time())}_{video_path.parent.name}.mp4", "parents": [folder_id]},
            media_body=media,
            fields="id",
        )
        .execute()
    )
    file_id = created["id"]
    drive.permissions().create(fileId=file_id, body={"type": "anyone", "role": "reader"}).execute()
    # Direct download URL without HTML interstitial; kept alive >= 60 min so Zapier+IG retries never 404
    video_url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
    status_code = _trigger_zapier_webhook(video_url, caption)
    time.sleep(min(15, max(5, wait_sec)))
    return {"ok": 200 <= status_code < 300, "via": "drive", "status_code": status_code}


def _crosspost_via_meta_direct(video_url: str, caption: str) -> dict[str, Any] | None:
    """Optional 100% free direct Meta Graph API Reels publisher (bypasses Zapier when configured)."""
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    ig_user_id = os.environ.get("IG_USER_ID", "").strip()
    if (not token or not ig_user_id) and IG_DIRECT_PATH.exists():
        try:
            dcfg = json.loads(IG_DIRECT_PATH.read_text(encoding="utf-8"))
            token = token or str(dcfg.get("access_token", "")).strip()
            ig_user_id = ig_user_id or str(dcfg.get("ig_user_id", "")).strip()
        except Exception:
            pass
    if not token or not ig_user_id:
        return None

    def _graph_post(path: str, params: dict[str, str]) -> dict[str, Any]:
        body = urllib.parse.urlencode(params).encode("utf-8")
        req = urllib.request.Request(f"https://graph.facebook.com/v21.0/{path}", data=body, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))

    c_res = _graph_post(
        f"{ig_user_id}/media",
        {"media_type": "REELS", "video_url": video_url, "caption": caption[:2200], "access_token": token},
    )
    creation_id = c_res.get("id")
    if not creation_id:
        return {"ok": False, "via": "meta_direct", "error": f"Container failed: {c_res}"}

    for _ in range(18):
        time.sleep(5)
        st_url = (
            f"https://graph.facebook.com/v21.0/{creation_id}?"
            + urllib.parse.urlencode({"fields": "status_code", "access_token": token})
        )
        st = json.loads(urllib.request.urlopen(st_url, timeout=20).read().decode("utf-8")).get("status_code")
        if st == "FINISHED":
            break
        if st in ("ERROR", "EXPIRED"):
            return {"ok": False, "via": "meta_direct", "error": f"Meta processing status={st}"}

    p_res = _graph_post(f"{ig_user_id}/media_publish", {"creation_id": str(creation_id), "access_token": token})
    if p_res.get("id"):
        return {"ok": True, "via": "meta_direct", "id": p_res["id"]}
    return {"ok": False, "via": "meta_direct", "error": f"Publish failed: {p_res}"}


def _crosspost_via_telegram(video_path: Path, caption: str, wait_sec: int) -> dict[str, Any]:
    token, chat_id = get_telegram_creds()
    if not token or not chat_id:
        return {"ok": False, "error": "Telegram bot credentials missing for temp file bridge."}

    send_path, is_temp = _shrink_if_needed(video_path)
    msg_id: int | None = None
    try:
        res = _post_multipart_file(
            f"https://api.telegram.org/bot{token}/sendVideo",
            {"chat_id": str(chat_id), "disable_notification": "true"},
            "video",
            send_path,
        )
        if not res.get("ok"):
            return {"ok": False, "error": f"Telegram sendVideo failed: {res}"}

        msg = res["result"]
        msg_id = int(msg["message_id"])
        vid_obj = msg.get("video") or msg.get("document") or {}
        file_id = vid_obj.get("file_id")
        if not file_id:
            return {"ok": False, "error": "Telegram did not return video file_id."}

        gf_url = f"https://api.telegram.org/bot{token}/getFile?file_id={urllib.parse.quote(file_id)}"
        gf = json.loads(urllib.request.urlopen(gf_url, timeout=20).read().decode("utf-8"))
        fpath = (gf.get("result") or {}).get("file_path")
        if not fpath:
            return {"ok": False, "error": f"Telegram getFile failed: {gf}"}

        public_url = f"https://api.telegram.org/file/bot{token}/{fpath}"
        direct_res = _crosspost_via_meta_direct(public_url, caption)
        if direct_res is not None:
            return direct_res

        status_code = _trigger_zapier_webhook(public_url, caption)
        # Keep Telegram .mp4 URL live >= 110s so Meta Reels download & media_publish (~100s) complete before deleteMessage
        time.sleep(max(110, wait_sec))
        return {"ok": 200 <= status_code < 300, "via": "telegram_cdn", "status_code": status_code}
    finally:
        if is_temp and send_path.exists():
            send_path.unlink(missing_ok=True)
        if msg_id is not None:
            try:
                del_url = (
                    f"https://api.telegram.org/bot{token}/deleteMessage?"
                    + urllib.parse.urlencode({"chat_id": str(chat_id), "message_id": str(msg_id)})
                )
                urllib.request.urlopen(del_url, timeout=10).read()
            except Exception:
                pass


def crosspost_reel(
    video_path: Path,
    title: str,
    description: str,
    ingest_wait_sec: int = 110,
) -> dict[str, Any]:
    """Post Reel to @hypevaultclips.360 via Zapier Webhook (Telegram CDN direct .mp4 first, Drive fallback)."""
    if not video_path.exists():
        return {"ok": False, "error": f"Video not found: {video_path}"}

    caption = format_instagram_caption(title, description)
    try:
        tg_res = _crosspost_via_telegram(video_path, caption, ingest_wait_sec)
        if tg_res.get("ok"):
            return tg_res
    except Exception:
        pass

    if DRIVE_TOKEN_PATH.exists():
        try:
            return _crosspost_via_drive(video_path, caption, ingest_wait_sec)
        except Exception as exc:
            return {"ok": False, "error": sanitize_error(exc)}

    return {"ok": False, "error": "Telegram CDN and Google Drive crosspost both failed."}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--auth-only", action="store_true", help="Authorize temporary Google Drive upload scope.")
    args = parser.parse_args()
    if args.auth_only:
        svc = get_drive_service(allow_interactive=True)
        about = svc.about().get(fields="user(emailAddress)").execute()
        print("Drive temp-bridge authorized for:", about.get("user", {}).get("emailAddress"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
