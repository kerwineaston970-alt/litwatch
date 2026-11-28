"""Deterministic ranking of triage candidates for the weekly brief.

This is the 8–24h stage: the 0–8h scaffold's Top 5 was only
time-descending, so edge candidates (poetry-to-video, game theory)
sat next to core agent papers. Ranking fixes that without an LLM:
every score is a sum of explainable components, a run still costs $0
and needs no API key.

Score (0–100, before edge penalty):
- Topic fit, max 55: core keyword in title +20, in abstract +10,
  +8 per distinct subdivision group hit (tool use / planning /
  multi-agent / evaluation), capped at 55.
- Recency, max 20: 20 (<1d), 17 (<2d), 14 (<3d), 10 (<5d), 6 (<7d),
  3 (older), 5 (unknown date).
- Signal, max 15: on-topic primary category (cs.AI / cs.MA) +6,
  substantive abstract (500–5000 chars) +4, 2+ authors +5.
- Edge penalty: -8 per off-topic marker in the title
  (poetry, video generation, game theory, Kantian equilibrium),
  capped at -16. Edge papers sink; they are never removed —
  ranking filters, triage decides what is a candidate.

Each ranked paper carries ``rank``: {score, components, reasons},
so the brief can say *why* a paper is worth reading.
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import config

# Subdivision keywords grouped by the four sub-topics of the watchlist.
SUBDIVISION_GROUPS = {
    "tool use": ["tool use", "tool calling", "function calling"],
    "planning": ["planning"],
    "multi-agent": ["multi-agent", "multiagent"],
    "evaluation": ["agent benchmark", "agent evaluation"],
}

# Off-topic markers that make a candidate borderline for an
# autonomous-agent brief. Title-only: an abstract may mention an
# application domain in passing without the paper being about it.
EDGE_MARKERS = ["poetry", "video generation", "game theory", "kantian equilibrium"]

_ON_TOPIC_CATEGORIES = {"cs.AI", "cs.MA"}
_MAX_EDGE_PENALTY = 16


def _parse_date(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _recency_score(published: str, now: datetime | None) -> int:
    dt = _parse_date(published)
    if dt is None:
        return 5
    now = now or datetime.now(timezone.utc)
    age_days = (now - dt).total_seconds() / 86400
    if age_days < 1:
        return 20
    if age_days < 2:
        return 17
    if age_days < 3:
        return 14
    if age_days < 5:
        return 10
    if age_days < 7:
        return 6
    return 3


def rank_one(paper: dict, now: datetime | None = None) -> dict:
    """Score one triaged candidate; returns the ``rank`` annotation."""
    title = paper.get("title", "")
    abstract = paper.get("abstract", "")
    text = f"{title} {abstract}".lower()
    title_lower = title.lower()
    verdict = paper.get("triage", {})
    core_hits = verdict.get("core_hits", [])
    sub_hits = verdict.get("subdivision_hits", [])

    groups_hit = sorted(
        name
        for name, kws in SUBDIVISION_GROUPS.items()
        if any(kw in text for kw in kws)
    )
    # Fall back to the triage subdivision hits when no verdict is attached
    # (e.g. ranking rows read back from the knowledge base).
    if not groups_hit and sub_hits:
        sub_text = " ".join(sub_hits)
        groups_hit = sorted(
            name
            for name, kws in SUBDIVISION_GROUPS.items()
            if any(kw in sub_text for kw in kws)
        )

    core_in_title = any(kw.lower() in title_lower for kw in config.CORE_KEYWORDS)
    core_in_abstract = bool(core_hits) or any(
        kw.lower() in abstract.lower() for kw in config.CORE_KEYWORDS
    )
    fit = min(55, (20 if core_in_title else 0) + (10 if core_in_abstract else 0) + 8 * len(groups_hit))

    recency = _recency_score(paper.get("published", ""), now)

    categories = paper.get("categories", [])
    signal = 0
    if categories and categories[0] in _ON_TOPIC_CATEGORIES:
        signal += 6
    if 500 <= len(abstract) <= 5000:
        signal += 4
    if len(paper.get("authors", [])) >= 2:
        signal += 5

    edge_markers = [m for m in EDGE_MARKERS if m in title_lower]
    penalty = -min(_MAX_EDGE_PENALTY, 8 * len(edge_markers))

    score = max(0, fit + recency + signal + penalty)

    reasons = []
    if groups_hit:
        reasons.append(" + ".join(groups_hit))
    if core_in_title:
        reasons.append("core topic in title")
    if edge_markers:
        reasons.append("edge topic: " + ", ".join(edge_markers))
    if not reasons:
        reasons.append("triage match")

    return {
        "score": score,
        "components": {
            "topic_fit": fit,
            "recency": recency,
            "signal": signal,
            "edge_penalty": penalty,
        },
        "groups": groups_hit,
        "edge_markers": edge_markers,
        "reasons": reasons,
    }


def rank_candidates(candidates: list[dict], now: datetime | None = None) -> list[dict]:
    """Return candidates sorted best-first, each annotated with ``rank``.

    Ties break on recency, then title, so the order is deterministic.
    """
    ranked = [{**paper, "rank": rank_one(paper, now)} for paper in candidates]
    ranked.sort(
        key=lambda p: (p["rank"]["score"], p.get("published", ""), p.get("title", "")),
        reverse=True,
    )
    return ranked
