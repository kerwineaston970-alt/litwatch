"""arXiv RSS adapter (freshness backup for the API).

The API's newest filtered hit lagged ~1 day behind the RSS listings in the
2026-11-28 calibration (API newest: Nov 25; RSS cs.AI recent: Thu Nov 26,
248 entries). RSS is therefore the freshness backup: when the API is down
or stale, the run falls back to these listings and the trace records it.

RSS entries carry title + link + a short description; abstracts are
shorter than the API's, so triage still works (title + summary text).
"""

from __future__ import annotations

import time

import feedparser

from .. import config
from ..guardrails import validate_url
from ..paper import make_paper

USER_AGENT = "LitWatch/0.1 (research-watch agent)"


def _parse_entry(entry, category: str) -> dict | None:
    link = getattr(entry, "link", "") or ""
    arxiv_id = link.rstrip("/").rsplit("/", 1)[-1]
    if not arxiv_id or "." not in arxiv_id:
        return None
    published = getattr(entry, "published", "") or getattr(entry, "updated", "") or ""
    return make_paper(
        arxiv_id=arxiv_id,
        title=getattr(entry, "title", "") or "",
        abstract=getattr(entry, "summary", "") or getattr(entry, "description", "") or "",
        authors=[],
        published=published,
        updated=published,
        categories=[category],
        source="arxiv_rss",
    )


def fetch_category(category: str, retries: int = config.MAX_RETRIES) -> list[dict]:
    """Fetch one category's recent-listing RSS feed."""
    url = config.ARXIV_RSS_URLS[category]
    validate_url(url)  # guardrail: only arXiv hosts, before any request
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            feed = feedparser.parse(url, agent=USER_AGENT)
            if getattr(feed, "bozo", 0) and not feed.entries:
                raise RuntimeError(f"RSS parse failed for {url}: {feed.bozo_exception}")
            papers = []
            for entry in feed.entries:
                paper = _parse_entry(entry, category)
                if paper is not None:
                    papers.append(paper)
            return papers
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(config.RETRY_BACKOFF_S * attempt)
    raise RuntimeError(f"RSS fetch failed for {url} after {retries} attempts: {last_error}")


def fetch(categories: list[str] | None = None) -> list[dict]:
    """Fetch recent listings for all watched categories, deduplicated by id."""
    categories = categories or config.ARXIV_CATEGORIES
    seen: set[str] = set()
    papers: list[dict] = []
    for cat in categories:
        for paper in fetch_category(cat):
            if paper["base_id"] in seen:
                continue
            seen.add(paper["base_id"])
            papers.append(paper)
    return papers
