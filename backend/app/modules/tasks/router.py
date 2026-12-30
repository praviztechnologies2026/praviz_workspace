"""Task Management module: full lifecycle, subtasks, checklists, comments, attachments, approvals."""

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
from app.core.id_generator import next_task_code
from app.core.permissions import FOUNDER_ROLES, PermissionCode
from app.core.storage import save_validated_upload
from app.models.enums import NotificationType, PriorityLevel, TaskStatus
from app.modules.notifications.service import notify_users

router = APIRouter(prefix="/tasks", tags=["Task Management"])


class CreateTaskRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: str | None = None
    project_id: str | None = None
    category_id: str | None = None
    parent_task_id: str | None = None
    priority: PriorityLevel = PriorityLevel.MEDIUM
    status: TaskStatus = TaskStatus.DRAFT
    start_date: str | None = None
    due_date: datetime | None = None
    estimated_hours: float | None = Field(default=None, ge=0, le=10000)
    assignee_ids: list[str] = Field(default_factory=list)
    tag_ids: list[str] = Field(default_factory=list)
    reviewer_id: str | None = None
    checklists: list[str] = Field(default_factory=list)


class UpdateTaskRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = None
    project_id: str | None = None
    category_id: str | None = None
    priority: PriorityLevel | None = None
    status: TaskStatus | None = None
    start_date: str | None = None
    due_date: datetime | None = None
    estimated_hours: float | None = Field(default=None, ge=0, le=10000)
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    tag_ids: list[str] | None = None
    reviewer_id: str | None = None


class ReassignRequest(BaseModel):
    assignee_ids: list[str] = Field(min_length=1)
    note: str | None = None


class ReviewActionRequest(BaseModel):
    note: str | None = None


class CommentRequest(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class ChecklistCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class ChecklistUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    is_completed: bool | None = None


class TimeLogRequest(BaseModel):
    minutes_spent: int = Field(gt=0, le=1440)
    work_date: str
    description: str | None = Field(default=None, max_length=500)


def _normalize_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def _add_history(
    db: AsyncIOMotorDatabase,
    task_id: str,
    actor_id: str,
    action: str,
    from_status: str | None = None,
    to_status: str | None = None,
    note: str | None = None,
) -> None:
    await db["task_status_history"].insert_one(
        {
            "task_id": task_id,
            "changed_by_id": actor_id,
            "action": action,
            "from_status": from_status,
            "to_status": to_status,
            "note": note,
            "created_at": utc_now(),
        }
    )


async def _can_access_task(db: AsyncIOMotorDatabase, user: dict[str, Any], task_doc: dict[str, Any]) -> bool:
    perms = set(user.get("permissions", []))
    if PermissionCode.TASKS_READ_ALL in perms or user.get("is_founder"):
        return True
    task_id = str(task_doc["_id"])
    if task_doc.get("created_by_id") == user["id"]:
        return True
    assigned = await db["task_assignees"].find_one({"task_id": task_id, "user_id": user["id"]})
    if assigned:
        return True
    if PermissionCode.TASKS_READ_TEAM in perms and user.get("department_id"):
        creator_oid = to_object_id(task_doc.get("created_by_id"))
        if creator_oid:
            creator = await db["users"].find_one({"_id": creator_oid})
            if creator and creator.get("department_id") == user.get("department_id"):
                return True
    return False


async def _enrich_tasks(db: AsyncIOMotorDatabase, docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not docs:
        return []
    task_ids = [str(d["_id"]) for d in docs]
    users_map = {
        str(u["_id"]): {"id": str(u["_id"]), "full_name": u["full_name"], "email": u["email"], "designation": u.get("designation")}
        for u in await db["users"].find({}, {"full_name": 1, "email": 1, "designation": 1}).to_list(length=500)
    }
    projects_map = {
        str(p["_id"]): {"id": str(p["_id"]), "name": p["name"], "code": p["code"]}
        for p in await db["projects"].find({}, {"name": 1, "code": 1}).to_list(length=200)
    }
    cats_map = {
        str(c["_id"]): {"id": str(c["_id"]), "name": c["name"], "color": c.get("color", "#2563EB"), "owner_role": c.get("owner_role")}
        for c in await db["task_categories"].find().to_list(length=100)
    }
    tags_map = {
        str(t["_id"]): {"id": str(t["_id"]), "name": t["name"], "color": t.get("color", "#64748B")}
        for t in await db["tags"].find().to_list(length=500)
    }

    assignees_docs = await db["task_assignees"].find({"task_id": {"$in": task_ids}}).to_list(length=5000)
    assignees_by_task: dict[str, list[dict[str, Any]]] = {}
    for a in assignees_docs:
        u = users_map.get(a["user_id"])
        if u:
            assignees_by_task.setdefault(a["task_id"], []).append({**u, "is_primary": a.get("is_primary", False)})

    tt_docs = await db["task_tags"].find({"task_id": {"$in": task_ids}}).to_list(length=5000)
    tags_by_task: dict[str, list[dict[str, Any]]] = {}
    for tt in tt_docs:
        t = tags_map.get(tt["tag_id"])
        if t:
            tags_by_task.setdefault(tt["task_id"], []).append(t)

    now = utc_now()
    terminal = {TaskStatus.COMPLETED.value, TaskStatus.CLOSED.value, TaskStatus.CANCELLED.value}
    items = []
    for d in docs:
        item = serialize_doc(d)
        assert item is not None
        tid = item["id"]
        item["project"] = projects_map.get(item.get("project_id") or "")
        item["category"] = cats_map.get(item.get("category_id") or "")
        item["created_by"] = users_map.get(item.get("created_by_id") or "")
        item["assignees"] = assignees_by_task.get(tid, [])
        item["tags"] = tags_by_task.get(tid, [])
        due = d.get("due_date")
        if due and due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        item["is_overdue"] = bool(due and due < now and item.get("status") not in terminal)
        items.append(item)
    return items


@router.get("")
async def list_tasks(
    scope: str = Query(default="all", pattern="^(my|team|all)$"),
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    assignee_id: str | None = Query(default=None),
    overdue: bool = Query(default=False),
    include_archived: bool = Query(default=False),
    top_level_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    query: dict[str, Any] = {"deleted_at": None}
    if not include_archived:
        query["is_archived"] = False
    if top_level_only:
        query["parent_task_id"] = None

    perms = set(user.get("permissions", []))
    can_read_all = PermissionCode.TASKS_READ_ALL in perms or user.get("is_founder")

    if scope == "my" or (scope == "all" and not can_read_all):
        assigned = await db["task_assignees"].find({"user_id": user["id"]}).to_list(length=1000)
        oids = [to_object_id(a["task_id"]) for a in assigned if a.get("task_id")]
        oids = [oid for oid in oids if oid is not None]
        query["$or"] = [{"_id": {"$in": oids}}, {"created_by_id": user["id"]}]
    elif scope == "team" and not can_read_all:
        dept_id = user.get("department_id")
        if dept_id:
            peers = await db["users"].find({"department_id": dept_id}, {"_id": 1}).to_list(length=500)
            peer_ids = [str(p["_id"]) for p in peers]
            peer_assigns = await db["task_assignees"].find({"user_id": {"$in": peer_ids}}).to_list(length=2000)
            oids = [to_object_id(a["task_id"]) for a in peer_assigns if a.get("task_id")]
            oids = [oid for oid in oids if oid is not None]
            query["$or"] = [{"_id": {"$in": oids}}, {"created_by_id": {"$in": peer_ids}}]
        else:
            query["created_by_id"] = user["id"]

    if assignee_id:
        a_docs = await db["task_assignees"].find({"user_id": assignee_id}).to_list(length=1000)
        a_oids = [to_object_id(a["task_id"]) for a in a_docs if a.get("task_id")]
        a_oids = [oid for oid in a_oids if oid is not None]
        assignee_clause = {"_id": {"$in": a_oids}}
        if "$or" in query or "_id" in query:
            query = {"$and": [query, assignee_clause]}
        else:
            query.update(assignee_clause)

    if search:
        search_clause = [
            {"title": {"$regex": search, "$options": "i"}},
            {"task_code": {"$regex": search, "$options": "i"}},
            {"description": {"$regex": search, "$options": "i"}},
        ]
        if "$or" in query:
            query = {"$and": [query, {"$or": search_clause}]}
        else:
            query["$or"] = search_clause

    if status_filter:
        statuses = [s.strip() for s in status_filter.split(",") if s.strip()]
        query["status"] = {"$in": statuses}
    if priority:
        query["priority"] = priority
    if project_id:
        query["project_id"] = project_id
    if category_id:
        query["category_id"] = category_id
    if overdue:
        query["due_date"] = {"$lt": utc_now()}
        query["status"] = {
            "$nin": [TaskStatus.COMPLETED.value, TaskStatus.CLOSED.value, TaskStatus.CANCELLED.value]
        }

    total = await db["tasks"].count_documents(query)
    skip = (page - 1) * page_size
    docs = (
        await db["tasks"]
        .find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(page_size)
        .to_list(length=page_size)
    )
    items = await _enrich_tasks(db, docs)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: CreateTaskRequest,
    request: Request,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TASKS_CREATE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    project_id = payload.project_id
    if not project_id:
        default_proj = await db["projects"].find_one({"is_default": True})
        if not default_proj:
            raise HTTPException(status_code=400, detail="project_id is required (no default project found).")
        project_id = str(default_proj["_id"])

    task_code = await next_task_code(db)
    now = utc_now()
    initial_status = payload.status.value
    if payload.assignee_ids and payload.status == TaskStatus.DRAFT:
        initial_status = TaskStatus.ASSIGNED.value

    doc = {
        "task_code": task_code,
        "title": payload.title.strip(),
        "description": payload.description,
        "project_id": project_id,
        "category_id": payload.category_id,
        "parent_task_id": payload.parent_task_id,
        "priority": payload.priority.value,
        "status": initial_status,
        "start_date": payload.start_date,
        "due_date": _normalize_dt(payload.due_date),
        "estimated_hours": payload.estimated_hours,
        "progress_percent": 0,
        "created_by_id": user["id"],
        "reviewer_id": payload.reviewer_id,
        "review_notes": None,
        "completed_at": None,
        "closed_at": None,
        "approaching_reminded_at": None,
        "overdue_reminded_at": None,
        "is_archived": False,
        "archived_at": None,
        "deleted_at": None,
        "created_at": now,
        "updated_at": now,
    }
    res = await db["tasks"].insert_one(doc)
    task_id = str(res.inserted_id)

    unique_assignees = list(dict.fromkeys(payload.assignee_ids))
    for idx, aid in enumerate(unique_assignees):
        await db["task_assignees"].insert_one(
            {
                "task_id": task_id,
                "user_id": aid,
                "assigned_by_id": user["id"],
                "is_primary": idx == 0,
                "assigned_at": now,
                "accepted_at": None,
            }
        )

    for tag_id in dict.fromkeys(payload.tag_ids):
        await db["task_tags"].update_one(
            {"task_id": task_id, "tag_id": tag_id},
            {"$setOnInsert": {"task_id": task_id, "tag_id": tag_id}},
            upsert=True,
        )

    for idx, item_title in enumerate(payload.checklists):
        if item_title.strip():
            await db["task_checklists"].insert_one(
                {
                    "task_id": task_id,
                    "title": item_title.strip(),
                    "is_completed": False,
                    "sort_order": idx,
                    "completed_by_id": None,
                    "completed_at": None,
                    "created_at": now,
                    "updated_at": now,
                }
            )

    await _add_history(db, task_id, user["id"], "created", None, initial_status, f"Task {task_code} created.")
    ip, ua = get_client_meta(request)
    await log_audit(
        db,
        actor_id=user["id"],
        action="task.created",
        entity_type="task",
        entity_id=task_id,
        summary=f"Created task {task_code}: {payload.title}",
        ip_address=ip,
        user_agent=ua,
    )

    if unique_assignees:
        due_str = doc["due_date"].strftime("%Y-%m-%d %H:%M UTC") if doc["due_date"] else "Not set"
        await notify_users(
            db,
            recipient_ids=unique_assignees,
            notification_type=NotificationType.TASK_ASSIGNED,
            title=f"Assigned: {task_code}",
            message=f"{user['full_name']} assigned '{doc['title']}' to you.",
            entity_type="task",
            entity_id=task_id,
            action_path=f"/tasks/{task_id}",
            template_key="task_assigned",
            email_context={
                "entity_code": task_code,
                "title": doc["title"],
                "actor_name": user["full_name"],
                "priority": doc["priority"].upper(),
                "due_date": due_str,
            },
            exclude_user_id=user["id"],
        )

    created_doc = await db["tasks"].find_one({"_id": res.inserted_id})
    return (await _enrich_tasks(db, [created_doc]))[0]  # type: ignore[list-item]


@router.get("/{task_id}")
async def get_task_detail(
    task_id: str,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Task not found.")
    if not await _can_access_task(db, user, doc):
        raise HTTPException(status_code=403, detail="Access denied to this task.")

    task = (await _enrich_tasks(db, [doc]))[0]
    users_map = {
        str(u["_id"]): u["full_name"]
        for u in await db["users"].find({}, {"full_name": 1}).to_list(length=500)
    }

    subtasks_docs = await db["tasks"].find({"parent_task_id": task_id, "deleted_at": None}).to_list(length=100)
    task["subtasks"] = await _enrich_tasks(db, subtasks_docs)

    checklists = await db["task_checklists"].find({"task_id": task_id}).sort("sort_order", 1).to_list(length=200)
    task["checklists"] = [serialize_doc(c) for c in checklists]

    comments = await db["task_comments"].find({"task_id": task_id, "deleted_at": None}).sort("created_at", 1).to_list(length=500)
    task["comments"] = [
        {**(serialize_doc(c) or {}), "author_name": users_map.get(c["author_id"], "Unknown")}
        for c in comments
    ]

    attachments = await db["task_attachments"].find({"task_id": task_id}).sort("created_at", -1).to_list(length=200)
    task["attachments"] = [
        {**(serialize_doc(a) or {}), "uploaded_by_name": users_map.get(a["uploaded_by_id"], "Unknown")}
        for a in attachments
    ]

    history = await db["task_status_history"].find({"task_id": task_id}).sort("created_at", -1).to_list(length=200)
    task["history"] = [
        {**(serialize_doc(h) or {}), "changed_by_name": users_map.get(h.get("changed_by_id") or "", "System")}
        for h in history
    ]

    time_logs = await db["task_time_logs"].find({"task_id": task_id}).sort("work_date", -1).to_list(length=200)
    task["time_logs"] = [
        {**(serialize_doc(tl) or {}), "user_name": users_map.get(tl["user_id"], "Unknown")}
        for tl in time_logs
    ]

    # Linked issues
    links = await db["ticket_task_links"].find({"task_id": task_id}).to_list(length=100)
    t_oids = [to_object_id(l["ticket_id"]) for l in links if l.get("ticket_id")]
    t_oids = [o for o in t_oids if o is not None]
    linked_tickets = await db["tickets"].find({"_id": {"$in": t_oids}}).to_list(length=100) if t_oids else []
    task["linked_tickets"] = [
        {"id": str(t["_id"]), "ticket_code": t["ticket_code"], "title": t["title"], "status": t["status"]}
        for t in linked_tickets
    ]
    return task


@router.patch("/{task_id}")
async def update_task(
    task_id: str,
    payload: UpdateTaskRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Task not found.")
    if not await _can_access_task(db, user, doc):
        raise HTTPException(status_code=403, detail="Access denied to this task.")

    updates = payload.model_dump(exclude_unset=True)
    tag_ids = updates.pop("tag_ids", None)
    if "priority" in updates and updates["priority"] is not None:
        updates["priority"] = updates["priority"].value
    old_status = doc["status"]
    new_status = old_status
    if "status" in updates and updates["status"] is not None:
        new_status = updates["status"].value
        updates["status"] = new_status
        if new_status in (TaskStatus.CLOSED.value, TaskStatus.CANCELLED.value):
            is_approver = bool(
                user.get("is_founder")
                or set(user.get("roles", [])).intersection(FOUNDER_ROLES)
                or PermissionCode.TASKS_APPROVE in user.get("permissions", [])
            )
            if not is_approver:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only managers or founders can close or cancel tasks.",
                )
        if new_status in (TaskStatus.COMPLETED.value, TaskStatus.CLOSED.value):
            updates["completed_at"] = utc_now()
            updates["progress_percent"] = 100
        if new_status == TaskStatus.CLOSED.value:
            updates["closed_at"] = utc_now()
    if "due_date" in updates:
        updates["due_date"] = _normalize_dt(updates["due_date"])
        updates["approaching_reminded_at"] = None
        updates["overdue_reminded_at"] = None

    now = utc_now()
    if updates:
        updates["updated_at"] = now
        await db["tasks"].update_one({"_id": oid}, {"$set": updates})

    if tag_ids is not None:
        await db["task_tags"].delete_many({"task_id": task_id})
        for tag_id in dict.fromkeys(tag_ids):
            await db["task_tags"].insert_one({"task_id": task_id, "tag_id": tag_id})

    action = "status_changed" if new_status != old_status else "updated"
    await _add_history(db, task_id, user["id"], action, old_status, new_status)

    ip, ua = get_client_meta(request)
    await log_audit(
        db,
        actor_id=user["id"],
        action=f"task.{action}",
        entity_type="task",
        entity_id=task_id,
        summary=f"Updated {doc['task_code']} ({old_status} -> {new_status})",
        ip_address=ip,
        user_agent=ua,
    )

    assignees = [a["user_id"] for a in await db["task_assignees"].find({"task_id": task_id}).to_list(length=100)]
    recipients = list(set(assignees + [doc["created_by_id"]]))
    if new_status == TaskStatus.COMPLETED.value and old_status != new_status:
        await notify_users(
            db,
            recipient_ids=recipients,
            notification_type=NotificationType.TASK_COMPLETED,
            title=f"Completed: {doc['task_code']}",
            message=f"{user['full_name']} marked '{doc['title']}' as completed.",
            entity_type="task",
            entity_id=task_id,
            action_path=f"/tasks/{task_id}",
            template_key="task_completed",
            email_context={"entity_code": doc["task_code"], "title": doc["title"], "actor_name": user["full_name"]},
            exclude_user_id=user["id"],
        )
    elif new_status != old_status:
        await notify_users(
            db,
            recipient_ids=recipients,
            notification_type=NotificationType.TASK_UPDATED,
            title=f"Updated: {doc['task_code']}",
            message=f"Status changed from {old_status} to {new_status}.",
            entity_type="task",
            entity_id=task_id,
            action_path=f"/tasks/{task_id}",
            template_key="task_updated",
            email_context={
                "entity_code": doc["task_code"],
                "title": doc["title"],
                "status": new_status.replace("_", " ").title(),
                "actor_name": user["full_name"],
            },
            exclude_user_id=user["id"],
        )

    updated = await db["tasks"].find_one({"_id": oid})
    return (await _enrich_tasks(db, [updated]))[0]  # type: ignore[list-item]


@router.post("/{task_id}/reassign")
async def reassign_task(
    task_id: str,
    payload: ReassignRequest,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TASKS_ASSIGN)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Task not found.")

    now = utc_now()
    await db["task_assignees"].delete_many({"task_id": task_id})
    unique_ids = list(dict.fromkeys(payload.assignee_ids))
    for idx, aid in enumerate(unique_ids):
        await db["task_assignees"].insert_one(
            {
                "task_id": task_id,
                "user_id": aid,
                "assigned_by_id": user["id"],
                "is_primary": idx == 0,
                "assigned_at": now,
                "accepted_at": None,
            }
        )
    if doc["status"] == TaskStatus.DRAFT.value:
        await db["tasks"].update_one({"_id": oid}, {"$set": {"status": TaskStatus.ASSIGNED.value, "updated_at": now}})

    await _add_history(db, task_id, user["id"], "reassigned", doc["status"], doc["status"], payload.note)
    await notify_users(
        db,
        recipient_ids=unique_ids,
        notification_type=NotificationType.TASK_REASSIGNED,
        title=f"Reassigned: {doc['task_code']}",
        message=f"{user['full_name']} reassigned '{doc['title']}' to you.",
        entity_type="task",
        entity_id=task_id,
        action_path=f"/tasks/{task_id}",
        template_key="task_reassigned",
        email_context={
            "entity_code": doc["task_code"],
            "title": doc["title"],
            "actor_name": user["full_name"],
            "note": payload.note or "Please review and begin work.",
        },
        exclude_user_id=user["id"],
    )
    updated = await db["tasks"].find_one({"_id": oid})
    return (await _enrich_tasks(db, [updated]))[0]  # type: ignore[list-item]


@router.post("/{task_id}/approve")
async def approve_task(
    task_id: str,
    payload: ReviewActionRequest,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TASKS_APPROVE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Task not found.")
    now = utc_now()
    await db["tasks"].update_one(
        {"_id": oid},
        {
            "$set": {
                "status": TaskStatus.COMPLETED.value,
                "reviewer_id": user["id"],
                "review_notes": payload.note,
                "completed_at": now,
                "progress_percent": 100,
                "updated_at": now,
            }
        },
    )
    await _add_history(db, task_id, user["id"], "approved", doc["status"], TaskStatus.COMPLETED.value, payload.note)
    assignees = [a["user_id"] for a in await db["task_assignees"].find({"task_id": task_id}).to_list(length=100)]
    await notify_users(
        db,
        recipient_ids=assignees,
        notification_type=NotificationType.TASK_COMPLETED,
        title=f"Approved: {doc['task_code']}",
        message=f"{user['full_name']} approved and completed '{doc['title']}'.",
        entity_type="task",
        entity_id=task_id,
        action_path=f"/tasks/{task_id}",
        template_key="task_completed",
        email_context={"entity_code": doc["task_code"], "title": doc["title"], "actor_name": user["full_name"]},
        exclude_user_id=user["id"],
    )
    updated = await db["tasks"].find_one({"_id": oid})
    return (await _enrich_tasks(db, [updated]))[0]  # type: ignore[list-item]


@router.post("/{task_id}/request-revision")
async def request_revision(
    task_id: str,
    payload: ReviewActionRequest,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TASKS_APPROVE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Task not found.")
    note = (payload.note or "").strip() or "Please review feedback and resubmit."
    now = utc_now()
    await db["tasks"].update_one(
        {"_id": oid},
        {
            "$set": {
                "status": TaskStatus.REVISION_REQUIRED.value,
                "reviewer_id": user["id"],
                "review_notes": note,
                "updated_at": now,
            }
        },
    )
    await _add_history(db, task_id, user["id"], "revision_requested", doc["status"], TaskStatus.REVISION_REQUIRED.value, note)
    assignees = [a["user_id"] for a in await db["task_assignees"].find({"task_id": task_id}).to_list(length=100)]
    await notify_users(
        db,
        recipient_ids=assignees,
        notification_type=NotificationType.TASK_REVISION_REQUESTED,
        title=f"Revision Required: {doc['task_code']}",
        message=f"{user['full_name']} requested revision: {note}",
        entity_type="task",
        entity_id=task_id,
        action_path=f"/tasks/{task_id}",
        template_key="task_revision_requested",
        email_context={
            "entity_code": doc["task_code"],
            "title": doc["title"],
            "actor_name": user["full_name"],
            "note": note,
        },
        exclude_user_id=user["id"],
    )
    updated = await db["tasks"].find_one({"_id": oid})
    return (await _enrich_tasks(db, [updated]))[0]  # type: ignore[list-item]


@router.post("/{task_id}/archive")
async def archive_task(
    task_id: str,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TASKS_ARCHIVE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    oid = to_object_id(task_id)
    if not oid or not await db["tasks"].find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="Task not found.")
    now = utc_now()
    await db["tasks"].update_one({"_id": oid}, {"$set": {"is_archived": True, "archived_at": now, "updated_at": now}})
    await _add_history(db, task_id, user["id"], "archived")
    return {"message": "Task archived."}


@router.delete("/{task_id}")
async def delete_task(
    task_id: str,
    user: dict[str, Any] = Depends(require_permissions(PermissionCode.TASKS_ARCHIVE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    oid = to_object_id(task_id)
    if not oid or not await db["tasks"].find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="Task not found.")
    now = utc_now()
    await db["tasks"].update_one({"_id": oid}, {"$set": {"deleted_at": now, "is_archived": True, "updated_at": now}})
    await _add_history(db, task_id, user["id"], "deleted")
    return {"message": "Task deleted."}


@router.post("/{task_id}/comments", status_code=status.HTTP_201_CREATED)
async def add_comment(
    task_id: str,
    payload: CommentRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc or not await _can_access_task(db, user, doc):
        raise HTTPException(status_code=404, detail="Task not found or access denied.")
    now = utc_now()
    res = await db["task_comments"].insert_one(
        {
            "task_id": task_id,
            "author_id": user["id"],
            "body": payload.body.strip(),
            "is_system": False,
            "is_edited": False,
            "deleted_at": None,
            "created_at": now,
            "updated_at": now,
        }
    )
    await _add_history(db, task_id, user["id"], "commented", note=payload.body.strip()[:120])
    saved = await db["task_comments"].find_one({"_id": res.inserted_id})
    out = serialize_doc(saved) or {}
    out["author_name"] = user["full_name"]
    return out


@router.post("/{task_id}/checklists", status_code=status.HTTP_201_CREATED)
async def add_checklist(
    task_id: str,
    payload: ChecklistCreateRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc or not await _can_access_task(db, user, doc):
        raise HTTPException(status_code=404, detail="Task not found or access denied.")
    count = await db["task_checklists"].count_documents({"task_id": task_id})
    now = utc_now()
    res = await db["task_checklists"].insert_one(
        {
            "task_id": task_id,
            "title": payload.title.strip(),
            "is_completed": False,
            "sort_order": count,
            "completed_by_id": None,
            "completed_at": None,
            "created_at": now,
            "updated_at": now,
        }
    )
    saved = await db["task_checklists"].find_one({"_id": res.inserted_id})
    return serialize_doc(saved)  # type: ignore[return-value]


@router.patch("/{task_id}/checklists/{item_id}")
async def update_checklist(
    task_id: str,
    item_id: str,
    payload: ChecklistUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    coid = to_object_id(item_id)
    if not coid:
        raise HTTPException(status_code=404, detail="Checklist item not found.")
    updates = payload.model_dump(exclude_unset=True)
    now = utc_now()
    if "is_completed" in updates:
        updates["completed_by_id"] = user["id"] if updates["is_completed"] else None
        updates["completed_at"] = now if updates["is_completed"] else None
    updates["updated_at"] = now
    await db["task_checklists"].update_one({"_id": coid, "task_id": task_id}, {"$set": updates})
    saved = await db["task_checklists"].find_one({"_id": coid})
    if not saved:
        raise HTTPException(status_code=404, detail="Checklist item not found.")
    return serialize_doc(saved)  # type: ignore[return-value]


@router.delete("/{task_id}/checklists/{item_id}")
async def delete_checklist(
    task_id: str,
    item_id: str,
    _: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    coid = to_object_id(item_id)
    if not coid:
        raise HTTPException(status_code=404, detail="Checklist item not found.")
    await db["task_checklists"].delete_one({"_id": coid, "task_id": task_id})
    return {"message": "Checklist item removed."}


@router.post("/{task_id}/time-logs", status_code=status.HTTP_201_CREATED)
async def add_time_log(
    task_id: str,
    payload: TimeLogRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc or not await _can_access_task(db, user, doc):
        raise HTTPException(status_code=404, detail="Task not found or access denied.")
    now = utc_now()
    res = await db["task_time_logs"].insert_one(
        {
            "task_id": task_id,
            "user_id": user["id"],
            "minutes_spent": payload.minutes_spent,
            "work_date": payload.work_date,
            "description": payload.description,
            "created_at": now,
            "updated_at": now,
        }
    )
    saved = await db["task_time_logs"].find_one({"_id": res.inserted_id})
    out = serialize_doc(saved) or {}
    out["user_name"] = user["full_name"]
    return out


@router.post("/{task_id}/attachments", status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    task_id: str,
    file: UploadFile = File(...),
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc or not await _can_access_task(db, user, doc):
        raise HTTPException(status_code=404, detail="Task not found or access denied.")
    meta = await save_validated_upload(file, f"tasks/{task_id}")
    res = await db["task_attachments"].insert_one(
        {
            "task_id": task_id,
            "uploaded_by_id": user["id"],
            **meta,
            "created_at": utc_now(),
        }
    )
    saved = await db["task_attachments"].find_one({"_id": res.inserted_id})
    out = serialize_doc(saved) or {}
    out["uploaded_by_name"] = user["full_name"]
    return out


@router.get("/{task_id}/attachments/{attachment_id}/download")
async def download_attachment(
    task_id: str,
    attachment_id: str,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> FileResponse:
    oid = to_object_id(task_id)
    doc = await db["tasks"].find_one({"_id": oid, "deleted_at": None}) if oid else None
    if not doc or not await _can_access_task(db, user, doc):
        raise HTTPException(status_code=404, detail="Task not found or access denied.")
    aoid = to_object_id(attachment_id)
    att = await db["task_attachments"].find_one({"_id": aoid, "task_id": task_id}) if aoid else None
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    full_path = (settings.upload_path / att["storage_path"]).resolve()
    if not str(full_path).startswith(str(settings.upload_path.resolve())) or not Path(full_path).exists():
        raise HTTPException(status_code=404, detail="Attachment file not found on disk.")
    return FileResponse(full_path, filename=att["original_filename"], media_type=att["mime_type"])
