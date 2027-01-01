"""
Private State & Script Queue Sync on Google Drive (`HypeVault_Cloud_Queue/_private_state`).
Allows a public GitHub Actions worker repo (with UNLIMITED $0 free minutes!) to run
the entire automation while keeping all story scripts, publish state, Telegram history,
and view logs 100% PRIVATE inside your own Google Drive.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
from typing import Any

from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from drive_queue import _ensure_queue_folder
from instagram_uploader import get_drive_service

ROOT = Path(__file__).resolve().parent
STATE_SUBFOLDER = "_private_state"

SYNC_FILES = [
    "pdf_scripts_40.json",
    "pdf_scripts_state.json",
    "telegram_cloud_state.json",
    "telegram_feedback.json",
    "telegram_creative_rules.txt",
    "history.json",
]


def _ensure_private_folder(drive: Any) -> str:
    root_id = _ensure_queue_folder(drive)
    q = (
        f"'{root_id}' in parents and name='{STATE_SUBFOLDER}' "
        f"and mimeType='application/vnd.google-apps.folder' and trashed=false"
    )
    res = drive.files().list(q=q, fields="files(id, name)", pageSize=5).execute()
    files = res.get("files", [])
    if files:
        return files[0]["id"]
    meta = {
        "name": STATE_SUBFOLDER,
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [root_id],
    }
    return drive.files().create(body=meta, fields="id").execute()["id"]


def _list_remote_files(drive: Any, folder_id: str) -> dict[str, str]:
    q = f"'{folder_id}' in parents and trashed=false"
    res = drive.files().list(q=q, fields="files(id, name)", pageSize=100).execute()
    return {f["name"]: f["id"] for f in res.get("files", [])}


def pull_private_state(only_files: list[str] | None = None) -> list[str]:
    drive = get_drive_service(allow_interactive=False)
    folder_id = _ensure_private_folder(drive)
    remote = _list_remote_files(drive, folder_id)
    targets = only_files or SYNC_FILES
    pulled: list[str] = []
    for fname in targets:
        fid = remote.get(fname)
        if not fid:
            continue
        dest = ROOT / fname
        req = drive.files().get_media(fileId=fid)
        buf = io.BytesIO()
        downloader = MediaIoBaseDownload(buf, req)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        raw_bytes = buf.getvalue()
        if fname == "pdf_scripts_40.json" and dest.exists():
            try:
                local_n = len(json.loads(dest.read_text(encoding="utf-8")).get("scripts", []))
                remote_n = len(json.loads(raw_bytes.decode("utf-8")).get("scripts", []))
                if local_n > remote_n:
                    print(
                        f"[drive-state] Keeping local {fname} ({local_n} scripts > Drive {remote_n}); run push --files {fname} to upload.",
                        flush=True,
                    )
                    continue
            except Exception:
                pass
        dest.write_bytes(raw_bytes)
        pulled.append(fname)
    # Keep engine copy of pdf_scripts_40.json in sync
    src_scripts = ROOT / "pdf_scripts_40.json"
    eng_scripts = ROOT / "town-story-engine-main" / "pdf_scripts_40.json"
    if src_scripts.exists() and eng_scripts.parent.exists():
        eng_scripts.write_bytes(src_scripts.read_bytes())
    print(f"[drive-state] Pulled {len(pulled)} private state file(s): {pulled}", flush=True)
    return pulled


def push_private_state(only_files: list[str] | None = None) -> list[str]:
    drive = get_drive_service(allow_interactive=False)
    folder_id = _ensure_private_folder(drive)
    remote = _list_remote_files(drive, folder_id)
    targets = only_files or SYNC_FILES
    pushed: list[str] = []
    # Prefer newer engine pdf_scripts_40.json if modified locally
    src_scripts = ROOT / "pdf_scripts_40.json"
    eng_scripts = ROOT / "town-story-engine-main" / "pdf_scripts_40.json"
    if eng_scripts.exists() and src_scripts.exists():
        if eng_scripts.stat().st_mtime > src_scripts.stat().st_mtime:
            src_scripts.write_bytes(eng_scripts.read_bytes())
    for fname in targets:
        local = ROOT / fname
        if not local.exists():
            continue
        mime = "application/json" if fname.endswith(".json") else "text/plain"
        media = MediaFileUpload(str(local), mimetype=mime, resumable=False)
        existing_id = remote.get(fname)
        if existing_id:
            drive.files().update(fileId=existing_id, media_body=media).execute()
        else:
            drive.files().create(
                body={"name": fname, "parents": [folder_id]},
                media_body=media,
                fields="id",
            ).execute()
        pushed.append(fname)
    print(f"[drive-state] Pushed {len(pushed)} private state file(s): {pushed}", flush=True)
    return pushed


def main() -> int:
    ap = argparse.ArgumentParser(description="Sync private HypeVault scripts & state with Google Drive")
    ap.add_argument("action", choices=["pull", "push"])
    ap.add_argument("--files", nargs="*", default=None, help="Optional subset of SYNC_FILES to sync")
    args = ap.parse_args()
    if args.action == "pull":
        pull_private_state(args.files)
    else:
        push_private_state(args.files)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
