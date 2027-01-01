"""
HypeVault 2-Way Cloud Telegram Assistant (Laptop-Off Inbox)
Reads unread messages, view reports, creative rules, and uploaded scripts (.txt/.pdf/text)
sent by the owner on Telegram, saves them straight into the repo, updates future video generation
rules automatically, and replies cleanly on Telegram.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

PROJECT_DIR = Path(__file__).resolve().parent
SCRIPTS_PATH = PROJECT_DIR / "pdf_scripts_40.json"
ENGINE_SCRIPTS_PATH = PROJECT_DIR / "town-story-engine-main" / "pdf_scripts_40.json"
QUEUE_STATE_PATH = PROJECT_DIR / "pdf_scripts_state.json"
CLOUD_TG_STATE_PATH = PROJECT_DIR / "telegram_cloud_state.json"
FEEDBACK_PATH = PROJECT_DIR / "telegram_feedback.json"
RULES_PATH = PROJECT_DIR / "telegram_creative_rules.txt"

IST = timezone(timedelta(hours=5, minutes=30))


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _get_tg_creds() -> tuple[str, str]:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    creds_path = PROJECT_DIR / "credentials" / "telegram.json"
    if (not token or not chat_id) and creds_path.exists():
        creds = _load_json(creds_path, {})
        token = token or str(creds.get("bot_token", "")).strip()
        chat_id = chat_id or str(creds.get("chat_id", "")).strip()
    return token, chat_id


def _tg_call(token: str, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _send_reply(token: str, chat_id: str, text: str) -> bool:
    if not token or not chat_id:
        return False
    try:
        res = _tg_call(token, "sendMessage", {
            "chat_id": chat_id,
            "text": text[:4000],
            "disable_web_page_preview": "true",
        })
        return bool(res.get("ok"))
    except Exception as exc:
        print(f"[tg-inbox] Failed sending reply: {exc}")
        return False


def _download_tg_file(token: str, file_id: str) -> tuple[str, bytes]:
    info = _tg_call(token, "getFile", {"file_id": file_id})
    fpath = info["result"]["file_path"]
    url = f"https://api.telegram.org/file/bot{token}/{fpath}"
    with urllib.request.urlopen(url, timeout=45) as resp:
        return fpath, resp.read()


def _extract_pdf_text(raw_bytes: bytes) -> str:
    tmp_pdf = Path("/tmp/tg_upload.pdf")
    tmp_txt = Path("/tmp/tg_upload.txt")
    tmp_pdf.write_bytes(raw_bytes)
    try:
        subprocess.run(["pdftotext", str(tmp_pdf), str(tmp_txt)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return tmp_txt.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        pass
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pypdf"], check=True)
        import pypdf  # type: ignore
        reader = pypdf.PdfReader(str(tmp_pdf))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:
        print(f"[tg-inbox] PDF extract failed: {exc}")
        return ""


def _parse_numbered_scripts(text: str) -> list[dict[str, str]]:
    clean = text.replace("\r\n", "\n").replace("’", "'")
    # Remove page markers like "81 / 81"
    clean = re.sub(r"\n\d+\s*/\s*\d+\s*\n", "\n", clean)
    pattern = re.compile(r"(?:^|\n)(\d{1,4})\.\s+([^\n]{3,100})\n(.*?)(?=(?:\n\d{1,4}\.\s+)|\Z)", re.DOTALL)
    out: list[dict[str, str]] = []
    for m in pattern.finditer(clean):
        title = m.group(2).strip()
        body = "\n".join(ln.strip() for ln in m.group(3).splitlines() if ln.strip())
        if len(body.split()) >= 25:
            out.append({"title": title[:100], "script_en": body})
    return out


def _append_scripts_to_queue(new_scripts: list[dict[str, str]]) -> tuple[int, int, int]:
    if not new_scripts:
        return 0, 0, 0
    data = _load_json(SCRIPTS_PATH, {"source": "PDF + Telegram", "count": 0, "scripts": []})
    scripts = data.get("scripts", [])
    existing_titles = {str(s.get("title", "")).strip().lower() for s in scripts}
    max_id = max((int(s["id"]) for s in scripts), default=0)
    added = 0
    first_new_id = max_id + 1
    for item in new_scripts:
        title = str(item.get("title", "")).strip()[:100]
        body = str(item.get("script_en", "")).strip()
        if not title or not body or title.lower() in existing_titles:
            continue
        max_id += 1
        scripts.append({"id": max_id, "title": title, "script_en": body})
        existing_titles.add(title.lower())
        added += 1
    data["count"] = len(scripts)
    data["scripts"] = scripts
    _save_json(SCRIPTS_PATH, data)
    if ENGINE_SCRIPTS_PATH.parent.exists():
        _save_json(ENGINE_SCRIPTS_PATH, data)
    return added, (first_new_id if added else 0), (max_id if added else 0)


def _call_gemini_rest(prompt_text: str) -> dict[str, Any]:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not configured")
    models = ("gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.1-flash-lite")
    payload = {
        "contents": [{"parts": [{"text": prompt_text}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    raw_body = json.dumps(payload).encode("utf-8")
    last_err: Exception | None = None
    for m in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={urllib.parse.quote(api_key)}"
        req = urllib.request.Request(url, data=raw_body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=35) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                txt = body["candidates"][0]["content"]["parts"][0]["text"].strip()
                if txt.startswith("```"):
                    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.I)
                out = json.loads(txt)
                if isinstance(out, list) and out and isinstance(out[0], dict):
                    out = out[0]
                if isinstance(out, dict):
                    return out
        except Exception as exc:
            last_err = exc
            continue
    raise last_err or RuntimeError("All Gemini models failed")


def _handle_text_message(
    msg_text: str,
    runs_summary: list[dict[str, Any]],
) -> str:
    now_str = datetime.now(IST).strftime("%Y-%m-%d %I:%M %p IST")
    low = msg_text.strip().lower()
    q_state = _load_json(QUEUE_STATE_PATH, {"next_hi_id": 1, "next_en_id": 2, "completed": []})
    fb = _load_json(FEEDBACK_PATH, {"messages": [], "views_log": [], "creative_rules": []})
    scripts_data = _load_json(SCRIPTS_PATH, {"count": 120, "scripts": []})
    total_scripts = len(scripts_data.get("scripts", []))

    if low in ("/help", "help"):
        return (
            "HYPEVAULT 2-WAY BOT HELP\n"
            "Message me anything from your phone anytime:\n"
            "- Views update: 'Hindi #1 got 500 views' or 'views are low, fix hooks'\n"
            "- New instructions: 'Make first 3 seconds crazier' (auto-saved for future videos!)\n"
            "- New scripts: paste stories or upload a .txt / .pdf file\n"
            "- Quick commands: 'status', 'pause', 'resume', 'rules'"
        )

    if low in ("/pause", "pause"):
        q_state["paused"] = True
        _save_json(QUEUE_STATE_PATH, q_state)
        return "Paused cloud auto-posting. Send 'resume' anytime to start again."

    if low in ("/resume", "resume"):
        q_state["paused"] = False
        _save_json(QUEUE_STATE_PATH, q_state)
        return "Resumed cloud auto-posting! Next scheduled IST slots will run normally."

    if low in ("/rules", "rules"):
        rules_txt = RULES_PATH.read_text(encoding="utf-8").strip() if RULES_PATH.exists() else ""
        return rules_txt or "No extra Telegram creative rules saved yet."

    # Quick check for pasted multi-line story / numbered script
    parsed_direct = _parse_numbered_scripts(msg_text)
    if parsed_direct:
        added, first_id, last_id = _append_scripts_to_queue(parsed_direct)
        fb.setdefault("messages", []).append({"at_ist": now_str, "text": msg_text[:300], "intent": "add_script"})
        _save_json(FEEDBACK_PATH, fb)
        if added:
            return f"Saved {added} new script(s) (#{first_id}..#{last_id}) directly into your queue! Total scripts: {total_scripts + added}."
        return "Those scripts were already in your queue (skipped duplicates)."

    # Otherwise classify & respond smartly via Gemini REST using full repo context
    rules_now = RULES_PATH.read_text(encoding="utf-8") if RULES_PATH.exists() else ""
    prompt = f"""You are HypeVault's smart cloud automation assistant talking to the creator on Telegram.
CURRENT TIME (IST): {now_str}
QUEUE STATE: paused={bool(q_state.get('paused'))}, total_scripts={total_scripts}, next_hi_id={q_state.get('next_hi_id')}, next_en_id={q_state.get('next_en_id')}, completed_count={len(q_state.get('completed', []))}
RECENT COMPLETED: {json.dumps(q_state.get('completed', [])[-5:], ensure_ascii=False)}
RECENT CLOUD RUNS: {json.dumps(runs_summary[:6], ensure_ascii=False)}
SAVED CREATIVE RULES: {rules_now[-800:]}
RECENT VIEWS LOG: {json.dumps(fb.get('views_log', [])[-5:], ensure_ascii=False)}

USER'S TELEGRAM MESSAGE:
\"\"\"{msg_text}\"\"\"

Classify the message and return JSON ONLY:
{{
  "intent": "add_script | views_feedback | creative_rule | pause | resume | chat",
  "views_entry": null or {{"note": "short summary of views/performance reported"}},
  "creative_rule": null or "short clear instruction for future storyboards in pdf_director.py (e.g., Make opening 3s shock hook faster)",
  "new_script": null or {{"title": "Short title", "script_en": "Full story script starting with In this town..."}},
  "reply": "Friendly, simple, plain-language reply to the user confirming exactly what was saved or answering their question concisely (max 6 lines)."
}}"""

    reply_text = ""
    intent = "chat"
    try:
        res = _call_gemini_rest(prompt)
        intent = str(res.get("intent", "chat"))
        reply_text = str(res.get("reply") or "").strip()

        if intent == "pause":
            q_state["paused"] = True
            _save_json(QUEUE_STATE_PATH, q_state)
        elif intent == "resume":
            q_state["paused"] = False
            _save_json(QUEUE_STATE_PATH, q_state)

        ns = res.get("new_script")
        if isinstance(ns, dict) and ns.get("title") and ns.get("script_en"):
            added, f_id, _l_id = _append_scripts_to_queue([ns])
            if added and not reply_text:
                reply_text = f"Added script #{f_id} ('{ns['title']}') to your queue!"

        ve = res.get("views_entry")
        if isinstance(ve, dict) and ve.get("note"):
            fb.setdefault("views_log", []).append({"at_ist": now_str, "note": ve["note"], "raw": msg_text[:300]})

        cr = str(res.get("creative_rule") or "").strip()
        if cr:
            fb.setdefault("creative_rules", []).append({"at_ist": now_str, "rule": cr})
            existing_rules = RULES_PATH.read_text(encoding="utf-8") if RULES_PATH.exists() else ""
            if cr not in existing_rules:
                with RULES_PATH.open("a", encoding="utf-8") as f:
                    f.write(f"- [{now_str}] {cr}\n")
    except Exception as exc:
        print(f"[tg-inbox] Gemini fallback ({exc})")
        if "view" in low or "hook" in low or "script" in low or "better" in low:
            fb.setdefault("creative_rules", []).append({"at_ist": now_str, "rule": msg_text[:250]})
            with RULES_PATH.open("a", encoding="utf-8") as f:
                f.write(f"- [{now_str}] {msg_text[:250]}\n")
        reply_text = "Got your message and saved your notes cleanly into the HypeVault queue & rules!"

    fb.setdefault("messages", []).append({"at_ist": now_str, "text": msg_text[:500], "intent": intent})
    fb["messages"] = fb["messages"][-100:]
    _save_json(FEEDBACK_PATH, fb)
    return reply_text or "Saved your update!"


def process_inbox(runs_json_path: Path | None = None) -> int:
    token, chat_id = _get_tg_creds()
    if not token or not chat_id:
        print("[tg-inbox] Telegram credentials missing; skipping inbox poll.")
        return 0

    tg_state = _load_json(CLOUD_TG_STATE_PATH, {"offset": 0, "last_processed_ist": None})
    offset = int(tg_state.get("offset", 0))
    runs_summary = _load_json(runs_json_path, []) if runs_json_path else []

    try:
        res = _tg_call(token, "getUpdates", {"offset": offset, "limit": 25, "timeout": 1})
    except Exception as exc:
        print(f"[tg-inbox] getUpdates failed cleanly: {exc}")
        return 0

    updates = res.get("result") or []
    if not updates:
        print("[tg-inbox] No new Telegram messages.")
        return 0

    max_uid = offset - 1
    handled = 0
    for upd in updates:
        uid = int(upd.get("update_id", 0))
        if uid > max_uid:
            max_uid = uid
        msg = upd.get("message") or upd.get("edited_message") or {}
        if str(msg.get("chat", {}).get("id", "")) != str(chat_id):
            continue

        # Ignore commands emitted only for old local auto_topup if stale? Process cleanly!
        doc = msg.get("document")
        txt = (msg.get("text") or msg.get("caption") or "").strip()

        if doc:
            fname = str(doc.get("file_name", "upload"))
            try:
                fpath, raw_bytes = _download_tg_file(token, doc["file_id"])
                extracted = ""
                if fname.lower().endswith(".pdf") or fpath.lower().endswith(".pdf"):
                    extracted = _extract_pdf_text(raw_bytes)
                elif fname.lower().endswith((".txt", ".md", ".json")):
                    extracted = raw_bytes.decode("utf-8", errors="ignore")
                parsed = _parse_numbered_scripts(extracted) if extracted else []
                if parsed:
                    added, f_id, l_id = _append_scripts_to_queue(parsed)
                    fb = _load_json(FEEDBACK_PATH, {"messages": [], "views_log": [], "creative_rules": []})
                    now_str = datetime.now(IST).strftime("%Y-%m-%d %I:%M %p IST")
                    fb.setdefault("messages", []).append({"at_ist": now_str, "text": f"Uploaded {fname} ({added} scripts)", "intent": "add_script"})
                    _save_json(FEEDBACK_PATH, fb)
                    reply = (
                        f"Processed '{fname}'! Added {added} new scripts (#{f_id}..#{l_id}) to your cloud queue."
                        if added else f"Read '{fname}', all scripts inside were already in your queue."
                    )
                elif extracted.strip():
                    reply = _handle_text_message(extracted[:4000], runs_summary)
                else:
                    reply = f"Could not extract text scripts from '{fname}'. Please send a numbered .txt or .pdf script file."
                _send_reply(token, chat_id, reply)
                handled += 1
            except Exception as exc:
                _send_reply(token, chat_id, f"Sorry, hit an error reading '{fname}': {exc}")
        elif txt:
            reply = _handle_text_message(txt, runs_summary)
            _send_reply(token, chat_id, reply)
            handled += 1

    tg_state["offset"] = max_uid + 1
    tg_state["last_processed_ist"] = datetime.now(IST).isoformat()
    _save_json(CLOUD_TG_STATE_PATH, tg_state)
    print(f"[tg-inbox] Processed {handled} Telegram message(s); new offset={tg_state['offset']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Process incoming Telegram feedback & script uploads for cloud automation")
    ap.add_argument("--runs-json", default=os.environ.get("ACTIONS_RUNS_JSON", ""))
    ap.add_argument("--dry-run-msg", default="", help="Simulate handling one text message locally without Telegram/Git")
    args = ap.parse_args()

    if args.dry_run_msg:
        # Test parser/command without mutating tracked files on dry-run
        parsed = _parse_numbered_scripts(args.dry_run_msg)
        print("DRY_RUN_PARSED_SCRIPTS:", len(parsed))
        return 0

    runs_path = Path(args.runs_json) if args.runs_json else None
    return process_inbox(runs_json_path=runs_path)


if __name__ == "__main__":
    raise SystemExit(main())
