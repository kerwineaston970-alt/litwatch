"""SQLite knowledge base: papers, dedup, and run records.

Schema (v1):
- papers: one row per arXiv base id. Re-inserting the same id updates
  ``last_seen`` / ``triage_pass`` but never duplicates the row
  (``INSERT ... ON CONFLICT(base_id) DO UPDATE``).
- runs: one row per unattended run, with counts and the trace file path,
  so every run is auditable after the fact.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    base_id        TEXT PRIMARY KEY,
    arxiv_id       TEXT NOT NULL,
    title          TEXT NOT NULL,
    abstract       TEXT NOT NULL,
    authors        TEXT NOT NULL,   -- JSON list
    published      TEXT,
    updated        TEXT,
    categories     TEXT NOT NULL,   -- JSON list
    url            TEXT NOT NULL,
    source         TEXT NOT NULL,
    triage_pass    INTEGER NOT NULL DEFAULT 0,
    core_hits      TEXT NOT NULL DEFAULT '[]',
    subdivision_hits TEXT NOT NULL DEFAULT '[]',
    first_seen     TEXT NOT NULL,
    last_seen      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    source_used TEXT,
    fetched     INTEGER NOT NULL DEFAULT 0,
    candidates  INTEGER NOT NULL DEFAULT 0,
    new_papers  INTEGER NOT NULL DEFAULT 0,
    duplicates  INTEGER NOT NULL DEFAULT 0,
    trace_path  TEXT
);
CREATE INDEX IF NOT EXISTS idx_papers_triage ON papers(triage_pass, published);
CREATE INDEX IF NOT EXISTS idx_papers_seen ON papers(last_seen);
"""


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def store_papers(conn: sqlite3.Connection, papers: list[dict]) -> tuple[int, int]:
    """Insert papers with dedup. Returns (new_count, duplicate_count)."""
    now = _now()
    new_count, dup_count = 0, 0
    for p in papers:
        verdict = p.get("triage", {})
        exists = conn.execute(
            "SELECT 1 FROM papers WHERE base_id = ?", (p["base_id"],)
        ).fetchone()
        if exists:
            conn.execute(
                """
                UPDATE papers SET last_seen=?, triage_pass=?, core_hits=?,
                                  subdivision_hits=?, arxiv_id=?
                WHERE base_id=?
                """,
                (
                    now,
                    1 if verdict.get("passed") else 0,
                    json.dumps(verdict.get("core_hits", [])),
                    json.dumps(verdict.get("subdivision_hits", [])),
                    p["arxiv_id"],
                    p["base_id"],
                ),
            )
            dup_count += 1
            continue
        conn.execute(
            """
            INSERT INTO papers
                (base_id, arxiv_id, title, abstract, authors, published,
                 updated, categories, url, source, triage_pass,
                 core_hits, subdivision_hits, first_seen, last_seen)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p["base_id"],
                p["arxiv_id"],
                p["title"],
                p["abstract"],
                json.dumps(p.get("authors", [])),
                p.get("published", ""),
                p.get("updated", ""),
                json.dumps(p.get("categories", [])),
                p["url"],
                p.get("source", ""),
                1 if verdict.get("passed") else 0,
                json.dumps(verdict.get("core_hits", [])),
                json.dumps(verdict.get("subdivision_hits", [])),
                now,
                now,
            ),
        )
        new_count += 1
    conn.commit()
    return new_count, dup_count


def record_run_start(conn: sqlite3.Connection, run_id: str, started_at: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO runs (run_id, started_at) VALUES (?, ?)",
        (run_id, started_at),
    )
    conn.commit()


def record_run_finish(
    conn: sqlite3.Connection,
    run_id: str,
    finished_at: str,
    source_used: str,
    fetched: int,
    candidates: int,
    new_papers: int,
    duplicates: int,
    trace_path: str,
) -> None:
    conn.execute(
        """
        UPDATE runs SET finished_at=?, source_used=?, fetched=?, candidates=?,
                        new_papers=?, duplicates=?, trace_path=?
        WHERE run_id=?
        """,
        (
            finished_at,
            source_used,
            fetched,
            candidates,
            new_papers,
            duplicates,
            trace_path,
            run_id,
        ),
    )
    conn.commit()


def count_candidates(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) FROM papers WHERE triage_pass = 1").fetchone()
    return row[0] if row else 0
