"""Unit tests for TenantContext and RBAC permission matrix."""

from uuid import uuid4

import pytest

from marketpilot.core.errors import AuthorizationError
from marketpilot.core.tenant import Permission, Role, TenantContext, WorkspaceMode


def _make_context(role: Role, mode: WorkspaceMode = WorkspaceMode.DEMO) -> TenantContext:
    return TenantContext(
        user_id=uuid4(),
        organization_id=uuid4(),
        workspace_id=uuid4(),
        role=role,
        workspace_mode=mode,
    )


def test_viewer_is_read_only() -> None:
    ctx = _make_context(Role.VIEWER)
    assert ctx.is_demo is True
    assert ctx.has_permission(Permission.READ_WORKSPACE) is True
    assert ctx.has_permission(Permission.RUN_CAMPAIGNS) is False
    assert ctx.has_permission(Permission.APPROVE_ACTIONS) is False
    with pytest.raises(AuthorizationError):
        ctx.require_permission(Permission.RUN_CAMPAIGNS)


def test_marketer_cannot_approve_or_toggle_kill_switch() -> None:
    ctx = _make_context(Role.MARKETER, WorkspaceMode.REAL)
    assert ctx.is_demo is False
    assert ctx.has_permission(Permission.EDIT_PROFILE) is True
    assert ctx.has_permission(Permission.RUN_CAMPAIGNS) is True
    assert ctx.has_permission(Permission.EDIT_ASSETS) is True
    assert ctx.has_permission(Permission.APPROVE_ACTIONS) is False
    assert ctx.has_permission(Permission.TOGGLE_KILL_SWITCH) is False


def test_approver_and_admin_and_owner_permissions() -> None:
    approver = _make_context(Role.APPROVER)
    assert approver.has_permission(Permission.APPROVE_ACTIONS) is True
    assert approver.has_permission(Permission.VIEW_AUDIT_LOGS) is True
    assert approver.has_permission(Permission.EDIT_ASSETS) is False

    admin = _make_context(Role.ADMIN)
    assert admin.has_permission(Permission.MANAGE_INTEGRATIONS) is True
    assert admin.has_permission(Permission.TOGGLE_KILL_SWITCH) is True
    assert admin.has_permission(Permission.MANAGE_ORG) is False

    owner = _make_context(Role.OWNER)
    for perm in Permission:
        assert owner.has_permission(perm) is True
