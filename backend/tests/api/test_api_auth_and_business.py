"""Offline API integration tests for Auth, CSRF, rate limits, RBAC, and business CRUD."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from marketpilot.api import create_app
from marketpilot.auth import REFRESH_COOKIE_NAME
from marketpilot.auth.passwords import DEMO_NON_LOGIN_PASSWORD_HASH
from marketpilot.auth.rate_limit import SlidingWindowRateLimiter
from marketpilot.core.config import Settings
from marketpilot.db.models.identity import User
from marketpilot.orchestration import create_in_memory_checkpointer

from ._fake_db import InMemoryDatabase

STRONG_SECRET = "p9M!xQ4vL7nB2zW8cT5yH1jF6dG3kR0aS"
ORIGIN_HEADERS = {"Origin": "http://localhost:3000"}


def _make_app(
    *,
    db: InMemoryDatabase | None = None,
    limiter: SlidingWindowRateLimiter | None = None,
):
    store = db if db is not None else InMemoryDatabase()
    settings = Settings(
        _env_file=None,
        secret_key=STRONG_SECRET,
        cookie_secure=False,
        cookie_samesite="lax",
    )
    app = create_app(
        settings,
        enable_db_lifespan=False,
        session_factory_override=store.session_factory,  # type: ignore[arg-type]
        checkpointer_override=create_in_memory_checkpointer(),
        rate_limiter_override=limiter or SlidingWindowRateLimiter(max_attempts=50),
    )
    return app, store


def _register(
    client: TestClient,
    *,
    email: str,
    org_name: str,
    password: str = "StrongPassword123!",
) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": "Test Owner",
            "organization_name": org_name,
            "workspace_name": f"{org_name} Demo WS",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_register_login_me_refresh_rotation_reuse_and_logout() -> None:
    app, db = _make_app()
    with TestClient(app) as client:
        reg = _register(client, email="owner@acme.example", org_name="Acme Coffee")
        assert "password_hash" not in str(reg)
        access_token = reg["token"]["access_token"]
        first_refresh_cookie = client.cookies.get(REFRESH_COOKIE_NAME)
        assert first_refresh_cookie

        # Verify DB stored ONLY SHA-256 hash, never raw cookie value
        rt_rows = db.all_rows("refresh_tokens")
        assert len(rt_rows) == 1
        assert rt_rows[0].token_hash != first_refresh_cookie
        assert len(rt_rows[0].token_hash) == 64

        # Duplicate email returns 409
        dup = client.post(
            "/api/v1/auth/register",
            json={
                "email": "OWNER@ACME.EXAMPLE",
                "password": "StrongPassword123!",
                "full_name": "Dup",
                "organization_name": "Dup Org",
            },
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "EMAIL_ALREADY_EXISTS"

        # /me returns user + org/demo workspace memberships, no hash
        me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert me.status_code == 200
        assert me.json()["user"]["email"] == "owner@acme.example"
        assert me.json()["memberships"][0]["role"] == "owner"
        assert me.json()["memberships"][0]["workspaces"][0]["workspace_mode"] == "demo"
        assert "password_hash" not in me.text

        # Missing CSRF Origin on /refresh rejected with 403
        no_csrf = client.post("/api/v1/auth/refresh")
        assert no_csrf.status_code == 403
        assert no_csrf.json()["error"]["code"] == "CSRF_ORIGIN_MISSING"

        # Evil Origin on /refresh rejected with 403
        bad_csrf = client.post(
            "/api/v1/auth/refresh",
            headers={"Origin": "https://attacker.example"},
        )
        assert bad_csrf.status_code == 403
        assert bad_csrf.json()["error"]["code"] == "CSRF_ORIGIN_REJECTED"

        # Valid refresh rotates token
        refreshed = client.post("/api/v1/auth/refresh", headers=ORIGIN_HEADERS)
        assert refreshed.status_code == 200
        second_refresh_cookie = client.cookies.get(REFRESH_COOKIE_NAME)
        assert second_refresh_cookie and second_refresh_cookie != first_refresh_cookie

        # Reuse of OLD refresh token triggers family-wide revocation persisted on 401!
        client.cookies.clear()
        client.cookies.set(REFRESH_COOKIE_NAME, first_refresh_cookie)
        reuse = client.post("/api/v1/auth/refresh", headers=ORIGIN_HEADERS)
        assert reuse.status_code == 401
        assert reuse.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

        # All tokens in that session family are now revoked in DB
        assert all(row.revoked_at is not None for row in db.all_rows("refresh_tokens"))

        # Even the previously valid rotated cookie is now rejected!
        client.cookies.clear()
        client.cookies.set(REFRESH_COOKIE_NAME, second_refresh_cookie)
        after_reuse = client.post("/api/v1/auth/refresh", headers=ORIGIN_HEADERS)
        assert after_reuse.status_code == 401

        # Fresh login + logout revokes new session family
        client.cookies.clear()
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "owner@acme.example", "password": "StrongPassword123!"},
        )
        assert login.status_code == 200
        new_cookie = client.cookies.get(REFRESH_COOKIE_NAME)
        assert new_cookie

        out = client.post("/api/v1/auth/logout", headers=ORIGIN_HEADERS)
        assert out.status_code == 204
        client.cookies.clear()
        client.cookies.set(REFRESH_COOKIE_NAME, new_cookie)
        assert client.post("/api/v1/auth/refresh", headers=ORIGIN_HEADERS).status_code == 401


def test_demo_placeholder_user_and_rate_limit_blocked_on_login() -> None:
    app, db = _make_app(limiter=SlidingWindowRateLimiter(max_attempts=2, window_seconds=60.0))
    db.tables.setdefault("users", []).append(
        User(
            id=uuid4(),
            email="demo@brewnest.example",
            password_hash=DEMO_NON_LOGIN_PASSWORD_HASH,
            full_name="BrewNest Demo",
            is_active=True,
        )
    )
    with TestClient(app) as client:
        r1 = client.post(
            "/api/v1/auth/login",
            json={"email": "demo@brewnest.example", "password": DEMO_NON_LOGIN_PASSWORD_HASH},
        )
        assert r1.status_code == 401
        r2 = client.post(
            "/api/v1/auth/login",
            json={"email": "demo@brewnest.example", "password": "AnotherPassword123!"},
        )
        assert r2.status_code == 401
        r3 = client.post(
            "/api/v1/auth/login",
            json={"email": "demo@brewnest.example", "password": "ThirdPassword123!"},
        )
        assert r3.status_code == 429
        assert r3.json()["error"]["code"] == "RATE_LIMITED"


def test_cross_tenant_isolation_rbac_matrix_mass_assignment_and_kill_switch() -> None:
    app, _db = _make_app()
    with TestClient(app) as client:
        # Tenant A Owner + Viewer + Marketer + Approver
        owner_a = _register(client, email="owner-a@example.com", org_name="Org A")
        viewer_a = _register(client, email="viewer-a@example.com", org_name="Viewer Own Org")
        marketer_a = _register(client, email="marketer-a@example.com", org_name="Marketer Own Org")
        owner_b = _register(client, email="owner-b@example.com", org_name="Org B")

        org_a = owner_a["organization_id"]
        ws_a = owner_a["workspace_id"]
        ws_b = owner_b["workspace_id"]
        hdr_owner_a = {"Authorization": f"Bearer {owner_a['token']['access_token']}"}
        hdr_viewer_a = {"Authorization": f"Bearer {viewer_a['token']['access_token']}"}
        hdr_marketer_a = {"Authorization": f"Bearer {marketer_a['token']['access_token']}"}
        hdr_owner_b = {"Authorization": f"Bearer {owner_b['token']['access_token']}"}

        # Owner A adds viewer_a and marketer_a to Org A
        add_v = client.post(
            f"/api/v1/organizations/{org_a}/members",
            headers=hdr_owner_a,
            json={"email": "viewer-a@example.com", "role": "viewer"},
        )
        assert add_v.status_code == 201
        add_m = client.post(
            f"/api/v1/organizations/{org_a}/members",
            headers=hdr_owner_a,
            json={"email": "marketer-a@example.com", "role": "marketer"},
        )
        assert add_m.status_code == 201

        # Mass assignment blocked (extra="forbid") on workspace & campaign creation
        bad_ws = client.post(
            f"/api/v1/organizations/{org_a}/workspaces",
            headers=hdr_owner_a,
            json={"name": "Sneaky", "workspace_mode": "real"},
        )
        assert bad_ws.status_code == 422

        bad_camp = client.post(
            f"/api/v1/workspaces/{ws_a}/campaigns",
            headers=hdr_owner_a,
            json={"name": "Sneaky", "objective": "Try live mode", "is_simulated": False},
        )
        assert bad_camp.status_code == 422

        # Create campaign in Org A
        camp = client.post(
            f"/api/v1/workspaces/{ws_a}/campaigns",
            headers=hdr_marketer_a,
            json={
                "name": "Summer Brew",
                "objective": "Promote cold brew starter kit",
                "budget_cap_usd": "500.00",
            },
        )
        assert camp.status_code == 201
        assert camp.json()["is_simulated"] is True
        camp_id = camp.json()["id"]

        # Update campaign works for Marketer, forbidden for Viewer
        assert (
            client.patch(
                f"/api/v1/workspaces/{ws_a}/campaigns/{camp_id}",
                headers=hdr_viewer_a,
                json={"name": "Hack"},
            ).status_code
            == 403
        )
        upd = client.patch(
            f"/api/v1/workspaces/{ws_a}/campaigns/{camp_id}",
            headers=hdr_marketer_a,
            json={"status": "active"},
        )
        assert upd.status_code == 200
        assert upd.json()["status"] == "active"

        # Business profile upsert blocked for Viewer, allowed for Marketer (forced simulated)
        assert (
            client.put(
                f"/api/v1/workspaces/{ws_a}/business-profile",
                headers=hdr_viewer_a,
                json={"brand_name": "Nope", "industry": "Coffee"},
            ).status_code
            == 403
        )
        prof = client.put(
            f"/api/v1/workspaces/{ws_a}/business-profile",
            headers=hdr_marketer_a,
            json={
                "brand_name": "BrewNest",
                "industry": "Specialty Coffee",
                "products_services": ["Cold Brew Kit"],
                "target_markets": ["Remote workers"],
            },
        )
        assert prof.status_code == 200
        assert prof.json()["is_simulated"] is True

        # Cross-tenant isolation: Owner B cannot read/modify Org A workspace or campaign
        assert client.get(f"/api/v1/workspaces/{ws_a}", headers=hdr_owner_b).status_code == 403
        assert (
            client.get(
                f"/api/v1/workspaces/{ws_a}/campaigns/{camp_id}",
                headers=hdr_owner_b,
            ).status_code
            == 403
        )
        # Owner B querying Org A's campaign ID inside Org B's workspace gets 404 (no existence leak)
        assert (
            client.get(
                f"/api/v1/workspaces/{ws_b}/campaigns/{camp_id}",
                headers=hdr_owner_b,
            ).status_code
            == 404
        )

        # Marketer cannot manage limits, toggle kill switch, add members, or view audit logs
        assert (
            client.patch(
                f"/api/v1/workspaces/{ws_a}/limits",
                headers=hdr_marketer_a,
                json={"monthly_budget_cap_usd": "9999.00"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/workspaces/{ws_a}/kill-switch",
                headers=hdr_marketer_a,
                json={"active": True},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/organizations/{org_a}/members",
                headers=hdr_marketer_a,
                json={"email": "owner-b@example.com", "role": "owner"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/workspaces/{ws_a}/audit-logs",
                headers=hdr_marketer_a,
            ).status_code
            == 403
        )

        # Owner toggles kill switch & reads append-only audit logs
        ks = client.post(
            f"/api/v1/workspaces/{ws_a}/kill-switch",
            headers=hdr_owner_a,
            json={"active": True},
        )
        assert ks.status_code == 200
        assert ks.json()["kill_switch_active"] is True

        audit = client.get(f"/api/v1/workspaces/{ws_a}/audit-logs", headers=hdr_owner_a)
        assert audit.status_code == 200
        actions = {entry["action"] for entry in audit.json()}
        assert {"campaign_created", "campaign_updated", "kill_switch_enabled"}.issubset(actions)

        # Audit logs have no write endpoints (405 Method Not Allowed)
        assert (
            client.post(
                f"/api/v1/workspaces/{ws_a}/audit-logs",
                headers=hdr_owner_a,
                json={},
            ).status_code
            == 405
        )
