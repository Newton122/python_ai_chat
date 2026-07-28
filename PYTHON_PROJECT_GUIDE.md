Python Beginner / Intermediate Guide and Project Overview
=======================================================

1. Why Python?
---------------
Python is a popular programming language for beginners because it is easy to read, has simple syntax, and is widely used in web apps, data science, automation, and AI.

- Python code uses indentation to show blocks.
- It is dynamically typed: variables do not need a type declaration.
- A strong ecosystem: packages like requests, streamlit, pydantic, dotenv, and web frameworks are available.


2. Python Basics
----------------
Variables and data types:
- int: 1, 42
- float: 3.14, 2.0
- str: "hello", 'text'
- bool: True, False
- list: [1, 2, 3]
- dict: {'name': 'Alice', 'age': 20}
- None: a special value meaning no value.

Example:

amount = 100
currency = "USD"
rate = 0.88
result = amount * rate


Control flow:
- if / elif / else
- for loops
- while loops
- break and continue

Example:

if result > 0:
    print("Conversion succeeded")
else:
    print("Conversion failed")


Functions:
- Define reusable blocks of code with def.
- Accept inputs as parameters and optionally return output.

Example:

def convert(amount, rate):
    return amount * rate

print(convert(100, 0.88))


Modules and imports:
- Python code lives in files.
- Use import to reuse code from other files or packages.

Example:

import os
import requests
from dotenv import load_dotenv


3. Important Python Concepts for This Project
---------------------------------------------

a) Files and modules
- Each .py file can define functions, classes, and variables.
- Use from file import name or import file as alias.

b) Exception handling (try / except)
- Use when working with APIs or external resources.
- Prevents crashes and allows graceful error messages.

Example:

try:
    response = requests.get(url)
    response.raise_for_status()
except Exception as exc:
    print("Request failed:", exc)


c) Working with JSON
- JSON is common for APIs and web applications.
- Use response.json() to parse response text into Python dictionaries.

Example:

import json
payload = {"message": "hello"}
json_text = json.dumps(payload)
parsed = json.loads(json_text)


d) Environment variables and .env files
- Store secrets like API keys outside the code.
- Use python-dotenv to load values from a .env file.

Example .env:
GEMINI_API_KEY=your_api_key_here

Example code:

from dotenv import load_dotenv
import os
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")


4. Packages and Virtual Environments
-------------------------------------

A virtual environment keeps dependencies separate for each project.

Create and activate (example):

python -m venv .venv
source .venv/bin/activate

Install packages:

pip install requests streamlit pydantic python-dotenv uvicorn starlette


5. Web Apps and API Calls
-------------------------

This project includes two styles of app:

- Streamlit app: a simple UI for local use in `chatbot_app.py`.
- Starlette web app: a small API server with a web page in `chatbot_web.py`.

Key components:
- `requests` to call external APIs.
- `streamlit` for a beginner-friendly interface.
- `starlette` for building API endpoints.
- `uvicorn` to run the ASGI app.


6. Pydantic and Data Validation
--------------------------------

Pydantic is used to define structured data models and validate JSON-like data.

Example:

from pydantic import BaseModel

class ReviewAnalysis(BaseModel):
    sentiment: str
    rating: int
    pros: list[str]
    cons: list[str]
    recommended_action: str

This ensures that AI output matches the expected format before the app uses it.


7. Project Files and Purpose
----------------------------

`chatbot_app.py`
- A Streamlit app that asks the user for text and sends it to Gemini AI.
- Displays conversation history in the browser.
- Uses a Gemini API key from `.env`.

`chatbot_web.py`
- A Starlette web app with a web page and API routes.
- Routes:
  - `/api/chat` for chatbot messages.
  - `/api/convert` for currency conversion.
  - `/api/analyze_review` for review analysis.
  - `/api/clear` to reset session history.
- Stores chat history in session data.

`exchange_rate_chatbot.py`
- Parses user text to find a currency conversion request.
- Calls a free exchange rate API (`open.er-api.com`) to compute conversions.
- Returns a readable result like "100 USD = 87.88 EUR".

`review_analysis.py`
- Defines `ReviewAnalysis`, the data structure for chatbot review summaries.
- Includes fields like sentiment, rating, pros, cons, and recommended action.

`run_review_analysis.py`
- Uses AI or a mock response to generate review analysis results.
- Validates the output with `ReviewAnalysis`.
- Provides a stable fallback when the real AI model is unavailable.

`README.md`
- Explains how to run the project and what each file does.


8. How This Project Works
--------------------------

1. User opens the web app or Streamlit UI.
2. The app reads the API key from `.env` if needed.
3. The user submits text:
   - Chat messages are sent to Gemini AI.
   - Currency queries are parsed and converted.
   - Product reviews are analyzed and summarized.

For review analysis, the project uses two patterns:
- A real AI call if a valid Gemini API key exists.
- A local mock fallback if the AI service fails or quota is exceeded.

For currency conversion, the project calls a free exchange rate API and computes the conversion locally.


9. Important Python Code Patterns to Know
-----------------------------------------

- Function definitions:

def my_function(x):
    return x * 2

- Conditionals:

if x > 0:
    print("positive")

- Loops:

for item in items:
    print(item)

- Dictionary access:

config = {"key": "value"}
value = config.get("key", "default")

- Error handling:

try:
    value = int(text)
except ValueError:
    print("Not a number")

- Importing from local files:

from exchange_rate_chatbot import get_exchange_rate

- API requests:

response = requests.get(url, params=params)
response.raise_for_status()
data = response.json()


10. Running the Project
------------------------

From project root `/home/newton/Desktop/Club_AI`:

Activate virtual environment:

source "Machine Learning/.venv/bin/activate"

Run the Starlette app:

"Machine Learning/.venv/bin/python" -m uvicorn "Machine Learning.AI_prac.chatbot_web:app" --host 127.0.0.1 --port 8010 --reload

Open browser at:

http://127.0.0.1:8010

Run the Streamlit app:

streamlit run "Machine Learning/AI_prac/chatbot_app.py"


11. Notes for Beginners
------------------------

- Always keep secrets like API keys out of code and in `.env` files.
- Test one piece at a time: first a function, then an endpoint, then the UI.
- Use descriptive variable and function names.
- Read error messages carefully: they tell you what failed.
- Start with small scripts before building the full app.


12. Summary
------------

This project combines Python fundamentals with web development and AI integration.
It teaches you how to:
- write functions and modules,
- use third-party libraries,
- make API calls,
- build web endpoints,
- parse text,
- validate structured data,
- and provide fallback behavior for reliability.

If you want, I can also create a second file that is shorter and shows only the most important Python commands and examples.
