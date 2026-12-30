"""Atomic MongoDB yearly sequence generator for PRV-TASK-YYYY-0001 and PRV-ISS-YYYY-0001."""

from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.core.database import utc_now


async def next_entity_code(
    db: AsyncIOMotorDatabase,
    entity_type: str,
    prefix: str,
    year: int | None = None,
) -> str:
    seq_year = year or datetime.now(timezone.utc).year
    now = utc_now()
    doc = await db["id_sequences"].find_one_and_update(
        {"entity_type": entity_type, "year": seq_year},
        {
            "$inc": {"last_value": 1},
            "$set": {"updated_at": now},
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    seq_value = int(doc["last_value"])
    return f"{prefix}-{seq_year}-{seq_value:04d}"


async def next_task_code(db: AsyncIOMotorDatabase, year: int | None = None) -> str:
    return await next_entity_code(db, entity_type="task", prefix="PRV-TASK", year=year)


async def next_ticket_code(db: AsyncIOMotorDatabase, year: int | None = None) -> str:
    return await next_entity_code(db, entity_type="ticket", prefix="PRV-ISS", year=year)
