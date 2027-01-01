"""One-click Google YouTube + Drive OAuth refresher & GitHub Secrets syncer."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

from config import CREDS_DIR, TOKEN_PATH
from instagram_uploader import DRIVE_TOKEN_PATH, get_drive_service
from youtube_uploader import verify_channel

GH_DEFAULT_PATHS = [
    "gh",
    r"C:\Program Files\GitHub CLI\gh.exe",
]
REPOS = [
    "Ai-explorer-09/hypevault-cloud-worker",
    "Ai-explorer-09/hypevault-cloud-automation",
]


def _find_gh() -> str | None:
    for p in GH_DEFAULT_PATHS:
        if shutil.which(p) or Path(p).exists():
            return p
    return None


def main() -> int:
    print("[1/3] Checking YouTube OAuth token (browser may open if expired)...")
    info = verify_channel(allow_interactive=True)
    print(f"  OK -> YouTube channel: {info['title']} ({info['id']})")

    print("[2/3] Checking Google Drive OAuth token (browser may open if expired)...")
    drive = get_drive_service(allow_interactive=True)
    drive.about().get(fields="user(emailAddress)").execute()
    print(f"  OK -> Drive token saved at {DRIVE_TOKEN_PATH}")

    print("[3/3] Syncing YT_TOKEN_JSON & DRIVE_TOKEN_JSON to GitHub Secrets...")
    gh = _find_gh()
    if not gh:
        print("  SKIP -> gh CLI not found; upload secrets manually in GitHub Settings.")
        return 0

    for repo in REPOS:
        for secret_name, path in [("YT_TOKEN_JSON", TOKEN_PATH), ("DRIVE_TOKEN_JSON", DRIVE_TOKEN_PATH)]:
            val = Path(path).read_text(encoding="utf-8").strip()
            subprocess.run(
                [gh, "secret", "set", secret_name, "--repo", repo, "--body", val],
                check=True,
            )
            print(f"  OK -> Updated GitHub Secret {secret_name} on {repo}")
    print("\nAll tokens fresh and synced to GitHub Cloud!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
