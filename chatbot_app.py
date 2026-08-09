import os
from dotenv import load_dotenv
from google import genai
import streamlit as st

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

st.set_page_config(page_title="Newton Chatbot", page_icon="🤖", layout="centered")
st.title("Newton Chatbot")
st.markdown(
    "Use this app to chat with Gemini in a simple, stateful interface. "
    "Type a message and click Send to get a response."
)

if not api_key:
    st.error(
        "No API key found. Set `GEMINI_API_KEY` or `GOOGLE_API_KEY` in your `.env` file."
    )
    st.stop()

try:
    client = genai.Client(api_key=api_key)
    chat = client.chats.create(model="models/gemini-2.5-flash")
except Exception as exc:
    st.error(f"Failed to initialize Gemini client: {exc}")
    st.stop()

if "history" not in st.session_state:
    st.session_state.history = []

with st.form(key="chat_form", clear_on_submit=True):
    user_input = st.text_input("Your message", "", placeholder="Say something to the chatbot...")
    submit = st.form_submit_button("Send")

if submit and user_input:
    try:
        response = chat.send_message(user_input)
        answer = response.text
    except Exception as exc:
        st.error(f"Error sending message: {exc}")
        answer = None

    if answer is not None:
        st.session_state.history.append({"user": user_input, "assistant": answer})

if st.session_state.history:
    st.markdown("---")
    st.subheader("Conversation")
    for turn in st.session_state.history:
        st.markdown(f"**You:** {turn['user']}")
        st.markdown(f"**Bot:** {turn['assistant']}")
        st.markdown("---")

st.write("\n")
st.caption("Run this app with: `streamlit run \"Machine Learning/AI_prac/chatbot_app.py\"`")
