"""
AI Content Summarizer — Streamlit app.

Paste an article URL or upload a PDF, get a structured summary (TL;DR, key
points, action items, tags) back as validated JSON, not free-form text.

Run:
    streamlit run app.py
"""
import os
import tempfile

import streamlit as st
from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, Field

from pdf_input import extract_pdf_text
from url_input import extract_url_text

load_dotenv()


# --- Structured output schema --------------------------------------------------
class Summary(BaseModel):
    tldr: str
    key_points: list[str] = Field(min_length=1)
    action_items: list[str]
    tags: list[str]


@st.cache_resource
def get_client():
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        st.error("GROQ_API_KEY not found in .env"); st.stop()
    return Groq(api_key=key)


SYSTEM = """You summarize text into a structured JSON summary. Respond with ONLY a JSON \
object (no markdown, no code fences, no explanation) in exactly this shape, filled in \
with real content extracted from the user text below:

{"tldr": "one or two sentence summary of the text", "key_points": ["concrete point from \
the text", "another point"], "action_items": ["a practical takeaway or next step"], \
"tags": ["topic keyword", "another keyword"]}

Do not output a JSON schema or describe the fields — fill them in with actual \
summarized content. If there are no clear action items, return an empty list for \
action_items."""
# Note: an earlier version of this prompt fed the model its raw Pydantic JSON Schema
# (field names/types/titles) and asked it to "reply with JSON only" — a smaller model
# like llama-3.1-8b-instant reliably misreads that as "generate a schema like this"
# rather than "fill this shape in with real content," and returns the schema itself.
# Showing a concrete filled-in example instead of the abstract schema fixes this.


def summarize(text: str) -> Summary:
    client = get_client()
    resp = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Summarize:\n\n{text[:6000]}"},
        ],
    )
    return Summary.model_validate_json(resp.choices[0].message.content.strip())


# --- UI --------------------------------------------------------------------------
st.set_page_config(page_title="AI Content Summarizer", page_icon="📄")
st.title("📄 AI Content Summarizer")
st.caption("Paste a URL or upload a PDF — get a structured summary in seconds.")

tab_url, tab_pdf = st.tabs(["🔗 Article URL", "📎 PDF Upload"])

raw_text = ""

with tab_url:
    url = st.text_input("Article URL", placeholder="https://en.wikipedia.org/wiki/...")
    if st.button("Summarize URL", disabled=not url):
        with st.spinner("Fetching article..."):
            try:
                raw_text = extract_url_text(url)
                st.success(f"Fetched {len(raw_text):,} characters")
            except Exception as e:
                st.error(f"Could not fetch URL: {e}")

with tab_pdf:
    uploaded = st.file_uploader("Upload PDF", type="pdf")
    if uploaded and st.button("Summarize PDF"):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(uploaded.read())
            tmp_path = tmp.name
        with st.spinner("Reading PDF..."):
            try:
                raw_text = extract_pdf_text(tmp_path)
                st.success(f"Extracted {len(raw_text):,} characters")
            except Exception as e:
                st.error(f"Could not read PDF: {e}")
        os.unlink(tmp_path)

if raw_text:
    with st.spinner("Summarizing with Groq..."):
        try:
            summary = summarize(raw_text)

            st.subheader("TL;DR")
            st.info(summary.tldr)

            col1, col2 = st.columns(2)
            with col1:
                st.subheader("Key Points")
                for point in summary.key_points:
                    st.markdown(f"- {point}")
            with col2:
                st.subheader("Action Items")
                for action in summary.action_items:
                    st.markdown(f"- {action}")

            st.subheader("Tags")
            st.write(" · ".join(f"`{t}`" for t in summary.tags))

        except Exception as e:
            st.error(f"Summarization failed: {e}")
