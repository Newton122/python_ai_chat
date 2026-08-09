# Python AI Chat

A lightweight web chatbot project powered by Google Gemini, with extra tools for currency conversion and review sentiment analysis.

## Features

- **Web Chatbot** — multi-turn conversation UI with history
- **Currency Converter** — natural-language currency conversion
- **Review Analyzer** — sentiment + rating analysis for text reviews

## Tech Stack

- Python 3.12
- Starlette + Uvicorn (web server)
- Google GenAI SDK (`google-genai`)
- Pydantic (review analysis model)

## Setup

```bash
# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install google-genai starlette uvicorn python-dotenv
```

## Configuration

Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_key_here
```

You can get a key from [Google AI Studio](https://aistudio.google.com/app/apikey).

## Run

```bash
uvicorn chatbot_web:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your browser.

## Project Structure

```
chatbot_web.py          # Main web app + frontend
chatbot_app.py          # Console chatbot
chatbot.ipynb           # Notebook-based chatbot experiments
exchange_rate_chatbot.py # Currency conversion helpers
review_analysis.py      # Pydantic review analysis model
run_review_analysis.py  # Review analysis runner
```
