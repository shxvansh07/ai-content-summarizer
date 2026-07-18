"""
Day 15 · Module 03 — URL Input

Reusable function to scrape article text from a URL.

Run:
    python url_input.py
"""

import requests
from bs4 import BeautifulSoup


def extract_url_text(url: str, max_chars: int = 8000, timeout: int = 10) -> str:
    """Scrape article text from a URL."""
    headers = {"User-Agent": "Mozilla/5.0 (AI Content Summarizer - educational)"}
    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()

    paragraphs = [
        p.get_text(separator=" ", strip=True)
        for p in soup.find_all("p")
        if len(p.get_text(strip=True)) > 40
    ]
    text = "\n\n".join(paragraphs)

    if len(text) > max_chars:
        text = text[:max_chars] + "\n\n[... truncated ...]"
    return text


if __name__ == "__main__":
    url = "https://en.wikipedia.org/wiki/Machine_learning"
    print(f"Scraping: {url}")
    try:
        text = extract_url_text(url)
        print(f"Got {len(text)} characters")
        print("Preview:", text[:300])
    except Exception as e:
        print(f"Error: {e}")
