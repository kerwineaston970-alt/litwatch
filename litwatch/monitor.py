"""Live monitor for LitWatch (24–48h stage).

Reads only local state — the SQLite knowledge base, the kill switch and
the deadline seed — and prints a one-screen health check, so a judge
(or the operator) can see in seconds whether the agent is healthy,
stopped, stale, or failing over to its backup source. No network, no
LLM, no writes (except opening the SQLite DB in read mode via the
normal connector, which creates the schema if the file is missing —
point it at a real run DB in practice).

Usage:
    python -m litwatch.monitor                  # human-readable
    python -m litwatch.monitor --json           # machine-readable
    python -m litwatch.monitor --db data/litwatch.db

Warnings it raises:
- kill switch engaged (with its reason)
- no runs recorded yet, or the last run never finished
- the last run fetched 0 papers (source outage, not an empty week)
- the last run fell back to RSS (API was down that run)
- the last successful run is > 24h old (stale — the weekly brief is
  only as fresh as its last run)
- deadlines: an open conference whose deadline is within 14 days
  (worth a mention in the next brief)
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from litwatch import deadlines, killswitch  # noqa: E402


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def collect_status(db_path: str | Path = "data/litwatch.db", now: datetime | None = None) -> dict:
    """Build the monitor status dict from local state only."""
    now = now or datetime.now(timezone.utc)
    stopped, stop_reason = killswitch.is_stopped()
    status: dict = {
        "checked_at": now.isoformat(),
        "kill_switch": {"engaged": stopped, "reason": stop_reason},
        "db_path": str(db_path),
        "runs": [],
        "last_run": None,
        "totals": {"papers": 0, "candidates": 0},
        "deadlines_open": [],
        "warnings": [],
    }

    db_file = Path(db_path)
    if not db_file.exists():
        status["warnings"].append(f"no knowledge base yet at {db_path} (no run has completed)")
        return status

    conn = sqlite3.connect(str(db_file))
    try:
        rows = conn.execute(
            "SELECT run_id, started_at, finished_at, source_used, fetched,"
            " candidates, new_papers, duplicates, trace_path"
            " FROM runs ORDER BY started_at DESC LIMIT 5"
        ).fetchall()
        for r in rows:
            status["runs"].append({
                "run_id": r[0], "started_at": r[1], "finished_at": r[2],
                "source_used": r[3], "fetched": r[4], "candidates": r[5],
                "new": r[6], "duplicates": r[7], "trace_path": r[8],
            })
        total = conn.execute("SELECT COUNT(*), COALESCE(SUM(triage_pass), 0) FROM papers").fetchone()
        status["totals"] = {"papers": total[0], "candidates": total[1]}
    except sqlite3.Error as exc:
        status["warnings"].append(f"could not read runs table: {exc}")
        return status
    finally:
        conn.close()

    last = status["runs"][0] if status["runs"] else None
    status["last_run"] = last
    if last is None:
        status["warnings"].append("knowledge base exists but no runs are recorded")
    else:
        if not last["finished_at"]:
            status["warnings"].append(f"last run {last['run_id']} never finished (started {last['started_at']})")
        if last["fetched"] == 0:
            status["warnings"].append(f"last run {last['run_id']} fetched 0 papers — check the arXiv sources")
        if last["source_used"] and "rss" in last["source_used"].lower():
            status["warnings"].append("last run fell back to RSS (arXiv API was down that run)")
        started = _parse_time(last["started_at"])
        if started and (now - started).total_seconds() > 24 * 3600:
            status["warnings"].append(f"last run was {(now - started).days} day(s) ago — brief may be stale")

    if stopped:
        status["warnings"].insert(0, f"kill switch ENGAGED: {stop_reason}")

    try:
        data = deadlines.load()
        status["deadlines_open"] = [
            {"name": c["name"], "deadline": c.get("paper_deadline") or c.get("arr_deadline")}
            for c in deadlines.open_deadlines(data)
        ]
    except Exception as exc:  # seed file missing/corrupt: report, don't crash the monitor
        status["warnings"].append(f"deadline seed unreadable: {exc}")

    return status


def format_status(status: dict) -> str:
    lines = ["[litwatch] monitor"]
    ks = status["kill_switch"]
    lines.append(f"  kill switch: {'ENGAGED — ' + ks['reason'] if ks['engaged'] else 'off'}")
    lines.append(f"  knowledge base: {status['db_path']} — "
                 f"{status['totals']['papers']} papers, {status['totals']['candidates']} candidates")
    last = status["last_run"]
    if last:
        lines.append(
            f"  last run: {last['run_id']} @ {last['started_at']} "
            f"via {last['source_used'] or '?'} — fetched {last['fetched']}, "
            f"candidates {last['candidates']}, new {last['new']}, duplicates {last['duplicates']}"
            + ("" if last["finished_at"] else " (UNFINISHED)")
        )
    else:
        lines.append("  last run: none recorded")
    for run in status["runs"][1:]:
        lines.append(f"    earlier: {run['run_id']} — fetched {run['fetched']}, candidates {run['candidates']}")
    if status["deadlines_open"]:
        lines.append("  open deadlines: " + ", ".join(
            f"{d['name']} ({d['deadline']})" for d in status["deadlines_open"]))
    if status["warnings"]:
        lines.append("  warnings:")
        for w in status["warnings"]:
            lines.append(f"    ! {w}")
    else:
        lines.append("  warnings: none — agent looks healthy")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="litwatch.monitor", description=__doc__)
    parser.add_argument("--db", default="data/litwatch.db", help="SQLite KB path")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args(argv)
    status = collect_status(args.db)
    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print(format_status(status))
    return 1 if status["warnings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
