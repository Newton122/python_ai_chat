import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse
from starlette.routing import Route
from starlette.middleware.sessions import SessionMiddleware
import sys

# Ensure local project folder is on sys.path so helper modules import correctly
sys.path.insert(0, str(Path(__file__).resolve().parent))

base_dir = Path(__file__).resolve().parent.parent
load_dotenv(base_dir / ".env")
API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
MODEL_NAME = os.getenv("GENAI_MODEL", "models/gemini-2.5-flash")
SESSION_SECRET = os.getenv("SESSION_SECRET", "change-this-secret")

if not API_KEY:
    raise RuntimeError(
        "No API key found. Set GEMINI_API_KEY or GOOGLE_API_KEY in your .env file."
    )

client = genai.Client(api_key=API_KEY)

# Optional integrations from the local project
try:
  from exchange_rate_chatbot import parse_currency_query, get_exchange_rate
except Exception:
  parse_currency_query = None
  get_exchange_rate = None

try:
  from run_review_analysis import analyze_review as analyze_review_fn
  from run_review_analysis import mock_model_response as mock_review_mock
except Exception:
  analyze_review_fn = None
  mock_review_mock = None

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Newton Web Chatbot</title>
    <style>
      body { font-family: Arial, sans-serif; background: #f4f6fb; color: #1f2937; margin: 0; padding: 0; }
      .container { max-width: 900px; margin: 0 auto; padding: 24px; }
      h1 { margin-bottom: 4px; }
      p.description { margin-top: 0; color: #475569; }
      .chat-window { background: #ffffff; border-radius: 16px; box-shadow: 0 16px 40px rgba(15, 23, 42, 0.08); padding: 20px; min-height: 360px; }
      .message { margin-bottom: 18px; }
      .message.user { text-align: right; }
      .message .bubble { display: inline-block; padding: 14px 18px; border-radius: 18px; max-width: 80%; white-space: pre-wrap; }
      .message.user .bubble { background: #0b69ff; color: white; border-bottom-right-radius: 4px; }
      .message.bot .bubble { background: #f1f5f9; color: #0f172a; border-bottom-left-radius: 4px; }
      .controls { margin-top: 16px; display: flex; gap: 12px; flex-wrap: wrap; }
      .controls input { flex: 1; padding: 12px 14px; border: 1px solid #cbd5e1; border-radius: 12px; font-size: 16px; }
      .controls button { padding: 12px 20px; border: none; border-radius: 12px; font-size: 16px; cursor: pointer; }
      .controls button.send { background: #0b69ff; color: white; }
      .controls button.clear { background: #e2e8f0; color: #0f172a; }
      .footer { margin-top: 20px; color: #64748b; font-size: 14px; }
    </style>
  </head>
  <body>
    <div class="container">
      <h1>Newton Web Chatbot</h1>
      <p class="description">A simple web chatbot using Gemini and Starlette. Type your message and click Send.</p>
      <div class="chat-window" id="chat-window"></div>
      <div class="controls">
        <select id="mode-select">
          <option value="chat">Chat</option>
          <option value="convert">Currency Convert</option>
          <option value="review">Analyze Review</option>
        </select>
        <input id="message-input" type="text" placeholder="Write a message..." autocomplete="off" />
        <button class="send" id="send-button">Send</button>
        <button class="clear" id="clear-button">Clear</button>
      </div>
      <div class="footer">Running with model: {model}</div>
    </div>
    <script>
      const chatWindow = document.getElementById('chat-window');
      const messageInput = document.getElementById('message-input');
      const sendButton = document.getElementById('send-button');
      const clearButton = document.getElementById('clear-button');

      function renderMessage(role, text) {
        const wrapper = document.createElement('div');
        wrapper.className = 'message ' + (role === 'user' ? 'user' : 'bot');
        const bubble = document.createElement('div');
        bubble.className = 'bubble';
        bubble.textContent = text;
        wrapper.appendChild(bubble);
        chatWindow.appendChild(wrapper);
        chatWindow.scrollTop = chatWindow.scrollHeight;
      }

      async function loadHistory() {
        const response = await fetch('/api/history');
        const data = await response.json();
        chatWindow.innerHTML = '';
        data.history.forEach(turn => renderMessage(turn.role, turn.text));
      }

      async function sendMessage() {
        const message = messageInput.value.trim();
        const mode = document.getElementById('mode-select').value;
        if (!message) return;
        sendButton.disabled = true;
        let endpoint = '/api/chat';
        let body = { message };
        if (mode === 'convert') {
          endpoint = '/api/convert';
          body = { message };
        } else if (mode === 'review') {
          endpoint = '/api/analyze_review';
          body = { review: message };
        }

        const response = await fetch(endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        });
        sendButton.disabled = false;
        if (!response.ok) {
          const error = await response.text();
          alert('Error: ' + error);
          return;
        }
        const data = await response.json();
        messageInput.value = '';
        loadHistory();

        if (mode === 'review' && data.analysis) {
          renderMessage('bot', JSON.stringify(data.analysis, null, 2));
        } else if (mode === 'convert' && data.result_text) {
          renderMessage('bot', data.result_text);
        }
      }

      async function clearChat() {
        const response = await fetch('/api/clear', { method: 'POST' });
        if (response.ok) {
          chatWindow.innerHTML = '';
        }
      }

      sendButton.addEventListener('click', sendMessage);
      messageInput.addEventListener('keydown', event => {
        if (event.key === 'Enter') {
          event.preventDefault();
          sendMessage();
        }
      });
      clearButton.addEventListener('click', clearChat);
      loadHistory();
    </script>
  </body>
</html>
""".replace("{model}", MODEL_NAME)


def build_history(session_history):
    return [
        {"role": turn["role"], "parts": [{"text": turn["text"]}]}
        for turn in session_history
    ]

async def homepage(request):
    return HTMLResponse(HTML_PAGE)

async def get_history(request):
    history = request.session.get("history", [])
    return JSONResponse({"history": history})

async def chat(request):
    payload = await request.json()
    message = payload.get("message", "").strip()
    if not message:
        return JSONResponse({"error": "Message is required."}, status_code=400)

    session_history = request.session.get("history", [])
    chat = client.chats.create(model=MODEL_NAME, history=build_history(session_history))

    try:
        response = chat.send_message(message)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=500)

    answer = response.text or ""
    session_history.append({"role": "user", "text": message})
    session_history.append({"role": "model", "text": answer})
    request.session["history"] = session_history
    return JSONResponse({"answer": answer, "history": session_history})


async def convert(request):
    payload = await request.json()
    message = payload.get("message", "").strip()
    if not message:
        return JSONResponse({"error": "Message is required."}, status_code=400)

    if parse_currency_query is None or get_exchange_rate is None:
        return JSONResponse({"error": "Currency conversion support not available."}, status_code=500)

    parsed = parse_currency_query(message)
    if not parsed:
        return JSONResponse({"error": "Could not parse currency query. Use format like '100 USD to EUR'."}, status_code=400)

    try:
        result = get_exchange_rate(parsed["from_currency"], parsed["to_currency"], parsed["amount"])
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=500)

    session_history = request.session.get("history", [])
    result_text = f"{result['amount']} {result['from']} = {result['result']:.4f} {result['to']} (rate: 1 {result['from']} = {result['rate']:.6f} {result['to']})"
    session_history.append({"role": "user", "text": message})
    session_history.append({"role": "model", "text": result_text})
    request.session["history"] = session_history
    return JSONResponse({"result": result, "result_text": result_text, "history": session_history})


async def analyze_review(request):
    payload = await request.json()
    review = payload.get("review", "").strip()
    if not review:
        return JSONResponse({"error": "Review text is required."}, status_code=400)

    if analyze_review_fn is None:
        return JSONResponse({"error": "Review analysis not available."}, status_code=500)

    try:
        analysis = analyze_review_fn(review)
    except Exception as exc:
      # If the model fails (quota or API error), fall back to a local mock if available
      if mock_review_mock is not None:
        try:
          json_text = mock_review_mock(review)
          import json as _json
          data = _json.loads(json_text)
          # Build a lightweight analysis dict to return
          analysis_dict = data
        except Exception:
          return JSONResponse({"error": str(exc)}, status_code=500)
      else:
        return JSONResponse({"error": str(exc)}, status_code=500)

    # If we already created analysis_dict from mock, skip conversion
    if 'analysis_dict' not in locals():
      # Convert pydantic model to plain dict
      if hasattr(analysis, "model_dump"):
        analysis_dict = analysis.model_dump()
      elif hasattr(analysis, "dict"):
        analysis_dict = analysis.dict()
      else:
        analysis_dict = dict(analysis)

    session_history = request.session.get("history", [])
    session_history.append({"role": "user", "text": review})
    summary_text = f"Review analysis: {analysis_dict.get('sentiment')} ({analysis_dict.get('rating')})"
    session_history.append({"role": "model", "text": summary_text})
    request.session["history"] = session_history
    return JSONResponse({"analysis": analysis_dict, "history": session_history})

async def clear(request):
    request.session["history"] = []
    return JSONResponse({"cleared": True})

app = Starlette(
    debug=True,
    routes=[
        Route("/", homepage),
        Route("/api/history", get_history),
        Route("/api/chat", chat, methods=["POST"]),
      Route("/api/convert", convert, methods=["POST"]),
      Route("/api/analyze_review", analyze_review, methods=["POST"]),
        Route("/api/clear", clear, methods=["POST"]),
    ],
)

app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET)
