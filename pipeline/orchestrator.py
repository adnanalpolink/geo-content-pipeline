"""Drives the full pipeline: stage sequence, resumability, and the
critique/revise loop. This is the only place stage order is defined — agents
themselves don't know about each other.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import yaml

from agents import (
    ai_optimization_agent,
    drafting_agent,
    editor_agent,
    eeat_agent,
    fact_check_agent,
    keyword_agent,
    outline_agent,
    qa_agent,
    semantic_seo_agent,
)
from dataforseo.client import DataForSEOClient
from dataforseo.content import fetch_competitor_pages
from dataforseo.serp import get_serp
from llm.client import LLMClient, get_client
from pipeline.models import (
    AiOptimizationReport,
    AuthorContext,
    CompetitorPage,
    Draft,
    EeatReport,
    FactCheckReport,
    KeywordPlan,
    Outline,
    Scorecard,
    SerpData,
    TopicCoverageMap,
)
from pipeline.state import RunState, hash_inputs
from utils.markdown import render_draft
from utils.slugify import slugify

logger = logging.getLogger(__name__)


class StageFailedError(Exception):
    def __init__(self, stage: str, cause: Exception):
        self.stage = stage
        self.cause = cause
        super().__init__(f"Stage '{stage}' failed: {cause}")


def load_config(path: str | Path = "config.yaml") -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _save_json(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _load_json(path: Path) -> dict | list:
    return json.loads(path.read_text(encoding="utf-8"))


def _guard(state: RunState, errors_log_path: Path, stage: str, input_hash: str, fn):
    """Run fn() and, on failure, record the failure against the CORRECT stage
    name/hash before raising a StageFailedError. Every agent call in this
    module goes through this — never through a single outer try/except —
    so a failure inside e.g. the critique loop is never misattributed to
    whatever stage happened to run earlier in the function."""
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - deliberately broad: any stage failure halts the run
        errors_log_path.parent.mkdir(parents=True, exist_ok=True)
        with errors_log_path.open("a", encoding="utf-8") as f:
            f.write(f"[{stage}] {type(e).__name__}: {e}\n")
        state.mark_failed(stage, input_hash, str(e))
        raise StageFailedError(stage, e) from e


def run(
    topic: str,
    location_name: str | None = None,
    language_code: str | None = None,
    max_iterations: int | None = None,
    score_threshold: int | None = None,
    author_context_path: str | None = None,
    force: bool = False,
    rerun_stage: str | None = None,
    config_path: str = "config.yaml",
) -> Path:
    config = load_config(config_path)
    locale = config.get("locale", {})
    location_name = location_name or locale.get("location_name", "United States")
    language_code = language_code or locale.get("language_code", "en")

    slug = slugify(topic)
    output_dir = Path(config["output"]["base_dir"]) / slug
    output_dir.mkdir(parents=True, exist_ok=True)
    cost_log_path = output_dir / "costs.jsonl"
    errors_log_path = output_dir / "errors.log"

    state = RunState.load(output_dir)

    def stage_force(stage_name: str) -> bool:
        return force or rerun_stage == stage_name

    llm_client = get_client("openrouter")
    df_cache_dir = Path("dataforseo_cache")
    df_client = DataForSEOClient(
        cache_dir=df_cache_dir,
        cache_ttl_days=config.get("research", {}).get("cache_ttl_days", 7),
    )

    author_context: AuthorContext | None = None
    if author_context_path:
        author_context = AuthorContext.model_validate(_load_json(Path(author_context_path)))
        _save_json(output_dir / "00_author_context.json", author_context.model_dump())

    # --- Stage 1: Keywords ------------------------------------------------
    stage = "keyword_agent"
    input_hash = hash_inputs(topic, location_name, language_code)
    out_file = "01_keywords.json"
    if state.is_complete(stage, input_hash, stage_force(stage)):
        keyword_plan = KeywordPlan.model_validate(_load_json(output_dir / out_file))
    else:
        keyword_plan = _guard(
            state,
            errors_log_path,
            stage,
            input_hash,
            lambda: keyword_agent.run(
                llm_client, df_client, config, topic, location_name, language_code, cost_log_path
            ),
        )
        _save_json(output_dir / out_file, keyword_plan.model_dump())
        state.mark_complete(stage, out_file, input_hash)

    # --- Stage 2: SERP + competitor research (no LLM) ---------------------
    stage = "serp_research"
    input_hash = hash_inputs(keyword_plan.primary_keyword, location_name, language_code)
    out_file = "02_serp_raw.json"
    if state.is_complete(stage, input_hash, stage_force(stage)):
        serp_data = SerpData.model_validate(_load_json(output_dir / out_file))
    else:
        serp_data = _guard(
            state,
            errors_log_path,
            stage,
            input_hash,
            lambda: get_serp(
                df_client,
                keyword_plan.primary_keyword,
                location_name,
                language_code,
                paa_click_depth=config.get("research", {}).get("paa_click_depth", 2),
            ),
        )
        _save_json(output_dir / out_file, serp_data.model_dump())
        state.mark_complete(stage, out_file, input_hash)

    stage = "competitor_research"
    input_hash = hash_inputs(*[r.url for r in serp_data.organic_results])
    out_file = "03_competitor_content.json"
    if state.is_complete(stage, input_hash, stage_force(stage)):
        competitor_pages = [
            CompetitorPage.model_validate(d) for d in _load_json(output_dir / out_file)
        ]
    else:
        urls = [r.url for r in serp_data.organic_results]
        competitor_pages = _guard(
            state,
            errors_log_path,
            stage,
            input_hash,
            lambda: fetch_competitor_pages(
                df_client,
                urls,
                sample_size=config.get("research", {}).get("competitor_url_sample_size", 6),
            ),
        )
        _save_json(output_dir / out_file, [p.model_dump() for p in competitor_pages])
        state.mark_complete(stage, out_file, input_hash)

    # --- Stage 3: Semantic SEO ---------------------------------------------
    stage = "semantic_seo_agent"
    input_hash = hash_inputs(
        keyword_plan.primary_keyword, str(len(competitor_pages)), str(len(serp_data.people_also_ask))
    )
    out_file = "04_semantic_seo.json"
    if state.is_complete(stage, input_hash, stage_force(stage)):
        topic_map = TopicCoverageMap.model_validate(_load_json(output_dir / out_file))
    else:
        topic_map = _guard(
            state,
            errors_log_path,
            stage,
            input_hash,
            lambda: semantic_seo_agent.run(
                llm_client, config, keyword_plan, serp_data, competitor_pages, cost_log_path
            ),
        )
        _save_json(output_dir / out_file, topic_map.model_dump())
        state.mark_complete(stage, out_file, input_hash)

    # --- Stage 4: Outline ---------------------------------------------------
    stage = "outline_agent"
    input_hash = hash_inputs(topic, json.dumps(topic_map.model_dump(), sort_keys=True))
    out_file = "05_outline.json"
    if state.is_complete(stage, input_hash, stage_force(stage)):
        outline = Outline.model_validate(_load_json(output_dir / out_file))
    else:
        outline = _guard(
            state,
            errors_log_path,
            stage,
            input_hash,
            lambda: outline_agent.run(llm_client, config, topic, keyword_plan, topic_map, cost_log_path),
        )
        _save_json(output_dir / out_file, outline.model_dump())
        state.mark_complete(stage, out_file, input_hash)

    # --- Stage 5: Draft (v1) --------------------------------------------------
    stage = "drafting_agent"
    input_hash = hash_inputs(json.dumps(outline.model_dump(), sort_keys=True))
    out_file = "06_draft_v1.json"
    if state.is_complete(stage, input_hash, stage_force(stage)):
        draft = Draft.model_validate(_load_json(output_dir / out_file))
    else:
        draft = _guard(
            state,
            errors_log_path,
            stage,
            input_hash,
            lambda: drafting_agent.run(
                llm_client, config, outline, keyword_plan, topic_map, author_context, cost_log_path
            ),
        )
        _save_json(output_dir / out_file, draft.model_dump())
        (output_dir / "06_draft_v1.md").write_text(render_draft(draft), encoding="utf-8")
        state.mark_complete(stage, out_file, input_hash)

    # --- Stage 6: Critique / revise loop --------------------------------------
    draft, iterations_run, stop_reason, eeat_report, ai_opt_report, fact_check_report = (
        _run_critique_loop(
            llm_client,
            df_client,
            config,
            draft,
            author_context,
            topic_map,
            location_name,
            language_code,
            output_dir,
            state,
            errors_log_path,
            cost_log_path,
            max_iterations_override=max_iterations,
            score_threshold_override=score_threshold,
            stage_force=stage_force,
        )
    )

    # --- Stage 7: QA scorecard --------------------------------------------------
    stage = "qa_agent"
    input_hash = hash_inputs(json.dumps(draft.model_dump(), sort_keys=True))
    out_file = "09_scorecard.json"
    if state.is_complete(stage, input_hash, stage_force(stage)):
        scorecard = Scorecard.model_validate(_load_json(output_dir / out_file))
    else:
        scorecard = _guard(
            state,
            errors_log_path,
            stage,
            input_hash,
            lambda: qa_agent.run(
                llm_client,
                config,
                topic,
                draft,
                keyword_plan,
                eeat_report,
                ai_opt_report,
                fact_check_report,
                iterations_run,
                stop_reason,
                cost_log_path,
            ),
        )
        _save_json(output_dir / out_file, scorecard.model_dump())
        state.mark_complete(stage, out_file, input_hash)

    (output_dir / "article.md").write_text(render_draft(draft), encoding="utf-8")
    _write_scorecard_md(output_dir / "09_scorecard.md", scorecard)
    _write_schema_jsonld(output_dir / "schema.jsonld", scorecard, author_context)

    return output_dir


def _run_critique_loop(
    llm_client: LLMClient,
    df_client: DataForSEOClient,
    config: dict,
    draft: Draft,
    author_context: AuthorContext | None,
    topic_map: TopicCoverageMap,
    location_name: str,
    language_code: str,
    output_dir: Path,
    state: RunState,
    errors_log_path: Path,
    cost_log_path: Path,
    max_iterations_override: int | None,
    score_threshold_override: int | None,
    stage_force,
) -> tuple[Draft, int, str, EeatReport, AiOptimizationReport, FactCheckReport]:
    loop_cfg = config.get("critique_loop", {})
    max_iterations = min(
        max_iterations_override or loop_cfg.get("max_iterations", 2),
        loop_cfg.get("hard_cap_iterations", 3),
    )
    threshold = score_threshold_override or loop_cfg.get("score_threshold", 85)
    min_delta = loop_cfg.get("min_score_delta", 2)

    prev_min_score: int | None = None
    eeat_report: EeatReport | None = None
    ai_opt_report: AiOptimizationReport | None = None
    fact_check_report: FactCheckReport = FactCheckReport(verdicts=[])
    stop_reason = f"max iterations ({max_iterations}) reached"
    i = 0

    for i in range(1, max_iterations + 1):
        draft_hash = hash_inputs(json.dumps(draft.model_dump(), sort_keys=True))

        eeat_stage = f"eeat_agent_v{draft.version}"
        eeat_file = f"07_critique_eeat_v{draft.version}.json"
        if state.is_complete(eeat_stage, draft_hash, stage_force(eeat_stage)):
            eeat_report = EeatReport.model_validate(_load_json(output_dir / eeat_file))
        else:
            eeat_report = _guard(
                state,
                errors_log_path,
                eeat_stage,
                draft_hash,
                lambda: eeat_agent.run(llm_client, config, draft, author_context, cost_log_path),
            )
            _save_json(output_dir / eeat_file, eeat_report.model_dump())
            state.mark_complete(eeat_stage, eeat_file, draft_hash)

        ai_opt_stage = f"ai_optimization_agent_v{draft.version}"
        ai_opt_file = f"07_critique_ai_opt_v{draft.version}.json"
        if state.is_complete(ai_opt_stage, draft_hash, stage_force(ai_opt_stage)):
            ai_opt_report = AiOptimizationReport.model_validate(_load_json(output_dir / ai_opt_file))
        else:
            ai_opt_report = _guard(
                state,
                errors_log_path,
                ai_opt_stage,
                draft_hash,
                lambda: ai_optimization_agent.run(llm_client, config, draft, topic_map, cost_log_path),
            )
            _save_json(output_dir / ai_opt_file, ai_opt_report.model_dump())
            state.mark_complete(ai_opt_stage, ai_opt_file, draft_hash)

        fc_stage = f"fact_check_agent_v{draft.version}"
        fc_file = f"07_fact_check_v{draft.version}.json"
        if state.is_complete(fc_stage, draft_hash, stage_force(fc_stage)):
            fact_check_report = FactCheckReport.model_validate(_load_json(output_dir / fc_file))
        else:
            fact_check_report = _guard(
                state,
                errors_log_path,
                fc_stage,
                draft_hash,
                lambda: fact_check_agent.run(
                    llm_client,
                    df_client,
                    config,
                    eeat_report.unverifiable_claims,
                    location_name,
                    language_code,
                    cost_log_path,
                ),
            )
            _save_json(output_dir / fc_file, fact_check_report.model_dump())
            state.mark_complete(fc_stage, fc_file, draft_hash)

        current_min_score = min(eeat_report.overall_score, ai_opt_report.citability_score)
        logger.info(
            "Iteration %d: E-E-A-T=%d, AI-citability=%d",
            i,
            eeat_report.overall_score,
            ai_opt_report.citability_score,
        )

        if current_min_score >= threshold:
            stop_reason = f"score threshold ({threshold}) met at iteration {i}"
            break
        if prev_min_score is not None and (current_min_score - prev_min_score) < min_delta:
            stop_reason = (
                f"diminishing returns: score improved by less than {min_delta} at iteration {i}"
            )
            break

        edit_stage = f"editor_agent_v{draft.version}"
        edit_file = f"08_draft_v{draft.version + 1}.json"
        if state.is_complete(edit_stage, draft_hash, stage_force(edit_stage)):
            draft = Draft.model_validate(_load_json(output_dir / edit_file))
        else:
            edit_result = _guard(
                state,
                errors_log_path,
                edit_stage,
                draft_hash,
                lambda: editor_agent.run(
                    llm_client, config, draft, eeat_report, ai_opt_report, fact_check_report, cost_log_path
                ),
            )
            draft = edit_result.draft
            _save_json(output_dir / edit_file, draft.model_dump())
            _save_json(
                output_dir / f"08_changelog_v{draft.version}.json",
                [c.model_dump() for c in edit_result.changelog],
            )
            (output_dir / f"08_draft_v{draft.version}.md").write_text(
                render_draft(draft), encoding="utf-8"
            )
            state.mark_complete(edit_stage, edit_file, draft_hash)

        prev_min_score = current_min_score

    assert eeat_report is not None and ai_opt_report is not None
    return draft, i, stop_reason, eeat_report, ai_opt_report, fact_check_report


def _write_scorecard_md(path: Path, scorecard: Scorecard) -> None:
    lines = [
        f"# QA Scorecard — {scorecard.topic}",
        f"Iterations: {scorecard.iterations_run}  |  Stopped: {scorecard.stop_reason}",
        "",
        "## Scores",
        f"- E-E-A-T: {scorecard.eeat_overall_score}/100 "
        f"(Experience {scorecard.eeat_breakdown.get('experience')}, "
        f"Expertise {scorecard.eeat_breakdown.get('expertise')}, "
        f"Authority {scorecard.eeat_breakdown.get('authoritativeness')}, "
        f"Trust {scorecard.eeat_breakdown.get('trustworthiness')})",
        f"- AI Citability: {scorecard.ai_citability_score}/100",
        f"- Keyword Coverage: {scorecard.keyword_coverage_pct}% ({scorecard.keyword_detail})",
        f"- Readability (Flesch-Kincaid grade): {scorecard.readability_grade}",
        "",
        "## Suggested Meta",
        f"- Title: {scorecard.suggested_meta_title}",
        f"- Description: {scorecard.suggested_meta_description}",
        "",
        "## Fact-Check Summary",
        scorecard.fact_check_summary,
        "",
        "## Unresolved Findings (carried from last critique pass)",
    ]
    if scorecard.unresolved_findings:
        for f in scorecard.unresolved_findings:
            lines.append(f"- [{f.severity}] {f.dimension}: {f.issue} ({f.location})")
    else:
        lines.append("- None recorded.")
    lines += ["", "## Files", "- article.md", "- schema.jsonld"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_schema_jsonld(path: Path, scorecard: Scorecard, author_context: AuthorContext | None) -> None:
    schema = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": scorecard.suggested_meta_title,
        "description": scorecard.suggested_meta_description,
    }
    if author_context and author_context.bio:
        schema["author"] = {
            "@type": "Person",
            "description": author_context.bio,
        }
    path.write_text(json.dumps(schema, indent=2), encoding="utf-8")
