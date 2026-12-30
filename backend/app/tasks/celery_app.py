"""Celery application configuration with Redis broker and scheduled reminders."""

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "praviz_workspace",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks.email_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "check-deadline-reminders-hourly": {
            "task": "app.tasks.email_tasks.check_deadline_reminders",
            "schedule": crontab(minute=0),  # Every hour on the hour
        },
        "retry-failed-emails-every-15m": {
            "task": "app.tasks.email_tasks.retry_failed_emails",
            "schedule": crontab(minute="*/15"),
        },
    },
)
