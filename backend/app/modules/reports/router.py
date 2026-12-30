"""Founder Dashboard, Basic Reports, and Audit History module."""

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import get_db, serialize_doc, to_object_id, utc_now
from app.core.deps import get_current_user, require_permissions
from app.core.permissions import PermissionCode
from app.models.enums import TaskStatus, TicketStatus

router = APIRouter(tags=["Dashboard & Reports"])

TERMINAL_TASK_STATUSES = [
    TaskStatus.COMPLETED.value,
    TaskStatus.CLOSED.value,
    TaskStatus.CANCELLED.value,
]
OPEN_TICKET_STATUSES = [
    TicketStatus.OPEN.value,
    TicketStatus.TRIAGED.value,
    TicketStatus.ASSIGNED.value,
    TicketStatus.IN_PROGRESS.value,
    TicketStatus.WAITING.value,
    TicketStatus.ESCALATED.value,
    TicketStatus.REOPENED.value,
]


@router.get("/dashboard/summary")
async def dashboard_summary(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    now = utc_now()
    soon = now + timedelta(days=3)
    base_task_query: dict[str, Any] = {"is_archived": False, "deleted_at": None}

    # Scope KPIs for non-founder/PM roles to their assigned tasks
    if PermissionCode.TASKS_READ_ALL not in user.get("permissions", []):
        assigned_ids = [
            to_object_id(d["task_id"])
            for d in await db["task_assignees"].find({"user_id": user["id"]}).to_list(length=500)
        ]
        assigned_ids = [oid for oid in assigned_ids if oid is not None]
        base_task_query["_id"] = {"$in": assigned_ids}

    total_tasks = await db["tasks"].count_documents(base_task_query)
    in_progress = await db["tasks"].count_documents(
        {**base_task_query, "status": TaskStatus.IN_PROGRESS.value}
    )
    under_review = await db["tasks"].count_documents(
        {**base_task_query, "status": TaskStatus.UNDER_REVIEW.value}
    )
    revision_required = await db["tasks"].count_documents(
        {**base_task_query, "status": TaskStatus.REVISION_REQUIRED.value}
    )
    completed_tasks = await db["tasks"].count_documents(
        {**base_task_query, "status": {"$in": [TaskStatus.COMPLETED.value, TaskStatus.CLOSED.value]}}
    )
    overdue_tasks = await db["tasks"].count_documents(
        {
            **base_task_query,
            "status": {"$nin": TERMINAL_TASK_STATUSES},
            "due_date": {"$lt": now},
        }
    )
    due_soon_tasks = await db["tasks"].count_documents(
        {
            **base_task_query,
            "status": {"$nin": TERMINAL_TASK_STATUSES},
            "due_date": {"$gte": now, "$lte": soon},
        }
    )

    open_tickets = await db["tickets"].count_documents(
        {"is_archived": False, "status": {"$in": OPEN_TICKET_STATUSES}}
    )
    escalated_tickets = await db["tickets"].count_documents(
        {"is_archived": False, "is_escalated": True, "status": {"$in": OPEN_TICKET_STATUSES}}
    )
    active_members = await db["users"].count_documents({"is_active": True})

    # Aggregations for charts
    status_pipeline = [
        {"$match": base_task_query},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
    ]
    tasks_by_status = [
        {"status": row["_id"], "count": row["count"]}
        async for row in db["tasks"].aggregate(status_pipeline)
    ]

    priority_pipeline = [
        {"$match": base_task_query},
        {"$group": {"_id": "$priority", "count": {"$sum": 1}}},
    ]
    tasks_by_priority = [
        {"priority": row["_id"], "count": row["count"]}
        async for row in db["tasks"].aggregate(priority_pipeline)
    ]

    # CTO vs COO operational domain split
    cats = await db["task_categories"].find().to_list(length=50)
    cat_owner = {str(c["_id"]): c.get("owner_role") for c in cats}
    cat_name = {str(c["_id"]): c["name"] for c in cats}
    all_cat_counts = [
        row
        async for row in db["tasks"].aggregate(
            [
                {"$match": base_task_query},
                {"$group": {"_id": "$category_id", "count": {"$sum": 1}}},
            ]
        )
    ]
    cto_tasks = 0
    coo_tasks = 0
    tasks_by_category = []
    for row in all_cat_counts:
        cid = row["_id"]
        cnt = row["count"]
        owner = cat_owner.get(cid)
        if owner == "cto":
            cto_tasks += cnt
        elif owner == "coo":
            coo_tasks += cnt
        if cid:
            tasks_by_category.append({"category": cat_name.get(cid, "Uncategorized"), "count": cnt, "owner": owner})

    recent_audit = (
        await db["audit_logs"].find().sort("created_at", -1).limit(12).to_list(length=12)
    )
    users_map = {
        str(u["_id"]): u["full_name"]
        for u in await db["users"].find({}, {"full_name": 1}).to_list(length=500)
    }
    activity = []
    for a in recent_audit:
        item = serialize_doc(a)
        assert item is not None
        item["actor_name"] = users_map.get(item.get("actor_id") or "", "System")
        activity.append(item)

    upcoming_docs = (
        await db["tasks"]
        .find(
            {
                **base_task_query,
                "status": {"$nin": TERMINAL_TASK_STATUSES},
                "due_date": {"$ne": None},
            }
        )
        .sort("due_date", 1)
        .limit(8)
        .to_list(length=8)
    )

    return {
        "kpis": {
            "total_tasks": total_tasks,
            "in_progress": in_progress,
            "under_review": under_review,
            "revision_required": revision_required,
            "completed_tasks": completed_tasks,
            "overdue_tasks": overdue_tasks,
            "due_soon_tasks": due_soon_tasks,
            "open_tickets": open_tickets,
            "escalated_tickets": escalated_tickets,
            "active_members": active_members,
        },
        "founder_domains": {
            "cto": {"name": "Syed Zaid Ali", "domain": "Technical Operations", "task_count": cto_tasks},
            "coo": {"name": "Pranjal Joshi", "domain": "Business Operations", "task_count": coo_tasks},
        },
        "charts": {
            "tasks_by_status": tasks_by_status,
            "tasks_by_priority": tasks_by_priority,
            "tasks_by_category": sorted(tasks_by_category, key=lambda x: x["count"], reverse=True),
        },
        "upcoming_tasks": [serialize_doc(t) for t in upcoming_docs],
        "recent_activity": activity,
    }


@router.get("/reports/overview")
async def reports_overview(
    _: dict[str, Any] = Depends(require_permissions(PermissionCode.REPORTS_VIEW)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    now = utc_now()
    # Team workload table
    users = await db["users"].find({"is_active": True}, {"full_name": 1, "designation": 1, "department_id": 1}).to_list(length=200)
    workload = []
    for u in users:
        uid = str(u["_id"])
        t_ids = [
            to_object_id(a["task_id"])
            for a in await db["task_assignees"].find({"user_id": uid}).to_list(length=500)
        ]
        t_ids = [oid for oid in t_ids if oid is not None]
        if t_ids:
            open_cnt = await db["tasks"].count_documents(
                {"_id": {"$in": t_ids}, "is_archived": False, "status": {"$nin": TERMINAL_TASK_STATUSES}}
            )
            done_cnt = await db["tasks"].count_documents(
                {"_id": {"$in": t_ids}, "status": {"$in": [TaskStatus.COMPLETED.value, TaskStatus.CLOSED.value]}}
            )
            overdue_cnt = await db["tasks"].count_documents(
                {
                    "_id": {"$in": t_ids},
                    "is_archived": False,
                    "status": {"$nin": TERMINAL_TASK_STATUSES},
                    "due_date": {"$lt": now},
                }
            )
        else:
            open_cnt = done_cnt = overdue_cnt = 0
        workload.append(
            {
                "user_id": uid,
                "full_name": u["full_name"],
                "designation": u.get("designation"),
                "open_tasks": open_cnt,
                "completed_tasks": done_cnt,
                "overdue_tasks": overdue_cnt,
            }
        )

    # Ticket breakdown by category & status
    cats = {str(c["_id"]): c["name"] for c in await db["ticket_categories"].find().to_list(length=50)}
    tickets_by_cat = [
        {"category": cats.get(row["_id"], "Other"), "count": row["count"]}
        async for row in db["tickets"].aggregate(
            [{"$match": {"is_archived": False}}, {"$group": {"_id": "$category_id", "count": {"$sum": 1}}}]
        )
    ]
    tickets_by_status = [
        {"status": row["_id"], "count": row["count"]}
        async for row in db["tickets"].aggregate(
            [{"$match": {"is_archived": False}}, {"$group": {"_id": "$status", "count": {"$sum": 1}}}]
        )
    ]

    return {
        "workload": workload,
        "tickets_by_category": tickets_by_cat,
        "tickets_by_status": tickets_by_status,
    }


@router.get("/audit-logs")
async def list_audit_logs(
    entity_type: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _: dict[str, Any] = Depends(require_permissions(PermissionCode.AUDIT_VIEW)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    query: dict[str, Any] = {}
    if entity_type:
        query["entity_type"] = entity_type
    if action:
        query["action"] = {"$regex": action, "$options": "i"}
    docs = await db["audit_logs"].find(query).sort("created_at", -1).limit(limit).to_list(length=limit)
    users_map = {
        str(u["_id"]): u["full_name"]
        for u in await db["users"].find({}, {"full_name": 1}).to_list(length=500)
    }
    items = []
    for d in docs:
        item = serialize_doc(d)
        assert item is not None
        item["actor_name"] = users_map.get(item.get("actor_id") or "", "System")
        items.append(item)
    return items
