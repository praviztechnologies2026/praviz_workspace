"""Team Management module: users, roles, departments, activation, and workload visibility."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.core.validators import WorkspaceEmail

from app.core.audit import log_audit
from app.core.database import get_db, serialize_doc, to_object_id, utc_now
from app.core.deps import get_client_meta, get_current_user, require_permissions
from app.core.permissions import FOUNDER_ROLES, PermissionCode
from app.core.security import hash_password
from app.models.enums import EmploymentType, TaskStatus

router = APIRouter(tags=["Team Management"])


class CreateUserRequest(BaseModel):
    email: WorkspaceEmail
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=10, max_length=256)
    employee_code: str | None = Field(default=None, max_length=40)
    phone: str | None = Field(default=None, max_length=32)
    designation: str | None = Field(default=None, max_length=120)
    operational_focus: str | None = Field(default=None, max_length=120)
    employment_type: EmploymentType = EmploymentType.EMPLOYEE
    department_id: str | None = None
    role_codes: list[str] = Field(min_length=1)


class UpdateUserRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    employee_code: str | None = Field(default=None, max_length=40)
    phone: str | None = Field(default=None, max_length=32)
    designation: str | None = Field(default=None, max_length=120)
    operational_focus: str | None = Field(default=None, max_length=120)
    employment_type: EmploymentType | None = None
    department_id: str | None = None
    role_codes: list[str] | None = None


class CreateDepartmentRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=32)
    operational_owner_role: str | None = None
    description: str | None = None
    head_user_id: str | None = None


@router.get("/roles")
async def list_roles(
    _: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    docs = await db["roles"].find().sort("name", 1).to_list(length=50)
    return [serialize_doc(d) for d in docs]  # type: ignore[misc]


@router.get("/departments")
async def list_departments(
    _: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    docs = await db["departments"].find({"is_active": True}).sort("name", 1).to_list(length=100)
    result = []
    for d in docs:
        item = serialize_doc(d)
        assert item is not None
        item["member_count"] = await db["users"].count_documents(
            {"department_id": item["id"], "is_active": True}
        )
        result.append(item)
    return result


@router.post("/departments", status_code=status.HTTP_201_CREATED)
async def create_department(
    payload: CreateDepartmentRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(require_permissions(PermissionCode.DEPARTMENTS_MANAGE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    code = payload.code.strip().upper()
    if await db["departments"].find_one({"$or": [{"code": code}, {"name": payload.name.strip()}]}):
        raise HTTPException(status_code=409, detail="Department code or name already exists.")
    now = utc_now()
    res = await db["departments"].insert_one(
        {
            "name": payload.name.strip(),
            "code": code,
            "operational_owner_role": payload.operational_owner_role,
            "description": payload.description,
            "head_user_id": payload.head_user_id,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
    )
    ip, ua = get_client_meta(request)
    await log_audit(
        db,
        actor_id=current_user["id"],
        action="department.created",
        entity_type="department",
        entity_id=str(res.inserted_id),
        summary=f"Created department {payload.name}",
        ip_address=ip,
        user_agent=ua,
    )
    doc = await db["departments"].find_one({"_id": res.inserted_id})
    return serialize_doc(doc)  # type: ignore[return-value]


@router.get("/users")
async def list_users(
    search: str | None = Query(default=None),
    department_id: str | None = Query(default=None),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    include_workload: bool = Query(default=True),
    current_user: dict[str, Any] = Depends(require_permissions(PermissionCode.USERS_READ)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    query: dict[str, Any] = {}
    if search:
        query["$or"] = [
            {"full_name": {"$regex": search, "$options": "i"}},
            {"email": {"$regex": search, "$options": "i"}},
            {"designation": {"$regex": search, "$options": "i"}},
        ]
    if department_id:
        query["department_id"] = department_id
    if is_active is not None:
        query["is_active"] = is_active

    users = await db["users"].find(query).sort("full_name", 1).to_list(length=500)
    depts = {str(d["_id"]): d["name"] for d in await db["departments"].find().to_list(length=200)}
    roles_by_id = {str(r["_id"]): r["code"] for r in await db["roles"].find().to_list(length=50)}
    all_user_roles = await db["user_roles"].find().to_list(length=2000)
    user_role_map: dict[str, list[str]] = {}
    for ur in all_user_roles:
        rc = roles_by_id.get(ur["role_id"])
        if rc:
            user_role_map.setdefault(ur["user_id"], []).append(rc)

    terminal = [
        TaskStatus.COMPLETED.value,
        TaskStatus.CLOSED.value,
        TaskStatus.CANCELLED.value,
    ]
    now = utc_now()
    result = []
    for u in users:
        item = serialize_doc(u, exclude={"password_hash"})
        assert item is not None
        item_roles = user_role_map.get(item["id"], [])
        if role and role not in item_roles:
            continue
        item["roles"] = item_roles
        item["is_founder"] = any(r in FOUNDER_ROLES for r in item_roles)
        item["department_name"] = depts.get(item.get("department_id") or "")

        if include_workload:
            assignments = await db["task_assignees"].find({"user_id": item["id"]}).to_list(length=500)
            task_oids = [to_object_id(a["task_id"]) for a in assignments if a.get("task_id")]
            task_oids = [oid for oid in task_oids if oid is not None]
            if task_oids:
                open_count = await db["tasks"].count_documents(
                    {
                        "_id": {"$in": task_oids},
                        "is_archived": False,
                        "deleted_at": None,
                        "status": {"$nin": terminal},
                    }
                )
                overdue_count = await db["tasks"].count_documents(
                    {
                        "_id": {"$in": task_oids},
                        "is_archived": False,
                        "deleted_at": None,
                        "status": {"$nin": terminal},
                        "due_date": {"$lt": now},
                    }
                )
                completed_count = await db["tasks"].count_documents(
                    {
                        "_id": {"$in": task_oids},
                        "status": {"$in": [TaskStatus.COMPLETED.value, TaskStatus.CLOSED.value]},
                    }
                )
            else:
                open_count = overdue_count = completed_count = 0
            item["workload"] = {
                "open_tasks": open_count,
                "overdue_tasks": overdue_count,
                "completed_tasks": completed_count,
            }
        result.append(item)
    return result


@router.get("/users/directory")
async def users_directory(
    _: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    """Lightweight active users list for task/ticket assignee dropdowns."""
    docs = await db["users"].find(
        {"is_active": True}, {"full_name": 1, "email": 1, "designation": 1, "department_id": 1}
    ).sort("full_name", 1).to_list(length=500)
    return [serialize_doc(d) for d in docs]  # type: ignore[misc]


@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: CreateUserRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(require_permissions(PermissionCode.USERS_MANAGE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    email = payload.email.strip().lower()
    if await db["users"].find_one({"email": email}):
        raise HTTPException(status_code=409, detail="A user with this email already exists.")

    role_docs = await db["roles"].find({"code": {"$in": payload.role_codes}}).to_list(length=20)
    if len(role_docs) != len(set(payload.role_codes)):
        raise HTTPException(status_code=400, detail="One or more role codes are invalid.")

    now = utc_now()
    res = await db["users"].insert_one(
        {
            "employee_code": payload.employee_code,
            "email": email,
            "full_name": payload.full_name.strip(),
            "password_hash": hash_password(payload.password),
            "phone": payload.phone,
            "designation": payload.designation,
            "operational_focus": payload.operational_focus,
            "employment_type": payload.employment_type.value,
            "department_id": payload.department_id,
            "avatar_url": None,
            "bio": None,
            "is_active": True,
            "is_email_verified": False,
            "must_change_password": True,
            "last_login_at": None,
            "deactivated_at": None,
            "created_at": now,
            "updated_at": now,
        }
    )
    uid = str(res.inserted_id)
    for r in role_docs:
        await db["user_roles"].insert_one(
            {
                "user_id": uid,
                "role_id": str(r["_id"]),
                "assigned_by_id": current_user["id"],
                "assigned_at": now,
            }
        )
    await db["notification_preferences"].insert_one(
        {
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
    )
    ip, ua = get_client_meta(request)
    await log_audit(
        db,
        actor_id=current_user["id"],
        action="user.created",
        entity_type="user",
        entity_id=uid,
        summary=f"Created user {email} with roles {payload.role_codes}",
        ip_address=ip,
        user_agent=ua,
    )
    doc = await db["users"].find_one({"_id": res.inserted_id})
    item = serialize_doc(doc, exclude={"password_hash"})
    assert item is not None
    item["roles"] = [r["code"] for r in role_docs]
    return item


@router.patch("/users/{user_id}")
async def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    request: Request,
    current_user: dict[str, Any] = Depends(require_permissions(PermissionCode.USERS_MANAGE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    oid = to_object_id(user_id)
    if not oid or not await db["users"].find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="User not found.")

    data = payload.model_dump(exclude_unset=True)
    role_codes = data.pop("role_codes", None)
    if "employment_type" in data and data["employment_type"] is not None:
        data["employment_type"] = data["employment_type"].value

    now = utc_now()
    if data:
        data["updated_at"] = now
        await db["users"].update_one({"_id": oid}, {"$set": data})

    if role_codes is not None:
        role_docs = await db["roles"].find({"code": {"$in": role_codes}}).to_list(length=20)
        if len(role_docs) != len(set(role_codes)):
            raise HTTPException(status_code=400, detail="One or more role codes are invalid.")
        await db["user_roles"].delete_many({"user_id": user_id})
        for r in role_docs:
            await db["user_roles"].insert_one(
                {
                    "user_id": user_id,
                    "role_id": str(r["_id"]),
                    "assigned_by_id": current_user["id"],
                    "assigned_at": now,
                }
            )

    ip, ua = get_client_meta(request)
    await log_audit(
        db,
        actor_id=current_user["id"],
        action="user.updated",
        entity_type="user",
        entity_id=user_id,
        summary=f"Updated user {user_id}",
        ip_address=ip,
        user_agent=ua,
    )
    doc = await db["users"].find_one({"_id": oid})
    return serialize_doc(doc, exclude={"password_hash"})  # type: ignore[return-value]


@router.post("/users/{user_id}/deactivate")
async def deactivate_user(
    user_id: str,
    request: Request,
    current_user: dict[str, Any] = Depends(require_permissions(PermissionCode.USERS_MANAGE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    if user_id == current_user["id"]:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")
    oid = to_object_id(user_id)
    if not oid or not await db["users"].find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="User not found.")

    now = utc_now()
    await db["users"].update_one(
        {"_id": oid},
        {"$set": {"is_active": False, "deactivated_at": now, "updated_at": now}},
    )
    await db["refresh_tokens"].update_many(
        {"user_id": user_id},
        {"$set": {"is_revoked": True, "revoked_at": now}},
    )
    ip, ua = get_client_meta(request)
    await log_audit(
        db,
        actor_id=current_user["id"],
        action="user.deactivated",
        entity_type="user",
        entity_id=user_id,
        summary="Deactivated user account",
        ip_address=ip,
        user_agent=ua,
    )
    return {"message": "User deactivated successfully."}


@router.post("/users/{user_id}/activate")
async def activate_user(
    user_id: str,
    request: Request,
    current_user: dict[str, Any] = Depends(require_permissions(PermissionCode.USERS_MANAGE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    oid = to_object_id(user_id)
    if not oid or not await db["users"].find_one({"_id": oid}):
        raise HTTPException(status_code=404, detail="User not found.")

    now = utc_now()
    await db["users"].update_one(
        {"_id": oid},
        {"$set": {"is_active": True, "deactivated_at": None, "updated_at": now}},
    )
    ip, ua = get_client_meta(request)
    await log_audit(
        db,
        actor_id=current_user["id"],
        action="user.activated",
        entity_type="user",
        entity_id=user_id,
        summary="Activated user account",
        ip_address=ip,
        user_agent=ua,
    )
    return {"message": "User activated successfully."}
