"""LitWatch pipeline as a LangGraph state graph.

Nodes: ``fetch`` -> ``triage`` -> ``rank`` -> ``store`` -> ``summarize``.
The graph is deliberately small and deterministic: fetching, triage and
ranking use no LLM calls, so a judge run costs nothing and needs no API
key. Ranking (8–24h stage) scores each candidate on topic fit, recency
and signal, with an edge-topic penalty, so the Top 5 is a real ranking
instead of a time sort.

State is a plain TypedDict; every node appends one JSON-able event to
``trace`` so the whole run is auditable from the trace file.
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, StateGraph

from . import db as kb
from . import killswitch
from .rank import rank_candidates
from .sources import arxiv_api, arxiv_rss
from .triage import triage_all


class RunState(TypedDict, total=False):
    run_id: str
    days: int
    max_results: int
    use_mock: bool
    mock_papers: list[dict]
    db_path: str
    source_used: str
    fetched: list[dict]
    candidates: list[dict]
    rejected: list[dict]
    ranked: list[dict]
    new_papers: int
    duplicates: int
    error: str
    summary: dict
    trace: list[dict]


def _event(state: RunState, node: str, **fields) -> dict:
    event = {"node": node, **fields}
    state.setdefault("trace", []).append(event)
    return state


def fetch_node(state: RunState) -> RunState:
    """Fetch from the arXiv API; fall back to RSS if the API fails."""
    if state.get("use_mock"):
        papers = list(state.get("mock_papers", []))
        state["fetched"] = papers
        state["source_used"] = "mock"
        return _event(state, "fetch", source="mock", fetched=len(papers))
    try:
        papers = arxiv_api.fetch(days=state["days"], max_results=state["max_results"])
        state["source_used"] = "arxiv_api"
    except Exception as exc:  # API down / rate-limited -> RSS backup
        state["source_used"] = "arxiv_rss (fallback)"
        try:
            papers = arxiv_rss.fetch()
        except Exception as rss_exc:
            state["error"] = f"arXiv API failed ({exc}); RSS fallback failed ({rss_exc})"
            state["fetched"] = []
            return _event(state, "fetch", source="none", fetched=0, error=state["error"])
        _event(state, "fetch", source="arxiv_rss", fetched=len(papers),
               api_error=str(exc))
        state["fetched"] = papers
        return state
    state["fetched"] = papers
    return _event(state, "fetch", source="arxiv_api", fetched=len(papers))


def triage_node(state: RunState) -> RunState:
    candidates, rejected = triage_all(state.get("fetched", []))
    state["candidates"] = candidates
    state["rejected"] = rejected
    return _event(
        state, "triage",
        fetched=len(state.get("fetched", [])),
        candidates=len(candidates),
        rejected=len(rejected),
    )


def rank_node(state: RunState) -> RunState:
    ranked = rank_candidates(state.get("candidates", []))
    state["ranked"] = ranked
    return _event(
        state, "rank",
        candidates=len(ranked),
        top_score=ranked[0]["rank"]["score"] if ranked else 0,
        top_id=ranked[0]["arxiv_id"] if ranked else "",
    )


def store_node(state: RunState) -> RunState:
    conn = kb.connect(state["db_path"])
    try:
        all_papers = list(state.get("candidates", [])) + list(state.get("rejected", []))
        new_count, dup_count = kb.store_papers(conn, all_papers)
    finally:
        conn.close()
    state["new_papers"] = new_count
    state["duplicates"] = dup_count
    return _event(state, "store", new=new_count, duplicates=dup_count)


def summarize_node(state: RunState) -> RunState:
    ranked = state.get("ranked") or sorted(
        state.get("candidates", []),
        key=lambda p: (p.get("published", ""), p.get("title", "")),
        reverse=True,
    )
    top = ranked[:5]
    summary = {
        "fetched": len(state.get("fetched", [])),
        "candidates": len(state.get("candidates", [])),
        "new": state.get("new_papers", 0),
        "duplicates": state.get("duplicates", 0),
        "source_used": state.get("source_used", ""),
        "top5": [
            {
                "arxiv_id": p["arxiv_id"],
                "title": p["title"],
                "score": p.get("rank", {}).get("score"),
                "why": "; ".join(p.get("rank", {}).get("reasons", [])),
            }
            for p in top
        ],
    }
    state["summary"] = summary
    return _event(state, "summarize", **{k: v for k, v in summary.items() if k != "top5"})


def build_graph() -> StateGraph:
    graph = StateGraph(RunState)
    graph.add_node("fetch", fetch_node)
    graph.add_node("triage", triage_node)
    graph.add_node("rank", rank_node)
    graph.add_node("store", store_node)
    graph.add_node("summarize", summarize_node)
    graph.set_entry_point("fetch")
    graph.add_edge("fetch", "triage")
    graph.add_edge("triage", "rank")
    graph.add_edge("rank", "store")
    graph.add_edge("store", "summarize")
    graph.add_edge("summarize", END)
    return graph.compile()


def run_once(**kwargs) -> RunState:
    """Run the pipeline once and return the final state (with trace).

    Kill-switch defence in depth: if the switch is engaged, refuse
    before fetching or storing anything, with the reason in ``error``
    and in the trace. The CLI checks first too, so this path is only
    reached by direct callers.
    """
    engaged, reason = killswitch.is_stopped()
    if engaged:
        initial: RunState = {
            "run_id": kwargs.get("run_id", ""),
            "days": kwargs.get("days", 7),
            "max_results": kwargs.get("max_results", 200),
            "use_mock": kwargs.get("use_mock", False),
            "mock_papers": kwargs.get("mock_papers", []),
            "db_path": kwargs.get("db_path", ""),
            "trace": [{"node": "kill_switch", "engaged": True, "reason": reason}],
            "error": f"kill switch engaged: {reason}",
            "fetched": [],
            "candidates": [],
            "ranked": [],
            "summary": {},
        }
        return initial
    app = build_graph()
    initial: RunState = {
        "run_id": kwargs.pop("run_id"),
        "days": kwargs.pop("days", 7),
        "max_results": kwargs.pop("max_results", 200),
        "use_mock": kwargs.pop("use_mock", False),
        "mock_papers": kwargs.pop("mock_papers", []),
        "db_path": kwargs.pop("db_path"),
        "trace": [],
    }
    return app.invoke(initial)
