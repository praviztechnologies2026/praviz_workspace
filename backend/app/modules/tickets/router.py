"""Issue Desk / Ticket Management module (PRV-ISS-YYYY-0001)."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.core.audit import log_audit
from app.core.config import settings
from app.core.database import get_db, serialize_doc, to_object_id, utc_now
from app.core.deps import get_client_meta, get_current_user, require_permissions
from app.core.id_generator import next_ticket_code
from app.core.permissions import PermissionCode
from app.core.storage import save_validated_upload
from app.models.enums import NotificationType, PriorityLevel, TicketStatus
from app.modules.notifications.service import notify_users

router = APIRouter(prefix="/tickets", tags=["Issue Desk"])


class CreateTicketRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: str = Field(min_length=2)
    category_id: str
    project_id: str | None = None
    priority: PriorityLevel = PriorityLevel.MEDIUM
    due_date: datetime | None = None
    assignee_ids: list[str] = Field(default_factory=list)


class UpdateTicketRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = None
    category_id: str | None = None
    priority: PriorityLevel | None = None
    status: TicketStatus | None = None
    due_date: datetime | None = None


class AssignTicketRequest(BaseModel):
    assignee_ids: list[str] = Field(min_length=1)


class ResolveTicketRequest(BaseModel):
    resolution_summary: str = Field(min_length=2)


class EscalateTicketRequest(BaseModel):
    escalated_to_id: str
    reason: str = Field(min_length=2)


class ReopenTicketRequest(BaseModel):
    reason: str = Field(min_length=2)


class TicketCommentRequest(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    is_internal: bool = False


class LinkTaskRequest(BaseModel):
    task_id: str


def _normalize_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def _add_history(
    db: AsyncIOMotorDatabase,
    ticket_id: str,
    actor_id: str,
    action: str,
    from_status: str | None = None,
    to_status: str | None = None,
    details: str | None = None,
) -> None:
    await db["ticket_history"].insert_one(
        {
            "ticket_id": ticket_id,
            "actor_id": actor_id,
            "action": action,
            "from_status": from_status,
            "to_status": to_status,
            "details": details,
            "created_at": utc_now(),
        }
    )


async def _enrich_tickets(db: AsyncIOMotorDatabase, docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not docs:
        return []
    ticket_ids = [str(d["_id"]) for d in docs]
    users_map = {
        str(u["_id"]): {"id": str(u["_id"]), "full_name": u["full_name"], "email": u["email"]}
        for u in await db["users"].find({}, {"full_name": 1, "email": 1}).to_list(length=500)
    }
    cats_map = {
        str(c["_id"]): {"id": str(c["_id"]), "name": c["name"], "color": c.get("color", "#7C3AED")}
        for c in await db["ticket_categories"].find().to_list(length=100)
    }
    assignees_docs = await db["ticket_assignees"].find({"ticket_id": {"$in": ticket_ids}}).to_list(length=2000)
    by_ticket: dict[str, list[dict[str, Any]]] = {}
    for a in assignees_docs:
        u = users_map.get(a["user_id"])
        if u:
            by_ticket.setdefault(a["ticket_id"], []).append({**u, "is_primary": a.get("is_primary", False)})

    out = []
    for d in docs:
        item = serialize_doc(d)
        assert item is not None
        item["category"] = cats_map.get(item.get("category_id") or "")
        item["reporter"] = users_map.get(item.get("reporter_id") or "")
        item["escalated_to"] = users_map.get(item.get("escalated_to_id") or "")
        item["resolved_by"] = users_map.get(item.get("resolved_by_id") or "")
        item["assignees"] = by_ticket.get(item["id"], [])
        out.append(item)
    return out


@router.get("")
async def list_tickets(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    escalated_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    query: dict[str, Any] = {"is_archived": False}
    can_read_all = PermissionCode.TICKETS_READ_ALL in user.get("permissions", []) or user.get("is_founder")
    if not can_read_all:
        a_docs = await db["ticket_assignees"].find({"user_id": user["id"]}).to_list(length=500)
        oids = [to_object_id(a["ticket_id"]) for a in a_docs if a.get("ticket_id")]
        oids = [o for o in oids if o is not None]
        query["$or"] = [{"_id": {"$in": oids}}, {"reporter_id": user["id"]}]

    if search:
        s_clause = [
            {"title": {"$regex": search, "$options": "i"}},
            {"ticket_code": {"$regex": search, "$options": "i"}},
            {"description": {"$regex": search, "$options": "i"}},
        ]
        if "$or" in query:
            query = {"$and": [query, {"$or": s_clause}]}
        else:
            query["$or"] = s_clause

    if status_filter:
        query["status"] = {"$in": [s.strip() for s in status_filter.split(",") if s.strip()]}
    if priority:
        query["priority"] = priority
    if category_id:
        query["category_id"] = category_id
    if escalated_only:
        query["is_escalated"] = True

    total = await db["tickets"].count_documents(query)
    skip = (page - 1) * page_size
    docs = (
        await db["tickets"]
        .find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(page_size)
        .to_list(length=page_size)
    )
    return {"items": await _enrich_tickets(db, docs), "total": total, "page": page, "page_size": page_size}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_ticket(
    payload: CreateTicketRequest,
    request: Request,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TICKETS_CREATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    coid = to_object_id(payload.category_id)
    cat = await db["ticket_categories"].find_one({"_id": coid}) if coid else None
    if not cat:
        raise HTTPException(status_code=400, detail="Invalid ticket category.")

    ticket_code = await next_ticket_code(db)
    now = utc_now()
    init_status = TicketStatus.ASSIGNED.value if payload.assignee_ids else TicketStatus.OPEN.value
    doc = {
        "ticket_code": ticket_code,
        "title": payload.title.strip(),
        "description": payload.description.strip(),
        "category_id": payload.category_id,
        "project_id": payload.project_id,
        "priority": payload.priority.value,
        "status": init_status,
        "reporter_id": user["id"],
        "source": "internal",
        "due_date": _normalize_dt(payload.due_date),
        "is_escalated": False,
        "escalated_to_id": None,
        "escalated_at": None,
        "escalation_reason": None,
        "resolution_summary": None,
        "resolved_by_id": None,
        "resolved_at": None,
        "closed_at": None,
        "reopen_count": 0,
        "reopened_at": None,
        "is_archived": False,
        "created_at": now,
        "updated_at": now,
    }
    res = await db["tickets"].insert_one(doc)
    ticket_id = str(res.inserted_id)

    unique_assignees = list(dict.fromkeys(payload.assignee_ids))
    for idx, aid in enumerate(unique_assignees):
        await db["ticket_assignees"].insert_one(
            {
                "ticket_id": ticket_id,
                "user_id": aid,
                "assigned_by_id": user["id"],
                "is_primary": idx == 0,
                "assigned_at": now,
            }
        )

    await _add_history(db, ticket_id, user["id"], "created", None, init_status, f"Issue {ticket_code} created.")
    ip, ua = get_client_meta(request)
    await log_audit(
        db,
        actor_id=user["id"],
        action="ticket.created",
        entity_type="ticket",
        entity_id=ticket_id,
        summary=f"Created issue {ticket_code}: {payload.title}",
        ip_address=ip,
        user_agent=ua,
    )

    # Notify assignees or default category owner founders
    notify_ids = list(unique_assignees)
    if not notify_ids:
        owner_role = cat.get("default_owner_role") or "cto"
        role_doc = await db["roles"].find_one({"code": owner_role})
        if role_doc:
            ur_docs = await db["user_roles"].find({"role_id": str(role_doc["_id"])}).to_list(length=20)
            notify_ids = [d["user_id"] for d in ur_docs]

    await notify_users(
        db,
        recipient_ids=notify_ids,
        notification_type=NotificationType.TICKET_CREATED,
        title=f"New Issue: {ticket_code}",
        message=f"{user['full_name']} logged '{doc['title']}' ({cat['name']}).",
        entity_type="ticket",
        entity_id=ticket_id,
        action_path=f"/issues/{ticket_id}",
        template_key="ticket_created",
        email_context={
            "entity_code": ticket_code,
            "title": doc["title"],
            "actor_name": user["full_name"],
            "category": cat["name"],
            "priority": doc["priority"].upper(),
        },
        exclude_user_id=user["id"],
    )

    created = await db["tickets"].find_one({"_id": res.inserted_id})
    return (await _enrich_tickets(db, [created]))[0]  # type: ignore[list-item]


async def _can_access_ticket(db: AsyncIOMotorDatabase, user: dict[str, Any], ticket_doc: dict[str, Any]) -> bool:
    if PermissionCode.TICKETS_READ_ALL in user.get("permissions", []) or user.get("is_founder"):
        return True
    if ticket_doc.get("reporter_id") == user["id"]:
        return True
    assigned = await db["ticket_assignees"].find_one({"ticket_id": str(ticket_doc["_id"]), "user_id": user["id"]})
    return assigned is not None


@router.get("/{ticket_id}")
async def get_ticket_detail(
    ticket_id: str,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(ticket_id)
    doc = await db["tickets"].find_one({"_id": oid}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Issue not found.")
    if not await _can_access_ticket(db, user, doc):
        raise HTTPException(status_code=403, detail="Access denied to this issue.")

    item = (await _enrich_tickets(db, [doc]))[0]
    users_map = {
        str(u["_id"]): u["full_name"]
        for u in await db["users"].find({}, {"full_name": 1}).to_list(length=500)
    }

    can_see_internal = PermissionCode.TICKETS_INTERNAL_NOTES in user.get("permissions", []) or user.get("is_founder")
    comment_query: dict[str, Any] = {"ticket_id": ticket_id, "deleted_at": None}
    if not can_see_internal:
        comment_query["is_internal"] = False
    comments = await db["ticket_comments"].find(comment_query).sort("created_at", 1).to_list(length=500)
    item["comments"] = [
        {**(serialize_doc(c) or {}), "author_name": users_map.get(c["author_id"], "Unknown")}
        for c in comments
    ]

    attachments = await db["ticket_attachments"].find({"ticket_id": ticket_id}).sort("created_at", -1).to_list(length=200)
    item["attachments"] = [
        {**(serialize_doc(a) or {}), "uploaded_by_name": users_map.get(a["uploaded_by_id"], "Unknown")}
        for a in attachments
    ]

    history = await db["ticket_history"].find({"ticket_id": ticket_id}).sort("created_at", -1).to_list(length=200)
    item["history"] = [
        {**(serialize_doc(h) or {}), "actor_name": users_map.get(h.get("actor_id") or "", "System")}
        for h in history
    ]

    links = await db["ticket_task_links"].find({"ticket_id": ticket_id}).to_list(length=100)
    task_oids = [to_object_id(l["task_id"]) for l in links if l.get("task_id")]
    task_oids = [o for o in task_oids if o is not None]
    linked_tasks = await db["tasks"].find({"_id": {"$in": task_oids}}).to_list(length=100) if task_oids else []
    item["linked_tasks"] = [
        {"id": str(t["_id"]), "task_code": t["task_code"], "title": t["title"], "status": t["status"]}
        for t in linked_tasks
    ]
    return item


@router.patch("/{ticket_id}")
async def update_ticket(
    ticket_id: str,
    payload: UpdateTicketRequest,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TICKETS_UPDATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(ticket_id)
    doc = await db["tickets"].find_one({"_id": oid}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Issue not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "priority" in updates and updates["priority"] is not None:
        updates["priority"] = updates["priority"].value
    old_status = doc["status"]
    new_status = old_status
    if "status" in updates and updates["status"] is not None:
        new_status = updates["status"].value
        updates["status"] = new_status
        if new_status == TicketStatus.CLOSED.value:
            updates["closed_at"] = utc_now()
    if "due_date" in updates:
        updates["due_date"] = _normalize_dt(updates["due_date"])
    updates["updated_at"] = utc_now()
    await db["tickets"].update_one({"_id": oid}, {"$set": updates})
    await _add_history(
        db,
        ticket_id,
        user["id"],
        "status_changed" if new_status != old_status else "updated",
        old_status,
        new_status,
    )
    updated = await db["tickets"].find_one({"_id": oid})
    return (await _enrich_tickets(db, [updated]))[0]  # type: ignore[list-item]


@router.post("/{ticket_id}/assign")
async def assign_ticket(
    ticket_id: str,
    payload: AssignTicketRequest,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TICKETS_ASSIGN)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(ticket_id)
    doc = await db["tickets"].find_one({"_id": oid}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Issue not found.")
    now = utc_now()
    await db["ticket_assignees"].delete_many({"ticket_id": ticket_id})
    unique_ids = list(dict.fromkeys(payload.assignee_ids))
    for idx, aid in enumerate(unique_ids):
        await db["ticket_assignees"].insert_one(
            {
                "ticket_id": ticket_id,
                "user_id": aid,
                "assigned_by_id": user["id"],
                "is_primary": idx == 0,
                "assigned_at": now,
            }
        )
    new_status = doc["status"]
    if doc["status"] in (TicketStatus.OPEN.value, TicketStatus.TRIAGED.value):
        new_status = TicketStatus.ASSIGNED.value
        await db["tickets"].update_one({"_id": oid}, {"$set": {"status": new_status, "updated_at": now}})
    await _add_history(db, ticket_id, user["id"], "assigned", doc["status"], new_status)
    await notify_users(
        db,
        recipient_ids=unique_ids,
        notification_type=NotificationType.TICKET_ASSIGNED,
        title=f"Issue Assigned: {doc['ticket_code']}",
        message=f"{user['full_name']} assigned '{doc['title']}' to you.",
        entity_type="ticket",
        entity_id=ticket_id,
        action_path=f"/issues/{ticket_id}",
        template_key="ticket_assigned",
        email_context={"entity_code": doc["ticket_code"], "title": doc["title"], "actor_name": user["full_name"]},
        exclude_user_id=user["id"],
    )
    updated = await db["tickets"].find_one({"_id": oid})
    return (await _enrich_tickets(db, [updated]))[0]  # type: ignore[list-item]


@router.post("/{ticket_id}/resolve")
async def resolve_ticket(
    ticket_id: str,
    payload: ResolveTicketRequest,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TICKETS_RESOLVE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(ticket_id)
    doc = await db["tickets"].find_one({"_id": oid}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Issue not found.")
    now = utc_now()
    await db["tickets"].update_one(
        {"_id": oid},
        {
            "$set": {
                "status": TicketStatus.RESOLVED.value,
                "resolution_summary": payload.resolution_summary.strip(),
                "resolved_by_id": user["id"],
                "resolved_at": now,
                "updated_at": now,
            }
        },
    )
    await _add_history(
        db,
        ticket_id,
        user["id"],
        "resolved",
        doc["status"],
        TicketStatus.RESOLVED.value,
        payload.resolution_summary.strip(),
    )
    assignees = [a["user_id"] for a in await db["ticket_assignees"].find({"ticket_id": ticket_id}).to_list(length=50)]
    recipients = list(set(assignees + [doc["reporter_id"]]))
    await notify_users(
        db,
        recipient_ids=recipients,
        notification_type=NotificationType.TICKET_RESOLVED,
        title=f"Issue Resolved: {doc['ticket_code']}",
        message=f"{user['full_name']} resolved '{doc['title']}'.",
        entity_type="ticket",
        entity_id=ticket_id,
        action_path=f"/issues/{ticket_id}",
        template_key="ticket_resolved",
        email_context={
            "entity_code": doc["ticket_code"],
            "title": doc["title"],
            "actor_name": user["full_name"],
            "note": payload.resolution_summary.strip(),
        },
        exclude_user_id=user["id"],
    )
    updated = await db["tickets"].find_one({"_id": oid})
    return (await _enrich_tickets(db, [updated]))[0]  # type: ignore[list-item]


@router.post("/{ticket_id}/escalate")
async def escalate_ticket(
    ticket_id: str,
    payload: EscalateTicketRequest,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TICKETS_ESCALATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(ticket_id)
    doc = await db["tickets"].find_one({"_id": oid}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Issue not found.")
    now = utc_now()
    await db["tickets"].update_one(
        {"_id": oid},
        {
            "$set": {
                "status": TicketStatus.ESCALATED.value,
                "is_escalated": True,
                "escalated_to_id": payload.escalated_to_id,
                "escalated_at": now,
                "escalation_reason": payload.reason.strip(),
                "updated_at": now,
            }
        },
    )
    await _add_history(db, ticket_id, user["id"], "escalated", doc["status"], TicketStatus.ESCALATED.value, payload.reason.strip())
    await notify_users(
        db,
        recipient_ids=[payload.escalated_to_id],
        notification_type=NotificationType.TICKET_ESCALATED,
        title=f"Escalated: {doc['ticket_code']}",
        message=f"{user['full_name']} escalated '{doc['title']}': {payload.reason.strip()}",
        entity_type="ticket",
        entity_id=ticket_id,
        action_path=f"/issues/{ticket_id}",
        exclude_user_id=user["id"],
    )
    updated = await db["tickets"].find_one({"_id": oid})
    return (await _enrich_tickets(db, [updated]))[0]  # type: ignore[list-item]


@router.post("/{ticket_id}/reopen")
async def reopen_ticket(
    ticket_id: str,
    payload: ReopenTicketRequest,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TICKETS_REOPEN)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(ticket_id)
    doc = await db["tickets"].find_one({"_id": oid}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Issue not found.")
    now = utc_now()
    await db["tickets"].update_one(
        {"_id": oid},
        {
            "$set": {"status": TicketStatus.REOPENED.value, "reopened_at": now, "updated_at": now},
            "$inc": {"reopen_count": 1},
        },
    )
    await _add_history(db, ticket_id, user["id"], "reopened", doc["status"], TicketStatus.REOPENED.value, payload.reason.strip())
    updated = await db["tickets"].find_one({"_id": oid})
    return (await _enrich_tickets(db, [updated]))[0]  # type: ignore[list-item]


@router.post("/{ticket_id}/link-task", status_code=status.HTTP_201_CREATED)
async def link_task(
    ticket_id: str,
    payload: LinkTaskRequest,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TICKETS_LINK_TASK)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    toid = to_object_id(payload.task_id)
    task = await db["tasks"].find_one({"_id": toid}) if toid else None
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    await db["ticket_task_links"].update_one(
        {"ticket_id": ticket_id, "task_id": payload.task_id},
        {
            "$setOnInsert": {
                "ticket_id": ticket_id,
                "task_id": payload.task_id,
                "linked_by_id": user["id"],
                "created_at": utc_now(),
            }
        },
        upsert=True,
    )
    await _add_history(db, ticket_id, user["id"], "task_linked", details=f"Linked task {task['task_code']}")
    return {"message": f"Linked task {task['task_code']}."}


@router.delete("/{ticket_id}/link-task/{task_id}")
async def unlink_task(
    ticket_id: str,
    task_id: str,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TICKETS_LINK_TASK)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    await db["ticket_task_links"].delete_one({"ticket_id": ticket_id, "task_id": task_id})
    await _add_history(db, ticket_id, user["id"], "task_unlinked", details=f"Unlinked task {task_id}")
    return {"message": "Task unlinked."}


@router.post("/{ticket_id}/comments", status_code=status.HTTP_201_CREATED)
async def add_comment(
    ticket_id: str,
    payload: TicketCommentRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(ticket_id)
    if not oid or not await db["tickets"].find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="Issue not found.")
    is_internal = payload.is_internal
    if is_internal and PermissionCode.TICKETS_INTERNAL_NOTES not in user.get("permissions", []) and not user.get("is_founder"):
        raise HTTPException(status_code=403, detail="Not allowed to post internal notes.")
    now = utc_now()
    res = await db["ticket_comments"].insert_one(
        {
            "ticket_id": ticket_id,
            "author_id": user["id"],
            "body": payload.body.strip(),
            "is_internal": is_internal,
            "deleted_at": None,
            "created_at": now,
            "updated_at": now,
        }
    )
    await _add_history(db, ticket_id, user["id"], "internal_note" if is_internal else "commented")
    saved = await db["ticket_comments"].find_one({"_id": res.inserted_id})
    out = serialize_doc(saved) or {}
    out["author_name"] = user["full_name"]
    return out


@router.post("/{ticket_id}/attachments", status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    ticket_id: str,
    file: UploadFile = File(...),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(ticket_id)
    if not oid or not await db["tickets"].find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="Issue not found.")
    meta = await save_validated_upload(file, f"tickets/{ticket_id}")
    res = await db["ticket_attachments"].insert_one(
        {
            "ticket_id": ticket_id,
            "uploaded_by_id": user["id"],
            **meta,
            "created_at": utc_now(),
        }
    )
    saved = await db["ticket_attachments"].find_one({"_id": res.inserted_id})
    out = serialize_doc(saved) or {}
    out["uploaded_by_name"] = user["full_name"]
    return out


@router.get("/{ticket_id}/attachments/{attachment_id}/download")
async def download_attachment(
    ticket_id: str,
    attachment_id: str,
    _: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> FileResponse:
    aoid = to_object_id(attachment_id)
    att = await db["ticket_attachments"].find_one({"_id": aoid, "ticket_id": ticket_id}) if aoid else None
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    full_path = (settings.upload_path / att["storage_path"]).resolve()
    if not str(full_path).startswith(str(settings.upload_path.resolve())) or not Path(full_path).exists():
        raise HTTPException(status_code=404, detail="Attachment file not found on disk.")
    return FileResponse(full_path, filename=att["original_filename"], media_type=att["mime_type"])
