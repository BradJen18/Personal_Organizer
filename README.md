## Personal Organizer

This is a safe conversational personal organizer built with LangChain and
Google Gemini. Conversation history stays in memory. The central tool
The central tool allow-list and all Google service tools live in `tools.py`;
OAuth credential handling remains in `google_auth.py`.
Gmail is read-only. Calendar events and Google Tasks can be created after an
explicit confirmation step; the agent does not delete data.

### Setup

1. Create a Google AI API key.
2. Copy `.env.example` to `.env` and set `GOOGLE_API_KEY`.
3. Run `uv run main.py` (or `uv run personal-organizer`).

### To run on desktop

1. Press Windows `key + R`.
2. Type cmd and press `Enter`.
3. Paste this command:
    cd /d "C:\Users\jense\Desktop\Fall 2026\AI Agent\Personal_Organizer" && .venv\Scripts\python.exe desktop_app.py
4. Press `Enter`
