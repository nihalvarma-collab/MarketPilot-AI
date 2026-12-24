"""Offline tests for FastAPI infrastructure: health, ready, CORS, headers, errors, lifespan."""

import json
import sys
from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from marketpilot.api import create_app
from marketpilot.core.config import Settings
from marketpilot.core.errors import ConfigurationError
from marketpilot.orchestration import checkpointer as cp_mod
from marketpilot.orchestration import (
    open_async_postgres_checkpointer_pool,
    run_async_with_selector_loop,
)

STRONG_SECRET = "t4K!mP8xQ2vL6nB9zW3cT7yH1jF5dG0aR"


def _settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        secret_key=STRONG_SECRET,
        cookie_secure=False,
        **overrides,  # type: ignore[arg-type]
    )


def test_health_ready_security_headers_cors_and_correlation_id() -> None:
    app = create_app(_settings(), enable_db_lifespan=False)
    with TestClient(app) as client:
        resp = client.get(
            "/health",
            headers={
                "X-Correlation-Id": "req_custom_42",
                "Origin": "http://localhost:3000",
            },
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        assert resp.json()["demo_mode"] is True
        assert resp.json()["llm_provider"] == "mock"
        assert resp.headers["x-correlation-id"] == "req_custom_42"
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["x-frame-options"] == "DENY"
        assert resp.headers["referrer-policy"] == "no-referrer"
        assert resp.headers["cache-control"] == "no-store"
        assert resp.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert resp.headers["access-control-allow-credentials"] == "true"

        # Disallowed CORS origin is not echoed
        evil = client.get("/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in evil.headers

        # Readiness returns 503 cleanly without DSN when DB is unconfigured
        rdy = client.get("/ready")
        assert rdy.status_code == 503
        assert rdy.json() == {"status": "unavailable", "database": "unconfigured"}

        # Invalid correlation ID is replaced server-side
        bad_corr = client.get("/health", headers={"X-Correlation-Id": "bad id\nwith newline"})
        assert bad_corr.headers["x-correlation-id"].startswith("req_")


def test_ready_reports_ok_and_hides_internal_db_errors() -> None:
    class _OkResult:
        def scalar_one(self) -> int:
            return 1

    class _OkSession:
        async def __aenter__(self) -> "_OkSession":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def execute(self, stmt: Any) -> _OkResult:
            return _OkResult()

    class _FailSession:
        async def __aenter__(self) -> "_FailSession":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def execute(self, stmt: Any) -> Any:
            raise RuntimeError("postgresql://admin:TopSecret@ep-secret.neon.tech/db failed")

    ok_app = create_app(_settings(), session_factory_override=lambda: _OkSession())  # type: ignore[arg-type]
    with TestClient(ok_app) as client:
        r = client.get("/ready")
        assert r.status_code == 200
        assert r.json()["database"] == "ok"

    fail_app = create_app(_settings(), session_factory_override=lambda: _FailSession())  # type: ignore[arg-type]
    with TestClient(fail_app) as client:
        r = client.get("/ready")
        assert r.status_code == 503
        assert "TopSecret" not in r.text
        assert "neon.tech" not in r.text


def test_validation_and_unhandled_exception_envelopes_hide_secrets() -> None:
    class _DummySession:
        async def __aenter__(self) -> "_DummySession":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def commit(self) -> None:
            return None

        async def rollback(self) -> None:
            return None

    app = create_app(
        _settings(),
        enable_db_lifespan=False,
        session_factory_override=lambda: _DummySession(),  # type: ignore[arg-type]
    )

    @app.get("/_boom_test")
    async def boom() -> dict[str, str]:
        raise RuntimeError("secret-dsn=postgresql://u:pw@host/db")

    with TestClient(app, raise_server_exceptions=False) as client:
        bad = client.post(
            "/api/v1/auth/login",
            json={"email": "not-an-email", "password": "MySecretPassword123!"},
        )
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "VALIDATION_FAILED"
        assert "MySecretPassword123!" not in json.dumps(bad.json())

        err500 = client.get("/_boom_test")
        assert err500.status_code == 500
        assert err500.json()["error"]["code"] == "INTERNAL_ERROR"
        assert "pw@host" not in err500.text


def test_lifespan_db_guard_blocks_unguarded_test_env_and_pool_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unguarded = _settings(
        app_env="test",
        database_url="postgresql://u:p@ep-test.neon.tech/db",
        expected_db_endpoint=None,
    )
    app = create_app(unguarded, enable_db_lifespan=True)
    with pytest.raises(ConfigurationError) as exc, TestClient(app):
        pass
    assert exc.value.code == "DB_TARGET_GUARD_MISSING"

    # Mock AsyncConnectionPool and verify pool options, strict serde, run_setup=False, close()
    events: dict[str, Any] = {"opened": False, "closed": False, "setup_calls": 0}

    class FakePool:
        def __init__(self, conninfo: str, **kwargs: Any) -> None:
            events["conninfo"] = conninfo
            events["pool_kwargs"] = kwargs

        async def open(self, *, wait: bool = False) -> None:
            events["opened"] = True
            events["wait"] = wait

        async def close(self) -> None:
            events["closed"] = True

    class FakeSaver:
        def __init__(self, conn: Any, *, serde: Any = None) -> None:
            events["saver_conn"] = conn
            events["serde"] = serde

        async def setup(self) -> None:
            events["setup_calls"] += 1

    monkeypatch.setattr(cp_mod, "AsyncConnectionPool", FakePool)
    monkeypatch.setattr(cp_mod, "AsyncPostgresSaver", FakeSaver)
    # Provide stub check_connection attr
    FakePool.check_connection = staticmethod(lambda conn: None)  # type: ignore[attr-defined]

    valid = _settings(
        app_env="test",
        database_url="postgresql+asyncpg://u:p@ep-testbranch.neon.tech/db",
        expected_db_endpoint="ep-testbranch",
    )

    async def exercise() -> None:
        if sys.platform == "win32":
            assert isinstance(
                __import__("asyncio").get_running_loop(),
                __import__("asyncio").SelectorEventLoop,
            )
        async with open_async_postgres_checkpointer_pool(valid) as saver:
            assert isinstance(saver, FakeSaver)
            assert events["opened"] is True
            assert events["closed"] is False

    run_async_with_selector_loop(exercise())
    assert events["closed"] is True
    assert events["setup_calls"] == 0
    assert events["wait"] is True
    assert events["serde"].pickle_fallback is False
    assert events["conninfo"] == "postgresql://u:p@ep-testbranch.neon.tech/db?sslmode=require"
    assert events["pool_kwargs"]["min_size"] == 1
    assert events["pool_kwargs"]["max_size"] == 5
    assert events["pool_kwargs"]["open"] is False
    assert events["pool_kwargs"]["kwargs"]["autocommit"] is True
    assert events["pool_kwargs"]["kwargs"]["prepare_threshold"] == 0

    # Confirm lifespan unwinds engine + pool cleanly on normal exit
    disposed = False
    entered_pool = False
    exited_pool = False

    class FakeEngine:
        async def dispose(self) -> None:
            nonlocal disposed
            disposed = True

    @asynccontextmanager
    async def fake_pool_ctx(*args: Any, **kwargs: Any):
        nonlocal entered_pool, exited_pool
        entered_pool = True
        try:
            yield object()
        finally:
            exited_pool = True

    import marketpilot.api.app as app_mod

    monkeypatch.setattr(app_mod, "create_async_engine_from_settings", lambda s: FakeEngine())
    monkeypatch.setattr(app_mod, "create_session_factory", lambda e: object())
    monkeypatch.setattr(app_mod, "open_async_postgres_checkpointer_pool", fake_pool_ctx)

    lifespan_app = create_app(valid, enable_db_lifespan=True)
    with TestClient(lifespan_app) as client:
        assert client.get("/health").status_code == 200
        assert entered_pool is True
        assert exited_pool is False
        assert disposed is False
    assert exited_pool is True
    assert disposed is True


@pytest.mark.asyncio
async def test_tenant_context_deps_normalize_asyncpg_uuids_for_strict_serde(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging
    from types import SimpleNamespace
    from uuid import UUID, uuid4

    from asyncpg.pgproto import pgproto

    import marketpilot.api.deps as deps_mod
    from marketpilot.orchestration.checkpointer import build_checkpoint_serde

    raw_user_id = pgproto.UUID(str(uuid4()))
    raw_org_id = pgproto.UUID(str(uuid4()))
    raw_ws_id = pgproto.UUID(str(uuid4()))
    stdlib_org_id = UUID(str(raw_org_id))

    user = SimpleNamespace(id=raw_user_id)
    workspace = SimpleNamespace(
        id=raw_ws_id,
        organization_id=raw_org_id,
        workspace_mode="demo",
    )
    membership = SimpleNamespace(role="approver")

    class _FakeMemRepo:
        def __init__(self, session: object) -> None:
            pass

        async def get_for_user_and_org(self, *, user_id: UUID, organization_id: UUID):
            return membership

    class _FakeWsRepo:
        def __init__(self, session: object) -> None:
            pass

        async def get_by_id(self, workspace_id: UUID):
            return workspace

    monkeypatch.setattr(deps_mod, "OrganizationMembershipRepository", _FakeMemRepo)
    monkeypatch.setattr(deps_mod, "WorkspaceRepository", _FakeWsRepo)

    org_tenant = await deps_mod.get_org_tenant_context(
        org_id=stdlib_org_id,
        user=user,  # type: ignore[arg-type]
        session=object(),  # type: ignore[arg-type]
    )
    ws_tenant = await deps_mod.get_workspace_tenant_context(
        workspace_id=UUID(str(raw_ws_id)),
        user=user,  # type: ignore[arg-type]
        session=object(),  # type: ignore[arg-type]
    )

    for ctx in (org_tenant, ws_tenant):
        assert type(ctx.user_id) is UUID
        assert type(ctx.organization_id) is UUID
        assert type(ctx.workspace_id) is UUID

    serde = build_checkpoint_serde()
    assert serde.pickle_fallback is False
    with caplog.at_level(logging.WARNING, logger="langgraph.checkpoint.serde.jsonplus"):
        blob = serde.dumps_typed(ws_tenant)
        restored = serde.loads_typed(blob)
    assert restored == ws_tenant
    assert type(restored.user_id) is UUID
    assert type(restored.organization_id) is UUID
    assert type(restored.workspace_id) is UUID
    assert "Blocked deserialization" not in caplog.text
