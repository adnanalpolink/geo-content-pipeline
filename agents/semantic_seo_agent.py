from __future__ import annotations

import json
from pathlib import Path

from agents._common import get_model, load_prompt
from llm.client import LLMClient, complete_structured
from pipeline.models import CompetitorPage, KeywordPlan, SerpData, TopicCoverageMap


def run(
    llm_client: LLMClient,
    config: dict,
    keyword_plan: KeywordPlan,
    serp_data: SerpData,
    competitor_pages: list[CompetitorPage],
    cost_log_path: Path | None = None,
) -> TopicCoverageMap:
    system = load_prompt("semantic_seo_agent")

    # Trim competitor content to headings + a text excerpt to keep the prompt
    # a reasonable size — full page text isn't needed for topic/entity mining.
    competitor_summaries = [
        {
            "url": p.url,
            "title": p.title,
            "headings": p.headings,
            "word_count": p.word_count,
            "content_excerpt": p.content_text[:2000],
        }
        for p in competitor_pages
    ]

    user = (
        f"Keyword plan:\n{json.dumps(keyword_plan.model_dump(exclude={'all_candidates'}), indent=2)}\n\n"
        f"SERP data (organic results, People Also Ask, related searches):\n"
        f"{json.dumps(serp_data.model_dump(), indent=2)}\n\n"
        f"Top-ranking competitor page content:\n{json.dumps(competitor_summaries, indent=2)}"
    )

    return complete_structured(
        llm_client,
        system=system,
        user=user,
        model=get_model(config, "semantic_seo_agent"),
        schema=TopicCoverageMap,
        max_tokens=8000,  # reasoning headroom
        cost_log_path=cost_log_path,
    )
