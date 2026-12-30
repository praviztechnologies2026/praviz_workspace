"""Celery background tasks for SMTP email dispatch, retries, and deadline/overdue reminders."""

from datetime import timedelta
from email.message import EmailMessage
import smtplib
import ssl

from bson import ObjectId
from jinja2 import Template

from app.core.config import settings
from app.core.database import get_sync_db, utc_now
from app.models.enums import EmailStatus, NotificationType, TaskStatus
from app.tasks.celery_app import celery_app


def _send_smtp(recipient: str, subject: str, html_body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
    msg["To"] = recipient
    msg.set_content("Please view this email in an HTML-capable client.")
    msg.add_alternative(html_body, subtype="html")

    if settings.SMTP_USE_SSL:
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, context=ctx, timeout=15) as server:
            if settings.SMTP_USERNAME:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            if settings.SMTP_USE_TLS:
                ctx = ssl.create_default_context()
                server.starttls(context=ctx)
            if settings.SMTP_USERNAME:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)


@celery_app.task(name="app.tasks.email_tasks.send_email_log", bind=True, max_retries=3)
def send_email_log(self, email_log_id: str) -> str:
    db = get_sync_db()
    try:
        oid = ObjectId(email_log_id)
    except Exception:
        return "invalid_id"

    log = db["email_logs"].find_one({"_id": oid})
    if not log:
        return "not_found"
    if log.get("status") == EmailStatus.SENT.value:
        return "already_sent"

    now = utc_now()
    if not settings.EMAIL_ENABLED or not settings.SMTP_HOST:
        db["email_logs"].update_one(
            {"_id": oid},
            {
                "$set": {
                    "status": EmailStatus.SKIPPED.value,
                    "error_message": "EMAIL_ENABLED is false or SMTP_HOST is not configured.",
                    "last_attempt_at": now,
                    "updated_at": now,
                }
            },
        )
        return "skipped"

    db["email_logs"].update_one(
        {"_id": oid},
        {"$set": {"status": EmailStatus.SENDING.value, "last_attempt_at": now, "updated_at": now}},
    )

    try:
        _send_smtp(log["recipient_email"], log["subject"], log["body_html"])
        db["email_logs"].update_one(
            {"_id": oid},
            {
                "$set": {
                    "status": EmailStatus.SENT.value,
                    "sent_at": utc_now(),
                    "error_message": None,
                    "updated_at": utc_now(),
                }
            },
        )
        return "sent"
    except Exception as exc:
        retry_count = int(log.get("retry_count", 0)) + 1
        max_retries = int(log.get("max_retries", settings.EMAIL_MAX_RETRIES))
        db["email_logs"].update_one(
            {"_id": oid},
            {
                "$set": {
                    "status": EmailStatus.FAILED.value,
                    "retry_count": retry_count,
                    "error_message": str(exc)[:500],
                    "updated_at": utc_now(),
                }
            },
        )
        if retry_count < max_retries:
            raise self.retry(exc=exc, countdown=60 * (2 ** retry_count))
        return "failed"


def _queue_reminder_sync(db, task_doc: dict, template_key: str, notif_type: NotificationType) -> None:
    tpl = db["email_templates"].find_one({"key": template_key, "is_active": True})
    assignees = list(db["task_assignees"].find({"task_id": str(task_doc["_id"])}))
    now = utc_now()
    action_url = f"{settings.APP_BASE_URL.rstrip('/')}/tasks/{task_doc['_id']}"
    due_str = task_doc["due_date"].strftime("%Y-%m-%d %H:%M UTC") if task_doc.get("due_date") else "N/A"

    for a in assignees:
        try:
            uoid = ObjectId(a["user_id"])
        except Exception:
            continue
        user = db["users"].find_one({"_id": uoid, "is_active": True})
        if not user:
            continue

        prefs = db["notification_preferences"].find_one({"user_id": a["user_id"]})
        if not prefs or prefs.get("in_app_enabled", True):
            db["notifications"].insert_one(
                {
                    "user_id": a["user_id"],
                    "type": notif_type.value,
                    "title": (
                        f"Overdue: {task_doc['task_code']}"
                        if notif_type == NotificationType.TASK_OVERDUE
                        else f"Due Soon: {task_doc['task_code']}"
                    ),
                    "message": f"{task_doc['title']} is due on {due_str}.",
                    "entity_type": "task",
                    "entity_id": str(task_doc["_id"]),
                    "action_url": f"/tasks/{task_doc['_id']}",
                    "is_read": False,
                    "read_at": None,
                    "created_at": now,
                }
            )

        if tpl and (not prefs or prefs.get("email_deadline_reminders", True)):
            ctx = {
                "recipient_name": user.get("full_name", "Team Member"),
                "entity_code": task_doc["task_code"],
                "title": task_doc["title"],
                "due_date": due_str,
                "action_url": action_url,
            }
            subject = Template(tpl["subject_template"]).render(**ctx)
            body_html = Template(tpl["body_html"]).render(**ctx)
            res = db["email_logs"].insert_one(
                {
                    "template_id": str(tpl["_id"]),
                    "recipient_user_id": a["user_id"],
                    "recipient_email": user["email"],
                    "subject_tag": tpl["subject_tag"],
                    "subject": subject,
                    "body_html": body_html,
                    "context_json": ctx,
                    "entity_type": "task",
                    "entity_id": str(task_doc["_id"]),
                    "status": EmailStatus.QUEUED.value,
                    "retry_count": 0,
                    "max_retries": settings.EMAIL_MAX_RETRIES,
                    "error_message": None,
                    "sent_at": None,
                    "last_attempt_at": None,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            send_email_log.delay(str(res.inserted_id))


@celery_app.task(name="app.tasks.email_tasks.check_deadline_reminders")
def check_deadline_reminders() -> dict[str, int]:
    db = get_sync_db()
    now = utc_now()
    window_end = now + timedelta(hours=settings.REMINDER_APPROACHING_HOURS)
    terminal_statuses = [
        TaskStatus.COMPLETED.value,
        TaskStatus.CLOSED.value,
        TaskStatus.CANCELLED.value,
    ]

    approaching_cursor = db["tasks"].find(
        {
            "is_archived": False,
            "deleted_at": None,
            "status": {"$nin": terminal_statuses},
            "due_date": {"$gt": now, "$lte": window_end},
            "approaching_reminded_at": None,
        }
    )
    approaching_count = 0
    for task_doc in approaching_cursor:
        _queue_reminder_sync(
            db, task_doc, "task_deadline_approaching", NotificationType.TASK_DEADLINE_APPROACHING
        )
        db["tasks"].update_one(
            {"_id": task_doc["_id"]}, {"$set": {"approaching_reminded_at": now}}
        )
        approaching_count += 1

    overdue_cursor = db["tasks"].find(
        {
            "is_archived": False,
            "deleted_at": None,
            "status": {"$nin": terminal_statuses},
            "due_date": {"$lte": now},
            "overdue_reminded_at": None,
        }
    )
    overdue_count = 0
    for task_doc in overdue_cursor:
        _queue_reminder_sync(db, task_doc, "task_overdue", NotificationType.TASK_OVERDUE)
        db["tasks"].update_one({"_id": task_doc["_id"]}, {"$set": {"overdue_reminded_at": now}})
        overdue_count += 1

    return {"approaching": approaching_count, "overdue": overdue_count}


@celery_app.task(name="app.tasks.email_tasks.retry_failed_emails")
def retry_failed_emails() -> int:
    db = get_sync_db()
    cursor = db["email_logs"].find(
        {
            "status": EmailStatus.FAILED.value,
            "$expr": {"$lt": ["$retry_count", "$max_retries"]},
        }
    ).limit(50)
    queued = 0
    for doc in cursor:
        send_email_log.delay(str(doc["_id"]))
        queued += 1
    return queued
