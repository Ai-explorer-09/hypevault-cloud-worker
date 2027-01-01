"""Shared configuration, API key resolution, ffmpeg discovery, and run history."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from google import genai
from google.genai import errors, types
import imageio_ffmpeg

PROJECT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_DIR / "output"
CREDS_DIR = PROJECT_DIR / "credentials"
LOGS_DIR = PROJECT_DIR / "logs"
HISTORY_PATH = PROJECT_DIR / "history.json"
READY_QUEUE_PATH = PROJECT_DIR / "ready_queue.json"
CLIENT_SECRETS_PATH = CREDS_DIR / "client_secrets.json"
TOKEN_PATH = CREDS_DIR / "token.json"
RUNS_LOG_PATH = LOGS_DIR / "runs.jsonl"

DEFAULT_TEXT_MODEL = "gemini-3.5-flash-lite"
TEXT_MODEL_FALLBACKS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-4-hydrogen",
)
DEFAULT_TTS_MODEL = "gemini-3.8-flash-tts"
YT_SKILL_DIR = PROJECT_DIR / "vendor" / "youtube-agent-skill" / "skills"
IST = timezone(timedelta(hours=5, minutes=30))


def ensure_dirs() -> None:
    """Ensure persistent project directories exist."""
    for folder in (OUTPUT_DIR, CREDS_DIR, LOGS_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def get_optional_env_var(name: str) -> str:
    """Resolve an optional API key from process env or Windows User Registry."""
    val = os.environ.get(name, "").strip()
    if val:
        return val
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as reg_key:
                raw, _ = winreg.QueryValueEx(reg_key, name)
                if isinstance(raw, str) and raw.strip():
                    os.environ[name] = raw.strip()
                    return raw.strip()
        except OSError:
            pass
    return ""


def get_gemini_api_key() -> str:
    """Resolve GEMINI_API_KEY from process env or Windows User Registry."""
    key = get_optional_env_var("GEMINI_API_KEY")
    if key:
        return key

    raise RuntimeError(
        "GEMINI_API_KEY is not set in environment variables or Windows User Environment."
    )


def get_genai_client(
    api_version: str | None = None,
    timeout_ms: int = 600_000,
) -> genai.Client:
    """Create a configured google-genai Client with explicit timeout."""
    api_key = get_gemini_api_key()
    opts: dict[str, Any] = {"timeout": timeout_ms}
    if api_version:
        opts["api_version"] = api_version
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(**opts))


def create_structured_interaction(
    prompt_or_input: Any,
    schema: dict[str, Any],
    timeout_ms: int = 45_000,
) -> str:
    """Call Gemini Interactions API with retries + fallback across available text models."""
    import time

    client = get_genai_client(timeout_ms=timeout_ms)
    last_err: Exception | None = None
    for round_idx in range(2):
        for model in TEXT_MODEL_FALLBACKS:
            try:
                interaction = client.interactions.create(
                    model=model,
                    input=prompt_or_input,
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": schema,
                    },
                )
                if interaction.output_text:
                    return interaction.output_text
            except Exception as exc:
                last_err = exc
        if round_idx == 0:
            time.sleep(3)
    raise RuntimeError(f"All text models failed: {sanitize_error(last_err)}")


def get_ffmpeg_exe() -> str:
    """Return the path to the bundled ffmpeg executable."""
    return imageio_ffmpeg.get_ffmpeg_exe()


def sanitize_error(err: Any) -> str:
    """Redact API keys, OAuth tokens, and sensitive query parameters from errors."""
    if isinstance(err, errors.APIError):
        msg = f"{getattr(err, 'code', '')} ({getattr(err, 'status', '')}): {getattr(err, 'message', '') or err}"
    else:
        msg = str(err)

    try:
        key = os.environ.get("GEMINI_API_KEY", "")
        if key and len(key) >= 8:
            msg = msg.replace(key, "[REDACTED_KEY]")
    except Exception:
        pass

    msg = re.sub(r"AIza[0-9A-Za-z_\-]{25,}", "[REDACTED_KEY]", msg)
    msg = re.sub(r"AQ\.[0-9A-Za-z_\-]{20,}", "[REDACTED_KEY]", msg)
    msg = re.sub(r"ya29\.[0-9A-Za-z_\-]+", "[REDACTED_TOKEN]", msg)
    msg = re.sub(r"Bearer\s+[A-Za-z0-9_\-\.]+", "Bearer [REDACTED_TOKEN]", msg, flags=re.I)
    msg = re.sub(r"([?&](?:key|api_key|access_token|token)=)[^&\s\"'<>]+", r"\1[REDACTED]", msg)
    msg = re.sub(r"\s+", " ", msg).strip()
    return msg[:600]


def load_history(limit: int = 50) -> list[dict[str, Any]]:
    """Load recent published/generated Short entries to prevent duplicate topics."""
    if not HISTORY_PATH.exists():
        return []
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data[-limit:]
    except Exception:
        pass
    return []


def append_history(entry: dict[str, Any]) -> None:
    """Append a run entry to history.json and logs/runs.jsonl."""
    ensure_dirs()
    entry_with_ts = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **entry,
    }

    existing: list[dict[str, Any]] = []
    if HISTORY_PATH.exists():
        try:
            loaded = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = loaded
        except Exception:
            existing = []

    existing.append(entry_with_ts)
    HISTORY_PATH.write_text(json.dumps(existing[-200:], indent=2), encoding="utf-8")

    with RUNS_LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry_with_ts) + "\n")


def load_ready_queue() -> list[dict[str, Any]]:
    """Load pre-rendered Shorts waiting in ready_queue.json."""
    if not READY_QUEUE_PATH.exists():
        return []
    try:
        data = json.loads(READY_QUEUE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def save_ready_queue(items: list[dict[str, Any]]) -> None:
    """Persist pre-rendered Shorts queue."""
    ensure_dirs()
    READY_QUEUE_PATH.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")


def enqueue_ready_short(item: dict[str, Any]) -> None:
    """Append a pre-rendered Short to ready_queue.json."""
    items = load_ready_queue()
    items.append(item)
    save_ready_queue(items)
