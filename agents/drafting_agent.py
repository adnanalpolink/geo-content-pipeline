from __future__ import annotations

import json
import logging
from pathlib import Path

from agents._common import get_model, load_prompt
from llm.client import LLMClient, complete_text
from pipeline.models import AuthorContext, Draft, DraftSection, KeywordPlan, Outline, TopicCoverageMap

logger = logging.getLogger(__name__)


def run(
    llm_client: LLMClient,
    config: dict,
    outline: Outline,
    keyword_plan: KeywordPlan,
    topic_map: TopicCoverageMap,
    author_context: AuthorContext | None = None,
    cost_log_path: Path | None = None,
) -> Draft:
    system = load_prompt("drafting_agent")
    model = get_model(config, "drafting_agent")

    outline_json = json.dumps(outline.model_dump(), indent=2)
    keyword_json = json.dumps(keyword_plan.model_dump(exclude={"all_candidates"}), indent=2)
    topic_map_json = json.dumps(topic_map.model_dump(), indent=2)
    author_json = json.dumps(author_context.model_dump()) if author_context else "(none provided)"

    sections: list[DraftSection] = []
    for section in outline.sections:
        logger.info("Drafting section: %s", section.heading)
        user = (
            f"Full outline (for context):\n{outline_json}\n\n"
            f"Section to write now:\n{section.model_dump_json(indent=2)}\n\n"
            f"Keyword plan:\n{keyword_json}\n\n"
            f"Semantic SEO coverage map:\n{topic_map_json}\n\n"
            f"Author/brand context:\n{author_json}"
        )
        content = complete_text(
            llm_client,
            system=system,
            user=user,
            model=model,
            # Reasoning models consume budget on reasoning before emitting the
            # prose, so keep a high floor even for short sections.
            max_tokens=max(4000, int(section.target_words * 4)),
            cost_log_path=cost_log_path,
            stage_label=f"drafting_agent:{section.id}",
        )
        sections.append(
            DraftSection(id=section.id, heading=section.heading, level=section.level, content=content)
        )

    return Draft(title=outline.title, sections=sections, version=1)
