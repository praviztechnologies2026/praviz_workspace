"""Projects, task categories, ticket categories, and tags module."""

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.core.database import get_db, serialize_doc, utc_now
from app.core.deps import get_current_user, require_permissions
from app.core.permissions import PermissionCode
from app.models.enums import ProjectStatus

router = APIRouter(tags=["Projects & Metadata"])


class CreateProjectRequest(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    department_id: str | None = None
    owner_id: str | None = None
    start_date: str | None = None
    target_end_date: str | None = None
    status: ProjectStatus = ProjectStatus.ACTIVE


class CreateTagRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    color: str = Field(default="#64748B", max_length=16)


@router.get("/projects")
async def list_projects(
    _: dict[str, Any] = Depends(require_permissions(PermissionCode.PROJECTS_READ)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    docs = await db["projects"].find({"is_archived": False}).sort("is_default", -1).to_list(length=100)
    return [serialize_doc(d) for d in docs]  # type: ignore[misc]


@router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: CreateProjectRequest,
    _: dict[str, Any] = Depends(require_permissions(PermissionCode.PROJECTS_MANAGE)),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    code = payload.code.strip().upper()
    if await db["projects"].find_one({"$or": [{"code": code}, {"name": payload.name.strip()}]}):
        raise HTTPException(status_code=409, detail="Project code or name already exists.")
    now = utc_now()
    res = await db["projects"].insert_one(
        {
            "code": code,
            "name": payload.name.strip(),
            "description": payload.description,
            "status": payload.status.value,
            "department_id": payload.department_id,
            "owner_id": payload.owner_id,
            "start_date": payload.start_date,
            "target_end_date": payload.target_end_date,
            "is_default": False,
            "is_archived": False,
            "created_at": now,
            "updated_at": now,
        }
    )
    doc = await db["projects"].find_one({"_id": res.inserted_id})
    return serialize_doc(doc)  # type: ignore[return-value]


@router.get("/task-categories")
async def list_task_categories(
    _: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    docs = await db["task_categories"].find({"is_active": True}).sort("sort_order", 1).to_list(length=100)
    return [serialize_doc(d) for d in docs]  # type: ignore[misc]


@router.get("/ticket-categories")
async def list_ticket_categories(
    _: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    docs = await db["ticket_categories"].find({"is_active": True}).sort("name", 1).to_list(length=100)
    return [serialize_doc(d) for d in docs]  # type: ignore[misc]


@router.get("/tags")
async def list_tags(
    _: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[dict[str, Any]]:
    docs = await db["tags"].find().sort("name", 1).to_list(length=200)
    return [serialize_doc(d) for d in docs]  # type: ignore[misc]


@router.post("/tags", status_code=status.HTTP_201_CREATED)
async def create_tag(
    payload: CreateTagRequest,
    _: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    clean = re.sub(r"\s+", " ", payload.name.strip())
    existing = await db["tags"].find_one({"name": clean})
    if existing:
        return serialize_doc(existing)  # type: ignore[return-value]
    now = utc_now()
    res = await db["tags"].insert_one(
        {"name": clean, "color": payload.color, "created_at": now, "updated_at": now}
    )
    doc = await db["tags"].find_one({"_id": res.inserted_id})
    return serialize_doc(doc)  # type: ignore[return-value]
