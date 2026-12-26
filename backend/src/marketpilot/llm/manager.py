"""Centralized runtime registry for switching between Mock and Gemini providers.

Rules:
- Mock Mode remains the default provider.
- Never silently fall back from Gemini to Mock when errors or quota limits occur.
- Never report Gemini as "connected" merely because GOOGLE_API_KEY is present;
  only a completed metadata `health_check()` sets `verified=True`.
- Never return or log API key values, prefixes, or lengths.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from marketpilot.core.config import LLMProviderName, Settings
from marketpilot.core.errors import ConfigurationError
from marketpilot.llm.base import LLMProvider, ProviderHealth
from marketpilot.llm.factory import create_llm_provider
from marketpilot.llm.mock_provider import FixtureKey, FixtureValue

ProviderState = Literal[
    "ready",
    "configured_unverified",
    "connected",
    "unconfigured",
    "unavailable",
]


class ProviderStatusItem(BaseModel):
    """Secret-free status descriptor for one supported LLM provider."""

    model_config = ConfigDict(frozen=True)

    name: LLMProviderName
    label: str
    model_name: str
    configured: bool
    is_simulated: bool
    status: ProviderState
    details: str
    quota_note: str
    last_verified_at: datetime | None = None


class LLMProvidersStatus(BaseModel):
    """Aggregate dual-provider configuration and verification snapshot."""

    model_config = ConfigDict(frozen=True)

    active_provider: LLMProviderName
    default_provider: LLMProviderName = "mock"
    demo_mode: bool
    gemini_configured: bool
    gemini_model: str
    gemini_timeout_seconds: float
    gemini_max_retries: int
    providers: list[ProviderStatusItem]


class LLMProviderManager:
    """Single centralized authority managing Mock and Gemini provider instances."""

    def __init__(
        self,
        settings: Settings,
        *,
        mock_fixtures: dict[FixtureKey, FixtureValue] | None = None,
        initial_provider_override: LLMProvider | None = None,
        gemini_client_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._settings = settings
        self._mock_fixtures = mock_fixtures
        self._gemini_client_factory = gemini_client_factory
        self._override_provider = initial_provider_override
        self._active_name: LLMProviderName = settings.llm_provider
        if initial_provider_override is not None:
            override_name = getattr(initial_provider_override, "provider_name", None)
            if override_name in ("mock", "gemini"):
                self._active_name = override_name

        self._providers: dict[LLMProviderName, LLMProvider] = {}
        self._gemini_last_health: ProviderHealth | None = None
        self._gemini_last_verified_at: datetime | None = None

        if initial_provider_override is None:
            # Always initialize Mock offline provider with zero external calls.
            self._providers["mock"] = create_llm_provider(
                settings,
                mock_fixtures=mock_fixtures,
                provider_override="mock",
            )
            if self._active_name == "gemini":
                self._providers["gemini"] = create_llm_provider(
                    settings,
                    provider_override="gemini",
                    gemini_client_factory=gemini_client_factory,
                )

    @property
    def active_provider_name(self) -> LLMProviderName:
        return self._active_name

    @property
    def gemini_configured(self) -> bool:
        return self._settings.google_api_key is not None

    def _get_or_create_provider(self, name: LLMProviderName) -> LLMProvider:
        if self._override_provider is not None:
            override_name = getattr(self._override_provider, "provider_name", self._active_name)
            if name == override_name:
                return self._override_provider

        if name in self._providers:
            return self._providers[name]

        if name == "gemini" and not self.gemini_configured:
            raise ConfigurationError(
                "Gemini Mode cannot be enabled because GOOGLE_API_KEY is not configured "
                "on the backend server.",
                code="GEMINI_API_KEY_MISSING",
            )

        provider = create_llm_provider(
            self._settings,
            mock_fixtures=self._mock_fixtures if name == "mock" else None,
            provider_override=name,
            gemini_client_factory=self._gemini_client_factory if name == "gemini" else None,
        )
        self._providers[name] = provider
        return provider

    def get_active_provider(self) -> LLMProvider:
        """Return the active provider strictly — never silently falls back to Mock."""
        return self._get_or_create_provider(self._active_name)

    def select_provider(self, name: LLMProviderName) -> LLMProvidersStatus:
        """Validate and switch the active provider without exposing or accepting API keys."""
        if name not in ("mock", "gemini"):
            raise ConfigurationError(
                f"Unsupported LLM provider: {name}",
                code="UNSUPPORTED_LLM_PROVIDER",
            )
        # Instantiate/validate target before mutating active selection.
        self._get_or_create_provider(name)
        self._active_name = name
        return self.get_status()

    async def verify_provider(self, name: LLMProviderName | None = None) -> LLMProvidersStatus:
        """Run a safe metadata-only availability check (zero generation tokens)."""
        target = name if name is not None else self._active_name
        if target == "gemini":
            if not self.gemini_configured and self._override_provider is None:
                self._gemini_last_health = ProviderHealth(
                    provider_name="gemini",
                    healthy=False,
                    is_simulated=False,
                    details="GOOGLE_API_KEY is not configured on the backend server.",
                )
                self._gemini_last_verified_at = datetime.now(tz=UTC)
                return self.get_status()
            provider = self._get_or_create_provider("gemini")
            self._gemini_last_health = await provider.health_check()
            self._gemini_last_verified_at = datetime.now(tz=UTC)
        else:
            provider = self._get_or_create_provider("mock")
            await provider.health_check()
        return self.get_status()

    def get_status(self) -> LLMProvidersStatus:
        """Return secret-free provider states (never marks Gemini connected without probe)."""
        gemini_state: ProviderState
        gemini_details: str
        if not self.gemini_configured and not (
            self._override_provider is not None
            and getattr(self._override_provider, "provider_name", None) == "gemini"
        ):
            gemini_state = "unconfigured"
            gemini_details = (
                "GOOGLE_API_KEY is not configured on the backend server. "
                "Add it to the server .env and restart to enable Gemini Mode."
            )
        elif self._gemini_last_health is None:
            gemini_state = "configured_unverified"
            gemini_details = (
                "API key is configured on the server, but live Gemini availability has not "
                "been verified yet. Click Verify Availability to run a metadata-only check."
            )
        elif self._gemini_last_health.healthy:
            gemini_state = "connected"
            gemini_details = self._gemini_last_health.details
        else:
            gemini_state = "unavailable"
            gemini_details = self._gemini_last_health.details

        return LLMProvidersStatus(
            active_provider=self._active_name,
            default_provider="mock",
            demo_mode=self._settings.demo_mode,
            gemini_configured=self.gemini_configured,
            gemini_model=self._settings.gemini_model,
            gemini_timeout_seconds=self._settings.effective_gemini_timeout_seconds,
            gemini_max_retries=self._settings.gemini_max_retries,
            providers=[
                ProviderStatusItem(
                    name="mock",
                    label="Mock Mode (Simulated Demo)",
                    model_name="mock-deterministic-v1",
                    configured=True,
                    is_simulated=True,
                    status="ready",
                    details="Offline deterministic fixtures active. No API key or quota required.",
                    quota_note="Unlimited local deterministic runs; zero external API calls.",
                ),
                ProviderStatusItem(
                    name="gemini",
                    label="Google Gemini Mode",
                    model_name=self._settings.gemini_model,
                    configured=self.gemini_configured,
                    is_simulated=False,
                    status=gemini_state,
                    details=gemini_details,
                    quota_note=(
                        "Subject to Google AI Studio free-tier rate limits and daily quotas. "
                        "No automatic silent fallback to Mock Mode occurs on quota exhaustion."
                    ),
                    last_verified_at=self._gemini_last_verified_at,
                ),
            ],
        )
