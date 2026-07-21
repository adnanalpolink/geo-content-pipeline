"""Provider-agnostic LLM client interface.

Agents call `get_client()` and pass a model name from config.yaml — they never
import a specific provider directly, so swapping providers later (or mixing
providers per agent) doesn't touch agent logic.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMResponse:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class LLMClient(Protocol):
    def complete(
        self,
        *,
        system: str,
        user: str,
        model: str,
        response_format: Literal["text", "json"] = "text",
        max_tokens: int = 4096,
        temperature: float = 0.4,
    ) -> LLMResponse: ...


def get_client(provider: str = "openrouter") -> LLMClient:
    if provider == "openrouter":
        from llm.providers.openrouter import OpenRouterClient

        return OpenRouterClient()
    raise ValueError(f"Unknown LLM provider: {provider}")


def _balanced_span(text: str, start: int) -> str | None:
    """Return the substring starting at `start` (a '{' or '[') up to its
    matching close, correctly ignoring braces/brackets inside quoted
    strings. Returns None if the span never balances."""
    close_ch = "}" if text[start] == "{" else "]"
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None


def _top_level_spans(text: str) -> list[str]:
    """All non-overlapping top-level '{...}'/'[...]' spans in `text`, in
    order. Once a span is found at position i, scanning resumes AFTER it —
    brackets inside it (e.g. a nested "findings": [...] array) are never
    treated as separate candidates in their own right."""
    spans: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] in "{[":
            span = _balanced_span(text, i)
            if span is not None:
                spans.append(span)
                i += len(span)
                continue
        i += 1
    return spans


def _extract_json_block(text: str) -> str:
    """Best-effort extraction of a JSON object/array from model output that may
    be wrapped in prose or a fenced code block.

    Deliberately robust against stray '{'/'}' characters appearing in
    surrounding prose (e.g. a repair-retry prompt that echoes back the
    previous error message, which itself may quote malformed JSON): finds
    top-level bracket spans only (never a nested field's own array/object
    mistaken for an independent candidate) and only accepts one that
    actually parses as JSON.

    Among multiple valid top-level candidates, the LAST one wins, not the
    first — models asked to "return ONLY the JSON" after an explanation
    reliably put their real answer at the end; anything parseable earlier is
    far more likely to be an incidental fragment quoted from preamble/error
    text than the actual structured response.
    """
    text = text.strip()
    if text.startswith("```"):
        stripped = text.strip("`")
        if stripped.lower().startswith("json"):
            stripped = stripped[4:]
        text = stripped.strip()

    spans = _top_level_spans(text)
    valid = []
    for span in spans:
        try:
            json.loads(span)
        except json.JSONDecodeError:
            continue
        valid.append(span)

    if valid:
        return valid[-1]
    return spans[-1] if spans else text


def complete_text(
    client: LLMClient,
    *,
    system: str,
    user: str,
    model: str,
    max_tokens: int = 4096,
    temperature: float = 0.4,
    cost_log_path: Path | None = None,
    stage_label: str = "text",
) -> str:
    """Plain-text completion (no JSON schema) — used by drafting_agent, which
    produces free-form Markdown body content rather than structured data."""
    response = client.complete(
        system=system,
        user=user,
        model=model,
        response_format="text",
        max_tokens=max_tokens,
        temperature=temperature,
    )
    log_cost(cost_log_path, response, agent_stage=stage_label)
    return response.content


def complete_structured(
    client: LLMClient,
    *,
    system: str,
    user: str,
    model: str,
    schema: type[T],
    max_tokens: int = 4096,
    temperature: float = 0.4,
    cost_log_path: Path | None = None,
) -> T:
    """Call the LLM expecting JSON matching `schema`, with one repair attempt
    if the model returns malformed/invalid JSON."""
    schema_hint = (
        f"\n\nRespond with ONLY a single JSON object matching this schema "
        f"(no prose, no markdown fences):\n{json.dumps(schema.model_json_schema())}"
    )
    original_user = user + schema_hint
    response = client.complete(
        system=system,
        user=original_user,
        model=model,
        response_format="json",
        max_tokens=max_tokens,
        temperature=temperature,
    )
    log_cost(cost_log_path, response, agent_stage=schema.__name__)

    try:
        return schema.model_validate_json(_extract_json_block(response.content))
    except (ValidationError, json.JSONDecodeError) as first_error:
        logger.warning("Malformed structured output, attempting one repair: %s", first_error)
        # CRITICAL: the repair call must RE-SEND the full original task, not just
        # the error. The original topic/data lived in `original_user`; a repair
        # prompt that omits it (especially when the first response was empty)
        # leaves the model with no idea what the content is about, and it will
        # hallucinate a generic off-topic answer.
        prev = response.content.strip() if response.content else "(the model returned an EMPTY response)"
        repair_user = (
            f"{original_user}\n\n"
            f"----------\n"
            f"IMPORTANT: your previous attempt at THIS SAME task failed to produce "
            f"valid JSON matching the schema above.\n"
            f"Validation error: {first_error}\n"
            f"Your previous response was:\n{prev}\n\n"
            f"Complete the ORIGINAL task above again — stay strictly on the given "
            f"topic and data — and return ONLY the corrected JSON object matching "
            f"the schema, nothing else."
        )
        repaired = client.complete(
            system=system,
            user=repair_user,
            model=model,
            response_format="json",
            max_tokens=max_tokens,
            temperature=0.0,
        )
        log_cost(cost_log_path, repaired, agent_stage=f"{schema.__name__}:repair")
        return schema.model_validate_json(_extract_json_block(repaired.content))


def log_cost(path: Path | None, response: LLMResponse, agent_stage: str) -> None:
    if path is None:
        return
    import datetime

    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.datetime.now().isoformat(),
        "stage": agent_stage,
        "model": response.model,
        "prompt_tokens": response.prompt_tokens,
        "completion_tokens": response.completion_tokens,
        "total_tokens": response.total_tokens,
    }
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
