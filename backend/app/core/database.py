"""MongoDB connection manager (async Motor for FastAPI, sync PyMongo for Celery/seed)."""

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import MongoClient
from pymongo.database import Database

from app.core.config import settings

_async_client: AsyncIOMotorClient | None = None
_sync_client: MongoClient | None = None


def utc_now() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def get_async_client() -> AsyncIOMotorClient:
    global _async_client
    if _async_client is None:
        _async_client = AsyncIOMotorClient(
            settings.MONGODB_URI,
            tz_aware=True,
            serverSelectionTimeoutMS=5000,
        )
    return _async_client


def get_db() -> AsyncIOMotorDatabase:
    """Return the async Motor database handle for FastAPI requests."""
    return get_async_client()[settings.MONGODB_DB_NAME]


async def close_async_client() -> None:
    global _async_client
    if _async_client is not None:
        _async_client.close()
        _async_client = None


def get_sync_client() -> MongoClient:
    global _sync_client
    if _sync_client is None:
        _sync_client = MongoClient(
            settings.MONGODB_URI,
            tz_aware=True,
            serverSelectionTimeoutMS=5000,
        )
    return _sync_client


def get_sync_db() -> Database:
    """Return a sync PyMongo database handle for Celery workers and CLI scripts."""
    return get_sync_client()[settings.MONGODB_DB_NAME]


async def check_db_health() -> bool:
    try:
        db = get_db()
        res = await db.command("ping")
        return bool(res.get("ok"))
    except Exception:
        return False


def to_object_id(value: str | ObjectId | None) -> ObjectId | None:
    if value is None:
        return None
    if isinstance(value, ObjectId):
        return value
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None


def serialize_value(val: Any) -> Any:
    if isinstance(val, ObjectId):
        return str(val)
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, list):
        return [serialize_value(v) for v in val]
    if isinstance(val, dict):
        return {k: serialize_value(v) for k, v in val.items()}
    return val


def serialize_doc(doc: dict[str, Any] | None, *, exclude: set[str] | None = None) -> dict[str, Any] | None:
    """Convert a MongoDB document into a JSON-safe dict with string `id`."""
    if doc is None:
        return None
    excluded = exclude or set()
    out: dict[str, Any] = {}
    for k, v in doc.items():
        if k in excluded:
            continue
        if k == "_id":
            out["id"] = str(v)
        else:
            out[k] = serialize_value(v)
    return out


def new_id() -> str:
    return str(ObjectId())
