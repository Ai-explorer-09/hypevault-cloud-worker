# HypeVault Autonomous YouTube Shorts Automation (100% Free Tier)

Automated pipeline for **HypeVault (`@hypevaultclips.360`)** scheduled 4× daily (9:00 AM, 1:00 PM, 5:00 PM, 9:00 PM IST):
1. **Free Trend Research & Hook/Title Scoring (`trend_scripter.py`)**: Pulls live trends from Google Trends RSS and Reddit, writes scripts via Free-Tier `gemini-3.5-flash-lite`, and deterministically scores candidate hooks and titles using `vendor/youtube-agent-skill` (`hookscore.py` + `title.py`).
2. **Free 9:16 Video & Voice Production (`media_producer.py`)**: Generates narration via `gemini-3.8-flash-tts` (with unlimited `edge-tts` fallback), fetches/renders 9:16 scene artwork (Wikimedia Commons + Pillow cards), and animates Ken Burns motion, ambient audio bed, and synced ASS captions with bundled `ffmpeg`.
3. **Multimodal Viral Review (`viral_reviewer.py`)**: Extracts frames from the final rendered `.mp4` and scores virality (0–100), hook/visual/caption quality, and refines title/description/tags before uploading.
4. **Direct YouTube Upload (`youtube_uploader.py`)**: Publishes directly to YouTube via YouTube Data API v3 (`credentials/client_secrets.json` + persistent `credentials/token.json`).

## One-Time YouTube OAuth Setup
1. Open [Google Cloud Console](https://console.cloud.google.com/) and select your project (or create one).
2. Go to **APIs & Services → Library**, search **YouTube Data API v3**, and click **Enable**.
3. Go to **APIs & Services → OAuth consent screen** (External → Testing → add your YouTube Google email under **Test users**).
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth client ID → Desktop app**, download the JSON, and save it to:
   `credentials/client_secrets.json`
5. Run once in PowerShell from this project folder:
   ```powershell
   python youtube_uploader.py --auth-only
   ```
   Sign into your **HypeVault** Google/YouTube account to save `credentials/token.json`.

## Commands
- Script-only test: `python run_short.py --script-only`
- Local render + viral review (no upload): `python run_short.py --dry-run`
- Test upload as Unlisted: `python run_short.py --privacy unlisted`
- Autonomous public publish: `python run_short.py --privacy public`
