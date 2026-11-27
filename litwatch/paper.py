"""Shared paper record used by every source adapter.

A paper is a plain dict so adapters, triage and the knowledge base stay
decoupled:

    {
        "arxiv_id": "2411.12345v1",   # canonical id, version stripped to base id for dedup
        "base_id":  "2411.12345",
        "title":    "...",
        "abstract": "...",
        "authors":  ["..."],
        "published": "2026-11-25T10:00:00Z",  # ISO 8601 string
        "updated":  "2026-11-25T10:00:00Z",
        "categories": ["cs.AI", "cs.CL"],
        "url":      "https://arxiv.org/abs/2411.12345",
        "source":   "arxiv_api" | "arxiv_rss",
    }
"""

from __future__ import annotations


def base_id(arxiv_id: str) -> str:
    """Strip the version suffix (``v1``, ``v2`` ...) from an arXiv id."""
    arxiv_id = arxiv_id.strip()
    if "v" in arxiv_id.rsplit("/", 1)[-1]:
        head, _, tail = arxiv_id.rpartition("v")
        if tail.isdigit():
            return head
    return arxiv_id


def make_paper(
    arxiv_id: str,
    title: str,
    abstract: str,
    authors: list[str],
    published: str,
    updated: str,
    categories: list[str],
    source: str,
) -> dict:
    arxiv_id = arxiv_id.strip()
    return {
        "arxiv_id": arxiv_id,
        "base_id": base_id(arxiv_id),
        "title": " ".join(title.split()),
        "abstract": " ".join(abstract.split()),
        "authors": authors,
        "published": published,
        "updated": updated,
        "categories": categories,
        "url": f"https://arxiv.org/abs/{base_id(arxiv_id)}",
        "source": source,
    }
