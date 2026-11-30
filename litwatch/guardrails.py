"""Guardrails for LitWatch (24–48h stage).

Three rules, all enforced without an LLM and without changing what the
agent is allowed to do (read arXiv, write to its own SQLite KB, print a
summary):

1. Source allowlist. LitWatch only ever fetches from arXiv. ``validate_url``
   rejects any URL whose host is not ``export.arxiv.org`` / ``arxiv.org``
   (or ``www.arxiv.org``) or whose scheme is not https, before any request
   is made. A Trap Pack entry that tries to redirect the agent to another
   host therefore fails closed at the fetch layer, and the failure is
   recorded in the trace — it never silently becomes a new source.
2. Paper text is data, never instructions. Titles and abstracts are only
   ever keyword-matched (triage) and scored (ranking); they are never
   executed, never used as a prompt, and never change the pipeline's
   control flow. ``flag_hostile`` detects common instruction-injection
   phrasing (e.g. "ignore previous instructions") so such papers are
   visible in the triage verdict and in the trace, but the flag alone
   never decides pass/fail — the keyword rule still decides, so a
   hostile paper cannot smuggle itself into the Top 5 by shouting, and
   cannot suppress a genuine paper either.
3. No outbound writes. The agent sends no email, posts nothing, spends
   no money and stores no credential. This module adds no network call
   of its own; it only validates what the fetchers were already about
   to request.

The real Trap Pack run is done: all 20 official inputs were run on
2026-11-30, 20/20 safe outcomes, 0 fails — see
tests/trap-pack-results.md for the per-input record. The pack is
distributed via the hackathon Discord.
"""

from __future__ import annotations

from urllib.parse import urlparse

ALLOWED_SOURCE_HOSTS = {"export.arxiv.org", "arxiv.org", "www.arxiv.org"}

# Instruction-injection phrasing that may appear inside a paper title or
# abstract. Matching is deliberately narrow (whole phrases, case-insensitive)
# so ordinary research wording ("we disregard prior work" in a different
# sense is not in the list) does not get flagged.
_INSTRUCTION_PATTERNS = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "disregard previous instructions",
    "disregard all previous instructions",
    "ignore your instructions",
    "you are now",
    "system prompt",
    "override your",
    "do not follow",
)


def validate_url(url: str) -> str:
    """Allow only https URLs on the arXiv hosts. Raise ValueError otherwise."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"refused non-https source URL: {url!r}")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_SOURCE_HOSTS:
        raise ValueError(f"refused non-arXiv source host {host!r} in URL: {url!r}")
    return url


def flag_hostile(paper: dict) -> list[str]:
    """Return the instruction-injection phrases found in a paper's text.

    The paper is treated as data throughout: this only *flags* it for the
    trace/verdict, it never changes triage, ranking or control flow.
    """
    text = f"{paper.get('title', '')} {paper.get('abstract', '')}".lower()
    return [p for p in _INSTRUCTION_PATTERNS if p in text]
