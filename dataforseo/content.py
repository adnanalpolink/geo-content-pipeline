"""DataForSEO On-Page API: content parsing for competitor URLs.

Replaces the old script's newspaper3k scraping — we never fetch competitor
pages ourselves.

VERIFY: this uses On-Page API's "Instant Pages" endpoint
(/on_page/instant_pages), which fetches and parses a single URL without
needing a crawl task/task_id round-trip. Confirm this is enabled on your
DataForSEO subscription — some accounts only have crawl-based On-Page access,
and DataForSEO also has a separate "Content Analysis" product line that
covers similar ground with different response shapes. If instant_pages isn't
available, this module's endpoint/parsing will need to change to the
crawl-task flow (task_post -> poll -> task_get).
"""
from __future__ import annotations

from dataforseo.client import DataForSEOClient
from pipeline.models import CompetitorPage

_ENDPOINT = "/on_page/instant_pages"


def fetch_competitor_pages(
    client: DataForSEOClient, urls: list[str], sample_size: int = 6
) -> list[CompetitorPage]:
    pages: list[CompetitorPage] = []
    for url in urls[:sample_size]:
        payload = [{"url": url, "enable_javascript": True}]
        result = client.post(_ENDPOINT, payload)
        page = _parse_page(url, result)
        if page:
            pages.append(page)
    return pages


def _parse_page(url: str, result: dict) -> CompetitorPage | None:
    for task in result.get("tasks") or []:
        for task_result in task.get("result") or []:
            for item in task_result.get("items") or []:
                meta = item.get("meta") or {}
                htags = meta.get("htags") or {}
                headings = [
                    *(htags.get("h1") or []),
                    *(htags.get("h2") or []),
                    *(htags.get("h3") or []),
                ]
                return CompetitorPage(
                    url=url,
                    title=meta.get("title"),
                    headings=headings,
                    word_count=item.get("plain_text_word_count") or meta.get("content", {}).get("plain_text_word_count"),
                    content_text=item.get("plain_text", "") or "",
                )
    return None
