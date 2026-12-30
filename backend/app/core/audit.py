"""Audit log writer for MongoDB `audit_logs` collection."""

from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import utc_now


async def log_audit(
    db: AsyncIOMotorDatabase,
    *,
    actor_id: str | None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    summary: str | None = None,
    metadata: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    try:
        await db["audit_logs"].insert_one(
            {
                "actor_id": actor_id,
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "summary": summary,
                "metadata_json": metadata or {},
                "ip_address": ip_address,
                "user_agent": user_agent,
                "created_at": utc_now(),
            }
        )
    except Exception:
        # Audit logging must never crash core domain workflows unexpectedly
        pass
