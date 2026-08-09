import os
import re
from pathlib import Path

import requests
from dotenv import load_dotenv
from google import genai

# Load API keys from the repository root .env file.
BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
MODEL_NAME = os.getenv("GENAI_MODEL", "models/gemini-2.5-flash")

if not GEMINI_API_KEY:
    raise RuntimeError(
        "No Gemini API key found. Set GEMINI_API_KEY or GOOGLE_API_KEY in your .env file."
    )

# Use a free rates endpoint that does not require an API key
EXCHANGE_API_BASE = "https://open.er-api.com/v6/latest"

CURRENCY_QUERY_PATTERN = re.compile(
    r"(?P<amount>[0-9]+(?:\.[0-9]+)?)\s*(?P<from>[A-Za-z]{3})\s*(?:to|in)\s*(?P<to>[A-Za-z]{3})",
    re.IGNORECASE,
)


def get_exchange_rate(from_currency: str, to_currency: str, amount: float = 1.0) -> dict:
    """Fetch latest rates for `from_currency` and compute conversion to `to_currency`.

    Uses open.er-api.com which provides free, unauthenticated JSON rates per base currency.
    """
    base = from_currency.upper()
    target = to_currency.upper()
    url = f"{EXCHANGE_API_BASE}/{base}"
    resp = requests.get(url, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    if data.get("result") != "success":
        raise ValueError("Exchange rate provider returned an unsuccessful response.")
    rates = data.get("rates", {})
    if target not in rates:
        raise ValueError(f"Target currency {target} not available")
    rate = rates[target]
    result = amount * rate
    return {
        "from": base,
        "to": target,
        "amount": amount,
        "result": result,
        "rate": rate,
    }


def parse_currency_query(text: str):
    """Try to parse a simple currency conversion request."""
    match = CURRENCY_QUERY_PATTERN.search(text)
    if not match:
        return None
    return {
        "amount": float(match.group("amount")),
        "from_currency": match.group("from").upper(),
        "to_currency": match.group("to").upper(),
    }


def create_gemini_chat():
    client = genai.Client(api_key=GEMINI_API_KEY)
    return client.chats.create(model=MODEL_NAME)


def answer_with_exchange_rate(user_text: str) -> str:
    parsed = parse_currency_query(user_text)
    if not parsed:
        return ""

    result = get_exchange_rate(
        parsed["from_currency"], parsed["to_currency"], parsed["amount"]
    )
    return (
        f"{result['amount']} {result['from']} = {result['result']:.4f} {result['to']} "
        f"(rate: 1 {result['from']} = {result['rate']:.6f} {result['to']})"
    )


def run_chatbot():
    print("Welcome to the Exchange Rate Chatbot project!")
    print("Type a currency conversion like '100 USD to EUR' or ask the AI for help.")
    print("Type 'exit' or 'quit' to stop.\n")

    chat = create_gemini_chat()
    history = []

    while True:
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            print("Goodbye!")
            break

        exchange_answer = answer_with_exchange_rate(user_input)
        if exchange_answer:
            bot_text = f"Exchange assistant: {exchange_answer}"
        else:
            response = chat.send_message(user_input)
            bot_text = response.text or "(No response received)"

        history.append({"role": "user", "text": user_input})
        history.append({"role": "assistant", "text": bot_text})

        print(bot_text)


if __name__ == "__main__":
    run_chatbot()
