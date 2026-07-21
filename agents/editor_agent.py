from __future__ import annotations

import logging
from pathlib import Path

from agents._common import get_model, load_prompt
from llm.client import LLMClient, complete_structured
from pipeline.models import (
    AiOptimizationReport,
    Draft,
    DraftSection,
    EditorEdits,
    EditResult,
    EeatReport,
    FactCheckReport,
)

logger = logging.getLogger(__name__)


def run(
    llm_client: LLMClient,
    config: dict,
    draft: Draft,
    eeat_report: EeatReport,
    ai_opt_report: AiOptimizationReport,
    fact_check_report: FactCheckReport,
    cost_log_path: Path | None = None,
) -> EditResult:
    system = load_prompt("editor_agent")

    # Give the model the sections as an id -> content map so it knows exactly
    # which ids to return edits against — headings/levels are intentionally
    # withheld because it must not (and cannot) change them.
    sections_for_prompt = [
        {"id": s.id, "heading": s.heading, "content": s.content} for s in draft.sections
    ]
    user = (
        f"Article title: {draft.title}\n\n"
        f"Current sections (revise the `content` of each as needed, keyed by `id`):\n"
        f"{_json(sections_for_prompt)}\n\n"
        f"E-E-A-T critique:\n{eeat_report.model_dump_json(indent=2)}\n\n"
        f"AI-optimization critique:\n{ai_opt_report.model_dump_json(indent=2)}\n\n"
        f"Fact-check results (for claims flagged as unverifiable):\n"
        f"{fact_check_report.model_dump_json(indent=2)}"
    )

    edits = complete_structured(
        llm_client,
        system=system,
        user=user,
        model=get_model(config, "editor_agent"),
        schema=EditorEdits,
        max_tokens=16000,  # reasoning headroom + full revised section content
        temperature=0.2,
        cost_log_path=cost_log_path,
    )

    # Reconstruct the Draft from the EXISTING structure: id/heading/level/order
    # all come from the current draft, never from the model. Any section the
    # model returns a matching id for gets its new content; sections it omits
    # keep their original content; ids it invents are ignored (with a warning).
    edits_by_id = {e.id: e.content for e in edits.sections if e.id}
    unknown_ids = set(edits_by_id) - {s.id for s in draft.sections}
    if unknown_ids:
        logger.warning("Editor returned unknown section ids (ignored): %s", sorted(unknown_ids))

    new_sections = [
        DraftSection(
            id=s.id,
            heading=s.heading,
            level=s.level,
            content=edits_by_id.get(s.id, s.content) or s.content,
        )
        for s in draft.sections
    ]
    new_draft = Draft(title=draft.title, sections=new_sections, version=draft.version + 1)
    return EditResult(draft=new_draft, changelog=edits.changelog)


def _json(obj) -> str:
    import json

    return json.dumps(obj, indent=2, ensure_ascii=False)
