"""Shared retry/backoff decorator for all external API calls (LLM + DataForSEO).

Centralizing this in one place fixes the old script's complete lack of error
handling: every network call in this project goes through the same
exponential-backoff-with-jitter policy, and exhausts into a typed error the
orchestrator can catch and record rather than letting the process crash or
silently produce partial output.
"""
from __future__ import annotations

import logging

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

logger = logging.getLogger(__name__)


class RetryableError(Exception):
    """Raised by API wrappers for transient failures (rate limits, 5xx, timeouts)."""


class StageFailedError(Exception):
    """Raised by the orchestrator when a stage exhausts retries or fails hard."""

    def __init__(self, stage: str, cause: Exception):
        self.stage = stage
        self.cause = cause
        super().__init__(f"Stage '{stage}' failed: {cause}")


def with_retry(max_attempts: int = 5):
    """Decorator applying exponential backoff with jitter to RetryableError.

    Non-retryable exceptions (bad request, auth failure, programming errors)
    propagate immediately instead of being retried.
    """
    return retry(
        reraise=True,
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential_jitter(initial=1, max=30),
        retry=retry_if_exception_type(RetryableError),
        before_sleep=lambda state: logger.warning(
            "Retrying after error (attempt %s): %s",
            state.attempt_number,
            state.outcome.exception() if state.outcome else "unknown",
        ),
    )
