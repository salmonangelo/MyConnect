from typing import Final

ROLE_SUPER_ADMIN: Final = "super_admin"
ROLE_BRANCH_ADMIN: Final = "branch_admin"
ROLE_TEAM_LEADER: Final = "team_leader"
ROLE_EMPLOYEE: Final = "employee"

ALL_ROLES: Final = (
    ROLE_SUPER_ADMIN,
    ROLE_BRANCH_ADMIN,
    ROLE_TEAM_LEADER,
    ROLE_EMPLOYEE,
)

PERMISSIONS_CATALOG: Final[dict[str, str]] = {
    "org:read": "Read organization metadata",
    "org:manage": "Manage organization settings",
    "branches:read": "Read branches within permitted scope",
    "branches:create": "Create new branches",
    "branches:update": "Update branches",
    "telephony:config_read": "Read central telephony config",
    "telephony:config_write": "Modify central telephony config and 2 virtual numbers",
    "users:read": "Read users and employees in scope",
    "users:manage": "Create, update, activate/deactivate users in scope",
    "teams:read": "Read teams in scope",
    "teams:manage": "Create and manage teams in scope",
    "extensions:manage": "Assign and update organization-unique extensions",
    "leads:import": "Import leads via CSV/Excel",
    "leads:create": "Create leads",
    "leads:read": "Read leads and customers in scope",
    "leads:update": "Update leads in scope",
    "leads:assign": "Assign or reassign leads in scope",
    "calls:initiate": "Initiate authorized outgoing calls",
    "calls:read": "Read call logs and timelines in scope",
    "dispositions:write": "Submit mandatory call dispositions",
    "recordings:read": "Access call recordings when explicitly authorized",
    "followups:read": "Read follow-ups in scope",
    "followups:manage": "Create, update, complete, reassign follow-ups in scope",
    "analytics:read": "Read role-scoped analytics",
    "analytics:export": "Export CSV analytics and leads",
    "audit_logs:read": "Read organization audit logs",
}

ROLE_PERMISSION_MAP: Final[dict[str, tuple[str, ...]]] = {
    ROLE_SUPER_ADMIN: tuple(PERMISSIONS_CATALOG.keys()),
    ROLE_BRANCH_ADMIN: (
        "org:read",
        "branches:read",
        "users:read",
        "users:manage",
        "teams:read",
        "teams:manage",
        "extensions:manage",
        "leads:import",
        "leads:create",
        "leads:read",
        "leads:update",
        "leads:assign",
        "calls:initiate",
        "calls:read",
        "dispositions:write",
        "recordings:read",  # Also gated by user.recording_access_authorized == True
        "followups:read",
        "followups:manage",
        "analytics:read",
        "analytics:export",
    ),
    ROLE_TEAM_LEADER: (
        "org:read",
        "branches:read",
        "users:read",
        "teams:read",
        "leads:create",
        "leads:read",
        "leads:update",
        "leads:assign",
        "calls:initiate",
        "calls:read",
        "dispositions:write",
        "followups:read",
        "followups:manage",
        "analytics:read",
        "analytics:export",
    ),
    ROLE_EMPLOYEE: (
        "org:read",
        "branches:read",
        "leads:read",
        "leads:update",
        "calls:initiate",
        "calls:read",
        "dispositions:write",
        "followups:read",
        "followups:manage",
        "analytics:read",
    ),
}
