# AGENT.md — how LitWatch runs

## Model and tech stack

- **Model (v0.1): none — deterministic rules only.** Fetching and triage
  use keyword matching and SQLite; no LLM is called, so a run costs $0
  and needs no API key. An LLM ranking step is planned for the 8–24h
  stage; when it lands, this file will name the exact model, what it is
  allowed to decide, and its cost per run.
- **Language:** Python 3.12.
- **Orchestration:** LangGraph 1.2 (`fetch → triage → store → summarize`).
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
- 24–48h stage: kill switch, live monitor, Trap Pack run (pending —
  the Trap Pack is distributed via the hackathon Discord, not yet received).
