"""LitWatch configuration: topic, sources, keywords, deadlines.

All values here were decided before kickoff (planning only) or verified
in the kickoff-morning calibration run (2026-11-28 07:30 CST).
No secrets live in this module.
"""

TOPIC = "autonomous LLM agents"

# arXiv categories for the watchlist. cs.MA (multiagent systems) was added
# pre-kickoff because it maps directly onto "multi-agent collaboration".
ARXIV_CATEGORIES = ["cs.AI", "cs.CL", "cs.LG", "cs.MA"]

# Core keywords for the arXiv API query (title/abstract). This is the exact
# query calibrated on 2026-11-28: past 7 days it returned 402 papers
# (~57/day). Both groups MUST be parenthesised in the query string:
# unparenthesised `cat:A OR cat:B ... AND (keywords)` silently fails and
# returned 497,619 mostly-irrelevant papers during calibration.
API_CORE_KEYWORDS = ["LLM agent", "autonomous agent", "agentic"]

# Full keyword lists for the second-stage (local) triage filter.
CORE_KEYWORDS = ["llm agent", "autonomous agent", "agentic", "ai agent"]
SUBDIVISION_KEYWORDS = [
    "tool use",
    "tool calling",
    "function calling",
    "planning",
    "multi-agent",
    "multiagent",
    "agent benchmark",
    "agent evaluation",
]

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ARXIV_RSS_URLS = {
    "cs.AI": "https://arxiv.org/list/cs.AI/recent",
    "cs.CL": "https://arxiv.org/list/cs.CL/recent",
    "cs.LG": "https://arxiv.org/list/cs.LG/recent",
    "cs.MA": "https://arxiv.org/list/cs.MA/recent",
}

# HTTP behaviour for the read-only arXiv sources.
REQUEST_TIMEOUT_S = 30
MAX_RETRIES = 3
RETRY_BACKOFF_S = 10

# Default run parameters (overridable from the CLI / environment).
DEFAULT_DAYS = 7
DEFAULT_MAX_RESULTS = 200
