from __future__ import annotations

import json
from pathlib import Path

from agents._common import get_model, load_prompt
from llm.client import LLMClient, complete_structured
from pipeline.models import KeywordPlan, Outline, TopicCoverageMap


def run(
    llm_client: LLMClient,
    config: dict,
    topic: str,
    keyword_plan: KeywordPlan,
    topic_map: TopicCoverageMap,
    cost_log_path: Path | None = None,
) -> Outline:
    system = load_prompt("outline_agent")
    user = (
        f"Topic: {topic}\n\n"
        f"Keyword plan:\n{json.dumps(keyword_plan.model_dump(exclude={'all_candidates'}), indent=2)}\n\n"
        f"Semantic SEO coverage map:\n{json.dumps(topic_map.model_dump(), indent=2)}"
    )

    outline = complete_structured(
        llm_client,
        system=system,
        user=user,
        model=get_model(config, "outline_agent"),
        schema=Outline,
        max_tokens=16000,  # reasoning models spend budget on reasoning before emitting JSON
        cost_log_path=cost_log_path,
    )

    # Guarantee unique section ids even if the model slips up — downstream
    # stages (drafting, editor) index sections by id.
    seen: set[str] = set()
    for i, section in enumerate(outline.sections):
        if not section.id or section.id in seen:
            section.id = f"sec-{i + 1}"
        seen.add(section.id)

    return outline
