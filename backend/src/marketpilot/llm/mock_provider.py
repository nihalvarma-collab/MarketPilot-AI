"""Deterministic offline MockLLMProvider with failure injection support."""

import json
from collections import deque
from collections.abc import Callable
from decimal import Decimal
from enum import StrEnum
from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, ValidationError

from marketpilot.core.errors import (
    LLMInvalidResponseError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from marketpilot.llm.base import (
    LLMRequest,
    LLMResponse,
    ProviderHealth,
    build_delimited_prompt,
)

T = TypeVar("T", bound=BaseModel)

FixtureKey = str | tuple[str, str] | tuple[str, str, str]
FixtureValue = dict[str, Any] | BaseModel | Callable[[LLMRequest[Any]], dict[str, Any] | BaseModel]


class MockFailureMode(StrEnum):
    """Simulated provider failure modes for testing orchestrator retries."""

    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"
    INVALID_JSON = "invalid_json"
    UNAVAILABLE = "unavailable"


class MockCallRecord(BaseModel):
    """Lightweight call record for test assertions (never stores raw secrets)."""

    model_config = ConfigDict(frozen=True)

    agent_id: str
    prompt_template_id: str
    seed_key: str | None
    correlation_id: str | None
    failed_with: str | None = None


def _estimate_tokens(text: str) -> int:
    """Fast deterministic token approximation for mock telemetry."""
    return max(1, (len(text) + 3) // 4)


class MockLLMProvider:
    """Offline, zero-cost LLM provider requiring no API keys.

    Matches fixtures in specificity order:
    1. ``(agent_id, prompt_template_id, seed_key)``
    2. ``(agent_id, prompt_template_id)``
    3. ``agent_id``
    """

    provider_name = "mock"
    model_name = "mock-deterministic-v1"

    def __init__(self, fixtures: dict[FixtureKey, FixtureValue] | None = None) -> None:
        self._fixtures: dict[FixtureKey, FixtureValue] = dict(fixtures) if fixtures else {}
        self._failure_queues: dict[FixtureKey, deque[MockFailureMode]] = {}
        self.call_history: list[MockCallRecord] = []

    def register_fixture(self, key: FixtureKey, value: FixtureValue) -> None:
        """Register or replace a deterministic mock payload for a lookup key."""
        self._fixtures[key] = value

    def queue_failure(self, key: FixtureKey, mode: MockFailureMode, *, times: int = 1) -> None:
        """Schedule deterministic failures on the next `times` matching calls."""
        if times < 1:
            raise ValueError("times must be >= 1")
        queue = self._failure_queues.setdefault(key, deque())
        for _ in range(times):
            queue.append(mode)

    def _candidate_keys(self, request: LLMRequest[Any]) -> list[FixtureKey]:
        keys: list[FixtureKey] = []
        if request.seed_key is not None:
            keys.append((request.agent_id, request.prompt_template_id, request.seed_key))
        keys.append((request.agent_id, request.prompt_template_id))
        keys.append(request.agent_id)
        return keys

    def _pop_queued_failure(self, request: LLMRequest[Any]) -> MockFailureMode | None:
        for key in self._candidate_keys(request):
            queue = self._failure_queues.get(key)
            if queue:
                return queue.popleft()
        return None

    def _resolve_fixture(self, request: LLMRequest[Any]) -> FixtureValue:
        for key in self._candidate_keys(request):
            if key in self._fixtures:
                return self._fixtures[key]
        raise LLMProviderError(
            f"No mock fixture registered for agent='{request.agent_id}', "
            f"prompt_template_id='{request.prompt_template_id}'.",
            code="MOCK_FIXTURE_NOT_FOUND",
            retryable=False,
            details={
                "agent_id": request.agent_id,
                "prompt_template_id": request.prompt_template_id,
                "seed_key": request.seed_key,
            },
        )

    async def generate_structured(self, request: LLMRequest[T]) -> LLMResponse[T]:
        failure = self._pop_queued_failure(request)
        if failure is not None:
            self.call_history.append(
                MockCallRecord(
                    agent_id=request.agent_id,
                    prompt_template_id=request.prompt_template_id,
                    seed_key=request.seed_key,
                    correlation_id=request.correlation_id,
                    failed_with=failure.value,
                )
            )
            if failure == MockFailureMode.TIMEOUT:
                raise LLMTimeoutError("Simulated LLM timeout.")
            if failure == MockFailureMode.RATE_LIMIT:
                raise LLMRateLimitError("Simulated LLM rate limit.")
            if failure == MockFailureMode.INVALID_JSON:
                raise LLMInvalidResponseError("Simulated malformed JSON from mock LLM.")
            raise LLMProviderError("Simulated LLM provider outage.")

        fixture = self._resolve_fixture(request)
        raw_payload = fixture(request) if callable(fixture) else fixture

        if isinstance(raw_payload, BaseModel):
            raw_data: Any = raw_payload.model_dump(mode="json")
        else:
            raw_data = raw_payload

        try:
            parsed = request.response_schema.model_validate(raw_data)
        except ValidationError as exc:
            self.call_history.append(
                MockCallRecord(
                    agent_id=request.agent_id,
                    prompt_template_id=request.prompt_template_id,
                    seed_key=request.seed_key,
                    correlation_id=request.correlation_id,
                    failed_with="schema_validation_error",
                )
            )
            raise LLMInvalidResponseError(
                f"Mock fixture failed schema validation for {request.response_schema.__name__}.",
                details={"error_count": exc.error_count()},
            ) from exc

        prompt_text = build_delimited_prompt(request)
        raw_text = json.dumps(parsed.model_dump(mode="json"), sort_keys=True)

        self.call_history.append(
            MockCallRecord(
                agent_id=request.agent_id,
                prompt_template_id=request.prompt_template_id,
                seed_key=request.seed_key,
                correlation_id=request.correlation_id,
            )
        )

        return LLMResponse(
            parsed_output=parsed,
            raw_text=raw_text,
            provider_name=self.provider_name,
            model_name=self.model_name,
            input_tokens=_estimate_tokens(prompt_text),
            output_tokens=_estimate_tokens(raw_text),
            estimated_cost_usd=Decimal("0.000000"),
            latency_ms=1,
            is_simulated=True,
        )

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            healthy=True,
            is_simulated=True,
            details="Offline mock provider active; no API key required.",
        )
