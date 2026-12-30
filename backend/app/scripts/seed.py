"""Idempotent MongoDB seed script for PRAVIZ WORKSPACE.

Run from backend/:
    python -m app.scripts.seed
"""

import re
import sys
from datetime import datetime, timezone

from pymongo.database import Database

from app.core.config import settings
from app.core.database import get_sync_db, utc_now
from app.core.indexes import ensure_indexes_sync
from app.core.permissions import ALL_PERMISSIONS, ROLE_PERMISSION_MAP, RoleCode
from app.core.security import hash_password
from app.models.enums import EmploymentType, ProjectStatus


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


ROLES_DATA = [
    (RoleCode.SUPER_ADMIN, "Super Admin", "Unrestricted system administration access.", True),
    (RoleCode.CTO, "CTO", "Co-Founder & CTO — full founder access, Technical Operations.", True),
    (RoleCode.COO, "COO", "Co-Founder & COO — full founder access, Business Operations.", True),
    (RoleCode.PROJECT_MANAGER, "Project Manager", "Manages projects, tasks, approvals, issues, and reports.", True),
    (RoleCode.EMPLOYEE, "Employee", "Internal team member executing tasks and handling issues.", True),
    (RoleCode.FREELANCER, "Freelancer", "External contributor scoped to assigned tasks and issues.", True),
]

DEPARTMENTS_DATA = [
    ("Executive Leadership", "EXEC", None, "Founders and company-wide strategic governance."),
    ("Technical Operations", "TECH", RoleCode.CTO, "IT infrastructure, software, website, domain, hosting, and security."),
    ("Business Operations", "BOPS", RoleCode.COO, "Registration, legal, banking, tax compliance, operations, and partnerships."),
    ("Product & Branding", "BRAND", RoleCode.COO, "Brand identity, design assets, and launch communications."),
    ("Marketing & Launch", "MKT", RoleCode.COO, "Go-to-market campaigns, outreach, and company launch activities."),
]

TASK_CATEGORIES_DATA = [
    ("Company Registration", RoleCode.COO, "#0F766E", 1),
    ("Legal Documentation", RoleCode.COO, "#4338CA", 2),
    ("Banking and Finance", RoleCode.COO, "#0369A1", 3),
    ("Tax and Compliance", RoleCode.COO, "#B45309", 4),
    ("Branding", RoleCode.COO, "#9333EA", 5),
    ("Website and Domain", RoleCode.CTO, "#2563EB", 6),
    ("IT Infrastructure", RoleCode.CTO, "#1D4ED8", 7),
    ("Business Operations", RoleCode.COO, "#059669", 8),
    ("Marketing", RoleCode.COO, "#DB2777", 9),
    ("Company Launch", RoleCode.COO, "#DC2626", 10),
]

TICKET_CATEGORIES_DATA = [
    ("Technical", RoleCode.CTO, "#2563EB"),
    ("Website", RoleCode.CTO, "#0284C7"),
    ("Software Bug", RoleCode.CTO, "#DC2626"),
    ("Domain", RoleCode.CTO, "#4F46E5"),
    ("Hosting", RoleCode.CTO, "#0891B2"),
    ("Legal", RoleCode.COO, "#7C3AED"),
    ("Banking", RoleCode.COO, "#059669"),
    ("Documentation", RoleCode.COO, "#D97706"),
    ("General", RoleCode.COO, "#475569"),
]


def _wrap_html(badge: str, heading: str, body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:#F1F5F9;font-family:Inter,Arial,sans-serif;color:#0F172A;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="background:#FFFFFF;border-radius:12px;overflow:hidden;border:1px solid #E2E8F0;">
          <tr>
            <td style="background:#0F172A;padding:24px 32px;color:#FFFFFF;">
              <div style="font-size:12px;letter-spacing:1.2px;text-transform:uppercase;color:#38BDF8;font-weight:700;">{badge}</div>
              <div style="font-size:20px;font-weight:700;margin-top:6px;">PRAVIZ WORKSPACE</div>
              <div style="font-size:12px;color:#94A3B8;margin-top:2px;">Work Smart. Learn Better. Grow Together.</div>
            </td>
          </tr>
          <tr>
            <td style="padding:28px 32px;">
              <h1 style="font-size:18px;margin:0 0 12px 0;color:#0F172A;">{heading}</h1>
              {body_html}
              <div style="margin-top:24px;">
                <a href="{{{{ action_url }}}}" style="display:inline-block;background:#2563EB;color:#FFFFFF;text-decoration:none;padding:10px 18px;border-radius:8px;font-weight:600;font-size:14px;">Open in PRAVIZ WORKSPACE</a>
              </div>
            </td>
          </tr>
          <tr>
            <td style="background:#F8FAFC;padding:16px 32px;border-top:1px solid #E2E8F0;font-size:12px;color:#64748B;">
              PRAVIZ Technologies Pvt. Ltd. &bull; Automated workspace notification.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


EMAIL_TEMPLATES_DATA = [
    (
        "task_assigned",
        "[PRAVIZ-TASK]",
        "[PRAVIZ-TASK] Assigned: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "TASK ASSIGNED",
            "You have been assigned a task",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;'><strong>{{ entity_code }}</strong> ({{ title }}) has been assigned to you by {{ actor_name }}.</p>"
            "<p style='font-size:14px;'>Priority: <strong>{{ priority }}</strong> &bull; Due: <strong>{{ due_date }}</strong></p>",
        ),
        "Sent when a task is assigned.",
    ),
    (
        "task_reassigned",
        "[PRAVIZ-TASK]",
        "[PRAVIZ-TASK] Reassigned: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "TASK REASSIGNED",
            "Task ownership updated",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;'>Task <strong>{{ entity_code }}</strong> ({{ title }}) has been reassigned by {{ actor_name }}.</p>"
            "<p style='font-size:14px;'>Note: {{ note }}</p>",
        ),
        "Sent when a task is reassigned.",
    ),
    (
        "task_updated",
        "[PRAVIZ-TASK]",
        "[PRAVIZ-TASK] Updated: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "TASK UPDATED",
            "A task you follow was updated",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;'><strong>{{ entity_code }}</strong> ({{ title }}) status is now <strong>{{ status }}</strong>.</p>"
            "<p style='font-size:14px;'>Updated by: {{ actor_name }}</p>",
        ),
        "Sent when a task is updated.",
    ),
    (
        "task_completed",
        "[PRAVIZ-TASK]",
        "[PRAVIZ-TASK] Completed: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "TASK COMPLETED",
            "Task marked as completed",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;'>Great work! <strong>{{ entity_code }}</strong> ({{ title }}) has been marked as completed by {{ actor_name }}.</p>",
        ),
        "Sent when a task is completed.",
    ),
    (
        "task_revision_requested",
        "[PRAVIZ-TASK]",
        "[PRAVIZ-TASK] Revision Requested: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "REVISION REQUIRED",
            "Revision requested on your task",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;'>{{ actor_name }} requested a revision on <strong>{{ entity_code }}</strong> ({{ title }}).</p>"
            "<p style='font-size:14px;background:#FEF3C7;padding:12px;border-radius:8px;'>{{ note }}</p>",
        ),
        "Sent when a reviewer requests revisions.",
    ),
    (
        "task_deadline_approaching",
        "[PRAVIZ-REMINDER]",
        "[PRAVIZ-REMINDER] Deadline Approaching: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "DEADLINE REMINDER",
            "Task deadline is approaching",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;'>Reminder: <strong>{{ entity_code }}</strong> ({{ title }}) is due on <strong>{{ due_date }}</strong>.</p>",
        ),
        "Sent before a task deadline.",
    ),
    (
        "task_overdue",
        "[PRAVIZ-REMINDER]",
        "[PRAVIZ-REMINDER] Overdue: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "OVERDUE ALERT",
            "Task is overdue",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;color:#B91C1C;'><strong>{{ entity_code }}</strong> ({{ title }}) passed its due date (<strong>{{ due_date }}</strong>).</p>",
        ),
        "Sent when a task becomes overdue.",
    ),
    (
        "ticket_created",
        "[PRAVIZ-ISSUE]",
        "[PRAVIZ-ISSUE] New Issue: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "NEW ISSUE",
            "A new issue has been logged",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;'><strong>{{ entity_code }}</strong> ({{ title }}) was created by {{ actor_name }}.</p>"
            "<p style='font-size:14px;'>Category: <strong>{{ category }}</strong> &bull; Priority: <strong>{{ priority }}</strong></p>",
        ),
        "Sent when a new issue is created.",
    ),
    (
        "ticket_assigned",
        "[PRAVIZ-ISSUE]",
        "[PRAVIZ-ISSUE] Assigned: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "ISSUE ASSIGNED",
            "An issue has been assigned to you",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;'>You have been assigned to issue <strong>{{ entity_code }}</strong> ({{ title }}) by {{ actor_name }}.</p>",
        ),
        "Sent when an issue is assigned.",
    ),
    (
        "ticket_resolved",
        "[PRAVIZ-ISSUE]",
        "[PRAVIZ-ISSUE] Resolved: {{ entity_code }} — {{ title }}",
        _wrap_html(
            "ISSUE RESOLVED",
            "Issue has been resolved",
            "<p style='font-size:14px;line-height:1.6;'>Hello {{ recipient_name }},</p>"
            "<p style='font-size:14px;line-height:1.6;'>Issue <strong>{{ entity_code }}</strong> ({{ title }}) has been resolved by {{ actor_name }}.</p>"
            "<p style='font-size:14px;background:#DCFCE7;padding:12px;border-radius:8px;'>{{ note }}</p>",
        ),
        "Sent when an issue is resolved.",
    ),
]


def seed_database(db: Database) -> None:
    now = utc_now()
    ensure_indexes_sync(db)

    # 1. Permissions
    perm_ids: dict[str, str] = {}
    for code in ALL_PERMISSIONS:
        module = code.split(":", 1)[0]
        doc = db["permissions"].find_one({"code": code})
        if not doc:
            res = db["permissions"].insert_one(
                {
                    "code": code,
                    "module": module,
                    "description": f"Allows {code}",
                    "created_at": now,
                    "updated_at": now,
                }
            )
            perm_ids[code] = str(res.inserted_id)
        else:
            perm_ids[code] = str(doc["_id"])

    # 2. Roles + RolePermissions
    role_ids: dict[str, str] = {}
    for code, name, desc, is_sys in ROLES_DATA:
        doc = db["roles"].find_one({"code": code})
        if not doc:
            res = db["roles"].insert_one(
                {
                    "code": code,
                    "name": name,
                    "description": desc,
                    "is_system": is_sys,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            rid = str(res.inserted_id)
        else:
            rid = str(doc["_id"])
        role_ids[code] = rid

        for perm_code in ROLE_PERMISSION_MAP[code]:
            pid = perm_ids[perm_code]
            db["role_permissions"].update_one(
                {"role_id": rid, "permission_id": pid},
                {"$setOnInsert": {"role_id": rid, "permission_id": pid, "created_at": now}},
                upsert=True,
            )

    # 3. Departments
    dept_ids: dict[str, str] = {}
    for name, code, owner_role, desc in DEPARTMENTS_DATA:
        doc = db["departments"].find_one({"code": code})
        if not doc:
            res = db["departments"].insert_one(
                {
                    "name": name,
                    "code": code,
                    "operational_owner_role": owner_role,
                    "description": desc,
                    "head_user_id": None,
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            dept_ids[code] = str(res.inserted_id)
        else:
            dept_ids[code] = str(doc["_id"])

    # 4. Seed Founders & optional Super Admin from environment variables ONLY
    def ensure_user(
        email: str,
        full_name: str,
        password: str,
        role_code: str,
        designation: str,
        emp_type: EmploymentType,
        dept_code: str,
        emp_code: str,
        focus: str | None = None,
    ) -> str | None:
        normalized = email.strip().lower()
        existing = db["users"].find_one({"email": normalized})
        if existing:
            return str(existing["_id"])
        if not password or len(password) < 10:
            print(
                f"[seed] Skipping user '{normalized}' — set its password env var (>= 10 chars)."
            )
            return None
        res = db["users"].insert_one(
            {
                "employee_code": emp_code,
                "email": normalized,
                "full_name": full_name,
                "password_hash": hash_password(password),
                "phone": None,
                "designation": designation,
                "operational_focus": focus,
                "employment_type": emp_type.value,
                "department_id": dept_ids[dept_code],
                "avatar_url": None,
                "bio": None,
                "is_active": True,
                "is_email_verified": True,
                "must_change_password": False,
                "last_login_at": None,
                "deactivated_at": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        uid = str(res.inserted_id)
        db["user_roles"].update_one(
            {"user_id": uid, "role_id": role_ids[role_code]},
            {
                "$setOnInsert": {
                    "user_id": uid,
                    "role_id": role_ids[role_code],
                    "assigned_by_id": None,
                    "assigned_at": now,
                }
            },
            upsert=True,
        )
        db["notification_preferences"].update_one(
            {"user_id": uid},
            {
                "$setOnInsert": {
                    "user_id": uid,
                    "email_task_assigned": True,
                    "email_task_updated": True,
                    "email_task_completed": True,
                    "email_task_revision": True,
                    "email_deadline_reminders": True,
                    "email_issue_events": True,
                    "in_app_enabled": True,
                    "created_at": now,
                    "updated_at": now,
                }
            },
            upsert=True,
        )
        return uid

    cto_id = ensure_user(
        email=settings.SEED_CTO_EMAIL,
        full_name=settings.SEED_CTO_NAME,
        password=settings.SEED_CTO_PASSWORD,
        role_code=RoleCode.CTO,
        designation="Co-Founder & CTO",
        emp_type=EmploymentType.FOUNDER,
        dept_code="TECH",
        emp_code="PRV-0001",
        focus="Technical Operations",
    )
    coo_id = ensure_user(
        email=settings.SEED_COO_EMAIL,
        full_name=settings.SEED_COO_NAME,
        password=settings.SEED_COO_PASSWORD,
        role_code=RoleCode.COO,
        designation="Co-Founder & COO",
        emp_type=EmploymentType.FOUNDER,
        dept_code="BOPS",
        emp_code="PRV-0002",
        focus="Business Operations",
    )
    ensure_user(
        email=settings.SEED_ADMIN_EMAIL,
        full_name="PRAVIZ System Admin",
        password=settings.SEED_ADMIN_PASSWORD,
        role_code=RoleCode.SUPER_ADMIN,
        designation="System Administrator",
        emp_type=EmploymentType.EMPLOYEE,
        dept_code="EXEC",
        emp_code="PRV-0000",
        focus="Platform Administration",
    )

    if cto_id:
        db["departments"].update_one(
            {"code": "TECH", "head_user_id": None}, {"$set": {"head_user_id": cto_id}}
        )
    if coo_id:
        db["departments"].update_one(
            {"code": "BOPS", "head_user_id": None}, {"$set": {"head_user_id": coo_id}}
        )

    # 5. Predefined Startup Project
    if not db["projects"].find_one({"code": "PRV-LAUNCH"}):
        db["projects"].insert_one(
            {
                "code": "PRV-LAUNCH",
                "name": "PRAVIZ — Company Establishment & Launch",
                "description": (
                    "Core establishment project covering registration, legal documentation, banking, "
                    "compliance, branding, website/domain, IT infrastructure, operations, marketing, and launch."
                ),
                "status": ProjectStatus.ACTIVE.value,
                "department_id": dept_ids["EXEC"],
                "owner_id": coo_id or cto_id,
                "start_date": datetime.now(timezone.utc).date().isoformat(),
                "target_end_date": None,
                "is_default": True,
                "is_archived": False,
                "created_at": now,
                "updated_at": now,
            }
        )

    # 6. Task Categories (10 predefined)
    for name, owner_role, color, sort_order in TASK_CATEGORIES_DATA:
        slug = _slugify(name)
        db["task_categories"].update_one(
            {"slug": slug},
            {
                "$setOnInsert": {
                    "name": name,
                    "slug": slug,
                    "description": None,
                    "owner_role": owner_role,
                    "color": color,
                    "sort_order": sort_order,
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                }
            },
            upsert=True,
        )

    # 7. Ticket Categories (9 predefined)
    for name, owner_role, color in TICKET_CATEGORIES_DATA:
        slug = _slugify(name)
        db["ticket_categories"].update_one(
            {"slug": slug},
            {
                "$setOnInsert": {
                    "name": name,
                    "slug": slug,
                    "description": None,
                    "default_owner_role": owner_role,
                    "color": color,
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                }
            },
            upsert=True,
        )

    # 8. Branded HTML Email Templates
    for key, tag, subject_tpl, body_html, desc in EMAIL_TEMPLATES_DATA:
        db["email_templates"].update_one(
            {"key": key},
            {
                "$setOnInsert": {
                    "key": key,
                    "subject_tag": tag,
                    "subject_template": subject_tpl,
                    "body_html": body_html,
                    "body_text": None,
                    "description": desc,
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                }
            },
            upsert=True,
        )

    print("[seed] PRAVIZ WORKSPACE MongoDB seed completed successfully.")


def main() -> None:
    try:
        db = get_sync_db()
        seed_database(db)
    except Exception as exc:
        print(f"[seed] Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
