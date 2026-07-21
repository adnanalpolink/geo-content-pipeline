from __future__ import annotations

from pathlib import Path

from agents._common import get_model, load_prompt
from llm.client import LLMClient, complete_structured
from pipeline.models import AuthorContext, Draft, EeatReport
from utils.markdown import render_draft


def run(
    llm_client: LLMClient,
    config: dict,
    draft: Draft,
    author_context: AuthorContext | None = None,
    cost_log_path: Path | None = None,
) -> EeatReport:
    system = load_prompt("eeat_agent")
    author_block = (
        f"Author/brand context:\n{author_context.model_dump_json(indent=2)}"
        if author_context
        else "Author/brand context: (none provided — score generically, but note in "
        "findings if the draft would benefit from real author grounding)"
    )
    user = f"Draft article:\n\n{render_draft(draft)}\n\n{author_block}"

    return complete_structured(
        llm_client,
        system=system,
        user=user,
        model=get_model(config, "eeat_agent"),
        schema=EeatReport,
        max_tokens=8000,  # reasoning headroom
        cost_log_path=cost_log_path,
    )
