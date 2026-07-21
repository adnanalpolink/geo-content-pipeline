"""DataForSEO Labs: keyword ideas, volume, difficulty, intent.

VERIFY: endpoint path and response shape below reflect DataForSEO Labs'
"Keyword Ideas" (v3) as documented at https://docs.dataforseo.com around the
time this was written. Field paths (keyword_info.search_volume,
keyword_properties.keyword_difficulty, search_intent_info.main_intent) should
be spot-checked against a live response for your account before trusting the
extraction below in production.
"""
from __future__ import annotations

from dataforseo.client import DataForSEOClient
from pipeline.models import KeywordCandidate

_ENDPOINT = "/dataforseo_labs/google/keyword_ideas/live"


def research_keywords(
    client: DataForSEOClient,
    seed_keyword: str,
    location_name: str,
    language_code: str,
    limit: int = 50,
) -> list[KeywordCandidate]:
    payload = [
        {
            "keywords": [seed_keyword],
            "location_name": location_name,
            "language_code": language_code,
            "limit": limit,
        }
    ]
    result = client.post(_ENDPOINT, payload)
    return _parse_candidates(result)


def _parse_candidates(result: dict) -> list[KeywordCandidate]:
    candidates: list[KeywordCandidate] = []
    for task in result.get("tasks") or []:
        for task_result in task.get("result") or []:
            for item in task_result.get("items") or []:
                keyword = item.get("keyword")
                if not keyword:
                    continue
                keyword_info = item.get("keyword_info") or {}
                keyword_props = item.get("keyword_properties") or {}
                intent_info = item.get("search_intent_info") or {}
                candidates.append(
                    KeywordCandidate(
                        keyword=keyword,
                        search_volume=keyword_info.get("search_volume"),
                        keyword_difficulty=keyword_props.get("keyword_difficulty"),
                        intent=intent_info.get("main_intent"),
                    )
                )
    return candidates
