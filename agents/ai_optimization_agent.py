from __future__ import annotations

import json
from pathlib import Path

from agents._common import get_model, load_prompt
from llm.client import LLMClient, complete_structured
from pipeline.models import AiOptimizationReport, Draft, TopicCoverageMap
from utils.markdown import render_draft


def run(
    llm_client: LLMClient,
    config: dict,
    draft: Draft,
    topic_map: TopicCoverageMap,
    cost_log_path: Path | None = None,
) -> AiOptimizationReport:
    system = load_prompt("ai_optimization_agent")
    user = (
        f"Draft article:\n\n{render_draft(draft)}\n\n"
        f"Semantic SEO coverage map (question clusters to check for direct answers):\n"
        f"{json.dumps(topic_map.model_dump(), indent=2)}"
    )

    return complete_structured(
        llm_client,
        system=system,
        user=user,
        model=get_model(config, "ai_optimization_agent"),
        schema=AiOptimizationReport,
        max_tokens=8000,  # reasoning headroom
        cost_log_path=cost_log_path,
    )
