"""Authentication module: login, refresh token rotation, logout, profile, password change."""

import secrets
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.core.validators import WorkspaceEmail

from app.core.audit import log_audit
from app.core.config import settings
from app.core.database import get_db, serialize_doc, to_object_id, utc_now
from app.core.deps import get_client_meta, get_current_user, load_user_roles_and_permissions
from app.core.permissions import FOUNDER_ROLES
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

REFRESH_COOKIE_NAME = "praviz_refresh_token"


class LoginRequest(BaseModel):
    email: WorkspaceEmail
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=10, max_length=256)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    bio: str | None = Field(default=None, max_length=1000)


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path=f"{settings.API_V1_PREFIX}/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path=f"{settings.API_V1_PREFIX}/auth")


async def _enrich_user(db: AsyncIOMotorDatabase, user_doc: dict[str, Any]) -> dict[str, Any]:
    uid = str(user_doc["_id"])
    roles, permissions = await load_user_roles_and_permissions(db, uid)
    user = serialize_doc(user_doc, exclude={"password_hash"})
    assert user is not None
    user["roles"] = roles
    user["permissions"] = permissions
    user["is_founder"] = any(r in FOUNDER_ROLES for r in roles)
    if user.get("department_id"):
        doid = to_object_id(user["department_id"])
        if doid:
            dept = await db["departments"].find_one({"_id": doid})
            user["department_name"] = dept["name"] if dept else None
    else:
        user["department_name"] = None
    return user


@router.post("/login")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    email = payload.email.strip().lower()
    user_doc = await db["users"].find_one({"email": email})
    ip, ua = get_client_meta(request)

    if not user_doc or not verify_password(payload.password, user_doc.get("password_hash", "")):
        await log_audit(
            db,
            actor_id=str(user_doc["_id"]) if user_doc else None,
            action="auth.login_failed",
            entity_type="user",
            entity_id=str(user_doc["_id"]) if user_doc else None,
            summary=f"Failed login attempt for {email}",
            ip_address=ip,
            user_agent=ua,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user_doc.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )

    now = utc_now()
    updates: dict[str, Any] = {"last_login_at": now, "updated_at": now}
    if password_needs_rehash(user_doc["password_hash"]):
        updates["password_hash"] = hash_password(payload.password)
    await db["users"].update_one({"_id": user_doc["_id"]}, {"$set": updates})

    user_id = str(user_doc["_id"])
    roles, permissions = await load_user_roles_and_permissions(db, user_id)
    access_token, expires_at = create_access_token(user_id, roles, permissions)

    raw_refresh, refresh_hash, refresh_expires = generate_refresh_token()
    await db["refresh_tokens"].insert_one(
        {
            "user_id": user_id,
            "token_hash": refresh_hash,
            "family_id": secrets.token_hex(16),
            "user_agent": ua,
            "ip_address": ip,
            "expires_at": refresh_expires.replace(tzinfo=timezone.utc),
            "is_revoked": False,
            "revoked_at": None,
            "replaced_by_id": None,
            "created_at": now,
        }
    )
    _set_refresh_cookie(response, raw_refresh)

    await log_audit(
        db,
        actor_id=user_id,
        action="auth.login",
        entity_type="user",
        entity_id=user_id,
        summary=f"User {email} logged in.",
        ip_address=ip,
        user_agent=ua,
    )

    user_doc["last_login_at"] = now
    user_doc["updated_at"] = now
    user = await _enrich_user(db, user_doc)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat(),
        "user": user,
    }


@router.post("/refresh")
async def refresh_token(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = None,
    cookie_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    raw_token = cookie_token or (payload.refresh_token if payload else None)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing.",
        )

    token_hash = hash_token(raw_token)
    stored = await db["refresh_tokens"].find_one({"token_hash": token_hash})
    now = utc_now()

    if not stored:
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
        )

    # Reuse detection: revoke entire token family if already revoked
    if stored.get("is_revoked", False):
        await db["refresh_tokens"].update_many(
            {"family_id": stored["family_id"]},
            {"$set": {"is_revoked": True, "revoked_at": now}},
        )
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Please log in again.",
        )

    expires_at_dt: datetime = stored["expires_at"]
    if expires_at_dt.tzinfo is None:
        expires_at_dt = expires_at_dt.replace(tzinfo=timezone.utc)
    if expires_at_dt <= now:
        await db["refresh_tokens"].update_one(
            {"_id": stored["_id"]}, {"$set": {"is_revoked": True, "revoked_at": now}}
        )
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token expired.",
        )

    user_oid = to_object_id(stored["user_id"])
    user_doc = await db["users"].find_one({"_id": user_oid}) if user_oid else None
    if not user_doc or not user_doc.get("is_active", False):
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive.",
        )

    ip, ua = get_client_meta(request)
    new_raw, new_hash, new_exp = generate_refresh_token()
    inserted = await db["refresh_tokens"].insert_one(
        {
            "user_id": stored["user_id"],
            "token_hash": new_hash,
            "family_id": stored["family_id"],
            "user_agent": ua,
            "ip_address": ip,
            "expires_at": new_exp.replace(tzinfo=timezone.utc),
            "is_revoked": False,
            "revoked_at": None,
            "replaced_by_id": None,
            "created_at": now,
        }
    )
    await db["refresh_tokens"].update_one(
        {"_id": stored["_id"]},
        {
            "$set": {
                "is_revoked": True,
                "revoked_at": now,
                "replaced_by_id": str(inserted.inserted_id),
            }
        },
    )

    roles, permissions = await load_user_roles_and_permissions(db, stored["user_id"])
    access_token, access_exp = create_access_token(stored["user_id"], roles, permissions)
    _set_refresh_cookie(response, new_raw)

    user = await _enrich_user(db, user_doc)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_at": access_exp.isoformat(),
        "user": user,
    }


@router.post("/logout")
async def logout(
    response: Response,
    cookie_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    if cookie_token:
        token_hash = hash_token(cookie_token)
        stored = await db["refresh_tokens"].find_one({"token_hash": token_hash})
        if stored:
            await db["refresh_tokens"].update_many(
                {"family_id": stored["family_id"]},
                {"$set": {"is_revoked": True, "revoked_at": utc_now()}},
            )
    _clear_refresh_cookie(response)
    return {"message": "Logged out successfully."}


@router.get("/me")
async def me(
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    if user.get("department_id"):
        doid = to_object_id(user["department_id"])
        if doid:
            dept = await db["departments"].find_one({"_id": doid})
            user["department_name"] = dept["name"] if dept else None
    return user


@router.patch("/me")
async def update_me(
    payload: ProfileUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    if not updates:
        return user
    updates["updated_at"] = utc_now()
    uoid = to_object_id(user["id"])
    await db["users"].update_one({"_id": uoid}, {"$set": updates})
    updated = await db["users"].find_one({"_id": uoid})
    return await _enrich_user(db, updated)  # type: ignore[arg-type]


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: dict[str, Any] = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, str]:
    uoid = to_object_id(user["id"])
    doc = await db["users"].find_one({"_id": uoid})
    if not doc or not verify_password(payload.current_password, doc.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    now = utc_now()
    await db["users"].update_one(
        {"_id": uoid},
        {
            "$set": {
                "password_hash": hash_password(payload.new_password),
                "must_change_password": False,
                "updated_at": now,
            }
        },
    )
    # Revoke all existing sessions on password change
    await db["refresh_tokens"].update_many(
        {"user_id": user["id"]},
        {"$set": {"is_revoked": True, "revoked_at": now}},
    )
    _clear_refresh_cookie(response)
    ip, ua = get_client_meta(request)
    await log_audit(
        db,
        actor_id=user["id"],
        action="auth.password_changed",
        entity_type="user",
        entity_id=user["id"],
        summary="User changed their password.",
        ip_address=ip,
        user_agent=ua,
    )
    return {"message": "Password changed successfully. Please sign in again."}
