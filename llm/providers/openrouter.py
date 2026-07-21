from __future__ import annotations

import logging
import os

import openai

from llm.client import LLMResponse
from utils.retry import RetryableError, with_retry

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504}


class OpenRouterClient:
    """LLMClient implementation backed by OpenRouter's OpenAI-compatible API."""

    def __init__(self) -> None:
        api_key = os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENROUTER_API_KEY is not set. Copy .env.example to .env and fill it in."
            )
        self._client = openai.OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key,
        )

    @with_retry(max_attempts=5)
    def complete(
        self,
        *,
        system: str,
        user: str,
        model: str,
        response_format: str = "text",
        max_tokens: int = 4096,
        temperature: float = 0.4,
    ) -> LLMResponse:
        kwargs = {}
        if response_format == "json":
            # Not all OpenRouter-routed models honor this, hence the repair-retry
            # path in llm.client.complete_structured as a fallback.
            kwargs["response_format"] = {"type": "json_object"}

        try:
            completion = self._client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_tokens=max_tokens,
                temperature=temperature,
                **kwargs,
            )
        except openai.APIStatusError as e:
            if e.status_code in _RETRYABLE_STATUS:
                raise RetryableError(str(e)) from e
            raise
        except (openai.APIConnectionError, openai.APITimeoutError) as e:
            raise RetryableError(str(e)) from e

        choice = completion.choices[0]
        usage = completion.usage
        content = (choice.message.content or "").strip()

        # Some OpenRouter-routed models (especially reasoning models)
        # intermittently return an EMPTY content field — sometimes after
        # burning the whole token budget on reasoning. Passing "" onward fails
        # JSON validation (or yields an empty article section), so treat it as
        # a transient failure and let the retry decorator re-request.
        if not content:
            finish = getattr(choice, "finish_reason", None)
            logger.warning(
                "Empty content from model '%s' (finish_reason=%s); retrying.",
                model,
                finish,
            )
            raise RetryableError(
                f"model '{model}' returned empty content (finish_reason={finish})"
            )

        return LLMResponse(
            content=content,
            model=completion.model,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            total_tokens=getattr(usage, "total_tokens", 0) or 0,
        )
