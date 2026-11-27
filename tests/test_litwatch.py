"""Unit tests for LitWatch v0.1 (stdlib unittest, no network).

Run:  python -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from litwatch import deadlines, db as kb  # noqa: E402
from litwatch.sources import arxiv_api  # noqa: E402
from litwatch.triage import triage  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "arxiv_sample.xml"


def _paper(title, abstract):
    return {
        "arxiv_id": "2611.99999v1",
        "base_id": "2611.99999",
        "title": title,
        "abstract": abstract,
        "authors": [],
        "published": "",
        "updated": "",
        "categories": ["cs.AI"],
        "url": "https://arxiv.org/abs/2611.99999",
        "source": "test",
    }


class TestTriage(unittest.TestCase):
    def test_passes_with_core_and_subdivision(self):
        verdict = triage(_paper(
            "Tool-Calling LLM Agents",
            "An LLM agent that uses tool calling and planning.",
        ))
        self.assertTrue(verdict["passed"])

    def test_fails_without_subdivision(self):
        # "agentic" is a core hit, but no subdivision keyword.
        verdict = triage(_paper(
            "Efficient Merging of RDF Graphs",
            "The agentic workflow of graph merging is described.",
        ))
        self.assertFalse(verdict["passed"])
        self.assertEqual(verdict["reason"], "no subdivision keyword")

    def test_planning_alone_does_not_pass(self):
        # "planning" is a subdivision hit, but there is no core keyword.
        verdict = triage(_paper(
            "Classical Planning Without Learning",
            "We study planning algorithms for deterministic domains.",
        ))
        self.assertFalse(verdict["passed"])
        self.assertEqual(verdict["reason"], "no core keyword")

    def test_multi_agent_passes(self):
        verdict = triage(_paper(
            "Multi-Agent Collaboration",
            "Autonomous agents coordinate in multi-agent settings.",
        ))
        self.assertTrue(verdict["passed"])


class TestArxivApiParsing(unittest.TestCase):
    def test_fixture_parses_to_four_papers(self):
        papers = arxiv_api.parse_atom(FIXTURE.read_text(encoding="utf-8"), source="mock")
        self.assertEqual(len(papers), 4)
        self.assertEqual(papers[0]["base_id"], "2611.00001")
        self.assertIn("cs.CL", papers[0]["categories"])

    def test_query_is_parenthesised(self):
        query = arxiv_api.build_search_query(days=7)
        self.assertTrue(query.startswith("(cat:cs.AI OR cat:cs.CL OR cat:cs.LG OR cat:cs.MA) AND ("))
        self.assertIn('ti:"LLM agent"', query)
        self.assertIn("submittedDate:[", query)


class TestDeadlines(unittest.TestCase):
    def test_seed_statuses(self):
        data = deadlines.load()
        by_name = {c["name"]: c for c in data["conferences"]}
        self.assertEqual(by_name["ICLR 2027"]["status"], "closed")
        self.assertEqual(by_name["ICML 2027"]["status"], "open")
        self.assertEqual(by_name["ACL 2027"]["status"], "open")
        self.assertEqual(by_name["NeurIPS 2027"]["status"], "tba")
        self.assertIsNone(by_name["NeurIPS 2027"]["paper_deadline"])

    def test_open_deadlines_are_the_demo_leads(self):
        data = deadlines.load()
        names = {c["name"] for c in deadlines.open_deadlines(data)}
        self.assertEqual(names, {"ICML 2027", "ACL 2027"})


class TestKnowledgeBase(unittest.TestCase):
    def test_dedup_counts_new_then_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = kb.connect(os.path.join(tmp, "test.db"))
            papers = arxiv_api.parse_atom(FIXTURE.read_text(encoding="utf-8"), source="mock")
            from litwatch.triage import triage_all
            candidates, rejected = triage_all(papers)
            new1, dup1 = kb.store_papers(conn, candidates + rejected)
            self.assertEqual((new1, dup1), (4, 0))
            new2, dup2 = kb.store_papers(conn, candidates + rejected)
            self.assertEqual((new2, dup2), (0, 4))
            self.assertEqual(kb.count_candidates(conn), 2)
            conn.close()


if __name__ == "__main__":
    unittest.main()
