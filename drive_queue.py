"""
Google Drive Rolling 24-30 Video Buffer Manager for HypeVault Cloud Automation.
Stores pre-rendered MP4s + metadata JSONs inside `HypeVault_Cloud_Queue` on your
already-connected Google Drive (15 GB free, 0 MB GitHub Actions Artifacts usage!),
so scheduled uploads post within ~45 seconds at 8am / 9am / 6pm / 7pm IST.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import re
from typing import Any

from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from instagram_uploader import get_drive_service

QUEUE_FOLDER_NAME = "HypeVault_Cloud_Queue"
_NAME_RE = re.compile(r"^pdf_(\d{3})_(hi|en)\.(mp4|json)$")


def _ensure_queue_folder(drive: Any) -> str:
    q = f"name='{QUEUE_FOLDER_NAME}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    res = drive.files().list(q=q, fields="files(id, name)", pageSize=5).execute()
    files = res.get("files", [])
    if files:
        return files[0]["id"]
    meta = {"name": QUEUE_FOLDER_NAME, "mimeType": "application/vnd.google-apps.folder"}
    created = drive.files().create(body=meta, fields="id").execute()
    return created["id"]


def list_ready_slots(require_approved: bool = False) -> dict[tuple[int, str], dict[str, Any]]:
    """Return {(script_id, lang): {'mp4_id': ..., 'meta_id': ..., 'mp4_bytes': ...}} for complete pairs in Drive."""
    drive = get_drive_service(allow_interactive=False)
    folder_id = _ensure_queue_folder(drive)
    q = f"'{folder_id}' in parents and trashed=false"
    items: dict[tuple[int, str], dict[str, Any]] = {}
    page_token = None
    while True:
        res = (
            drive.files()
            .list(q=q, fields="nextPageToken, files(id, name, size)", pageSize=200, pageToken=page_token)
            .execute()
        )
        for f in res.get("files", []):
            m = _NAME_RE.match(f["name"])
            if not m:
                continue
            sid = int(m.group(1))
            lang = m.group(2)
            ext = m.group(3)
            slot = items.setdefault((sid, lang), {})
            if ext == "mp4":
                slot["mp4_id"] = f["id"]
                slot["mp4_bytes"] = int(f.get("size") or 0)
            else:
                slot["meta_id"] = f["id"]
        page_token = res.get("nextPageToken")
        if not page_token:
            break

    complete = {
        k: v for k, v in items.items()
        if "mp4_id" in v and "meta_id" in v and int(v.get("mp4_bytes", 0)) > 500_000
    }
    if not require_approved:
        return complete

    verified: dict[tuple[int, str], dict[str, Any]] = {}
    for k, v in complete.items():
        try:
            raw = drive.files().get_media(fileId=v["meta_id"]).execute()
            meta = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw))
            if bool(meta.get("approved_automated")):
                v["overall_score"] = meta.get("overall_score", 0.0)
                v["title"] = meta.get("title", "")
                verified[k] = v
        except Exception:
            pass
    return verified


def inspect_queue_inventory() -> dict[str, Any]:
    """Strictly read-only audit of HypeVault_Cloud_Queue files (never modifies or deletes Drive files)."""
    import time
    from datetime import datetime, timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))
    now_ist = datetime.now(ist).isoformat()
    for attempt in range(3):
        try:
            drive = get_drive_service(allow_interactive=False)
            q_folder = f"name='{QUEUE_FOLDER_NAME}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
            f_res = drive.files().list(q=q_folder, fields="files(id)", pageSize=5).execute().get("files", [])
            if not f_res:
                return {
                    "ok": True,
                    "checked_at_ist": now_ist,
                    "approved_count": 0,
                    "unapproved_count": 0,
                    "approved": [],
                    "unapproved_or_incomplete": [],
                    "last_upload_ist": None,
                }
            folder_id = f_res[0]["id"]
            raw_slots: dict[tuple[int, str], dict[str, Any]] = {}
            page_token = None
            while True:
                res = drive.files().list(
                    q=f"'{folder_id}' in parents and trashed=false",
                    fields="nextPageToken, files(id, name, size, modifiedTime)",
                    pageSize=200,
                    pageToken=page_token,
                ).execute()
                for f in res.get("files", []):
                    m = _NAME_RE.match(f["name"])
                    if not m:
                        continue
                    slot = raw_slots.setdefault((int(m.group(1)), m.group(2)), {"script_id": int(m.group(1)), "lang": m.group(2)})
                    if m.group(3) == "mp4":
                        slot["mp4_id"] = f["id"]
                        slot["mp4_bytes"] = int(f.get("size") or 0)
                        slot["modified_utc"] = f.get("modifiedTime")
                    else:
                        slot["meta_id"] = f["id"]
                page_token = res.get("nextPageToken")
                if not page_token:
                    break

            approved: list[dict[str, Any]] = []
            unapproved: list[dict[str, Any]] = []
            last_upload_dt: datetime | None = None
            for (sid, lang), info in sorted(raw_slots.items()):
                sz_mb = round(int(info.get("mp4_bytes", 0)) / 1_000_000, 2)
                if "mp4_id" not in info or "meta_id" not in info or int(info.get("mp4_bytes", 0)) <= 500_000:
                    unapproved.append({"script_id": sid, "lang": lang, "issue": "incomplete_or_small", "size_mb": sz_mb})
                    continue
                try:
                    raw = drive.files().get_media(fileId=info["meta_id"]).execute()
                    meta = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw))
                except Exception as exc:
                    unapproved.append({"script_id": sid, "lang": lang, "issue": f"meta_read_error: {exc}", "size_mb": sz_mb})
                    continue
                if bool(meta.get("approved_automated")):
                    mod_raw = info.get("modified_utc")
                    if mod_raw:
                        try:
                            mdt = datetime.fromisoformat(str(mod_raw).replace("Z", "+00:00")).astimezone(ist)
                            if last_upload_dt is None or mdt > last_upload_dt:
                                last_upload_dt = mdt
                        except Exception:
                            pass
                    approved.append({
                        "script_id": sid,
                        "lang": lang,
                        "title": str(meta.get("title") or f"Script #{sid}"),
                        "score": meta.get("overall_score", 0.0),
                        "size_mb": sz_mb,
                    })
                else:
                    unapproved.append({"script_id": sid, "lang": lang, "issue": "not_qa_approved", "size_mb": sz_mb})

            return {
                "ok": True,
                "checked_at_ist": now_ist,
                "approved_count": len(approved),
                "unapproved_count": len(unapproved),
                "approved": approved,
                "unapproved_or_incomplete": unapproved,
                "last_upload_ist": last_upload_dt.isoformat() if last_upload_dt else None,
            }
        except Exception as exc:
            msg = str(exc)
            is_oauth = any(k in msg.lower() for k in ("invalid_grant", "refresherror", "expired", "revoked", "token missing"))
            if not is_oauth and attempt < 2 and ("429" in msg or "503" in msg or "rate" in msg.lower()):
                time.sleep(2 ** (attempt + 1))
                continue
            return {
                "ok": False,
                "checked_at_ist": now_ist,
                "oauth_error": is_oauth,
                "error": msg[:260],
            }
    return {"ok": False, "checked_at_ist": now_ist, "oauth_error": False, "error": "Drive retry limit reached"}


def upload_slot(script_id: int, lang: str, mp4_path: Path, meta_path: Path) -> None:
    """Upload pdf_{id:03d}_{lang}.mp4 + .json cleanly into HypeVault_Cloud_Queue on Google Drive."""
    drive = get_drive_service(allow_interactive=False)
    folder_id = _ensure_queue_folder(drive)
    mp4_name = f"pdf_{script_id:03d}_{lang}.mp4"
    meta_name = f"pdf_{script_id:03d}_{lang}.json"

    # Remove any old duplicate with same name first
    for fname in (mp4_name, meta_name):
        q = f"'{folder_id}' in parents and name='{fname}' and trashed=false"
        old = drive.files().list(q=q, fields="files(id)").execute().get("files", [])
        for f in old:
            try:
                drive.files().delete(fileId=f["id"]).execute()
            except Exception:
                pass

    media_mp4 = MediaFileUpload(str(mp4_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    drive.files().create(
        body={"name": mp4_name, "parents": [folder_id]},
        media_body=media_mp4,
        fields="id",
    ).execute()

    media_meta = MediaFileUpload(str(meta_path), mimetype="application/json")
    drive.files().create(
        body={"name": meta_name, "parents": [folder_id]},
        media_body=media_meta,
        fields="id",
    ).execute()
    print(f"[drive-queue] Uploaded {mp4_name} + {meta_name} to Google Drive ({QUEUE_FOLDER_NAME}).")


def _download_file(drive: Any, file_id: str, dest: Path) -> None:
    req = drive.files().get_media(fileId=file_id)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as fh:
        downloader = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
        done = False
        while not done:
            _, done = downloader.next_chunk()


def download_slot(script_id: int, lang: str, out_dir: Path) -> bool:
    """Download ready MP4 + metadata for (script_id, lang) into release_bundle format."""
    ready = list_ready_slots()
    entry = ready.get((script_id, lang))
    if not entry:
        return False
    drive = get_drive_service(allow_interactive=False)
    mp4_name = "hindi.mp4" if lang == "hi" else "english.mp4"
    meta_name = "hindi_metadata.json" if lang == "hi" else "english_metadata.json"
    _download_file(drive, entry["mp4_id"], out_dir / mp4_name)
    _download_file(drive, entry["meta_id"], out_dir / meta_name)
    (out_dir / f"script_id_{lang}.txt").write_text(str(script_id), encoding="utf-8")
    (out_dir / "script_id.txt").write_text(str(script_id), encoding="utf-8")
    print(f"[drive-queue] Downloaded ready PDF #{script_id} ({lang.upper()}) from Google Drive!")
    return True


def delete_slot(script_id: int, lang: str) -> None:
    """Delete published MP4 + meta from Drive queue to keep Drive tidy."""
    try:
        drive = get_drive_service(allow_interactive=False)
        folder_id = _ensure_queue_folder(drive)
        for fname in (f"pdf_{script_id:03d}_{lang}.mp4", f"pdf_{script_id:03d}_{lang}.json"):
            q = f"'{folder_id}' in parents and name='{fname}' and trashed=false"
            for f in drive.files().list(q=q, fields="files(id)").execute().get("files", []):
                drive.files().delete(fileId=f["id"]).execute()
    except Exception as exc:
        print(f"[drive-queue] Cleanup warning for #{script_id} ({lang}): {exc}")


def compute_missing_buffer_targets(
    next_hi_id: int,
    next_en_id: int,
    max_id: int,
    ready: dict[tuple[int, str], Any],
    buffer_size: int = 24,
    skip_slots: set[tuple[int, str]] | None = None,
) -> list[tuple[int, str]]:
    """Return ordered upcoming (script_id, lang) targets not yet in Google Drive buffer (up to buffer_size)."""
    skip = skip_slots or set()
    hi_c = int(next_hi_id)
    en_c = int(next_en_id)
    desired: list[tuple[int, str]] = []
    while len(desired) < buffer_size and (hi_c <= max_id or en_c <= max_id):
        if hi_c <= max_id:
            if (hi_c, "hi") not in skip:
                desired.append((hi_c, "hi"))
            hi_c += 2
        if len(desired) >= buffer_size:
            break
        if en_c <= max_id:
            if (en_c, "en") not in skip:
                desired.append((en_c, "en"))
            en_c += 2
    return [(sid, lg) for (sid, lg) in desired if (sid, lg) not in ready and (sid, lg) not in skip]
