"""Tenant context and role-based access control (RBAC) primitives."""

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from marketpilot.core.errors import AuthorizationError


class WorkspaceMode(StrEnum):
    """Strict isolation mode between simulated demo and real customer workspaces."""

    DEMO = "demo"
    REAL = "real"


class Role(StrEnum):
    """Workspace/organization roles ordered loosely by privilege."""

    VIEWER = "viewer"
    MARKETER = "marketer"
    APPROVER = "approver"
    ADMIN = "admin"
    OWNER = "owner"


class Permission(StrEnum):
    """Fine-grained actions enforced deterministically on the backend."""

    READ_WORKSPACE = "read_workspace"
    EDIT_PROFILE = "edit_profile"
    RUN_CAMPAIGNS = "run_campaigns"
    EDIT_ASSETS = "edit_assets"
    APPROVE_ACTIONS = "approve_actions"
    VIEW_AUDIT_LOGS = "view_audit_logs"
    MANAGE_INTEGRATIONS = "manage_integrations"
    MANAGE_LIMITS = "manage_limits"
    TOGGLE_KILL_SWITCH = "toggle_kill_switch"
    MANAGE_ORG = "manage_org"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.VIEWER: frozenset({Permission.READ_WORKSPACE}),
    Role.MARKETER: frozenset(
        {
            Permission.READ_WORKSPACE,
            Permission.EDIT_PROFILE,
            Permission.RUN_CAMPAIGNS,
            Permission.EDIT_ASSETS,
        }
    ),
    Role.APPROVER: frozenset(
        {
            Permission.READ_WORKSPACE,
            Permission.APPROVE_ACTIONS,
            Permission.VIEW_AUDIT_LOGS,
        }
    ),
    Role.ADMIN: frozenset(
        {
            Permission.READ_WORKSPACE,
            Permission.EDIT_PROFILE,
            Permission.RUN_CAMPAIGNS,
            Permission.EDIT_ASSETS,
            Permission.APPROVE_ACTIONS,
            Permission.VIEW_AUDIT_LOGS,
            Permission.MANAGE_INTEGRATIONS,
            Permission.MANAGE_LIMITS,
            Permission.TOGGLE_KILL_SWITCH,
        }
    ),
    Role.OWNER: frozenset(Permission),
}


class TenantContext(BaseModel):
    """Verified caller identity, workspace scope, mode, and RBAC role.

    Constructed exclusively from authenticated server-side session state,
    never from an unverified request body.
    """

    model_config = ConfigDict(frozen=True)

    user_id: UUID
    organization_id: UUID
    workspace_id: UUID
    role: Role
    workspace_mode: WorkspaceMode

    @property
    def is_demo(self) -> bool:
        return self.workspace_mode == WorkspaceMode.DEMO

    def has_permission(self, permission: Permission) -> bool:
        return permission in ROLE_PERMISSIONS[self.role]

    def require_permission(self, permission: Permission) -> None:
        if not self.has_permission(permission):
            raise AuthorizationError(
                f"Role '{self.role.value}' lacks required permission '{permission.value}'.",
                details={
                    "role": self.role.value,
                    "required_permission": permission.value,
                },
            )
