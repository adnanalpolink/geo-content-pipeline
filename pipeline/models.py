"""Shared data shapes passed between pipeline stages.

Everything downstream of the outline stage works off these structured models,
never off regex-parsed prose. Markdown is only ever rendered from these models
at the very end (utils/markdown.py) — this replaces the old script's fragile
Roman-numeral regex section splitter.
"""
from __future__ import annotations

import json
from typing import Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


def _coerce_to_str(v: object) -> str:
    """Tolerantly turn whatever the model returned for a text field into a
    string — models sometimes emit a list/object where a string was asked
    for, and an advisory field should never crash validation over that."""
    if v is None:
        return ""
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


# --- Stage 1: Keywords -------------------------------------------------------

class KeywordCandidate(BaseModel):
    keyword: str
    search_volume: int | None = None
    keyword_difficulty: int | None = None
    intent: str | None = None


class KeywordSelection(BaseModel):
    """LLM-facing schema: the model only chooses from candidates, it never
    has to reproduce the full candidate list back to us."""

    primary_keyword: str
    secondary_keywords: list[str] = Field(default_factory=list)
    search_intent: str
    rationale: str


class KeywordPlan(BaseModel):
    primary_keyword: str
    secondary_keywords: list[str] = Field(default_factory=list)
    search_intent: str
    rationale: str
    all_candidates: list[KeywordCandidate] = Field(default_factory=list)


# --- Stage 2: SERP + competitor research (no LLM, raw data) -----------------

class SerpResultItem(BaseModel):
    position: int
    url: str
    title: str
    description: str | None = None


class SerpData(BaseModel):
    query: str
    organic_results: list[SerpResultItem] = Field(default_factory=list)
    people_also_ask: list[str] = Field(default_factory=list)
    related_searches: list[str] = Field(default_factory=list)


class CompetitorPage(BaseModel):
    url: str
    title: str | None = None
    headings: list[str] = Field(default_factory=list)
    word_count: int | None = None
    content_text: str = ""


# --- Stage 3: Semantic SEO ---------------------------------------------------

class TopicCoverageMap(BaseModel):
    must_cover_entities: list[str] = Field(default_factory=list)
    must_cover_subtopics: list[str] = Field(default_factory=list)
    question_clusters: list[str] = Field(default_factory=list)  # from PAA, grouped
    notes: str = ""


# --- Stage 4: Outline ---------------------------------------------------------

class OutlineSection(BaseModel):
    id: str
    heading: str
    level: Literal[2, 3] = 2
    intent: str = ""
    target_words: int = 200


class Outline(BaseModel):
    title: str
    sections: list[OutlineSection] = Field(default_factory=list)


# --- Stage 5: Draft ------------------------------------------------------------

class DraftSection(BaseModel):
    id: str
    heading: str
    level: Literal[2, 3] = 2
    content: str = ""


class Draft(BaseModel):
    title: str
    sections: list[DraftSection] = Field(default_factory=list)
    version: int = 1


# --- Stage 6: Critique / fact-check --------------------------------------------

class CritiqueFinding(BaseModel):
    dimension: str
    severity: Literal["high", "medium", "low"]
    issue: str
    location: str = ""
    suggested_fix: str = ""


class EeatReport(BaseModel):
    experience_score: int
    expertise_score: int
    authoritativeness_score: int
    trustworthiness_score: int
    overall_score: int
    findings: list[CritiqueFinding] = Field(default_factory=list)
    unverifiable_claims: list[str] = Field(default_factory=list)


class AiOptimizationReport(BaseModel):
    citability_score: int
    findings: list[CritiqueFinding] = Field(default_factory=list)


class ClaimVerdict(BaseModel):
    claim: str
    verdict: Literal["verified", "refuted", "inconclusive"]
    evidence: str = ""
    source_urls: list[str] = Field(default_factory=list)


class FactCheckReport(BaseModel):
    verdicts: list[ClaimVerdict] = Field(default_factory=list)


class ChangelogEntry(BaseModel):
    """Advisory record of what the editor changed. Deliberately lenient —
    this is human-readable metadata written to disk, never re-parsed by the
    pipeline, so a model that renames keys or emits a non-string here must
    not be able to fail the whole revision stage over it."""

    model_config = ConfigDict(populate_by_name=True)

    finding: str = Field(
        default="", validation_alias=AliasChoices("finding", "issue", "description", "item")
    )
    action: str = Field(
        default="addressed", validation_alias=AliasChoices("action", "status", "change")
    )
    reason: str = Field(
        default="", validation_alias=AliasChoices("reason", "explanation", "why", "rationale")
    )

    @field_validator("finding", "action", "reason", mode="before")
    @classmethod
    def _stringify(cls, v: object) -> str:
        return _coerce_to_str(v)


class SectionEdit(BaseModel):
    """One section's revised body content, keyed by the section id from the
    existing draft. The editor never re-emits headings/levels/order — those
    are reconstructed from the current draft — so structural integrity can't
    depend on the model reproducing them correctly."""

    model_config = ConfigDict(populate_by_name=True)

    id: str = Field(default="", validation_alias=AliasChoices("id", "section_id", "sectionId"))
    content: str = Field(
        default="",
        validation_alias=AliasChoices("content", "text", "revised_content", "body", "revised_text"),
    )

    @field_validator("id", "content", mode="before")
    @classmethod
    def _stringify(cls, v: object) -> str:
        return _coerce_to_str(v)


class EditorEdits(BaseModel):
    """LLM-facing schema for the editor: a flat list of per-section content
    edits plus a changelog. Tolerant of the common ways models rename these
    keys (e.g. returning the section list under `revised_draft`) or nest the
    sections inside a `draft` object."""

    model_config = ConfigDict(populate_by_name=True)

    sections: list[SectionEdit] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "sections", "revised_sections", "updated_sections", "revised_draft", "edits"
        ),
    )
    changelog: list[ChangelogEntry] = Field(
        default_factory=list,
        validation_alias=AliasChoices("changelog", "changes", "change_log"),
    )

    @model_validator(mode="before")
    @classmethod
    def _lift_nested_sections(cls, data: object) -> object:
        """If the model wrapped its edits in a nested draft/article object
        (e.g. {"draft": {"title": ..., "sections": [...]}}), lift those
        sections to the top level so validation still finds them."""
        if isinstance(data, dict) and "sections" not in data:
            for key in ("draft", "revised_draft", "updated_draft", "article"):
                nested = data.get(key)
                if isinstance(nested, dict) and isinstance(nested.get("sections"), list):
                    data = {**data, "sections": nested["sections"]}
                    break
        return data


class EditResult(BaseModel):
    """Internal result of the editor stage (reconstructed in Python, not
    produced directly by the model)."""

    draft: Draft
    changelog: list[ChangelogEntry] = Field(default_factory=list)


# --- Stage 7: QA / scorecard ----------------------------------------------------

class Scorecard(BaseModel):
    topic: str
    iterations_run: int
    stop_reason: str
    eeat_overall_score: int
    eeat_breakdown: dict[str, int]
    ai_citability_score: int
    keyword_coverage_pct: float
    keyword_detail: str
    readability_grade: float
    suggested_meta_title: str
    suggested_meta_description: str
    unresolved_findings: list[CritiqueFinding] = Field(default_factory=list)
    fact_check_summary: str = ""


class QaNarrative(BaseModel):
    """LLM-facing schema for the QA agent; the numeric/computed parts of
    Scorecard (readability, keyword coverage, iteration bookkeeping) are
    filled in programmatically, not by the model."""

    suggested_meta_title: str
    suggested_meta_description: str
    fact_check_summary: str


# --- Author / brand context (optional input) ------------------------------------

class AuthorContext(BaseModel):
    bio: str = ""
    credentials: str = ""
    brand_facts: str = ""
