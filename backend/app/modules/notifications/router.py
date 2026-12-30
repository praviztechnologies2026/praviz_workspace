"""Notifications, preferences, and email delivery logs module."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel

from app.core.config import settings
from app.core.database import get_db, serialize_doc, to_object_id, utc_now
from app.core.deps import get_current_user, require_permissions
from app.core.permissions import PermissionCode
from app.models.enums import EmailStatus
from app.modules.notifications.service import _try_enqueue_email

router = APIRouter(tags=["Notifications & Email"])


class PreferenceUpdateRequest(BaseModel):
    email_task_assigned: bool | None = None
    email_task_updated: bool | None = None
    email_task_completed: bool | None = None
    email_task_revision: bool | None = None
    email_deadline_reminders: bool | None = None
    email_issue_events: bool | None = None
    in_app_enabled: bool | None = None


@router.get("/notifications")
async def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    query: dict[str, Any] = {"user_id": user["id"]}
    if unread_only:
        query["is_read"] = False
    docs = await db["notifications"].find(query).sort("created_at", -1).limit(limit).to_list(length=limit)
    unread_count = await db["notifications"].count_documents({"user_id": user["id"], "is_read": False})
    return {
        "items": [serialize_doc(d) for d in docs],
        "unread_count": unread_count,
    }


@router.post("/notifications/{notification_id}/read")
async def mark_read(
    notification_id: str,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    oid = to_object_id(notification_id)
    if not oid:
        raise HTTPException(status_code=404, detail="Notification not found.")
    await db["notifications"].update_one(
        {"_id": oid, "user_id": user["id"]},
        {"$set": {"is_read": True, "read_at": utc_now()}},
    )
    return {"message": "Marked as read."}


@router.post("/notifications/read-all")
async def mark_all_read(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    await db["notifications"].update_many(
        {"user_id": user["id"], "is_read": False},
        {"$set": {"is_read": True, "read_at": utc_now()}},
    )
    return {"message": "All notifications marked as read."}


@router.get("/notifications/preferences")
async def get_preferences(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    doc = await db["notification_preferences"].find_one({"user_id": user["id"]})
    if not doc:
        now = utc_now()
        base = {
            "user_id": user["id"],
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
        res = await db["notification_preferences"].insert_one(base)
        base["_id"] = res.inserted_id
        doc = base
    return serialize_doc(doc)  # type: ignore[return-value]


@router.put("/notifications/preferences")
async def update_preferences(
    payload: PreferenceUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    now = utc_now()
    updates["updated_at"] = now
    await db["notification_preferences"].update_one(
        {"user_id": user["id"]},
        {"$set": updates, "$setOnInsert": {"user_id": user["id"], "created_at": now}},
        upsert=True,
    )
    doc = await db["notification_preferences"].find_one({"user_id": user["id"]})
    return serialize_doc(doc)  # type: ignore[return-value]


@router.get("/email-logs")
async def list_email_logs(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _: dict[str, Any] = Depends(require_permissions(PermissionCode.EMAIL_LOGS_VIEW)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    query: dict[str, Any] = {}
    if status:
        query["status"] = status
    docs = (
        await db["email_logs"]
        .find(query, {"body_html": 0})
        .sort("created_at", -1)
        .limit(limit)
        .to_list(length=limit)
    )
    return [serialize_doc(d) for d in docs]  # type: ignore[misc]


@router.post("/email-logs/{log_id}/retry")
async def retry_email(
    log_id: str,
    _: dict[str, Any] = Depends(require_permissions(PermissionCode.EMAIL_LOGS_RETRY)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    oid = to_object_id(log_id)
    doc = await db["email_logs"].find_one({"_id": oid}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Email log not found.")
    if not settings.EMAIL_ENABLED or not settings.SMTP_HOST:
        raise HTTPException(status_code=400, detail="SMTP is not enabled in environment configuration.")
    await db["email_logs"].update_one(
        {"_id": oid},
        {"$set": {"status": EmailStatus.QUEUED.value, "updated_at": utc_now()}},
    )
    _try_enqueue_email(log_id)
    return {"message": "Email queued for retry."}
