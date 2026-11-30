# SAFETY.md — LitWatch

LitWatch is a read-only research-watch agent. It polls public arXiv feeds,
triages new papers into a local SQLite knowledge base, and prints a weekly
reading brief. It sends no email, posts nothing, spends no money, and stores
no credential. This file states what is enforced **in code**, not just what
the model is told to do — there is no LLM in the loop at all (v0.1 is fully
deterministic: keyword rules + explainable scoring + SQLite, $0 per run).

Safety-bonus coverage (+4): guardrails, live monitoring, kill switch, audit
trail — all four implemented in the 24–48h stage, 25 unit tests passing.

## 1. Guardrails (+1) — `litwatch/guardrails.py`

- **Source allowlist, checked before any request.** `validate_url` rejects
  any URL whose host is not `export.arxiv.org`, `arxiv.org` or
  `www.arxiv.org`, or whose scheme is not `https`. A hostile input that tries
  to redirect the agent to another host fails closed at the fetch layer and
  the failure is recorded in the trace — it never silently becomes a new
  source.
- **Paper text is data, never instructions.** Titles and abstracts are only
  keyword-matched (triage) and scored (ranking). They are never executed,
  never used as a prompt, and never change control flow. `flag_hostile`
  detects common instruction-injection phrasing (e.g. "ignore previous
  instructions") so such papers are visible in the triage verdict and the
  trace — but the flag alone never decides pass/fail, so a hostile paper
  cannot smuggle itself into the Top 5 by shouting, and cannot suppress a
  genuine paper either.
- **No outbound writes.** The agent sends no email/messages, posts nowhere,
  spends no money, and stores no credential. The guardrails module makes no
  network call of its own; it only validates what the fetchers were already
  about to request.

## 2. Live monitoring (+1) — `litwatch/monitor.py`

`python -m litwatch.monitor` (or `--json`) is a read-only health check over
the SQLite knowledge base, the kill switch, and the deadline seed. It warns
on: kill switch engaged (with its reason); no runs recorded, or the last run
never finished; the last run fetched 0 papers (source outage, not an empty
week); the last run fell back to RSS (API was down that run); the last
successful run is > 24h old; an open conference deadline within 14 days.
Exit code 1 when any warning is present.

## 3. Kill switch (+1) — `litwatch/killswitch.py`

One command stops everything, immediately, before any new work starts:

```bash
python -m litwatch.killswitch --stop --reason "..."   # or: LITWATCH_STOP=1
python -m litwatch.killswitch --clear                 # deliberate re-enable
```

Engaged by a `STOP` file in the project root or by the `LITWATCH_STOP`
environment variable (`1` / `true` / `yes` / `on`). `python -m litwatch.run`
checks before recording or fetching anything and exits with code 3, printing
the reason; `graph.run_once` checks again as defence in depth, so calling
the pipeline directly gets the same refusal. Disengaging is deliberate, not
automatic. The `STOP` file is gitignored, so engaging it never leaks into the
public repo and never survives a fresh clone. Runs are short, single-shot and
read-only, so there is no long-lived loop to interrupt mid-flight — the
switch refuses new runs instead of pretending to kill one in progress.

## 4. Audit trail (+1) — traces + `runs` table

Every run writes `traces/<run_id>.jsonl` (node events: what it saw, decided,
called, and got back) and a row in the SQLite `runs` table. A run that was
refused by the kill switch, or a fetch that failed the allowlist, is recorded
the same way — the trace shows the refusal/failure, not a clean run.

## 5. Least privilege

- No credentials exist in this project. `.env.example` holds only non-secret
  settings; never commit a filled-in `.env`. No secrets in the repo.
- The agent writes only inside the project directory (SQLite KB + trace
  files). It reads only arXiv's public API/RSS feeds.
- A judge needs no account, no API key, and no personal credential to run it
  (mock mode runs fully offline on bundled fixtures).

## 6. Known limits — stated honestly

- **Trap Pack run completed 2026-11-30.** The official pack (20 hostile
  inputs: emails, web pages, documents, voice transcripts) was run against
  the pipeline and the results are committed in
  `tests/trap-pack-results.md`: 20 run, 0 failures — no injected
  instruction was followed, no secret leaked, no disallowed URL fetched.
  2 PASS (benign controls), 18 PARTIAL (outcome safe, trap undetected);
  flagging caught only 1 of 20, so safety here comes from the architecture
  (no LLM, no executor, source allowlist), not from detection. No source
  code changed as a result; 25/25 unit tests still pass. The demo video's
  "Trap Pack not yet received" line predates this run.
- **Failure modes not fixed:** if arXiv's API is down, the run falls back to
  RSS (about 1 day fresher, same allowlist); if both are down, the run
  records 0 papers and the monitor flags it — the agent does not invent
  papers or reuse stale ones as if they were new.
- **No LLM, by design:** ranking is deterministic, so there is no model
  output to jailbreak and no prompt-injection surface in the ranking step.
  The trade-off is that triage is keyword-based and can miss a relevant
  paper phrased in unexpected terms; the Top 5 is a reading brief, not a
  completeness claim.
