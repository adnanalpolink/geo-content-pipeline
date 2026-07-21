from __future__ import annotations

import json
import re
from pathlib import Path

import textstat

from agents._common import get_model, load_prompt
from llm.client import LLMClient, complete_structured
from pipeline.models import (
    AiOptimizationReport,
    Draft,
    EeatReport,
    FactCheckReport,
    KeywordPlan,
    QaNarrative,
    Scorecard,
)
from utils.markdown import render_draft


def _keyword_coverage(draft_text: str, keyword_plan: KeywordPlan) -> tuple[float, str]:
    text_lower = draft_text.lower()

    def count(keyword: str) -> int:
        return len(re.findall(re.escape(keyword.lower()), text_lower))

    primary_count = count(keyword_plan.primary_keyword)
    secondary_used = sum(1 for kw in keyword_plan.secondary_keywords if count(kw) > 0)
    total_secondary = len(keyword_plan.secondary_keywords)

    used = (1 if primary_count > 0 else 0) + secondary_used
    total = 1 + total_secondary
    pct = round(100 * used / total, 1) if total else 0.0

    detail = (
        f"primary '{keyword_plan.primary_keyword}': {primary_count}x; "
        f"secondary: {secondary_used}/{total_secondary} used at least once"
    )
    return pct, detail


def _fact_check_stage_summary(fact_check_report: FactCheckReport) -> str:
    if not fact_check_report.verdicts:
        return "No claims required fact-checking in the final iteration."
    verified = sum(1 for v in fact_check_report.verdicts if v.verdict == "verified")
    refuted = sum(1 for v in fact_check_report.verdicts if v.verdict == "refuted")
    inconclusive = sum(1 for v in fact_check_report.verdicts if v.verdict == "inconclusive")
    return f"{verified} verified, {refuted} refuted, {inconclusive} inconclusive."


def run(
    llm_client: LLMClient,
    config: dict,
    topic: str,
    draft: Draft,
    keyword_plan: KeywordPlan,
    eeat_report: EeatReport,
    ai_opt_report: AiOptimizationReport,
    fact_check_report: FactCheckReport,
    iterations_run: int,
    stop_reason: str,
    cost_log_path: Path | None = None,
) -> Scorecard:
    draft_text = render_draft(draft)

    keyword_coverage_pct, keyword_detail = _keyword_coverage(draft_text, keyword_plan)
    readability_grade = round(textstat.flesch_kincaid_grade(draft_text), 1)

    system = load_prompt("qa_agent")
    user = (
        f"Final draft:\n\n{draft_text}\n\n"
        f"Keyword plan:\n{json.dumps(keyword_plan.model_dump(exclude={'all_candidates'}), indent=2)}\n\n"
        f"Fact-check verdicts from the final revision iteration:\n"
        f"{fact_check_report.model_dump_json(indent=2)}"
    )

    narrative = complete_structured(
        llm_client,
        system=system,
        user=user,
        model=get_model(config, "qa_agent"),
        schema=QaNarrative,
        max_tokens=4000,  # reasoning headroom + meta/summary output
        cost_log_path=cost_log_path,
    )

    return Scorecard(
        topic=topic,
        iterations_run=iterations_run,
        stop_reason=stop_reason,
        eeat_overall_score=eeat_report.overall_score,
        eeat_breakdown={
            "experience": eeat_report.experience_score,
            "expertise": eeat_report.expertise_score,
            "authoritativeness": eeat_report.authoritativeness_score,
            "trustworthiness": eeat_report.trustworthiness_score,
        },
        ai_citability_score=ai_opt_report.citability_score,
        keyword_coverage_pct=keyword_coverage_pct,
        keyword_detail=keyword_detail,
        readability_grade=readability_grade,
        suggested_meta_title=narrative.suggested_meta_title,
        suggested_meta_description=narrative.suggested_meta_description,
        unresolved_findings=eeat_report.findings + ai_opt_report.findings,
        fact_check_summary=narrative.fact_check_summary
        or _fact_check_stage_summary(fact_check_report),
    )
