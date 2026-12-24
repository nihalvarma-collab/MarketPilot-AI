"""Offline unit tests for checkpointer wiring, serde injection, and loop guards."""

import asyncio
import sys
from contextlib import asynccontextmanager
from typing import Any

import pytest
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row

from marketpilot.core.config import Settings
from marketpilot.core.errors import ConfigurationError
from marketpilot.orchestration import (
    CHECKPOINT_ALLOWED_MSGPACK_MODULES,
    create_in_memory_checkpointer,
    open_async_postgres_checkpointer,
    open_sync_postgres_checkpointer,
    run_async_with_selector_loop,
)
from marketpilot.orchestration import checkpointer as cp_mod


def _settings_with_url(url: str) -> Settings:
    return Settings(_env_file=None, database_url=url)


def test_create_in_memory_checkpointer_injects_strict_serde() -> None:
    saver = create_in_memory_checkpointer()
    assert isinstance(saver.serde, JsonPlusSerializer)
    assert saver.serde.pickle_fallback is False
    assert saver.serde._allowed_json_modules is None
    assert saver.serde._allowed_msgpack_modules == set(CHECKPOINT_ALLOWED_MSGPACK_MODULES)


def test_sync_postgres_checkpointer_uses_explicit_connection_and_serde(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: dict[str, Any] = {"closed": False, "setup_calls": 0}

    class FakeConn:
        def close(self) -> None:
            recorded["closed"] = True

    class FakeSyncSaver:
        def __init__(self, conn: Any, *, serde: Any = None, pipe: Any = None) -> None:
            recorded["conn"] = conn
            recorded["serde"] = serde
            recorded["pipe"] = pipe

        def setup(self) -> None:
            recorded["setup_calls"] += 1

    def fake_connect(conninfo: str, **kwargs: Any) -> FakeConn:
        recorded["conninfo"] = conninfo
        recorded["connect_kwargs"] = kwargs
        return FakeConn()

    monkeypatch.setattr(cp_mod.psycopg.Connection, "connect", fake_connect)
    monkeypatch.setattr(cp_mod, "PostgresSaver", FakeSyncSaver)

    settings = _settings_with_url("postgresql+asyncpg://u:p@ep-fake.neon.tech/marketpilot")
    with open_sync_postgres_checkpointer(settings) as saver:
        assert isinstance(saver, FakeSyncSaver)
        assert recorded["closed"] is False

    assert recorded["conninfo"] == "postgresql://u:p@ep-fake.neon.tech/marketpilot?sslmode=require"
    assert recorded["connect_kwargs"] == {
        "autocommit": True,
        "prepare_threshold": 0,
        "row_factory": dict_row,
    }
    assert isinstance(recorded["serde"], JsonPlusSerializer)
    assert recorded["serde"].pickle_fallback is False
    assert recorded["serde"]._allowed_msgpack_modules == set(CHECKPOINT_ALLOWED_MSGPACK_MODULES)
    assert recorded["setup_calls"] == 0
    assert recorded["closed"] is True


def test_sync_postgres_checkpointer_closes_on_setup_and_body_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    closed_count = 0
    setup_calls = 0

    class FakeConn:
        def close(self) -> None:
            nonlocal closed_count
            closed_count += 1

    class FailingSetupSaver:
        def __init__(self, conn: Any, *, serde: Any = None) -> None:
            self.conn = conn
            self.serde = serde

        def setup(self) -> None:
            nonlocal setup_calls
            setup_calls += 1
            raise RuntimeError("setup boom")

    class OkSaver:
        def __init__(self, conn: Any, *, serde: Any = None) -> None:
            self.conn = conn
            self.serde = serde

        def setup(self) -> None:
            nonlocal setup_calls
            setup_calls += 1

    monkeypatch.setattr(cp_mod.psycopg.Connection, "connect", lambda *a, **kw: FakeConn())
    settings = _settings_with_url("postgresql://u:p@ep-fake.neon.tech/db")

    monkeypatch.setattr(cp_mod, "PostgresSaver", FailingSetupSaver)
    with (
        pytest.raises(RuntimeError, match="setup boom"),
        open_sync_postgres_checkpointer(settings, run_setup=True),
    ):
        pass
    assert setup_calls == 1
    assert closed_count == 1

    monkeypatch.setattr(cp_mod, "PostgresSaver", OkSaver)
    with (
        pytest.raises(ValueError, match="caller boom"),
        open_sync_postgres_checkpointer(settings, run_setup=True),
    ):
        raise ValueError("caller boom")
    assert setup_calls == 2
    assert closed_count == 2


def test_async_postgres_checkpointer_injects_serde_and_uses_selector_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: dict[str, Any] = {"setup_calls": 0, "exited": False}

    class FakeAsyncSaver:
        def __init__(self, serde: Any) -> None:
            self.serde = serde

        async def setup(self) -> None:
            recorded["setup_calls"] += 1

        @classmethod
        @asynccontextmanager
        async def from_conn_string(
            cls, conn_string: str, *, pipeline: bool = False, serde: Any = None
        ):
            recorded["conn_string"] = conn_string
            recorded["pipeline"] = pipeline
            recorded["serde"] = serde
            try:
                yield cls(serde)
            finally:
                recorded["exited"] = True

    monkeypatch.setattr(cp_mod, "AsyncPostgresSaver", FakeAsyncSaver)
    policy_before = asyncio.get_event_loop_policy()
    settings = _settings_with_url("postgresql+asyncpg://u:p@ep-fake.neon.tech/marketpilot")

    async def exercise() -> None:
        if sys.platform == "win32":
            assert isinstance(asyncio.get_running_loop(), asyncio.SelectorEventLoop)
        async with open_async_postgres_checkpointer(settings) as saver:
            assert isinstance(saver, FakeAsyncSaver)
            assert recorded["exited"] is False

    run_async_with_selector_loop(exercise())
    assert asyncio.get_event_loop_policy() is policy_before
    assert recorded["conn_string"] == (
        "postgresql://u:p@ep-fake.neon.tech/marketpilot?sslmode=require"
    )
    assert recorded["pipeline"] is False
    assert isinstance(recorded["serde"], JsonPlusSerializer)
    assert recorded["serde"].pickle_fallback is False
    assert recorded["serde"]._allowed_msgpack_modules == set(CHECKPOINT_ALLOWED_MSGPACK_MODULES)
    assert recorded["setup_calls"] == 0
    assert recorded["exited"] is True

    # Verify run_setup=True invokes setup and still cleans up on exception.
    recorded["exited"] = False

    async def exercise_with_error() -> None:
        async with open_async_postgres_checkpointer(settings, run_setup=True):
            raise RuntimeError("async body boom")

    with pytest.raises(RuntimeError, match="async body boom"):
        run_async_with_selector_loop(exercise_with_error())
    assert recorded["setup_calls"] == 1
    assert recorded["exited"] is True


@pytest.mark.skipif(sys.platform != "win32", reason="Windows ProactorEventLoop guard only")
def test_async_postgres_checkpointer_rejects_proactor_loop_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    @asynccontextmanager
    async def fail_if_called(*args: Any, **kwargs: Any):
        nonlocal called
        called = True
        yield None

    class GuardedFakeAsyncSaver:
        from_conn_string = staticmethod(fail_if_called)

    monkeypatch.setattr(cp_mod, "AsyncPostgresSaver", GuardedFakeAsyncSaver)
    settings = _settings_with_url("postgresql://u:p@ep-fake.neon.tech/marketpilot")

    async def exercise_on_proactor() -> None:
        async with open_async_postgres_checkpointer(settings):
            pass

    policy_before = asyncio.get_event_loop_policy()
    with pytest.raises(ConfigurationError) as exc_info:
        asyncio.run(exercise_on_proactor(), loop_factory=asyncio.ProactorEventLoop)

    assert exc_info.value.code == "UNSUPPORTED_EVENT_LOOP"
    assert called is False
    assert asyncio.get_event_loop_policy() is policy_before
