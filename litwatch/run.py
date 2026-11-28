"""LitWatch CLI: one unattended run (fetch -> triage -> store -> summary).

Usage:
    python -m litwatch.run                  # live run, last 7 days
    python -m litwatch.run --mock           # offline run on bundled fixtures
    python -m litwatch.run --days 3 --max-results 100

Outputs:
- SQLite knowledge base at --db (default data/litwatch.db)
- JSONL trace at --trace-dir (default traces/<run_id>.jsonl)
- A one-line summary printed to stdout, plus deadline watch lines.

Exit code 0 on a completed run even if zero candidates were found;
exit code 2 if both sources failed; exit code 3 if the kill switch
is engaged (no run is recorded and nothing is fetched or stored).
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from litwatch import db as kb  # noqa: E402
from litwatch import deadlines  # noqa: E402
from litwatch import graph  # noqa: E402
from litwatch import killswitch  # noqa: E402
from litwatch.sources import arxiv_api  # noqa: E402


def _load_mock_papers() -> list[dict]:
    fixture = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "arxiv_sample.xml"
    return arxiv_api.parse_atom(fixture.read_text(encoding="utf-8"), source="mock")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="litwatch", description=__doc__)
    parser.add_argument("--days", type=int, default=7, help="lookback window in days")
    parser.add_argument("--max-results", type=int, default=200)
    parser.add_argument("--db", default="data/litwatch.db", help="SQLite KB path")
    parser.add_argument("--trace-dir", default="traces", help="trace output dir")
    parser.add_argument("--mock", action="store_true", help="offline fixture run")
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args(argv)

    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:6]
    stopped, stop_reason = killswitch.is_stopped()
    if stopped:
        print(f"[litwatch] run refused: kill switch engaged: {stop_reason}")
        print("  clear it with: python -m litwatch.killswitch --clear")
        return 3
    started_at = datetime.now(timezone.utc).isoformat()
    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    trace_dir = Path(args.trace_dir)
    trace_dir.mkdir(parents=True, exist_ok=True)
    trace_path = trace_dir / f"{run_id}.jsonl"

    conn = kb.connect(str(db_path))
    kb.record_run_start(conn, run_id, started_at)
    conn.close()

    mock_papers = _load_mock_papers() if args.mock else []
    final = graph.run_once(
        run_id=run_id,
        days=args.days,
        max_results=args.max_results,
        use_mock=args.mock,
        mock_papers=mock_papers,
        db_path=str(db_path),
    )

    with open(trace_path, "w", encoding="utf-8") as fh:
        for event in final.get("trace", []):
            fh.write(json.dumps({"run_id": run_id, **event}, ensure_ascii=False) + "\n")

    finished_at = datetime.now(timezone.utc).isoformat()
    summary = final.get("summary", {})
    conn = kb.connect(str(db_path))
    kb.record_run_finish(
        conn,
        run_id,
        finished_at,
        summary.get("source_used", ""),
        summary.get("fetched", 0),
        summary.get("candidates", 0),
        summary.get("new", 0),
        summary.get("duplicates", 0),
        str(trace_path),
    )
    conn.close()

    print(f"[litwatch] run {run_id} finished")
    print(f"  source: {summary.get('source_used', '')}")
    print(f"  fetched: {summary.get('fetched', 0)}  candidates: {summary.get('candidates', 0)}"
          f"  new: {summary.get('new', 0)}  duplicates: {summary.get('duplicates', 0)}")
    if final.get("error"):
        print(f"  ERROR: {final['error']}")
    for item in summary.get("top5", []):
        print(f"  - {item['arxiv_id']}  [{item.get('score')}]  {item['title'][:100]}")
        if item.get("why"):
            print(f"      why: {item['why']}")
    print("  deadlines:")
    for line in deadlines.summary_lines(deadlines.load()):
        print(f"    {line}")
    print(f"  trace: {trace_path}")
    return 0 if not final.get("error") else 2


if __name__ == "__main__":
    raise SystemExit(main())
