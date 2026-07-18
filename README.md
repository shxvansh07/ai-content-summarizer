# AI Content Summarizer

A Streamlit app that turns a PDF, article URL, or transcript into a structured summary —
TL;DR, key points, action items, and tags — returned as validated JSON, not free-form text.

## How it works

1. **Input** — paste an article URL (scraped with `requests` + BeautifulSoup) or upload a PDF
   (text extracted with `pdfplumber`).
2. **Summarize** — the extracted text is sent to Groq's `llama-3.1-8b-instant`, which returns a
   JSON object matching a fixed schema (`tldr`, `key_points`, `action_items`, `tags`).
3. **Validate** — the response is parsed through a Pydantic model, so a malformed response fails
   loudly instead of silently showing broken output.

## A real prompt-engineering bug, fixed

The first version of this prompt handed the model its raw Pydantic JSON Schema (field names,
types, `title`s) and said "reply with JSON only." With a smaller model like
`llama-3.1-8b-instant`, that reliably backfires: the model interprets "here's a schema, reply
with JSON" as an instruction to *generate a schema*, and hands back a description of the fields
instead of a filled-in summary — confirmed by testing against a live Wikipedia article, where the
model returned a schema about "history/foundations/key_events" instead of an actual summary.

The fix was showing the model a **concrete filled-in example** instead of an abstract schema, plus
enabling Groq's `response_format={"type": "json_object"}` JSON mode as a second guarantee. Both
prompt versions are visible in `app.py`'s `summarize()` — right there in a docstring — as a
worked example of why "reply with JSON" prompts need an example, not just a schema, when the
model is small.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # then fill in your GROQ_API_KEY
streamlit run app.py
```

## Stack

Python · Streamlit · Groq API · Pydantic (structured output validation) · pdfplumber · BeautifulSoup

## Files

| File | Purpose |
|---|---|
| `app.py` | Streamlit UI, Groq summarization call, structured-output validation |
| `pdf_input.py` | Extracts and cleans text from an uploaded PDF |
| `url_input.py` | Scrapes and cleans article text from a URL |

Built as part of the Softpro School of AI (SSAI-101) Generative AI internship — Mini-Project 1.
