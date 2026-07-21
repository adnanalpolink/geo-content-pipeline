"""Renders structured Draft/Outline models to Markdown.

This is the ONLY place Markdown text is produced from structured data. Every
pipeline stage before this one reads/writes JSON models (pipeline.models),
never prose it has to re-parse — this is the direct fix for the old script's
fragile Roman-numeral regex section splitter.
"""
from __future__ import annotations

from pipeline.models import Draft, Outline


def render_draft(draft: Draft) -> str:
    lines = [f"# {draft.title}", ""]
    for section in draft.sections:
        lines.append(f"{'#' * section.level} {section.heading}")
        lines.append("")
        lines.append(section.content.strip())
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def render_outline(outline: Outline) -> str:
    lines = [f"# {outline.title}", ""]
    for section in outline.sections:
        lines.append(
            f"{'#' * section.level} {section.heading}  "
            f"_(intent: {section.intent}; ~{section.target_words} words)_"
        )
        lines.append("")
    return "\n".join(lines).strip() + "\n"
