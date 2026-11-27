"""Conference deadline watch: seeded data with an explicit status field.

Statuses: ``open`` (submissions live), ``closed`` (window ended; the
next milestone is what matters), ``tba`` (not announced; no date is ever
invented). The seed was verified against official CFP pages on 2026-11-27;
the loader only reads the JSON, it never scrapes, so the demo does not
depend on external deadline sites being reachable.
"""

from __future__ import annotations

import json
from pathlib import Path

VALID_STATUSES = {"open", "closed", "tba"}

DEFAULT_PATH = Path(__file__).parent / "data" / "deadlines.json"


def load(path: str | Path = DEFAULT_PATH) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    for conf in data.get("conferences", []):
        assert conf["status"] in VALID_STATUSES, f"bad status: {conf}"
        if conf["status"] == "tba":
            assert conf.get("paper_deadline") is None, "tba must not carry a date"
    return data


def by_status(data: dict, status: str) -> list[dict]:
    return [c for c in data.get("conferences", []) if c["status"] == status]


def open_deadlines(data: dict) -> list[dict]:
    """The demo leads with these: real, verifiable open windows."""
    return by_status(data, "open")


def summary_lines(data: dict) -> list[str]:
    lines = []
    for conf in data.get("conferences", []):
        name, status = conf["name"], conf["status"]
        if status == "open":
            dl = conf.get("paper_deadline") or conf.get("arr_deadline") or "?"
            lines.append(f"{name}: OPEN, paper/ARR deadline {dl} ({conf.get('timezone', 'AoE')})")
        elif status == "closed":
            lines.append(f"{name}: CLOSED, next milestone: {conf.get('next_milestone', '?')}")
        else:
            lines.append(f"{name}: TBA (not announced yet)")
    return lines
