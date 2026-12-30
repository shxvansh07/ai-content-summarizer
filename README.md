<img src="docs/cover.png" width="100%" alt="AI Content Summarizer">

# AI Content Summarizer

Turn a public article or text-based PDF into a short brief with key points, action items and tags. Streamlit displays the result after Pydantic checks its structure.

[Run locally](#run-locally) · [Prompt and schema](app.py) · [Project notes](STUDY-AND-INTERVIEW-PREP.md)

## What the app reads

| Input | Extraction | Limit |
| --- | --- | --- |
| [Article URL](url_input.py) | Requests and BeautifulSoup | Up to 8,000 extracted characters |
| [PDF upload](pdf_input.py) | pdfplumber | Up to five pages and 8,000 characters |

**The prompt uses the first 6,000 characters.** A conclusion near the end of a long report may be missing. Scanned pages need text recognition before upload.

## Example output

For a short meeting note about moving a product demo, the response could look like this:

```json
{
  "tldr": "The product demo moved to Thursday.",
  "key_points": ["The team needs a fresh test account."],
  "action_items": ["Create the account before Thursday."],
  "tags": ["demo", "testing"]
}
```

## Run locally

Use a fresh Python environment in the repository root. These commands use a macOS or Linux shell.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `GROQ_API_KEY` in the local `.env` file, then run:

```bash
python -m streamlit run app.py
```

Keep the key out of version control. Use sample documents you have permission to send to Groq.

## Why the prompt contains an example

An early prompt gave the model a JSON Schema. In testing, the model sometimes described the fields instead of filling them in. [The current prompt](app.py) supplies a sample object, requests JSON mode from Groq and validates the result with `Summary.model_validate_json`. This checks field types and requires a key point. It cannot confirm that the claims are accurate.

*Softpro School of AI · Generative AI internship · Mini-project 1*
