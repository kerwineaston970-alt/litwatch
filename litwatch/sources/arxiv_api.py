"""arXiv API adapter (Atom feed, read-only).

Builds the calibrated search query, fetches ``export.arxiv.org/api/query``
and parses the Atom response into paper records.

Calibration note (2026-11-28 07:30 CST): both the category group and the
keyword group MUST be wrapped in parentheses. Without them the query
silently degenerates and returned 497,619 mostly-irrelevant papers.
With parentheses, the past 7 days returned 402 papers (~57/day).
"""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import requests

from .. import config
from ..guardrails import validate_url
from ..paper import make_paper

ATOM_NS = "{http://www.w3.org/2005/Atom}"
USER_AGENT = "LitWatch/0.1 (research-watch agent; mailto:litwatch@example.invalid)"


def build_search_query(days: int = config.DEFAULT_DAYS) -> str:
    """Calibrated query: (categories) AND (title/abstract keywords) AND date range."""
    cats = " OR ".join(f"cat:{c}" for c in config.ARXIV_CATEGORIES)
    terms = []
    for kw in config.API_CORE_KEYWORDS:
        terms.append(f'ti:"{kw}"')
        terms.append(f'abs:"{kw}"')
    keywords = " OR ".join(terms)
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    date_range = (
        f"submittedDate:[{start.strftime('%Y%m%d%H%M')} "
        f"TO {end.strftime('%Y%m%d%H%M')}]"
    )
    return f"({cats}) AND ({keywords}) AND {date_range}"


def parse_atom(xml_text: str, source: str = "arxiv_api") -> list[dict]:
    """Parse an arXiv Atom feed into paper records. Raises on bad XML."""
    root = ET.fromstring(xml_text)
    papers: list[dict] = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        id_el = entry.find(f"{ATOM_NS}id")
        title_el = entry.find(f"{ATOM_NS}title")
        summary_el = entry.find(f"{ATOM_NS}summary")
        published_el = entry.find(f"{ATOM_NS}published")
        updated_el = entry.find(f"{ATOM_NS}updated")
        if id_el is None or title_el is None:
            continue
        arxiv_id = id_el.text.strip().rsplit("/", 1)[-1]
        authors = [
            a.find(f"{ATOM_NS}name").text.strip()
            for a in entry.findall(f"{ATOM_NS}author")
            if a.find(f"{ATOM_NS}name") is not None
        ]
        categories = [
            c.get("term")
            for c in entry.findall(f"{ATOM_NS}category")
            if c.get("term")
        ]
        papers.append(
            make_paper(
                arxiv_id=arxiv_id,
                title=title_el.text or "",
                abstract=summary_el.text if summary_el is not None else "",
                authors=authors,
                published=published_el.text if published_el is not None else "",
                updated=updated_el.text if updated_el is not None else "",
                categories=categories,
                source=source,
            )
        )
    return papers


def fetch(
    days: int = config.DEFAULT_DAYS,
    max_results: int = config.DEFAULT_MAX_RESULTS,
    session: requests.Session | None = None,
) -> list[dict]:
    """Fetch recent papers from the arXiv API.

    Retries transient failures (429/5xx, network errors) with backoff.
    Returns papers newest-first. Raises RuntimeError after all retries.
    Guardrail: the source URL is allowlist-checked before any request.
    """
    validate_url(config.ARXIV_API_URL)
    query = build_search_query(days)
    params = {
        "search_query": query,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
        "start": 0,
        "max_results": max_results,
    }
    sess = session or requests.Session()
    headers = {"User-Agent": USER_AGENT}
    last_error: Exception | None = None
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            resp = sess.get(
                config.ARXIV_API_URL,
                params=params,
                headers=headers,
                timeout=config.REQUEST_TIMEOUT_S,
            )
            if resp.status_code == 200:
                return parse_atom(resp.text)
            last_error = RuntimeError(f"arXiv API HTTP {resp.status_code}")
        except Exception as exc:  # network error, timeout, bad XML
            last_error = exc
        if attempt < config.MAX_RETRIES:
            time.sleep(config.RETRY_BACKOFF_S * attempt)
    raise RuntimeError(f"arXiv API fetch failed after {config.MAX_RETRIES} attempts: {last_error}")
