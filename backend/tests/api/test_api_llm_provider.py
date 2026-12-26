"""Offline API tests for /api/v1/llm dual-provider endpoints and RBAC."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from marketpilot.api import create_app
from marketpilot.api.deps import get_current_user, get_db_session
from marketpilot.core.config import Settings
from marketpilot.llm import LLMProviderManager
from marketpilot.llm.base import ProviderHealth

STRONG_SECRET = "t4K!mP8xQ2vL6nB9zW3cT7yH1jF5dG0aR"
DUMMY_KEY = "AIzaApiTestKeyNeverExposed99999999"


class _FakeGemini:
    provider_name = "gemini"
    model_name = "gemini-3.5-flash-lite"

    async def generate_structured(self, request):  # pragma: no cover
        raise AssertionError("No generation should happen in status/verify tests")

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name="gemini",
            healthy=True,
            is_simulated=False,
            details="Gemini model verified via metadata probe.",
        )


def _make_client(*, role: str, google_api_key: str | None = DUMMY_KEY) -> tuple[TestClient, object]:
    user = SimpleNamespace(
        id=uuid4(),
        email="owner@example.com",
        full_name="Test User",
        is_active=True,
    )
    settings = Settings(
        _env_file=None,
        secret_key=STRONG_SECRET,
        cookie_secure=False,
        llm_provider="mock",
        google_api_key=google_api_key,
    )
    app = create_app(settings, enable_db_lifespan=False)

    async def _override_user():
        return user

    async def _override_db():
        yield object()

    app.dependency_overrides[get_current_user] = _override_user
    app.dependency_overrides[get_db_session] = _override_db

    import marketpilot.api.routers.llm as llm_router

    class _FakeMemRepo:
        def __init__(self, session: object) -> None:
            pass

        async def list_for_user(self, user_id):
            return [
                SimpleNamespace(
                    id=uuid4(),
                    organization_id=uuid4(),
                    user_id=user_id,
                    role=role,
                    created_at=datetime.now(tz=UTC),
                )
            ]

    llm_router.OrganizationMembershipRepository = _FakeMemRepo  # type: ignore[misc]
    client = TestClient(app)
    return client, app


def test_llm_status_requires_auth_and_never_exposes_api_key() -> None:
    settings = Settings(
        _env_file=None,
        secret_key=STRONG_SECRET,
        cookie_secure=False,
        google_api_key=DUMMY_KEY,
    )
    app = create_app(settings, enable_db_lifespan=False)

    async def _override_db():
        yield object()

    app.dependency_overrides[get_db_session] = _override_db
    with TestClient(app) as client:
        assert client.get("/api/v1/llm/status").status_code == 401

    auth_client, _ = _make_client(role="viewer")
    with auth_client:
        resp = auth_client.get("/api/v1/llm/status")
        assert resp.status_code == 200
        body = resp.json()
        assert DUMMY_KEY not in resp.text
        assert body["active_provider"] == "mock"
        assert body["gemini_configured"] is True
        gemini = next(p for p in body["providers"] if p["name"] == "gemini")
        assert gemini["status"] == "configured_unverified"


def test_llm_provider_switch_rbac_validation_and_health_sync() -> None:
    # Marketer cannot switch server-wide provider.
    marketer_client, _ = _make_client(role="marketer")
    with marketer_client:
        denied = marketer_client.patch("/api/v1/llm/provider", json={"provider": "gemini"})
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "PROVIDER_SWITCH_FORBIDDEN"

    # Owner cannot pass client-side api_key (extra="forbid").
    owner_client, app = _make_client(role="owner")
    with owner_client:
        bad_payload = owner_client.patch(
            "/api/v1/llm/provider",
            json={"provider": "gemini", "api_key": "should-be-rejected"},
        )
        assert bad_payload.status_code == 422

        # Inject fake Gemini instance into manager so verify consumes zero quota.
        mgr: LLMProviderManager = app.state.llm_provider_manager  # type: ignore[attr-defined]
        mgr._providers["gemini"] = _FakeGemini()  # type: ignore[assignment]

        verified = owner_client.post("/api/v1/llm/verify", json={"provider": "gemini"})
        assert verified.status_code == 200
        gemini_v = next(p for p in verified.json()["providers"] if p["name"] == "gemini")
        assert gemini_v["status"] == "connected"

        switched = owner_client.patch("/api/v1/llm/provider", json={"provider": "gemini"})
        assert switched.status_code == 200
        assert switched.json()["active_provider"] == "gemini"
        assert owner_client.get("/health").json()["llm_provider"] == "gemini"

        back = owner_client.patch("/api/v1/llm/provider", json={"provider": "mock"})
        assert back.status_code == 200
        assert back.json()["active_provider"] == "mock"
        assert owner_client.get("/health").json()["llm_provider"] == "mock"
