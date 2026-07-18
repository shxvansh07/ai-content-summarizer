"""
Reusable function to extract clean text from a PDF.
Limits pages and character count for LLM context budget.

Run:
    python pdf_input.py path/to/file.pdf
"""
import os
import sys

import pdfplumber


def extract_pdf_text(path: str, max_pages: int = 5, max_chars: int = 8000) -> str:
    """Extract text from PDF, clean it, return a string ready for the LLM."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"PDF not found: {path}")

    pages = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages[:max_pages]:
            text = page.extract_text()
            if text:
                lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 15]
                pages.append("\n".join(lines))

    full_text = "\n\n".join(pages)
    if len(full_text) > max_chars:
        full_text = full_text[:max_chars] + "\n\n[... truncated for LLM context ...]"
    return full_text


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python pdf_input.py path/to/file.pdf")
        sys.exit(1)
    text = extract_pdf_text(sys.argv[1])
    print(f"Extracted {len(text)} characters")
    print("Preview:", text[:300])
