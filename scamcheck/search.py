"""Web research through Tavily."""

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from tavily import TavilyClient

from . import config
from .errors import NotConfiguredError, ScamCheckError
from .models import Source

log = logging.getLogger(__name__)


@lru_cache
def _client() -> TavilyClient:
    key = os.getenv("TAVILY_API_KEY")
    if not key:
        raise NotConfiguredError("The server is missing its TAVILY_API_KEY.")
    return TavilyClient(api_key=key)


def build_queries(company: str, domain: str) -> list[str]:
    queries = []
    if company:
        queries += [
            f"{company} company official website",
            f"{company} job scam fake recruiter complaints",
            f"{company} employee reviews glassdoor reddit",
        ]
    if domain:
        queries.append(f"{domain} recruiter email legitimate or scam")
    return queries


def _search(query: str) -> list[dict]:
    response = _client().search(
        query,
        max_results=config.RESULTS_PER_SEARCH,
        timeout=config.SEARCH_TIMEOUT_SECONDS,
    )
    return response.get("results", [])


def research(company: str, domain: str) -> tuple[list[Source], int]:
    """Run all searches at once. Returns the sources and how many searches failed."""
    queries = build_queries(company, domain)
    if not queries:
        return [], 0
    _client()  # Report a missing key as such, not as a failed search.

    batches, failed = [], 0
    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        for query, future in [(q, pool.submit(_search, q)) for q in queries]:
            try:
                batches.append(future.result())
            except Exception:
                log.exception("Search failed: %r", query)
                failed += 1
    if failed == len(queries):
        raise ScamCheckError("Web search is unavailable right now. Try again in a minute.")
    return select_sources(batches), failed


def select_sources(batches: list[list[dict]]) -> list[Source]:
    """Take results from each search in turn, so all get a share of the budget."""
    sources, seen, used = [], set(), 0
    for rank in range(max(map(len, batches), default=0)):
        for batch in batches:
            if rank >= len(batch):
                continue
            url = batch[rank].get("url", "")
            if not url.startswith(("http://", "https://")) or url in seen:
                continue
            snippet = " ".join((batch[rank].get("content") or "").split())
            snippet = snippet[: config.SNIPPET_CHARS]
            title = (batch[rank].get("title") or url)[:120]
            size = len(title) + len(url) + len(snippet)
            if used + size > config.EVIDENCE_CHARS:
                continue
            seen.add(url)
            used += size
            sources.append(Source(id=len(sources) + 1, title=title, url=url, snippet=snippet))
    return sources
