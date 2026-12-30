"""FastAPI auth, RBAC, and request-context dependencies (MongoDB)."""

from collections.abc import Callable
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import get_db, serialize_doc, to_object_id
from app.core.permissions import FOUNDER_ROLES, ROLE_PERMISSION_MAP
from app.core.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


async def load_user_roles_and_permissions(
    db: AsyncIOMotorDatabase, user_id: str
) -> tuple[list[str], list[str]]:
    user_role_docs = await db["user_roles"].find({"user_id": user_id}).to_list(length=50)
    role_ids = [to_object_id(d["role_id"]) for d in user_role_docs if d.get("role_id")]
    if not role_ids:
        return [], []
    role_docs = await db["roles"].find({"_id": {"$in": role_ids}}).to_list(length=50)
    role_codes = [d["code"] for d in role_docs]

    rp_docs = await db["role_permissions"].find(
        {"role_id": {"$in": [str(r["_id"]) for r in role_docs]}}
    ).to_list(length=500)
    perm_ids = [to_object_id(d["permission_id"]) for d in rp_docs if d.get("permission_id")]
    if perm_ids:
        perm_docs = await db["permissions"].find({"_id": {"$in": perm_ids}}).to_list(length=500)
        perms = sorted({d["code"] for d in perm_docs})
    else:
        perm_set: set[str] = set()
        for rc in role_codes:
            perm_set.update(ROLE_PERMISSION_MAP.get(rc, []))
        perms = sorted(perm_set)
    return role_codes, perms


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> dict[str, Any]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token expired.",
        )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    user_id = payload.get("sub")
    oid = to_object_id(user_id)
    if not oid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
        )

    user_doc = await db["users"].find_one({"_id": oid})
    if not user_doc or not user_doc.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or does not exist.",
        )

    roles, permissions = await load_user_roles_and_permissions(db, str(oid))
    user = serialize_doc(user_doc, exclude={"password_hash"})
    assert user is not None
    user["roles"] = roles
    user["permissions"] = permissions
    user["is_founder"] = any(r in FOUNDER_ROLES for r in roles)
    return user


def require_permissions(*required: str) -> Callable:
    async def _checker(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        user_perms = set(user.get("permissions", []))
        if not all(p in user_perms for p in required):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return user

    return _checker


def require_any_permission(*options: str) -> Callable:
    async def _checker(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        user_perms = set(user.get("permissions", []))
        if not any(p in user_perms for p in options):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return user

    return _checker


def get_client_meta(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    return ip, ua[:255] if ua else None
