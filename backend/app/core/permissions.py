"""Centralized RBAC role codes, permission codes, and role-to-permission mapping."""

from enum import Enum


class StrEnum(str, Enum):
    """Python 3.10-compatible StrEnum fallback."""

    def __str__(self) -> str:
        return self.value


class RoleCode(StrEnum):
    SUPER_ADMIN = "super_admin"
    CTO = "cto"
    COO = "coo"
    PROJECT_MANAGER = "project_manager"
    EMPLOYEE = "employee"
    FREELANCER = "freelancer"


FOUNDER_ROLES: frozenset[str] = frozenset(
    {RoleCode.SUPER_ADMIN, RoleCode.CTO, RoleCode.COO}
)

OPERATIONAL_DOMAINS: dict[str, dict[str, str]] = {
    RoleCode.CTO: {
        "title": "Co-Founder & CTO",
        "domain": "Technical Operations",
        "focus": "IT Infrastructure, Website & Domain, Software Bugs, Hosting, Security",
    },
    RoleCode.COO: {
        "title": "Co-Founder & COO",
        "domain": "Business Operations",
        "focus": "Company Registration, Legal, Banking, Tax & Compliance, Branding, Ops, Marketing, Launch",
    },
}


class PermissionCode(StrEnum):
    # Dashboard & Reports
    DASHBOARD_VIEW_FOUNDER = "dashboard:view_founder"
    DASHBOARD_VIEW = "dashboard:view"
    REPORTS_VIEW = "reports:view"
    AUDIT_VIEW = "audit:view"

    # Users, Roles & Departments
    USERS_READ = "users:read"
    USERS_MANAGE = "users:manage"
    ROLES_MANAGE = "roles:manage"
    DEPARTMENTS_READ = "departments:read"
    DEPARTMENTS_MANAGE = "departments:manage"

    # Projects
    PROJECTS_READ = "projects:read"
    PROJECTS_MANAGE = "projects:manage"

    # Tasks
    TASKS_READ_ALL = "tasks:read_all"
    TASKS_READ_TEAM = "tasks:read_team"
    TASKS_READ_ASSIGNED = "tasks:read_assigned"
    TASKS_CREATE = "tasks:create"
    TASKS_UPDATE = "tasks:update"
    TASKS_ASSIGN = "tasks:assign"
    TASKS_APPROVE = "tasks:approve"
    TASKS_ARCHIVE = "tasks:archive"
    TASKS_COMMENT = "tasks:comment"
    TASKS_UPLOAD = "tasks:upload"
    TASKS_LOG_TIME = "tasks:log_time"

    # Issue Desk / Tickets
    TICKETS_READ_ALL = "tickets:read_all"
    TICKETS_READ_ASSIGNED = "tickets:read_assigned"
    TICKETS_CREATE = "tickets:create"
    TICKETS_UPDATE = "tickets:update"
    TICKETS_ASSIGN = "tickets:assign"
    TICKETS_INTERNAL_NOTES = "tickets:internal_notes"
    TICKETS_RESOLVE = "tickets:resolve"
    TICKETS_ESCALATE = "tickets:escalate"
    TICKETS_REOPEN = "tickets:reopen"
    TICKETS_LINK_TASK = "tickets:link_task"

    # Notifications, Email & Settings
    NOTIFICATIONS_READ = "notifications:read"
    EMAIL_LOGS_VIEW = "email_logs:view"
    EMAIL_LOGS_RETRY = "email_logs:retry"
    SETTINGS_MANAGE = "settings:manage"


ALL_PERMISSIONS: list[str] = [p.value for p in PermissionCode]

ROLE_PERMISSION_MAP: dict[str, list[str]] = {
    RoleCode.SUPER_ADMIN: ALL_PERMISSIONS,
    RoleCode.CTO: ALL_PERMISSIONS,
    RoleCode.COO: ALL_PERMISSIONS,
    RoleCode.PROJECT_MANAGER: [
        PermissionCode.DASHBOARD_VIEW,
        PermissionCode.REPORTS_VIEW,
        PermissionCode.USERS_READ,
        PermissionCode.DEPARTMENTS_READ,
        PermissionCode.PROJECTS_READ,
        PermissionCode.PROJECTS_MANAGE,
        PermissionCode.TASKS_READ_ALL,
        PermissionCode.TASKS_READ_TEAM,
        PermissionCode.TASKS_READ_ASSIGNED,
        PermissionCode.TASKS_CREATE,
        PermissionCode.TASKS_UPDATE,
        PermissionCode.TASKS_ASSIGN,
        PermissionCode.TASKS_APPROVE,
        PermissionCode.TASKS_ARCHIVE,
        PermissionCode.TASKS_COMMENT,
        PermissionCode.TASKS_UPLOAD,
        PermissionCode.TASKS_LOG_TIME,
        PermissionCode.TICKETS_READ_ALL,
        PermissionCode.TICKETS_READ_ASSIGNED,
        PermissionCode.TICKETS_CREATE,
        PermissionCode.TICKETS_UPDATE,
        PermissionCode.TICKETS_ASSIGN,
        PermissionCode.TICKETS_INTERNAL_NOTES,
        PermissionCode.TICKETS_RESOLVE,
        PermissionCode.TICKETS_ESCALATE,
        PermissionCode.TICKETS_REOPEN,
        PermissionCode.TICKETS_LINK_TASK,
        PermissionCode.NOTIFICATIONS_READ,
    ],
    RoleCode.EMPLOYEE: [
        PermissionCode.DASHBOARD_VIEW,
        PermissionCode.USERS_READ,
        PermissionCode.DEPARTMENTS_READ,
        PermissionCode.PROJECTS_READ,
        PermissionCode.TASKS_READ_TEAM,
        PermissionCode.TASKS_READ_ASSIGNED,
        PermissionCode.TASKS_CREATE,
        PermissionCode.TASKS_UPDATE,
        PermissionCode.TASKS_COMMENT,
        PermissionCode.TASKS_UPLOAD,
        PermissionCode.TASKS_LOG_TIME,
        PermissionCode.TICKETS_READ_ASSIGNED,
        PermissionCode.TICKETS_CREATE,
        PermissionCode.TICKETS_UPDATE,
        PermissionCode.NOTIFICATIONS_READ,
    ],
    RoleCode.FREELANCER: [
        PermissionCode.DASHBOARD_VIEW,
        PermissionCode.PROJECTS_READ,
        PermissionCode.TASKS_READ_ASSIGNED,
        PermissionCode.TASKS_COMMENT,
        PermissionCode.TASKS_UPLOAD,
        PermissionCode.TASKS_LOG_TIME,
        PermissionCode.TICKETS_READ_ASSIGNED,
        PermissionCode.TICKETS_CREATE,
        PermissionCode.NOTIFICATIONS_READ,
    ],
}
