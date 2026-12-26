"""Factory selecting an LLMProvider based on validated application Settings."""

from collections.abc import Callable
from typing import Any

from marketpilot.core.config import LLMProviderName, Settings
from marketpilot.core.errors import ConfigurationError
from marketpilot.llm.base import LLMProvider
from marketpilot.llm.gemini_provider import GeminiLLMProvider
from marketpilot.llm.mock_provider import FixtureKey, FixtureValue, MockLLMProvider


def create_llm_provider(
    settings: Settings,
    *,
    mock_fixtures: dict[FixtureKey, FixtureValue] | None = None,
    provider_override: LLMProviderName | None = None,
    gemini_client_factory: Callable[[], Any] | None = None,
) -> LLMProvider:
    """Instantiate the configured LLMProvider without exposing vendor details to agents."""
    target = provider_override if provider_override is not None else settings.llm_provider

    if target == "mock":
        return MockLLMProvider(fixtures=mock_fixtures)

    if target == "gemini":
        if settings.google_api_key is None:
            raise ConfigurationError(
                "GOOGLE_API_KEY is required when LLM_PROVIDER=gemini.",
                code="GEMINI_API_KEY_MISSING",
            )
        return GeminiLLMProvider(
            api_key=settings.google_api_key,
            model_name=settings.gemini_model,
            timeout_seconds=settings.effective_gemini_timeout_seconds,
            max_retries=settings.gemini_max_retries,
            client_factory=gemini_client_factory,
        )

    raise ConfigurationError(
        f"Unsupported LLM provider: {target}",
        code="UNSUPPORTED_LLM_PROVIDER",
    )
