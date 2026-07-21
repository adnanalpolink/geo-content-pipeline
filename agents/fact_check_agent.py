from __future__ import annotations

import json
import logging
from pathlib import Path

from agents._common import get_model, load_prompt
from dataforseo.client import DataForSEOClient
from dataforseo.serp import search_snippets
from llm.client import LLMClient, complete_structured
from pipeline.models import ClaimVerdict, FactCheckReport

logger = logging.getLogger(__name__)


def run(
    llm_client: LLMClient,
    df_client: DataForSEOClient,
    config: dict,
    claims: list[str],
    location_name: str,
    language_code: str,
    cost_log_path: Path | None = None,
) -> FactCheckReport:
    fc_config = config.get("fact_check", {})
    if not fc_config.get("enabled", True) or not claims:
        return FactCheckReport(verdicts=[])

    max_claims = fc_config.get("max_claims_per_iteration", 8)
    claims_to_check = claims[:max_claims]
    if len(claims) > max_claims:
        logger.warning(
            "%d claims flagged, only checking the first %d (max_claims_per_iteration). "
            "Remaining claims stay unverified this iteration.",
            len(claims),
            max_claims,
        )

    system = load_prompt("fact_check_agent")
    model = get_model(config, "fact_check_agent")
    verdicts: list[ClaimVerdict] = []

    for claim in claims_to_check:
        snippets = search_snippets(df_client, claim, location_name, language_code, top_n=5)
        snippets_json = json.dumps([s.model_dump() for s in snippets], indent=2)
        user = f"Claim to check:\n{claim}\n\nSearch result snippets:\n{snippets_json}"

        verdict = complete_structured(
            llm_client,
            system=system,
            user=user,
            model=model,
            schema=ClaimVerdict,
            max_tokens=4000,  # reasoning headroom + verdict output
            cost_log_path=cost_log_path,
        )
        verdict.claim = claim  # ensure the exact original claim text is preserved
        verdicts.append(verdict)

    return FactCheckReport(verdicts=verdicts)
