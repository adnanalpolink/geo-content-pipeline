"""DataForSEO SERP API: organic results, People Also Ask, related searches.

Also used by agents.fact_check_agent as the search backend for verifying
flagged claims — reusing this integration avoids a second search API key.

VERIFY: endpoint path (/serp/google/organic/live/advanced) and the item
"type" discriminators ("organic", "people_also_ask", "related_searches")
against current DataForSEO SERP API docs; response nesting for PAA
sub-questions (via people_also_ask_click_depth) has changed across DataForSEO
API versions in the past.
"""
from __future__ import annotations

from dataforseo.client import DataForSEOClient
from pipeline.models import SerpData, SerpResultItem

_ENDPOINT = "/serp/google/organic/live/advanced"


def get_serp(
    client: DataForSEOClient,
    query: str,
    location_name: str,
    language_code: str,
    paa_click_depth: int = 2,
) -> SerpData:
    payload = [
        {
            "keyword": query,
            "location_name": location_name,
            "language_code": language_code,
            "device": "desktop",
            "people_also_ask_click_depth": paa_click_depth,
        }
    ]
    result = client.post(_ENDPOINT, payload)
    return _parse_serp(query, result)


def search_snippets(
    client: DataForSEOClient,
    query: str,
    location_name: str,
    language_code: str,
    top_n: int = 5,
) -> list[SerpResultItem]:
    """Lightweight wrapper for fact-check queries: just the top organic snippets."""
    serp = get_serp(client, query, location_name, language_code, paa_click_depth=0)
    return serp.organic_results[:top_n]


def _parse_serp(query: str, result: dict) -> SerpData:
    organic: list[SerpResultItem] = []
    paa: list[str] = []
    related: list[str] = []

    for task in result.get("tasks") or []:
        for task_result in task.get("result") or []:
            for item in task_result.get("items") or []:
                item_type = item.get("type")
                if item_type == "organic":
                    organic.append(
                        SerpResultItem(
                            position=item.get("rank_absolute", len(organic) + 1),
                            url=item.get("url", ""),
                            title=item.get("title", ""),
                            description=item.get("description"),
                        )
                    )
                elif item_type == "people_also_ask":
                    for paa_item in item.get("items") or []:
                        question = paa_item.get("title") or paa_item.get("question")
                        if question:
                            paa.append(question)
                elif item_type == "related_searches":
                    related.extend(item.get("items") or [])

    return SerpData(
        query=query,
        organic_results=organic,
        people_also_ask=paa,
        related_searches=related,
    )
