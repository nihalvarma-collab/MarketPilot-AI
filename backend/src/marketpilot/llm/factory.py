"""Factory selecting an LLMProvider based on validated application Settings."""

from marketpilot.core.config import Settings
from marketpilot.core.errors import ConfigurationError
from marketpilot.llm.base import LLMProvider
from marketpilot.llm.mock_provider import FixtureKey, FixtureValue, MockLLMProvider


def create_llm_provider(
    settings: Settings,
    *,
    mock_fixtures: dict[FixtureKey, FixtureValue] | None = None,
) -> LLMProvider:
    """Instantiate the configured LLMProvider without exposing vendor details to agents."""
    if settings.llm_provider == "mock":
        return MockLLMProvider(fixtures=mock_fixtures)

    if settings.llm_provider == "gemini":
        raise ConfigurationError(
            "GeminiLLMProvider is planned for Phase 11 and is not yet implemented. "
            "Use LLM_PROVIDER=mock for development and testing.",
            code="LLM_PROVIDER_NOT_IMPLEMENTED",
        )

    raise ConfigurationError(
        f"Unsupported LLM provider: {settings.llm_provider}",
        code="UNSUPPORTED_LLM_PROVIDER",
    )
