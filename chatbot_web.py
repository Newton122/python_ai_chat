import os
import sqlite3
import json
import re
import io
import uuid
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from google import genai
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Route
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.cors import CORSMiddleware
import requests
from bs4 import BeautifulSoup
from fpdf import FPDF
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

base_dir = Path(__file__).resolve().parent.parent
load_dotenv(base_dir / ".env")
API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
MODEL_NAME = os.getenv("GENAI_MODEL", "models/gemini-2.5-flash")
SESSION_SECRET = os.getenv("SESSION_SECRET", "change-this-secret")
DB_PATH = os.getenv("DB_PATH", str(Path(__file__).resolve().parent / "app_data.db"))

if not API_KEY:
    raise RuntimeError(
        "No API key found. Set GEMINI_API_KEY or GOOGLE_API_KEY in your .env file."
    )

client = genai.Client(api_key=API_KEY)

# Optional integrations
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

# ==================== DATABASE ====================

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            content TEXT NOT NULL,
            prediction TEXT NOT NULL,
            confidence REAL NOT NULL,
            risk_level TEXT NOT NULL,
            key_terms TEXT,
            explanation TEXT,
            sources TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            user_agent TEXT,
            ip_address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def save_analysis(title, content, prediction, confidence, risk_level, key_terms, explanation, sources):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO analyses (title, content, prediction, confidence, risk_level, key_terms, explanation, sources)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (title, content, prediction, confidence, risk_level, json.dumps(key_terms), json.dumps(explanation), json.dumps(sources)))
    conn.commit()
    conn.close()

def get_recent_analyses(limit=20):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT title, prediction, confidence, risk_level, created_at FROM analyses
        ORDER BY created_at DESC LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows

def get_dashboard_stats():
    conn = get_db()
    cur = conn.cursor()
    
    cur.execute("SELECT COUNT(*) as total FROM analyses")
    total = cur.fetchone()[0]
    
    cur.execute("SELECT prediction, COUNT(*) as count FROM analyses GROUP BY prediction")
    predictions = {r[0]: r[1] for r in cur.fetchall()}
    
    cur.execute("SELECT AVG(confidence) as avg_conf FROM analyses")
    avg_confidence = cur.fetchone()[0] or 0
    
    cur.execute("SELECT COUNT(DISTINCT session_id) as users FROM chat_messages")
    unique_users = cur.fetchone()[0] or 0
    
    cur.execute("""
        SELECT strftime('%Y-%m-%d', created_at) as date, COUNT(*) as count
        FROM analyses
        WHERE created_at >= date('now', '-7 days')
        GROUP BY date ORDER BY date
    """)
    weekly = [dict(zip(['date', 'count'], r)) for r in cur.fetchall()]
    
    conn.close()
    return {
        "total_analyses": total,
        "predictions": predictions,
        "avg_confidence": round(avg_confidence, 4),
        "unique_users": unique_users,
        "weekly_activity": weekly
    }

def record_session(request):
    session_id = request.session.get("session_id")
    if not session_id:
        session_id = str(uuid.uuid4())
        request.session["session_id"] = session_id
    return session_id

def save_chat_message(session_id, role, content):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO chat_messages (session_id, role, content) VALUES (?, ?, ?)
    """, (session_id, role, content))
    conn.commit()
    conn.close()

# ==================== SCRAPING & ANALYSIS ====================

def scrape_url(url: str) -> str:
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        for script in soup(["script", "style", "nav", "footer", "header"]):
            script.decompose()
        text = soup.get_text(separator=' ', strip=True)
        text = re.sub(r'\s+', ' ', text)
        return text[:8000]
    except Exception as e:
        raise Exception(f"Failed to scrape URL: {str(e)}")

def extract_key_terms(text: str, num_terms=10) -> list:
    words = re.findall(r'\b[A-Za-z]{4,}\b', text.lower())
    stop_words = {'this', 'that', 'with', 'from', 'they', 'have', 'would', 'could', 'should', 'about', 'which', 'their', 'there', 'being', 'some', 'more', 'most', 'other', 'into', 'than', 'them', 'then', 'these', 'those', 'what', 'when', 'where', 'while', 'also', 'just', 'very', 'much', 'many', 'well', 'back', 'even', 'still', 'only', 'over', 'such', 'after', 'before', 'between', 'under', 'again', 'further', 'once', 'here', 'there', 'where', 'why', 'how', 'all', 'any', 'both', 'each', 'few', 'more', 'most', 'other', 'some', 'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so', 'than', 'too', 'very', 'can', 'will', 'just', 'don', 'should', 'now'}
    filtered = [w for w in words if w not in stop_words and len(w) > 3]
    freq = {}
    for w in filtered:
        freq[w] = freq.get(w, 0) + 1
    sorted_terms = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:num_terms]
    return [t[0] for t in sorted_terms]

def analyze_with_gemini(text: str, title: str = "") -> dict:
    try:
        prompt = f"""Analyze the following article text for truthfulness and credibility.

Title: {title}

Text: {text[:4000]}

Provide a JSON response with:
1. "prediction": "True News" or "Likely Fake"
2. "confidence": float between 0 and 1
3. "key_terms": list of 5-10 important terms found in the text
4. "explanation": list of 3-5 bullet points explaining why the article is likely true or fake
5. "related_links": list of 2-3 hypothetical related search topics (not real URLs, just search terms)

Be objective and analytical."""
        
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config={"response_mime_type": "application/json"}
        )
        
        text_resp = response.text or "{}"
        if "```json" in text_resp:
            text_resp = text_resp.split("```json")[1].split("```")[0].strip()
        elif "```" in text_resp:
            text_resp = text_resp.split("```")[1].split("```")[0].strip()
        
        data = json.loads(text_resp)
        return {
            "prediction": data.get("prediction", "Unknown"),
            "confidence": float(data.get("confidence", 0.5)),
            "key_terms": data.get("key_terms", []),
            "explanation": data.get("explanation", []),
            "related_links": data.get("related_links", [])
        }
    except Exception as e:
        print(f"Gemini analysis failed: {e}")
        return {
            "prediction": "Unknown",
            "confidence": 0.5,
            "key_terms": extract_key_terms(text),
            "explanation": [f"Analysis error: {str(e)}"],
            "related_links": []
        }

def generate_pdf(title, prediction, confidence, risk_level, key_terms, explanation, sources, content_preview):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    
    pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 10, "Article Analysis Report", ln=True, align="C")
    pdf.ln(5)
    
    pdf.set_font("Arial", "", 10)
    pdf.cell(0, 6, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", ln=True)
    pdf.cell(0, 6, f"Model: {MODEL_NAME}", ln=True)
    pdf.ln(5)
    
    pdf.set_font("Arial", "B", 14)
    pdf.cell(0, 10, f"Title: {title[:80]}", ln=True)
    pdf.ln(3)
    
    pdf.set_fill_color(230, 230, 230)
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, f"Prediction: {prediction}", ln=True)
    pdf.set_font("Arial", "", 11)
    pdf.cell(0, 8, f"Confidence: {confidence*100:.1f}%   |   Risk Level: {risk_level}", ln=True)
    pdf.ln(5)
    
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, "Key Terms Found:", ln=True)
    pdf.set_font("Arial", "", 10)
    for term in key_terms[:10]:
        pdf.cell(0, 6, f"- {term}", ln=True)
    pdf.ln(3)
    
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, "Explanation:", ln=True)
    pdf.set_font("Arial", "", 10)
    for item in explanation[:10]:
        pdf.multi_cell(0, 6, f"- {item}")
    pdf.ln(3)
    
    if sources:
        pdf.set_font("Arial", "B", 12)
        pdf.cell(0, 10, "Related Sources:", ln=True)
        pdf.set_font("Arial", "", 10)
        for src in sources[:5]:
            pdf.multi_cell(0, 6, f"- {src}")
    
    pdf.add_page()
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, "Content Preview:", ln=True)
    pdf.set_font("Arial", "", 9)
    preview = content_preview[:2000] if content_preview else ""
    pdf.multi_cell(0, 5, preview)
    
    return bytes(pdf.output())

# ==================== FAQ ====================

FAQ_ITEMS = [
    {
        "question": "How does the article analyzer work?",
        "answer": "It scrapes the article from the provided URL (or uses pasted text), then uses AI analysis to determine if the content appears true or fake, along with a confidence score and key terms."
    },
    {
        "question": "Is the analysis 100% accurate?",
        "answer": "No. AI-based analysis provides an indicator, not a definitive fact-check. Always verify important claims with multiple trusted sources."
    },
    {
        "question": "What data is stored?",
        "answer": "We store analysis results (title, prediction, confidence, key terms) locally to power the dashboard. No personal data is collected."
    },
    {
        "question": "Can I download the analysis report?",
        "answer": "Yes. After analyzing an article, click the 'Download PDF' button to get a formatted report."
    },
    {
        "question": "What does 'Confidence' mean?",
        "answer": "Confidence is a 0-100% score indicating how certain the model is about its prediction. Higher confidence means stronger signals were detected."
    },
    {
        "question": "What are 'Key Terms'?",
        "answer": "These are the most frequently mentioned and significant words/phrases in the article that help characterize its topic and claims."
    },
    {
        "question": "How can I tell if an article is fake?",
        "answer": "Look for: excessive emotional language, lack of credible sources, clickbait headlines, poor grammar, and check if other reputable outlets report the same story."
    },
    {
        "question": "Do you support multiple languages?",
        "answer": "Currently the analyzer works best with English content. Other languages may produce less accurate results."
    }
]

# ==================== FRONTEND ====================

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>AI Chat & News Analyzer</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #f8fafc; color: #1e293b; margin: 0; }
  .container { max-width: 1100px; margin: 0 auto; padding: 24px; }
  header { background: #0f172a; color: white; padding: 16px 0; }
  header .container { display: flex; align-items: center; justify-content: space-between; }
  header h1 { margin: 0; font-size: 1.25rem; }
  nav { display: flex; gap: 12px; }
  nav button { background: transparent; border: 1px solid #334155; color: #e2e8f0; padding: 8px 14px; border-radius: 8px; cursor: pointer; font-size: 0.9rem; }
  nav button.active { background: #3b82f6; border-color: #3b82f6; color: white; }
  .card { background: white; border-radius: 16px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); padding: 24px; margin-bottom: 24px; }
  .grid { display: grid; gap: 16px; }
  .grid-2 { grid-template-columns: 1fr 1fr; }
  @media (max-width: 768px) { .grid-2 { grid-template-columns: 1fr; } }
  input, textarea, select { width: 100%; padding: 12px; border: 1px solid #cbd5e1; border-radius: 12px; font-size: 1rem; }
  textarea { resize: vertical; min-height: 140px; }
  button.primary { background: #2563eb; color: white; border: none; padding: 12px 24px; border-radius: 12px; cursor: pointer; font-size: 1rem; }
  button.primary:disabled { opacity: 0.6; cursor: not-allowed; }
  button.secondary { background: #e2e8f0; color: #1e293b; border: none; padding: 10px 18px; border-radius: 10px; cursor: pointer; }
  .chat-window { background: #ffffff; border-radius: 16px; padding: 20px; min-height: 320px; max-height: 500px; overflow-y: auto; border: 1px solid #e2e8f0; }
  .message { margin-bottom: 14px; }
  .message.user { text-align: right; }
  .message .bubble { display: inline-block; padding: 12px 16px; border-radius: 16px; max-width: 80%; white-space: pre-wrap; text-align: left; }
  .message.user .bubble { background: #2563eb; color: white; border-bottom-right-radius: 4px; }
  .message.bot .bubble { background: #f1f5f9; color: #0f172a; border-bottom-left-radius: 4px; }
  .controls { margin-top: 12px; display: flex; gap: 10px; }
  .badge { display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; }
  .badge.true { background: #dcfce7; color: #166534; }
  .badge.fake { background: #fee2e2; color: #991b1b; }
  .badge.unknown { background: #f1f5f9; color: #475569; }
  .progress { height: 8px; background: #e2e8f0; border-radius: 999px; overflow: hidden; }
  .progress > div { height: 100%; background: #2563eb; width: 0%; transition: width 0.3s; }
  .result-section { margin-top: 16px; padding: 16px; background: #f8fafc; border-radius: 12px; border: 1px solid #e2e8f0; }
  .result-section h4 { margin: 0 0 8px 0; font-size: 0.95rem; color: #334155; }
  .term { display: inline-block; background: #dbeafe; color: #1e40af; padding: 4px 10px; border-radius: 999px; margin: 4px; font-size: 0.85rem; }
  .link-item { color: #2563eb; text-decoration: none; }
  .link-item:hover { text-decoration: underline; }
  table { width: 100%; border-collapse: collapse; }
  th, td { text-align: left; padding: 10px; border-bottom: 1px solid #e2e8f0; }
  th { color: #64748b; font-weight: 600; font-size: 0.85rem; }
  .faq-item { border-bottom: 1px solid #e2e8f0; padding: 14px 0; }
  .faq-item summary { cursor: pointer; font-weight: 600; color: #0f172a; }
  .faq-item p { margin: 8px 0 0; color: #475569; }
  .hidden { display: none; }
  .tab-content { display: none; }
  .tab-content.active { display: block; }
  .error { color: #dc2626; background: #fef2f2; padding: 10px; border-radius: 10px; margin-top: 10px; }
  .success { color: #166534; background: #f0fdf4; padding: 10px; border-radius: 10px; margin-top: 10px; }
</style>
</head>
<body>
<header>
  <div class="container">
    <h1>AI Chat & News Analyzer</h1>
    <nav>
      <button data-tab="chat" class="active">Chat</button>
      <button data-tab="analyze">Analyze</button>
      <button data-tab="faq">FAQ</button>
      <button data-tab="dashboard">Dashboard</button>
    </nav>
  </div>
</header>

<div class="container">
  <!-- Chat Tab -->
  <div id="tab-chat" class="tab-content active">
    <div class="card">
      <h2>Chat</h2>
      <p class="description">Chat with the AI assistant. Ask anything.</p>
      <div class="chat-window" id="chat-window"></div>
      <div class="controls">
        <input id="chat-input" type="text" placeholder="Type a message..." autocomplete="off" />
        <button class="primary" id="chat-send">Send</button>
        <button class="secondary" id="chat-clear">Clear</button>
      </div>
      <div class="controls" style="margin-top:8px;">
        <select id="chat-mode">
          <option value="chat">Chat</option>
          <option value="convert">Currency Convert</option>
          <option value="review">Analyze Review</option>
        </select>
      </div>
    </div>
  </div>

  <!-- Analyze Tab -->
  <div id="tab-analyze" class="tab-content">
    <div class="card">
      <h2>Article Analyzer</h2>
      <p class="description">Paste an article text or URL to check for truthfulness, confidence, key terms, and more.</p>
      <form id="analyze-form" class="grid grid-2">
        <div>
          <label style="font-weight:600;font-size:0.9rem;">Article URL</label>
          <input id="analyze-url" type="url" placeholder="https://example.com/news/article" />
        </div>
        <div>
          <label style="font-weight:600;font-size:0.9rem;">Title</label>
          <input id="analyze-title" type="text" placeholder="Enter article title..." />
        </div>
        <div style="grid-column: 1 / -1;">
          <label style="font-weight:600;font-size:0.9rem;">Article Text</label>
          <textarea id="analyze-text" placeholder="Paste the full article text here..."></textarea>
        </div>
        <div style="grid-column: 1 / -1;">
          <button type="submit" class="primary" id="analyze-btn">Analyze Article</button>
          <button type="button" class="secondary" id="analyze-clear" style="margin-left:8px;">Clear</button>
        </div>
      </form>
      <div id="analyze-error" class="error hidden"></div>
      <div id="analyze-loading" class="hidden" style="margin-top:12px;">Analyzing... please wait.</div>
    </div>

    <div id="analyze-result" class="hidden">
      <div class="card">
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;">
          <div>
            <span class="badge" id="result-badge">Unknown</span>
            <span style="margin-left:10px;font-weight:600;" id="result-confidence"></span>
          </div>
          <button class="secondary" id="download-pdf">Download PDF</button>
        </div>
        <div class="progress" style="margin-top:12px;"><div id="confidence-bar"></div></div>
        
        <div class="result-section">
          <h4>Key Terms Found</h4>
          <div id="result-terms"></div>
        </div>

        <div class="result-section">
          <h4>Explanation</h4>
          <ul id="result-explanation" style="margin:0;padding-left:18px;color:#334155;"></ul>
        </div>

        <div class="result-section">
          <h4>Related Links / Topics</h4>
          <div id="result-links"></div>
        </div>

        <div class="result-section">
          <h4>Scraped Source Info</h4>
          <p id="result-source" style="color:#475569;font-size:0.9rem;"></p>
        </div>
      </div>
    </div>
  </div>

  <!-- FAQ Tab -->
  <div id="tab-faq" class="tab-content">
    <div class="card">
      <h2>Frequently Asked Questions</h2>
      <div id="faq-list"></div>
    </div>
  </div>

  <!-- Dashboard Tab -->
  <div id="tab-dashboard" class="tab-content">
    <div class="card">
      <h2>Dashboard</h2>
      <p class="description">Usage statistics and recent analyses.</p>
      <div class="grid grid-2" id="dashboard-stats"></div>
      <div style="margin-top:20px;">
        <h3>Recent Analyses</h3>
        <table>
          <thead><tr><th>Title</th><th>Prediction</th><th>Confidence</th><th>Risk</th><th>Date</th></tr></thead>
          <tbody id="dashboard-table"></tbody>
        </table>
      </div>
    </div>
  </div>
</div>

<script>
  const API_URL = window.location.origin;

  function $(id) { return document.getElementById(id); }

  function showTab(name) {
    document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
    document.querySelectorAll('nav button').forEach(el => el.classList.remove('active'));
    $('tab-' + name).classList.add('active');
    document.querySelector(`nav button[data-tab="${name}"]`).classList.add('active');
    if (name === 'dashboard') loadDashboard();
    if (name === 'faq') loadFaq();
  }

  document.querySelectorAll('nav button').forEach(btn => {
    btn.addEventListener('click', () => showTab(btn.dataset.tab));
  });

  // Chat
  function renderMessage(role, text) {
    const w = document.createElement('div');
    w.className = 'message ' + (role === 'user' ? 'user' : 'bot');
    const b = document.createElement('div');
    b.className = 'bubble';
    b.textContent = text;
    w.appendChild(b);
    document.getElementById('chat-window').appendChild(w);
    document.getElementById('chat-window').scrollTop = document.getElementById('chat-window').scrollHeight;
  }

  async function loadChatHistory() {
    const res = await fetch(API_URL + '/api/history');
    const data = await res.json();
    const win = document.getElementById('chat-window');
    win.innerHTML = '';
    data.history.forEach(t => renderMessage(t.role, t.text));
  }

  async function sendChat() {
    const input = document.getElementById('chat-input');
    const mode = document.getElementById('chat-mode').value;
    const message = input.value.trim();
    if (!message) return;
    renderMessage('user', message);
    input.value = '';
    const endpoint = mode === 'convert' ? '/api/convert' : mode === 'review' ? '/api/analyze_review' : '/api/chat';
    const body = mode === 'review' ? { review: message } : { message };
    const res = await fetch(endpoint, { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) });
    if (!res.ok) { const err = await res.text(); renderMessage('bot', 'Error: ' + err); return; }
    const data = await res.json();
    if (mode === 'review' && data.analysis) renderMessage('bot', JSON.stringify(data.analysis, null, 2));
    else if (mode === 'convert' && data.result_text) renderMessage('bot', data.result_text);
    else renderMessage('bot', data.answer || data.result_text || 'Done');
    loadChatHistory();
  }

  document.getElementById('chat-send').addEventListener('click', sendChat);
  document.getElementById('chat-clear').addEventListener('click', async () => {
    await fetch(API_URL + '/api/clear', { method: 'POST' });
    document.getElementById('chat-window').innerHTML = '';
  });
  document.getElementById('chat-input').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); sendChat(); } });
  loadChatHistory();

  // Analyze
  let lastAnalysis = null;

  document.getElementById('analyze-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const url = document.getElementById('analyze-url').value.trim();
    const title = document.getElementById('analyze-title').value.trim();
    const text = document.getElementById('analyze-text').value.trim();
    if (!text && !url) { showError('Please enter article text or a URL.'); return; }
    hideError();
    document.getElementById('analyze-loading').classList.remove('hidden');
    document.getElementById('analyze-btn').disabled = true;
    try {
      const res = await fetch(API_URL + '/api/analyze', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({ url, title, text })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Analysis failed');
      lastAnalysis = data;
      showResult(data);
    } catch (err) {
      showError(err.message);
    } finally {
      document.getElementById('analyze-loading').classList.add('hidden');
      document.getElementById('analyze-btn').disabled = false;
    }
  });

  document.getElementById('analyze-clear').addEventListener('click', () => {
    document.getElementById('analyze-form').reset();
    document.getElementById('analyze-result').classList.add('hidden');
    lastAnalysis = null;
  });

  function showResult(data) {
    const badge = document.getElementById('result-badge');
    badge.textContent = data.prediction || 'Unknown';
    badge.className = 'badge ' + ((data.prediction || '').includes('True') ? 'true' : (data.prediction || '').includes('Fake') ? 'fake' : 'unknown');
    document.getElementById('result-confidence').textContent = (data.confidence * 100).toFixed(1) + '% confidence';
    document.getElementById('confidence-bar').style.width = (data.confidence * 100) + '%';
    document.getElementById('result-terms').innerHTML = (data.key_terms || []).map(t => `<span class="term">${t}</span>`).join('');
    document.getElementById('result-explanation').innerHTML = (data.explanation || []).map(x => `<li>${x}</li>`).join('');
    document.getElementById('result-links').innerHTML = (data.related_links || []).map(l => `<div><a class="link-item" href="https://www.google.com/search?q=${encodeURIComponent(l)}" target="_blank">${l}</a></div>`).join('');
    document.getElementById('result-source').textContent = data.scraped_source || 'No source info';
    document.getElementById('analyze-result').classList.remove('hidden');
  }

  function showError(msg) { const el = document.getElementById('analyze-error'); el.textContent = msg; el.classList.remove('hidden'); }
  function hideError() { document.getElementById('analyze-error').classList.add('hidden'); }

  document.getElementById('download-pdf').addEventListener('click', async () => {
    if (!lastAnalysis) return;
    const res = await fetch(API_URL + '/api/export/pdf', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify(lastAnalysis)
    });
    if (!res.ok) { alert('PDF export failed'); return; }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'analysis-report.pdf';
    a.click();
    URL.revokeObjectURL(url);
  });

  // FAQ
  async function loadFaq() {
    const res = await fetch(API_URL + '/api/faq');
    const data = await res.json();
    const container = document.getElementById('faq-list');
    container.innerHTML = data.items.map(item => `
      <details class="faq-item">
        <summary>${item.question}</summary>
        <p>${item.answer}</p>
      </details>
    `).join('');
  }

  // Dashboard
  async function loadDashboard() {
    const res = await fetch(API_URL + '/api/dashboard');
    const data = await res.json();
    const stats = document.getElementById('dashboard-stats');
    stats.innerHTML = `
      <div class="card"><h4>Total Analyses</h4><p style="font-size:2rem;font-weight:700;">${data.total_analyses}</p></div>
      <div class="card"><h4>Unique Users</h4><p style="font-size:2rem;font-weight:700;">${data.unique_users}</p></div>
      <div class="card"><h4>Avg Confidence</h4><p style="font-size:2rem;font-weight:700;">${(data.avg_confidence * 100).toFixed(1)}%</p></div>
      <div class="card"><h4>Predictions</h4><p style="font-size:1.1rem;">True: ${data.predictions['True News'] || 0} | Fake: ${data.predictions['Likely Fake'] || 0}</p></div>
    `;
    const tbody = document.getElementById('dashboard-table');
    tbody.innerHTML = data.recent.map(r => `
      <tr>
        <td>${r.title || 'Untitled'}</td>
        <td><span class="badge ${(r.prediction || '').includes('True') ? 'true' : 'fake'}">${r.prediction}</span></td>
        <td>${(r.confidence * 100).toFixed(1)}%</td>
        <td>${r.risk_level}</td>
        <td>${new Date(r.created_at).toLocaleDateString()}</td>
      </tr>
    `).join('');
  }
</script>
</body>
</html>"""


# ==================== ROUTES ====================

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
    chat_obj = client.chats.create(model=MODEL_NAME, history=build_history(session_history))

    try:
        response = chat_obj.send_message(message)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=500)

    answer = response.text or ""
    session_history.append({"role": "user", "text": message})
    session_history.append({"role": "model", "text": answer})
    request.session["history"] = session_history
    
    sid = record_session(request)
    save_chat_message(sid, "user", message)
    save_chat_message(sid, "assistant", answer)
    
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
        if mock_review_mock is not None:
            try:
                json_text = mock_review_mock(review)
                data = json.loads(json_text)
                analysis_dict = data
            except Exception:
                return JSONResponse({"error": str(exc)}, status_code=500)
        else:
            return JSONResponse({"error": str(exc)}, status_code=500)

    if 'analysis_dict' not in locals():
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


async def analyze_article(request):
    payload = await request.json()
    url = payload.get("url", "").strip()
    title = payload.get("title", "").strip()
    text = payload.get("text", "").strip()
    
    if not text and not url:
        return JSONResponse({"error": "Please provide article text or a URL."}, status_code=400)
    
    scraped_source = ""
    if url and not text:
        try:
            text = scrape_url(url)
            scraped_source = f"Scraped from: {url}"
        except Exception as e:
            return JSONResponse({"error": str(e)}, status_code=400)
    
    if not text:
        return JSONResponse({"error": "No text content available."}, status_code=400)
    
    analysis = analyze_with_gemini(text, title)
    
    save_analysis(
        title=title or "Untitled",
        content=text,
        prediction=analysis["prediction"],
        confidence=analysis["confidence"],
        risk_level="Medium",
        key_terms=analysis["key_terms"],
        explanation=analysis["explanation"],
        sources=analysis["related_links"]
    )
    
    return JSONResponse({
        "prediction": analysis["prediction"],
        "confidence": analysis["confidence"],
        "risk_level": "Medium",
        "key_terms": analysis["key_terms"],
        "explanation": analysis["explanation"],
        "related_links": analysis["related_links"],
        "scraped_source": scraped_source,
        "content_preview": text[:2000]
    })


async def get_faq(request):
    return JSONResponse({"items": FAQ_ITEMS})


async def get_dashboard(request):
    stats = get_dashboard_stats()
    recent = get_recent_analyses(20)
    return JSONResponse({
        "total_analyses": stats["total_analyses"],
        "predictions": stats["predictions"],
        "avg_confidence": stats["avg_confidence"],
        "unique_users": stats["unique_users"],
        "weekly_activity": stats["weekly_activity"],
        "recent": recent
    })


async def export_pdf(request):
    payload = await request.json()
    title = payload.get("title", "Untitled")
    prediction = payload.get("prediction", "Unknown")
    confidence = payload.get("confidence", 0.5)
    risk_level = payload.get("risk_level", "Unknown")
    key_terms = payload.get("key_terms", [])
    explanation = payload.get("explanation", [])
    sources = payload.get("related_links", [])
    content_preview = payload.get("content_preview", "")
    
    pdf_bytes = generate_pdf(title, prediction, confidence, risk_level, key_terms, explanation, sources, content_preview)
    return PlainTextResponse(pdf_bytes, media_type="application/pdf")


async def clear(request):
    request.session["history"] = []
    return JSONResponse({"cleared": True})


def build_history(session_history):
    return [
        {"role": turn["role"], "parts": [{"text": turn["text"]}]}
        for turn in session_history
    ]


init_db()

app = Starlette(
    debug=True,
    routes=[
        Route("/", homepage),
        Route("/api/history", get_history),
        Route("/api/chat", chat, methods=["POST"]),
        Route("/api/convert", convert, methods=["POST"]),
        Route("/api/analyze_review", analyze_review, methods=["POST"]),
        Route("/api/analyze", analyze_article, methods=["POST"]),
        Route("/api/faq", get_faq),
        Route("/api/dashboard", get_dashboard),
        Route("/api/export/pdf", export_pdf, methods=["POST"]),
        Route("/api/clear", clear, methods=["POST"]),
    ],
)

app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
