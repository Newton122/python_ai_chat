import os
import json
import re
from pathlib import Path
from dotenv import load_dotenv

from review_analysis import ReviewAnalysis

# Try to import genai; if not available or no API key, we'll use a mock
try:
    from google import genai
    GENAI_AVAILABLE = True
except Exception:
    GENAI_AVAILABLE = False

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
MODEL_NAME = os.getenv("GENAI_MODEL", "models/gemini-2.5-flash")


SAMPLE_REVIEWS = [
    "I bought these earbuds last week. Sound is great and battery lasts long. A bit pricey though.",
    "Terrible experience — arrived broken and customer service was unhelpful. Never buying again.",
    "Decent phone for the price. Camera is good but battery could be better. Recommended for budget buyers.",
]

JSON_BLOCK_RE = re.compile(r"\{[\s\S]*\}")


def mock_model_response(review_text: str) -> str:
    # Simple heuristic-based mock to produce a JSON output
    low = review_text.lower()
    sentiment = "neutral"
    rating = 3
    pros = []
    cons = []
    if any(w in low for w in ("great", "good", "recommended", "love", "excellent", "decent")):
        sentiment = "positive"
        rating = 4
    if any(w in low for w in ("terrible", "bad", "broken", "never", "poor")):
        sentiment = "negative"
        rating = 1
    if "battery" in low:
        cons.append("battery")
    if "price" in low or "pricey" in low:
        cons.append("price")
    if "sound" in low or "camera" in low:
        pros.append("sound" if "sound" in low else "camera")
    if "customer service" in low:
        cons.append("customer service")

    result = {
        "sentiment": sentiment,
        "rating": rating,
        "pros": pros,
        "cons": cons,
        "recommended_action": (
            "Offer refund/replace and escalate to support"
            if sentiment == "negative"
            else "Consider promotional offer" if sentiment == "positive" else None
        ),
    }
    return json.dumps(result)


def call_model_for_json(review_text: str) -> str:
    # If genai is available and API key is present, call the model with a prompt
    if GENAI_AVAILABLE and GEMINI_API_KEY:
        client = genai.Client(api_key=GEMINI_API_KEY)
        prompt = (
            "Analyze the following customer review and return a JSON object with keys: "
            "sentiment (positive|negative|neutral), rating (1-5), pros (list of short strings), "
            "cons (list of short strings), and recommended_action (optional string).\n\n"
            f"Review: \"{review_text}\"\n\nRespond ONLY with valid JSON."
        )
        resp = client.models.generate_content(model=MODEL_NAME, contents=prompt)
        text = resp.text or ""
        # extract JSON block if model added extraneous text
        m = JSON_BLOCK_RE.search(text)
        if m:
            return m.group(0)
        return text
    else:
        return mock_model_response(review_text)


def analyze_review(review_text: str) -> ReviewAnalysis:
    json_text = call_model_for_json(review_text)
    try:
        # pydantic v2 method
        analysis = ReviewAnalysis.model_validate_json(json_text)
    except Exception:
        # try to load as python dict then validate
        data = json.loads(json_text)
        analysis = ReviewAnalysis.model_validate(data)
    return analysis


def main():
    print("Running review analysis on sample reviews...\n")
    for r in SAMPLE_REVIEWS:
        print(f"Review: {r}\n")
        analysis = analyze_review(r)
        print(f"Sentiment: {analysis.sentiment}")
        print(f"Rating: {analysis.rating}")
        print("Pros:")
        for p in analysis.pros:
            print(f" - {p}")
        print("Cons:")
        for c in analysis.cons:
            print(f" - {c}")
        if analysis.recommended_action:
            print(f"Recommended action: {analysis.recommended_action}")
        print("-" * 40 + "\n")


if __name__ == "__main__":
    main()
