"""Free Telegram Bot notifier & phone-command handler (status, /topic, /pause, /resume)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

from config import CREDS_DIR, PROJECT_DIR, ensure_dirs, get_optional_env_var, load_history

TELEGRAM_CONFIG_PATH = CREDS_DIR / "telegram.json"
TELEGRAM_STATE_PATH = CREDS_DIR / "telegram_state.json"
CUSTOM_TOPICS_PATH = PROJECT_DIR / "custom_topics.json"


def _load_json(path: Path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default


def _save_json(path: Path, data) -> None:
    ensure_dirs()
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_telegram_creds() -> tuple[str, str]:
    """Return (bot_token, chat_id) from env vars or credentials/telegram.json."""
    cfg = _load_json(TELEGRAM_CONFIG_PATH, {})
    token = get_optional_env_var("TELEGRAM_BOT_TOKEN") or str(cfg.get("bot_token", "")).strip()
    chat_id = get_optional_env_var("TELEGRAM_CHAT_ID") or str(cfg.get("chat_id", "")).strip()
    return token, chat_id


def _tg_call(token: str, method: str, params: dict | None = None) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params or {}).encode("utf-8") if params else None
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_telegram(text: str) -> bool:
    """Send a Telegram message to the owner; silently no-op if Telegram isn't configured."""
    token, chat_id = get_telegram_creds()
    if not token or not chat_id:
        return False
    try:
        res = _tg_call(
            token,
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": text[:4000],
                "disable_web_page_preview": "false",
            },
        )
        return bool(res.get("ok"))
    except Exception:
        return False


def is_paused() -> bool:
    state = _load_json(TELEGRAM_STATE_PATH, {})
    return bool(state.get("paused", False))


def pop_custom_topic() -> str | None:
    """Pop one user-requested topic queued via Telegram, if any."""
    topics = _load_json(CUSTOM_TOPICS_PATH, [])
    if not isinstance(topics, list) or not topics:
        return None
    topic = str(topics.pop(0)).strip()
    _save_json(CUSTOM_TOPICS_PATH, topics)
    return topic or None


def _build_status_text() -> str:
    from auto_topup import compute_topup_plan
    from youtube_growth import get_channel_insights

    plan = compute_topup_plan()
    history = load_history(limit=30)
    upcoming = [
        f"- {it.get('publish_at', '')[:16].replace('T', ' ')} | {it.get('title', '')} ({it.get('youtube_url', '')})"
        for it in history
        if it.get("status") == "scheduled"
    ][-6:]
    paused_str = "PAUSED" if is_paused() else "ACTIVE"
    insights = get_channel_insights(max_videos=10)
    top_line = insights.splitlines()[0] if insights else "Stats unavailable"

    lines = [
        f"HypeVault Status: {paused_str}",
        f"Today's uploads: {plan['uploads_since_reset']}/6 | Upcoming queued: {plan['upcoming_scheduled']}",
        top_line,
    ]
    if upcoming:
        lines.append("\nQueued Shorts:")
        lines.extend(upcoming)
    return "\n".join(lines)


def process_telegram_commands() -> None:
    """Read new Telegram messages from the owner and act on /status, /topic, /pause, /resume."""
    token, owner_chat_id = get_telegram_creds()
    if not token or not owner_chat_id:
        return

    state = _load_json(TELEGRAM_STATE_PATH, {"offset": 0, "paused": False})
    offset = int(state.get("offset", 0) or 0)
    try:
        res = _tg_call(token, "getUpdates", {"offset": str(offset), "timeout": "1"})
    except Exception:
        return

    updates = res.get("result", [])
    if not updates:
        return

    for upd in updates:
        offset = max(offset, int(upd.get("update_id", 0)) + 1)
        msg = upd.get("message") or {}
        chat_id = str((msg.get("chat") or {}).get("id", ""))
        text = (msg.get("text") or "").strip()
        if chat_id != owner_chat_id or not text:
            continue

        lower = text.lower()
        if lower in ("/status", "status"):
            send_telegram(_build_status_text())
        elif lower in ("/pause", "pause"):
            state["paused"] = True
            send_telegram("Paused HypeVault Auto Top-Up. Send 'resume' anytime to restart.")
        elif lower in ("/resume", "resume"):
            state["paused"] = False
            send_telegram("Resumed HypeVault Auto Top-Up! New Shorts will queue automatically.")
        elif lower.startswith("/topic ") or lower.startswith("topic "):
            idea = text.split(" ", 1)[1].strip()
            if idea:
                topics = _load_json(CUSTOM_TOPICS_PATH, [])
                topics.append(idea)
                _save_json(CUSTOM_TOPICS_PATH, topics)
                send_telegram(f"Queued custom topic for next Short: {idea}")
        elif lower in ("/help", "help", "/start"):
            send_telegram(
                "HypeVault Bot commands:\n"
                "- status : view queued Shorts, today's quota & channel stats\n"
                "- topic <idea> : request a custom topic for the next Short\n"
                "- pause / resume : pause or resume background scheduling"
            )
        else:
            send_telegram(
                "Got it! Use:\n"
                "- status\n"
                "- topic <your video idea>\n"
                "- pause / resume"
            )

    state["offset"] = offset
    _save_json(TELEGRAM_STATE_PATH, state)


def setup_telegram() -> int:
    """Prompt for bot token if missing, detect chat_id from /start, save config, and send test alert."""
    token, existing_chat = get_telegram_creds()
    if not token:
        token = input("Paste your Telegram Bot Token and press Enter: ").strip()
    if not token:
        print("Error: No Telegram Bot Token provided.")
        return 1

    try:
        res = _tg_call(token, "getUpdates", {"limit": "20"})
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            print(
                "Error: Telegram rejected that bot token (401 Unauthorized). "
                "There may be a typo (like I vs l vs 1) or the token was revoked. "
                "Copy-paste the exact token from @BotFather (or run /revoke in @BotFather for a fresh one)."
            )
            return 1
        raise
    updates = res.get("result", [])
    chat_id = existing_chat
    max_update_id = 0
    for upd in updates:
        max_update_id = max(max_update_id, int(upd.get("update_id", 0)) + 1)
        msg = upd.get("message") or {}
        cid = str((msg.get("chat") or {}).get("id", "")).strip()
        if cid:
            chat_id = cid

    if not chat_id:
        _save_json(TELEGRAM_CONFIG_PATH, {"bot_token": token, "chat_id": ""})
        print(
            "Token saved! Now open your new bot in Telegram, tap Start (or send 'hi'), "
            "then run `python telegram_notifier.py --setup` once more."
        )
        return 1

    _save_json(TELEGRAM_CONFIG_PATH, {"bot_token": token, "chat_id": chat_id})
    state = _load_json(TELEGRAM_STATE_PATH, {"offset": 0, "paused": False})
    if max_update_id:
        state["offset"] = max_update_id
    _save_json(TELEGRAM_STATE_PATH, state)

    ok = send_telegram(
        "HypeVault Bot connected! I'll message you here whenever a Short is scheduled or published. "
        "Reply 'status', 'topic <idea>', or 'pause'/'resume' anytime."
    )
    print(f"Telegram connected (chat_id={chat_id}, test_sent={ok})")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Telegram notifier setup and test.")
    parser.add_argument("--setup", action="store_true", help="Detect chat_id and save config.")
    parser.add_argument("--test", default=None, help="Send a test Telegram message.")
    args = parser.parse_args()

    if args.setup:
        return setup_telegram()
    if args.test:
        print("Sent:", send_telegram(args.test))
        return 0
    process_telegram_commands()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
