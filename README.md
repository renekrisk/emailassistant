# Jarvis — Personal Email & Calendar Briefing Assistant

Jarvis is a personal AI assistant that runs locally (or on a server). It scans recent emails and calendar events, produces a concise, structured morning briefing via an LLM (Groq Llama 3.3 or Google Gemini), optionally suggests/creates calendar events, and delivers the briefing as a formatted HTML message to Telegram.

<img src="https://raw.githubusercontent.com/renekrisk/emailassistant/main/hero.png" alt="Jarvis - Morning Briefing (placeholder)">

> Note: This repository currently has no LICENSE file. Add one if you wish to open-source this project.

Features
- Fetches recent Gmail messages (reads message bodies, extracts attachments, extracts text from PDFs).
- Fetches calendar events across calendars and deduplicates shared events.
- Uses an LLM to return a strict JSON summary of briefing items and suggested events.
- Optionally creates suggested events in your primary calendar.
- Sends a structured, HTML-formatted daily briefing to Telegram (supports chunking and basic HTML balancing).
- Easy interactive OAuth setup for Google APIs, plus headless/server friendly token injection.

Contents
- Quick start — clone, create virtualenv, install.
- Configuration — environment variables explained (see .env.example).
- Google OAuth — interactive setup and headless deployment.
- Running — one-off run and scheduled daily runs.
- Provider selection — Groq vs Gemini, API key notes.
- Architecture and file map.
- Troubleshooting and developer notes.

---

## Quick Start

1. Clone repository
   ```
   git clone https://github.com/renekrisk/emailassistant.git
   cd emailassistant
   ```

2. Create and activate a Python virtual environment (recommended)
   ```
   python -m venv .venv
   source .venv/bin/activate   # macOS / Linux
   .venv\Scripts\activate      # Windows (PowerShell)
   ```

3. Install dependencies
   ```
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. Copy the environment example and edit:
   ```
   cp .env.example .env
   ```
   Edit `.env` with your credentials and API keys (see Configuration below).

5. Perform Google OAuth setup (see below) or inject token for headless servers.

6. Run once to test:
   ```
   python main.py --once
   ```

7. Run as a scheduler (daily at 07:00 local time by default):
   ```
   python main.py --schedule
   ```
   Or specify time:
   ```
   python main.py --schedule --hour 7 --minute 30
   ```

---

## Configuration

Copy `.env.example` to `.env` and set the variables:

Example contents (from .env.example):
```
# Google APIs
GOOGLE_CREDENTIALS_PATH=./credentials.json
GOOGLE_TOKEN_PATH=./data/token.json

# AI Summarization
GEMINI_API_KEY=your_gemini_api_key_here

# Telegram Bot
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_CHAT_ID=your_chat_id_here

# Settings
TIMEZONE=Africa/Nairobi
SUMMARY_WINDOW_HOURS=24
```

Important variables:
- GOOGLE_CREDENTIALS_PATH — Path to the Google OAuth client secret JSON (downloaded from Google Cloud Console).
- GOOGLE_TOKEN_PATH — Where the assistant will store the OAuth token (default: data/token.json).
- GEMINI_API_KEY / GROQ_API_KEY — API key for your selected LLM provider.
- AI_PROVIDER — `groq` or `gemini` (defaults to `groq`).
- TELEGRAM_BOT_TOKEN & TELEGRAM_CHAT_ID — For sending the briefing to your Telegram chat.
- TIMEZONE — Timezone used by the scheduler (e.g. `Africa/Nairobi`).
- SUMMARY_WINDOW_HOURS — How far back to look for emails/events (default 24).

Note: The code reads environment variables via python-dotenv. Keep `.env` out of version control.

---

## Google OAuth Authentication

You must create credentials in Google Cloud Console for OAuth client (Desktop app) to allow Gmail and Calendar API access.

Required scopes (the app requests these):
- Gmail Read: https://www.googleapis.com/auth/gmail.readonly
- Calendar Read/Write: https://www.googleapis.com/auth/calendar

Steps:
1. In Google Cloud Console:
   - Create a new project (or use existing).
   - Enable Gmail API and Google Calendar API.
   - Create OAuth 2.0 credentials (Desktop app recommended for setup).
   - Download the JSON and place it at `./credentials.json` (or set GOOGLE_CREDENTIALS_PATH to the file path).

2. Run interactive setup:
   ```
   python setup_auth.py
   ```
   This will:
   - Launch a browser to authorize (desktop flow).
   - Save token to the path specified in GOOGLE_TOKEN_PATH (default: data/token.json).

3. If running on a headless server, you have two options:
   - Run setup_auth.py locally, copy the produced token (data/token.json) to the server.
   - Or use the entrypoint/base64 trick to inject token via an environment variable:
     - Base64-encode your token file:
       ```
       base64 data/token.json | tr -d '\n' > token.b64
       ```
     - On the server, set environment variable `GOOGLE_TOKEN_BASE64` to the base64 string and the provided entrypoint will decode it to `data/token.json` before starting:
       ```
       export GOOGLE_TOKEN_BASE64="$(cat token.b64)"
       ./entrypoint.sh
       ```

Security note: Keep tokens and client secrets private. Do not commit credentials to git.

---

## Running & Scheduling

- One-off run (useful for debugging):
  ```
  python main.py --once
  ```

- Start daily scheduling (uses APScheduler BlockingScheduler):
  ```
  python main.py --schedule
  ```
  You can override schedule time:
  ```
  python main.py --schedule --hour 7 --minute 0
  ```

- Container / startup script:
  The repository contains `entrypoint.sh` which:
  - Decodes `GOOGLE_TOKEN_BASE64` into `data/token.json` if present.
  - Starts the assistant in scheduled mode:
    ```
    ./entrypoint.sh
    ```

Notes:
- Logs are written to `assistant.log` (configured in main.py).
- Attachments are saved under `data/attachments` by default and are cleaned up after 7 days.

---

## AI Provider (Gemini vs Groq)

Jarvis supports two providers for the summarization step:

- Groq (preferred default in this repo): Uses Groq Llama 3.3. Requires `groq` package and a valid Groq API key in `GROQ_API_KEY`.
  - The code attempts to use `groq` first when `AI_PROVIDER=groq`.

- Google Gemini (fallback): Uses `google.generativeai` (note: this package is deprecated; models.txt mentions switching to `google.genai`).
  - Set `AI_PROVIDER=gemini` and provide `GEMINI_API_KEY`.

Behavior:
- The assistant will call an LLM to return strict JSON describing briefing_items and suggested_events.
- If the model output is invalid JSON, the code logs an error and returns a safe empty summary.

Developer note: models.txt indicates `google.generativeai` is deprecated. Consider migrating to `google.genai` or updating the summarizer logic if you choose Gemini.

---

## How it works (high-level)

1. main.py gets Settings and credentials.
2. Build Gmail and Calendar clients with Google credentials.
3. fetch_recent_emails reads messages, extracts bodies and attachments (PDF text extracted).
4. fetch_upcoming_events collects upcoming calendar events across calendars and deduplicates them.
5. summarize_emails_structured sends email batches + calendar context to the selected LLM and expects a strict JSON schema in return:
   - briefing_items (topic, details, action_items, related_calendar_event)
   - suggested_events (summary, start_time, end_time, location, description)
6. If suggested events exist, create_event attempts to add them to the primary calendar (with basic collision checks).
7. render_briefing converts structured JSON into HTML for Telegram and send_telegram_message posts it to Telegram.

---

## File Map (important files)

- main.py — Orchestrator and CLI (run-once or schedule).
- .env.example — Example environment variables and configuration.
- setup_auth.py — Interactive Google OAuth helper (saves token).
- entrypoint.sh — Startup script for headless deployment (decodes base64 token).
- app/config.py — Settings dataclass and env reading.
- app/google_auth.py — Google OAuth token management.
- app/gmail_client.py — Gmail API interactions, email parsing, attachment download.
- app/calendar_client.py — Calendar event fetching and event creation.
- app/summarize.py — LLM prompts and JSON parsing (Groq and Gemini support).
- app/notify.py — HTML rendering and Telegram send logic (with chunking).
- app/scheduler.py — APScheduler wrapper.
- requirements.txt — Python dependencies.

---

## Troubleshooting & Tips

- Token / OAuth errors:
  - Ensure `GOOGLE_CREDENTIALS_PATH` points to a valid OAuth client secret JSON.
  - If running headless, either copy `data/token.json` from a machine that completed setup or use `GOOGLE_TOKEN_BASE64`.
  - If you change scopes, delete `data/token.json` and re-run `setup_auth.py`.

- Telegram errors:
  - Verify `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
  - `assistant.log` will show response text if Telegram returns an error.

- LLM JSON parse errors:
  - Summarizer expects exact JSON. If the LLM wraps in markdown code fences or text, the code tries to strip common fences for Gemini but errors can still occur.
  - Lower temperature and stricter prompt helps; summarize.py already uses low temperature for Groq.

- Dependencies:
  - `google.generativeai` is present in requirements.txt but is deprecated. If using Gemini, you may need to upgrade to the recommended `google.genai` and update summarize.py accordingly.
  - Groq usage requires the `groq` package and model availability.

- Attachment parsing:
  - PDFs are read using PyPDF2, extracting up to a configured number of characters. OCR is not performed; PDFs with only scans will yield no text.

- Logs:
  - `assistant.log` contains runtime logs. Use this for debugging exceptions and seeing AI errors.

---

## Development Notes & Suggestions

- If you plan to develop further:
  - Add tests around summarizer prompt/response parsing.
  - Consider adding a retry/backoff strategy for API calls.
  - Improve JSON validation/schema checking (e.g., pydantic) in summarize.py.
  - Migrate from `google.generativeai` -> `google.genai` if using Gemini.
  - Add a configuration UI or CLI to manage `TIMEZONE`, `SUMMARY_WINDOW_HOURS`, and `AI_PROVIDER`.

---

## Security & Privacy

- The assistant reads your emails and calendar events locally (or wherever you run it). Treat it as sensitive software:
  - Keep `credentials.json`, `data/token.json`, and `.env` out of version control.
  - Use secure storage for API keys.
  - If running on a public server, use proper firewalling and run under a dedicated user.
  - Telegram messages will be sent to the configured chat; ensure the chat is private.

---

## Example Commands

- Install deps:
  ```
  pip install -r requirements.txt
  ```

- Interactive auth (desktop):
  ```
  python setup_auth.py
  ```

- Test run:
  ```
  python main.py --once
  ```

- Schedule daily at 7:00:
  ```
  python main.py --schedule --hour 7 --minute 0
  ```

- Headless token injection (example, create token.b64 locally):
  ```
  base64 data/token.json > token.b64
  # set GOOGLE_TOKEN_BASE64 in your environment to contents of token.b64
  export GOOGLE_TOKEN_BASE64="$(cat token.b64)"
  ./entrypoint.sh
  ```

---

## Known Limitations

- JSON-only responses rely on LLM compliance; occasional parse failures may happen.
- No built-in retry/backoff for all APIs.
- The Gemini client used in this repo (`google.generativeai`) is deprecated per models.txt — migration may be required.
- Timezone handling for event creation assumes UTC in create_event (see calendar_client.py); you may want to adapt timeZone per user settings.

---

## Contributing

Contributions are welcome. Suggested first tasks:
- Add a LICENSE file (e.g., MIT).
- Add tests and CI.
- Replace deprecated Gemini client with new official client.
- Harden JSON schema validation and add a schema validator.

---

If you want, I can:
- Generate a minimal Dockerfile and docker-compose snippet that uses entrypoint.sh.
- Add a GitHub Actions workflow template for running tests.
- Convert the summarizer to use a schema validator (pydantic) and offer a sample test harness.