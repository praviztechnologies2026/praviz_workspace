"""In-app notification + non-blocking email queueing service."""

from typing import Any

from jinja2 import Template
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings
from app.core.database import to_object_id, utc_now
from app.models.enums import EmailStatus, NotificationType

PREF_FIELD_MAP: dict[str, str] = {
    "task_assigned": "email_task_assigned",
    "task_reassigned": "email_task_assigned",
    "task_updated": "email_task_updated",
    "task_completed": "email_task_completed",
    "task_revision_requested": "email_task_revision",
    "task_deadline_approaching": "email_deadline_reminders",
    "task_overdue": "email_deadline_reminders",
    "ticket_created": "email_issue_events",
    "ticket_assigned": "email_issue_events",
    "ticket_resolved": "email_issue_events",
}


def _try_enqueue_email(email_log_id: str) -> None:
    """Best-effort enqueue to Celery; never raises so core mutations always succeed."""
    try:
        from app.tasks.email_tasks import send_email_log

        send_email_log.delay(email_log_id)
    except Exception:
        pass


async def notify_users(
    db: AsyncIOMotorDatabase,
    *,
    recipient_ids: list[str],
    notification_type: NotificationType,
    title: str,
    message: str,
    entity_type: str,
    entity_id: str,
    action_path: str,
    template_key: str | None = None,
    email_context: dict[str, Any] | None = None,
    exclude_user_id: str | None = None,
) -> None:
    """Create in-app notifications and queue branded HTML emails without blocking mutations."""
    unique_ids = [uid for uid in dict.fromkeys(recipient_ids) if uid and uid != exclude_user_id]
    if not unique_ids:
        return

    now = utc_now()
    tpl = None
    if template_key:
        tpl = await db["email_templates"].find_one({"key": template_key, "is_active": True})

    pref_field = PREF_FIELD_MAP.get(template_key or "")
    full_action_url = f"{settings.APP_BASE_URL.rstrip('/')}{action_path}"

    for uid in unique_ids:
        uoid = to_object_id(uid)
        if not uoid:
            continue
        user = await db["users"].find_one({"_id": uoid, "is_active": True})
        if not user:
            continue

        prefs = await db["notification_preferences"].find_one({"user_id": uid})
        if not prefs or prefs.get("in_app_enabled", True):
            await db["notifications"].insert_one(
                {
                    "user_id": uid,
                    "type": notification_type.value,
                    "title": title,
                    "message": message,
                    "entity_type": entity_type,
                    "entity_id": entity_id,
                    "action_url": action_path,
                    "is_read": False,
                    "read_at": None,
                    "created_at": now,
                }
            )

        if tpl:
            allow_email = True
            if prefs and pref_field:
                allow_email = bool(prefs.get(pref_field, True))
            if not allow_email:
                continue

            try:
                ctx = {
                    **(email_context or {}),
                    "recipient_name": user.get("full_name", "Team Member"),
                    "action_url": full_action_url,
                }
                subject = Template(tpl["subject_template"]).render(**ctx)
                body_html = Template(tpl["body_html"]).render(**ctx)
                log_res = await db["email_logs"].insert_one(
                    {
                        "template_id": str(tpl["_id"]),
                        "recipient_user_id": uid,
                        "recipient_email": user["email"],
                        "subject_tag": tpl["subject_tag"],
                        "subject": subject,
                        "body_html": body_html,
                        "context_json": ctx,
                        "entity_type": entity_type,
                        "entity_id": entity_id,
                        "status": (
                            EmailStatus.QUEUED.value
                            if settings.EMAIL_ENABLED and settings.SMTP_HOST
                            else EmailStatus.SKIPPED.value
                        ),
                        "retry_count": 0,
                        "max_retries": settings.EMAIL_MAX_RETRIES,
                        "error_message": (
                            None
                            if settings.EMAIL_ENABLED and settings.SMTP_HOST
                            else "SMTP disabled in current environment."
                        ),
                        "sent_at": None,
                        "last_attempt_at": None,
                        "created_at": now,
                        "updated_at": now,
                    }
                )
                if settings.EMAIL_ENABLED and settings.SMTP_HOST:
                    _try_enqueue_email(str(log_res.inserted_id))
            except Exception:
                # Email failures must never break task or ticket creation
                continue
