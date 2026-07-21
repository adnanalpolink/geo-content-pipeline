from __future__ import annotations

import json
from pathlib import Path

from agents._common import get_model, load_prompt
from dataforseo.client import DataForSEOClient
from dataforseo.keywords import research_keywords
from llm.client import LLMClient, complete_structured
from pipeline.models import KeywordPlan, KeywordSelection


def run(
    llm_client: LLMClient,
    df_client: DataForSEOClient,
    config: dict,
    topic: str,
    location_name: str,
    language_code: str,
    cost_log_path: Path | None = None,
) -> KeywordPlan:
    candidates = research_keywords(df_client, topic, location_name, language_code)
    if not candidates:
        raise RuntimeError(
            f"DataForSEO returned no keyword candidates for '{topic}'. "
            "Check DataForSEO credentials/quota before continuing."
        )

    system = load_prompt("keyword_agent")
    candidates_json = json.dumps([c.model_dump() for c in candidates], indent=2)
    user = (
        f"Topic/seed keyword: {topic}\n\n"
        f"Keyword candidates (from DataForSEO, real search data):\n{candidates_json}"
    )

    selection = complete_structured(
        llm_client,
        system=system,
        user=user,
        model=get_model(config, "keyword_agent"),
        schema=KeywordSelection,
        cost_log_path=cost_log_path,
    )

    return KeywordPlan(
        primary_keyword=selection.primary_keyword,
        secondary_keywords=selection.secondary_keywords,
        search_intent=selection.search_intent,
        rationale=selection.rationale,
        all_candidates=candidates,
    )
