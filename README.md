# LitWatch — a research-watch agent for autonomous LLM agents

**Agentware 2026 · Track T3 Research & Study · 72-hour hackathon entry**
Kickoff 2026-11-28 02:00 → code freeze 2026-12-01 02:00 (Beijing).

LitWatch watches one research topic — **autonomous LLM agents** (tool use,
planning, multi-agent collaboration, agent evaluation) — polls trusted
sources, triages new papers into a deduplicated SQLite knowledge base,
watches conference deadlines, and produces a weekly reading brief
(Top 5 + why each is worth reading).

## Demo video (1:58)

[Watch the demo (mp4, 2.8 MB)](demo/litwatch-demo.mp4) — one full
unattended run: the mock run live on screen (4 papers in, 2 candidates,
Top 1 scored 70), a real-data cutaway (403 papers → 32 candidates),
Top 5 + deadlines, guardrails + kill switch, and the judge reproduction
path (~30 s). AI voiceover; the run on screen is a real recorded mock
run, not staged output.

## What it does (v0.1, 0–8h scaffold)

- **arXiv API adapter** — calibrated query over cs.AI / cs.CL / cs.LG / cs.MA,
  past 7 days ≈ 400 papers; both query groups parenthesised (an
  unparenthesised query silently returned ~500k irrelevant papers).
- **arXiv RSS adapter** — freshness backup (RSS runs ~1 day ahead of the API).
- **Second-stage triage** — a paper becomes a candidate only if its title
  or abstract hits ≥1 core keyword *and* ≥1 subdivision keyword.
- **SQLite knowledge base** — dedup by arXiv base id, every run recorded.
- **Deadline watch** — seeded, verified 2026-11-27: ICML 2027 and ACL 2027
  open; ICLR 2027 closed (next milestone: decisions Dec 16); NeurIPS 2027
  TBA (no date invented).
- **LangGraph pipeline** — `fetch → triage → store → summarize`, with a
  JSONL audit trace for every run.
- **Kill switch** — `python -m litwatch.killswitch --stop --reason "..."`
  refuses any new run (exit 3, nothing fetched or stored) until
  `python -m litwatch.killswitch --clear`; `LITWATCH_STOP=1` works too.
- **Live monitor** — `python -m litwatch.monitor` reads the KB, the kill
  switch and the deadline seed and warns about an engaged switch, an
  unfinished or empty last run, an RSS fallback, or a stale brief.
- **Guardrails** — source allowlist (arXiv hosts only, https only,
  checked before any request); paper titles/abstracts are data, never
  instructions — instruction-injection phrasing is flagged in the
  triage verdict but cannot change triage, ranking or control flow.
  Trap Pack run still pending: the pack is distributed via the
  hackathon Discord and has not been received yet.
- **Mock mode** — bundled fixtures let a judge run the whole pipeline
  offline in under a minute.

## Quickstart (judge run, < 15 min)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v   # 25 unit tests, no network
python -m litwatch.run --mock             # offline demo run on fixtures
python -m litwatch.run                    # live run (arXiv API, last 7 days)
python -m litwatch.monitor                # health check: kill switch, last run, deadlines
```

No API key, no account, no secrets. The live run only reads the public
arXiv API/RSS feeds.

## Cost of one judge run

**$0.** LitWatch makes zero LLM calls: fetching, triage and ranking are
deterministic (keyword rules + explainable scoring + SQLite). arXiv is
free and keyless. Ranking is deliberately not LLM-based: a deterministic
ranker already separates core agent papers from edge candidates, and an
LLM would add cost and a prompt-injection surface for little gain on a
Top 5. See `AGENT.md` for the scoring breakdown.

## Safety

- **Read-only sources.** LitWatch only ever *reads* arXiv. It sends no
  email, posts nothing, spends no money.
- **Least privilege.** No credentials exist in v0.1; `.env.example` holds
  only non-secret settings. Never commit a filled-in `.env`.
- **Kill switch / guardrails / live monitor:** done in the 24–48h stage
  (see below); the run against the hackathon Trap Pack is still pending
  — the pack is distributed via Discord and has not been received yet.
- **Audit trail.** Every run writes `traces/<run_id>.jsonl` (node events)
  and a row in the `runs` table.

## Project layout

```
litwatch/
  litwatch/
    config.py        topic, categories, keywords, source URLs
    paper.py         shared paper record
    sources/arxiv_api.py   Atom API adapter (calibrated query)
    sources/arxiv_rss.py   RSS adapter (freshness backup)
    triage.py        second-stage keyword filter
    db.py            SQLite KB + dedup + run records
    deadlines.py     deadline watch (open/closed/tba)
    graph.py         LangGraph pipeline
    run.py           CLI: one unattended run
    killswitch.py    STOP-file / env-var kill switch + CLI
    monitor.py       live health check from KB + kill switch + deadlines
    guardrails.py    source allowlist + hostile-text flagging
    data/deadlines.json    verified deadline seed
  tests/             unittest suite + Atom fixtures
  traces/            JSONL audit traces (gitignored except samples)
```

## Status

- 0–8h (Nov 28 daytime): scaffold + source adapters + KB + traces. ✅
- 8–24h: ranking, weekly brief (Top 5), scheduler. ✅ (ranking done;
  scheduler is the weekly brief cadence, not a separate daemon)
- 24–48h: guardrails, kill switch, monitor panel, mock mode. ✅ (code
  done and tested; Trap Pack run still pending — pack not received)
- 48–66h: demo video (≤3 min, one full unattended run), judge dry run.
- 66–72h: buffer + submit (before Dec 1 02:00 Beijing).

## License

MIT — see `LICENSE`.
