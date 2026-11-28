# AGENT.md — how LitWatch runs

## Model and tech stack

- **Model (v0.1): none — deterministic rules only.** Fetching, triage and
  ranking use keyword matching, scoring and SQLite; no LLM is called, so
  a run costs $0 and needs no API key. An LLM ranking step is not
  planned any more: the deterministic ranker (8–24h stage) already
  separates core agent papers from edge candidates with explainable
  scores; an LLM would add cost and a prompt-injection surface for
  little gain on a Top 5.
- **Language:** Python 3.12.
- **Orchestration:** LangGraph 1.2 (`fetch → triage → rank → store → summarize`).
- **Storage:** SQLite (WAL mode) — `papers` + `runs` tables, dedup by
  arXiv base id.
- **Sources (read-only):** arXiv API (Atom) + arXiv RSS recent listings.
- **Tests:** stdlib `unittest`, no network required.

## What the agent may and may not do

- MAY: read public arXiv API/RSS feeds; write to the local SQLite KB and
  local trace files; print a run summary.
- MAY NOT: send email/messages, post anywhere, spend money, call any
  paid API, write outside the project directory, or store any credential.
- There are no credentials in this project. `.env.example` contains only
  non-secret settings.

## Running

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m litwatch.run --mock   # offline, fixtures
python -m litwatch.run          # live, last 7 days
python -m unittest discover -s tests -v
```

## Guardrails (status)

- v0.1: input is only arXiv's own feeds; triage is a fixed keyword rule,
  so prompt-injection via paper text cannot change behaviour (titles and
  abstracts are treated as data, never as instructions).
- 24–48h stage (done 2026-11-28, 25 unit tests passing):
  - **Kill switch** (`litwatch/killswitch.py`): a `STOP` file in the
    project root or `LITWATCH_STOP=1` refuses any new run — the CLI
    exits 3 before recording, fetching or storing anything, and
    `graph.run_once` refuses the same way. Clear with
    `python -m litwatch.killswitch --clear`. The `STOP` file is
    gitignored. This is the one-click stop behind the safety bonus
    and the Best Kill Switch prize.
  - **Live monitor** (`litwatch/monitor.py`): `python -m litwatch.monitor`
    (or `--json`) reports kill-switch state, KB totals, the last 5 runs
    and open deadlines, and warns on an engaged switch, an unfinished
    or empty last run, an RSS fallback, or a run > 24h old. Exit 1
    when any warning is present.
  - **Guardrails** (`litwatch/guardrails.py`): source allowlist
    (https + `export.arxiv.org` / `arxiv.org` only, checked before any
    request) and hostile-text flagging in the triage verdict — flagged
    papers are visible, but the flag never decides pass/fail.
  - **Trap Pack run: still pending** — the pack is distributed via the
    hackathon Discord, not yet received; no Trap Pack test has been
    fabricated. When it arrives, run it and commit the results.
