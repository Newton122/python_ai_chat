# AI_prac Chatbot & Exchange/Review Projects

This folder contains a small set of tools and a web app demonstrating:

- A Starlette-based chatbot web app (`chatbot_web.py`) with routes for:
  - `/api/chat` — AI chat (via Google GenAI client)
  - `/api/convert` — currency conversion (uses `open.er-api.com` rates)
  - `/api/analyze_review` — review analysis (uses model if available, falls back to mock)
- A console exchange-rate chatbot (`exchange_rate_chatbot.py`) with helper functions
- A Pydantic model for review analysis (`review_analysis.py`)
- A console runner that validates review analysis (`run_review_analysis.py`)

Quick start (from repository root `/home/newton/Desktop/Club_AI`):

1. Activate your virtual environment (example):

```bash
source "Machine Learning/.venv/bin/activate"
```

2. Start the web app (we used port `8010`):

```bash
"Machine Learning/.venv/bin/python" -m uvicorn "Machine Learning.AI_prac.chatbot_web:app" --host 127.0.0.1 --port 8010 --reload
```

Open `http://127.0.0.1:8010` in your browser.

3. Run the console review analyzer (mock mode if no API available):

```bash
"Machine Learning/.venv/bin/python" "Machine Learning/AI_prac/run_review_analysis.py"
```

Files of interest

- `chatbot_web.py` — Web app and frontend HTML/JS
- `exchange_rate_chatbot.py` — Currency parse + rate helper (uses free `open.er-api.com`)
- `review_analysis.py` — `ReviewAnalysis` Pydantic model
- `run_review_analysis.py` — Console runner that validates model outputs

Notes

- If you have a valid Gemini/GenAI API key in the repo `.env` (`GEMINI_API_KEY` or `GOOGLE_API_KEY`), the app will attempt to use it for AI responses. If you hit quota limits, the review analysis endpoint falls back to a local mock.
- The exchange-rate provider used (`open.er-api.com`) does not require an API key.

If you want, I can:

- Improve the frontend presentation for review results (friendly cards instead of raw JSON)
- Add unit tests for the helpers
- Create a small deployment script or Dockerfile

Tell me which next step you want me to take.