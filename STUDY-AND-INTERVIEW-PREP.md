# Study & Interview Prep — AI Content Summarizer

Internal study doc. Not part of the app, not linked from the README on purpose — this is
for interview prep, not for someone evaluating the project.

---

## 1. The 60–90 second spoken pitch

> "I built a small Streamlit app that turns a PDF or an article URL into a structured
> summary — a TL;DR, key points, action items, and tags — instead of a wall of free text.
> The interesting part isn't the UI, it's the reliability of the LLM call. I use Groq's
> `llama-3.1-8b-instant` with a Pydantic schema and `response_format={"type":
> "json_object"}` so the output is validated JSON, not prose I have to regex out. I hit a
> real bug early on: my first prompt showed the model its own Pydantic JSON Schema —
> field names, types, titles — and asked it to 'reply with JSON only.' A smaller model
> like `llama-3.1-8b-instant` reads that literally and hands back a *description* of the
> schema instead of a filled-in summary. I fixed it by showing the model a concrete
> filled-in example object instead of an abstract schema, and kept JSON mode on as a
> second guarantee. That's the thing I'd lead with in an interview — it's a real
> prompt-engineering failure mode with smaller models, not something you'd hit with
> GPT-4-class models, and I found it by actually testing against a live Wikipedia article
> rather than assuming the prompt would work. The rest of the app is intentionally
> simple: `pdfplumber` for PDF text, `requests` + `BeautifulSoup` for URL scraping, both
> capped to a character budget before they ever reach the model."

Practice trimming this — the schema-bug story is the payload, everything else is scaffolding.

---

## 2. Architecture walkthrough

### Files and responsibilities

- **`app.py`** — Streamlit UI, the `Summary` Pydantic model, the `SYSTEM` prompt, the
  `summarize()` function that calls Groq, and the `get_client()` singleton
  (`@st.cache_resource`) that builds the `Groq` client once per session instead of on
  every rerun.
- **`pdf_input.py`** — `extract_pdf_text(path, max_pages=5, max_chars=8000)`. Opens the
  PDF with `pdfplumber`, walks at most 5 pages, extracts text per page, filters out
  lines shorter than 15 characters (kills page numbers, headers, stray artifacts),
  joins pages with blank lines, then hard-truncates to `max_chars` with a
  `"[... truncated for LLM context ...]"` marker.
- **`url_input.py`** — `extract_url_text(url, max_chars=8000, timeout=10)`. Fetches the
  URL with a custom `User-Agent` (some sites block the default `python-requests` UA),
  parses with `BeautifulSoup`, strips `script/style/nav/footer/header/aside` tags
  (removes chrome, not content), keeps only `<p>` tags with more than 40 characters of
  text (filters nav-link paragraphs and boilerplate), joins with blank lines, truncates
  to `max_chars`.
- **`requirements.txt`** — `streamlit`, `python-dotenv`, `groq`, `pydantic`,
  `pdfplumber`, `requests`, `beautifulsoup4`. Verified: every import in the three `.py`
  files is covered, nothing unused is listed.
- **`.env` / `.env.example`** — single required key, `GROQ_API_KEY`. `get_client()` in
  `app.py` reads it via `os.environ.get` after `load_dotenv()` and calls `st.error()` +
  `st.stop()` if it's missing, so the failure is visible in the UI, not a stack trace.

### Data flow, end to end

1. User pastes a URL or uploads a PDF in one of two `st.tabs`.
2. **URL path:** `extract_url_text()` → raw article text (≤8000 chars) →
   `st.success(f"Fetched {len(raw_text):,} characters")`.
   **PDF path:** the uploaded file is written to a `tempfile.NamedTemporaryFile` (Streamlit
   gives you an in-memory `UploadedFile`, not a path, and `pdfplumber` needs a path or
   file-like object) → `extract_pdf_text()` → cleaned text → the temp file is
   `os.unlink()`'d immediately after extraction.
3. Whichever path ran, `raw_text` is non-empty → `summarize(raw_text)` is called.
4. `summarize()` grabs the cached `Groq` client, sends `SYSTEM` + a user message
   containing `text[:6000]` (a *second*, tighter truncation right before the LLM call —
   belt and suspenders on top of the 8000-char extraction cap), with `temperature=0`
   (deterministic-ish output for a structured-extraction task — no reason to add
   creativity here) and `response_format={"type": "json_object"}` (Groq's JSON mode,
   which constrains generation rather than just asking nicely).
5. The raw JSON string comes back and goes straight into
   `Summary.model_validate_json(...)`. If the model's output doesn't match the schema
   (missing key, wrong type, empty `key_points` since it has `min_length=1`), Pydantic
   raises and the `except Exception as e: st.error(...)` in the UI catches it — the app
   fails loudly instead of rendering broken data.
6. On success, the four fields are rendered: `tldr` in an `st.info` box, `key_points`
   and `action_items` in two side-by-side `st.columns`, `tags` as inline code chips.

### Why Groq

Speed and cost for a task that doesn't need frontier reasoning — structured extraction
from already-short, already-truncated text is well within what an 8B model does
reliably (once the prompt is fixed, see the schema bug above), and Groq's LPU inference
means the summarization step feels closer to "instant" than "wait for a spinner," which
matters a lot for a demo/interview-project UX. It's also a natural fit for showing you
know that model size should match task difficulty — you don't need GPT-4o to fill in
four JSON fields from an 8000-character article.

### Why Streamlit

Zero frontend code for a two-input, one-output tool. `st.tabs`, `st.file_uploader`,
`st.spinner`, `st.columns` cover the entire UI surface with no HTML/CSS/JS, no state
management framework, no client-server split to reason about — appropriate for a
mini-project whose value is the LLM/prompt logic, not the interface.

---

## 3. Key concepts to be ready to explain in depth

**Structured output via schema + JSON mode (defense in depth).** Two independent
mechanisms push the model toward valid JSON: (1) Groq's `response_format={"type":
"json_object"}` constrains the model's generation at decode time; (2) `Summary`
(Pydantic) validates the *content* after the fact — types, required fields,
`min_length=1` on `key_points`. JSON mode guarantees syntactically valid JSON; it does
not guarantee your schema. Pydantic is the layer that catches "valid JSON, wrong shape."

**The schema-in-prompt bug — the specific failure, precisely.** Feeding a model
`Summary.model_json_schema()` (field names, JSON-schema `type`s, `title`s) plus "reply
with JSON only" is ambiguous: does "JSON like this" mean *this shape, filled in* or
*generate something structurally similar to this*? Larger/instruction-tuned-harder
models usually resolve the ambiguity correctly from other context; `llama-3.1-8b-instant`
did not, and returned schema-shaped output (field descriptions) instead of a filled-in
summary. The fix — a concrete worked example inside the system prompt showing exact
key names with example string values — removes the ambiguity entirely. This is a
one-shot / example-based prompting technique, and it's worth being able to say *why*
an example beats a schema for smaller models: an example is unambiguous about the task
(fill in these blanks), a schema is ambiguous about the task (describe or match this
structure?).

**No chunking — and why that's a real, stated tradeoff, not an oversight.**
There's no map-reduce or sliding-window summarization here. Both extractors truncate
input (`max_chars=8000` in each), and `summarize()` truncates *again* to
`text[:6000]` before the API call. For a single-article/single-short-PDF mini-project
this is fine and keeps the token budget/cost/latency predictable — but it means content
past character ~6000 of the extracted text is silently invisible to the model. Know this
number and be ready to say what breaks (see interview Q&A below).

**PDF extraction gotchas actually handled here.** `pdfplumber.extract_text()` returns
`None` for pages with no extractable text (scanned images, pure-vector pages) — the
`if text:` guard in `pdf_input.py` prevents a `None` from breaking `"\n".join(lines)`.
The `len(l.strip()) > 15` filter is a heuristic against short-line noise (page numbers,
headers/footers, table fragments) — it's a real editorial choice, and also a real
limitation: any genuinely short but meaningful line (a heading, a one-word list item) is
silently dropped.

**URL scraping gotchas actually handled here.** Custom `User-Agent` because some sites
403 the default `python-requests` UA string. Removing `script/style/nav/footer/header/
aside` before text extraction, because naive `soup.get_text()` on a raw page pulls in
nav menus and JS blobs. Filtering `<p>` tags to `len(text) > 40` chars to drop link-list
paragraphs and empty/short boilerplate `<p>` tags. None of this is a general-purpose
readability algorithm (like `readability-lxml` or `trafilatura`) — it's a fast heuristic
that works well on article-style pages (Wikipedia, blogs) and will do worse on JS-heavy
SPAs where the content never appears in the initial HTML `requests.get()` fetches.

**Streamlit caching used here, and what isn't.** `@st.cache_resource` on `get_client()`
caches the `Groq` client object itself (not API responses) across reruns within a
session — the right decorator for a non-serializable client/connection object (vs.
`@st.cache_data`, which is for cacheable return values like dataframes or API JSON).
There is no caching of `summarize()` results — every click re-calls the API, even for
identical input, and no `st.session_state` is used to persist `raw_text` or `summary`
across reruns/tab switches.

**Error handling pattern.** Every external call (`extract_url_text`,
`extract_pdf_text`, `summarize`) is wrapped in a narrow `try/except Exception as e:
st.error(...)` right where it's called, so failures surface inline in the UI next to
the action that caused them, rather than crashing the whole script or being handled
generically at the top. There is no retry logic anywhere — a transient Groq rate limit
or timeout is a one-shot failure the user has to manually retry by re-clicking.

---

## 4. Interview questions with model answers

**Q1: Walk me through what happens when I upload a PDF.**
A: `st.file_uploader` gives an in-memory `UploadedFile`, not a filesystem path, but
`pdfplumber.open()` needs one, so `app.py` writes it to a `tempfile.NamedTemporaryFile`
first. `extract_pdf_text()` then opens that path, walks up to 5 pages, extracts text per
page, drops lines under 15 characters, joins everything, and hard-truncates to 8000
characters. The temp file is deleted with `os.unlink(tmp_path)` right after extraction —
it's not needed once we have the text, so I don't leave it on disk.

**Q2: Why Groq instead of OpenAI or a local model?**
A: The task — extract four short structured fields from ~6000 characters of text — is
well within an 8B model's ability once the prompt is right, so I don't need a frontier
model's reasoning; I need speed and low cost. Groq's LPU-based inference makes the
summarization step feel near-instant in the UI, which matters for a demo. A local model
would remove the API dependency entirely but adds setup friction (GPU/quantization) that
isn't worth it for a mini-project meant to be `pip install` and run in one command.

**Q3: Why did you choose an example-based system prompt over sending the actual JSON
Schema?**
A: I tried the schema first — it's the "correct-looking" approach — and it broke:
`llama-3.1-8b-instant` interpreted a schema-plus-"reply with JSON only" instruction as
"generate a schema," returning field descriptions instead of a summary. Testing against
a live Wikipedia article, it literally responded with a summary *about* "history,
foundations, key_events" — describing schema field names as if they were the topic. A
concrete filled-in example removes that ambiguity: there's only one reasonable reading
of "here is exactly what a good answer looks like, now do that for this text."

**Q4: Why `temperature=0`?**
A: This is extraction, not creative generation — I want the same input text to produce
essentially the same structured summary every time, and I want to minimize the model's
freedom to wander off the requested JSON shape. There's no upside to sampling
temperature for a task with one correct-ish answer per input.

**Q5: What happens if the model returns malformed JSON, or valid JSON with a missing
field?**
A: `Summary.model_validate_json(...)` raises a Pydantic `ValidationError` — caught by
the `except Exception as e: st.error(f"Summarization failed: {e}")` around the whole
summarization block in `app.py`. The user sees an inline error instead of a broken
render or a stack trace. In practice `response_format={"type":"json_object"}` makes
syntactically invalid JSON rare on Groq; the more likely failure is *schema-valid-but-
wrong*, e.g., an empty `key_points` list, which Pydantic's `Field(min_length=1)` also
catches.

**Q6: What breaks at scale — say, 100 concurrent users?**
A: A few things, in order of how fast they'd bite: (1) no retry/backoff on the Groq
call, so any rate-limit or transient 5xx is a hard failure the user has to manually
retry; (2) `get_client()` is `@st.cache_resource`, so it's shared across sessions in the
same server process — fine for the client object, but there's no request queuing or
rate-limit-aware throttling, so a burst of users hits Groq's rate limits with no
backpressure; (3) no caching of summarization results, so identical inputs (a popular
URL, say) re-call the API every time instead of reusing a prior summary; (4) each
request does its own blocking `requests.get()` / PDF parse / LLM call synchronously —
Streamlit's single-threaded-per-session model means a slow PDF or slow API response
blocks that user's session but not others, which is fine at small scale but wouldn't
survive a real production load without a task queue.

**Q7: Why cap input to 6000/8000 characters instead of chunking the whole document?**
A: Scope control for a mini-project — the extractors cap at 8000 chars and
`summarize()` re-caps at 6000 before the API call. It keeps token cost and latency
predictable and avoids building a map-reduce summarization pipeline (summarize chunks,
then summarize the summaries) that this project doesn't need for short articles/PDFs.
The real cost is silent truncation: a 20-page PDF only ever gets its first ~5 pages
seen, and anything past character 6000 of *that* is invisible to the model with no
indication to the user beyond the `[... truncated ...]` marker in the extracted text
(which isn't even shown in the UI, only the character count is).

**Q8: How would you test this?**
A: Three layers. Unit-level: `pdf_input.extract_pdf_text` and
`url_input.extract_url_text` are pure-ish functions (file/network in, string out) —
easy to test with a fixture PDF and a `responses`/`requests-mock`-stubbed HTTP call,
asserting truncation behavior at the `max_chars` boundary and the short-line filter.
Schema-level: feed `Summary.model_validate_json` a battery of good, malformed, and
edge-case JSON strings (empty `key_points`, extra fields, wrong types) and assert it
accepts/rejects correctly. Integration-level: mock the `Groq` client (`unittest.mock`
or a fake that returns canned `response_format` JSON) so `summarize()` can be tested
without hitting the real API or burning quota, plus one real, occasionally-run
end-to-end test against the live API to catch prompt regressions like the schema bug.
None of this exists yet — it's the most honest gap in the project.

**Q9: What's the `@st.cache_resource` decorator doing, and why not `@st.cache_data`?**
A: `st.cache_resource` is for objects that shouldn't be recreated or serialized —
connections, clients, models. The `Groq` client isn't data, it's a stateful resource, so
`cache_resource` is correct: it's built once and reused across Streamlit reruns in the
same session instead of reconnecting on every widget interaction. `cache_data` is for
serializable return values (like the summary itself), and I'm deliberately *not* using
it there — every summarization call is fresh.

**Q10: Why validate with Pydantic instead of just `json.loads()` and trusting the
keys?**
A: `json.loads()` only guarantees syntactically valid JSON — it says nothing about
whether `key_points` exists, is a list, or is non-empty. Pydantic's `Summary` model
enforces the actual contract the UI depends on (`st.columns` iterates `key_points` and
`action_items` assuming lists of strings), so a malformed response fails at the
validation boundary with a clear error, not three lines later with an `AttributeError`
or a blank UI section that looks like a bug instead of an LLM failure.

**Q11: The PDF extractor filters lines under 15 characters and the URL extractor
filters paragraphs under 40 characters. Why different thresholds, and what do you
lose?**
A: They're filtering different things: PDF lines are often short structural noise
(page numbers, running headers, table cell fragments), so 15 characters is enough to
kill those while keeping short-but-real sentence fragments. URL paragraphs are HTML
`<p>` tags, which on a real article page tend to be either full sentences or
navigational/boilerplate text ("Read more", "Subscribe now"), so 40 characters targets
boilerplate specifically. Both are heuristics tuned by eyeballing real output, not
derived from a principled model — they're not validated against a labeled dataset of
"is this line signal or noise," so genuinely short meaningful content (a one-line
heading, a short but real paragraph) can be silently dropped either way.

**Q12: What happens if `GROQ_API_KEY` is missing or invalid?**
A: Missing: `get_client()` explicitly checks `os.environ.get("GROQ_API_KEY")` and calls
`st.error("GROQ_API_KEY not found in .env")` followed by `st.stop()` — the script halts
cleanly with a visible message instead of failing deep inside the Groq SDK. Invalid
(present but wrong): that check passes since it only checks presence, so the failure
happens on the actual API call inside `summarize()`, caught by the surrounding
`try/except` and shown as `"Summarization failed: {e}"` — less specific than the
missing-key case, which is a real, fixable gap (see improvements below).

**Q13: Why is `.env` in `.gitignore` but `.env.example` isn't, and why does that
matter?**
A: `.env` holds the real secret (`GROQ_API_KEY`) and must never be committed;
`.env.example` documents *which* keys are required with placeholder values
(`your_groq_api_key_here`) so a new clone knows what to set up, per the README's `cp
.env.example .env` step. Keeping them in sync — same key names, nothing extra or
missing — is what makes onboarding actually work; I verified this project's `.env.example`
lists exactly the one key the code reads (`GROQ_API_KEY`), no more, no less.

**Q14: If a user pastes a URL to a JS-heavy single-page app, what happens?**
A: It mostly breaks silently rather than erroring. `requests.get()` only fetches the
initial server-rendered HTML — no JS execution — so if the article content is rendered
client-side, `soup.find_all("p")` finds little or nothing, `paragraphs` ends up
sparse or empty, and the app either shows a very short/empty "Fetched N characters"
result or the downstream `summarize()` call gets almost no real content to summarize
and produces a thin or off-target summary. There's no explicit check for "did we
actually get meaningful content" — it would fetch successfully (`resp.raise_for_status()`
passes) even though the scrape yielded nothing useful.

**Q15: Why does `summarize()` truncate to `text[:6000]` when the extractors already
cap at 8000?**
A: Belt-and-suspenders, and slightly different purposes. The extractors' 8000-char cap
controls how much text is pulled out of the *source* (PDF/page) at all. The 6000-char
cap in `summarize()` is the actual token/cost/latency control right at the LLM call
site — independent of which extractor produced the text, so if either extractor's cap
were ever loosened or a third input source were added later, the API call still has its
own hard ceiling and doesn't silently balloon in cost. It's redundant today (8000 > 6000
so the outer cap always wins) but it's a deliberate safety margin, not dead code.

---

## 5. What I'd improve with more time

- **Chunked/map-reduce summarization** for long PDFs — right now anything past ~6000
  characters of extracted text is invisible to the model with no user-visible warning
  beyond a truncation marker buried in the extracted text (not surfaced in the UI at
  all). A real map-reduce (summarize chunks, then summarize the summaries) would let
  the tool handle actual long documents instead of "the first few pages."
- **Retry/backoff on the Groq call** — a transient rate-limit or network blip is
  currently a dead-end error the user has to notice and manually retry by re-clicking.
  A small exponential-backoff wrapper around `client.chat.completions.create` would
  make the app resilient to exactly the kind of transient failure that's common with
  any hosted LLM API.
- **Caching summarization results**, not just the client — `@st.cache_data` (keyed on
  the extracted text or URL) would mean re-summarizing the same article twice in a demo
  doesn't cost a second API call, and would matter a lot more under real traffic.
- **Streaming output** — Groq supports streaming completions; rendering the TL;DR/key
  points incrementally instead of one `st.spinner()` block would make the perceived
  latency much lower, which matters given the whole pitch of using Groq is speed.
- **Actual test suite** — right now correctness rests on manual smoke tests (I ran the
  extractors and a live Groq call directly to verify this project); a real `pytest`
  suite with a fixture PDF, a mocked HTTP response for URL scraping, and a mocked Groq
  client for the summarization path would catch regressions like the original
  schema-in-prompt bug automatically instead of by hand.
- **Better failure specificity for a present-but-invalid API key** — right now an
  invalid key surfaces as a generic `"Summarization failed: {e}"` from deep inside the
  Groq SDK exception; catching Groq's auth error specifically and showing "Your
  GROQ_API_KEY looks invalid" would be a much clearer signal than the current message.
- **A real readability/extraction library for URLs** (`trafilatura` or
  `readability-lxml`) instead of the hand-rolled `<p>`-tag heuristic — it would handle
  more page layouts correctly and reduce the boilerplate-vs-content misses that the
  40-character heuristic sometimes gets wrong.
