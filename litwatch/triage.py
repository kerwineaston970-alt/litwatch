"""Second-stage triage: deterministic keyword filter over title + abstract.

Why a second stage exists: the API query's core keywords alone return
~57 papers/day (402 in the past 7 days at calibration). A weekly brief
needs a Top 5, so candidates must also hit at least one subdivision
keyword (tool use / planning / multi-agent / agent benchmark ...).
Calibration also found false positives (e.g. an RDF-merge paper) that
only keyword matching on title/abstract can catch this way; a later
stage (8–24h) adds ranking on top of this filter.

Rule: pass iff (≥1 core keyword) AND (≥1 subdivision keyword),
matched case-insensitively in title + abstract. A lone ``planning``
hit does NOT pass on its own — it still needs a core keyword.
"""

from __future__ import annotations

from . import config
from .guardrails import flag_hostile


def triage(paper: dict) -> dict:
    """Return the triage verdict for one paper record."""
    text = f"{paper.get('title', '')} {paper.get('abstract', '')}".lower()
    core_hits = [kw for kw in config.CORE_KEYWORDS if kw in text]
    sub_hits = [kw for kw in config.SUBDIVISION_KEYWORDS if kw in text]
    passed = bool(core_hits) and bool(sub_hits)
    reason = (
        "core+subdivision match"
        if passed
        else ("no core keyword" if not core_hits else "no subdivision keyword")
    )
    return {
        "passed": passed,
        "core_hits": core_hits,
        "subdivision_hits": sub_hits,
        "reason": reason,
        # Guardrail (24–48h): paper text is data, never instructions.
        # Flagging only records the finding; it never decides pass/fail.
        "hostile_flags": flag_hostile(paper),
    }


def triage_all(papers: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split papers into (candidates, rejected), each annotated with its verdict."""
    candidates, rejected = [], []
    for paper in papers:
        verdict = triage(paper)
        annotated = {**paper, "triage": verdict}
        (candidates if verdict["passed"] else rejected).append(annotated)
    return candidates, rejected
