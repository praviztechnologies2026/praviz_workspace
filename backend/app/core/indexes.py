"""Idempotent MongoDB index creation for all 31 PRAVIZ WORKSPACE collections."""

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.database import Database
from motor.motor_asyncio import AsyncIOMotorDatabase


COLLECTION_INDEXES: dict[str, list[IndexModel]] = {
    "id_sequences": [
        IndexModel([("entity_type", ASCENDING), ("year", ASCENDING)], unique=True),
    ],
    "departments": [
        IndexModel([("code", ASCENDING)], unique=True),
        IndexModel([("name", ASCENDING)], unique=True),
    ],
    "roles": [
        IndexModel([("code", ASCENDING)], unique=True),
        IndexModel([("name", ASCENDING)], unique=True),
    ],
    "permissions": [
        IndexModel([("code", ASCENDING)], unique=True),
        IndexModel([("module", ASCENDING)]),
    ],
    "role_permissions": [
        IndexModel([("role_id", ASCENDING), ("permission_id", ASCENDING)], unique=True),
    ],
    "users": [
        IndexModel([("email", ASCENDING)], unique=True),
        IndexModel([("employee_code", ASCENDING)], unique=True, sparse=True),
        IndexModel([("is_active", ASCENDING), ("department_id", ASCENDING)]),
        IndexModel([("full_name", ASCENDING)]),
    ],
    "user_roles": [
        IndexModel([("user_id", ASCENDING), ("role_id", ASCENDING)], unique=True),
        IndexModel([("role_id", ASCENDING)]),
    ],
    "refresh_tokens": [
        IndexModel([("token_hash", ASCENDING)], unique=True),
        IndexModel([("family_id", ASCENDING), ("is_revoked", ASCENDING)]),
        IndexModel([("user_id", ASCENDING)]),
        IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0),
    ],
    "projects": [
        IndexModel([("code", ASCENDING)], unique=True),
        IndexModel([("name", ASCENDING)], unique=True),
        IndexModel([("status", ASCENDING)]),
    ],
    "task_categories": [
        IndexModel([("slug", ASCENDING)], unique=True),
        IndexModel([("name", ASCENDING)], unique=True),
        IndexModel([("sort_order", ASCENDING)]),
    ],
    "tags": [
        IndexModel([("name", ASCENDING)], unique=True),
    ],
    "tasks": [
        IndexModel([("task_code", ASCENDING)], unique=True),
        IndexModel([("status", ASCENDING), ("priority", ASCENDING)]),
        IndexModel([("project_id", ASCENDING), ("status", ASCENDING)]),
        IndexModel([("due_date", ASCENDING), ("is_archived", ASCENDING)]),
        IndexModel([("parent_task_id", ASCENDING)]),
        IndexModel([("created_by_id", ASCENDING)]),
        IndexModel([("category_id", ASCENDING)]),
        IndexModel([("created_at", DESCENDING)]),
    ],
    "task_assignees": [
        IndexModel([("task_id", ASCENDING), ("user_id", ASCENDING)], unique=True),
        IndexModel([("user_id", ASCENDING)]),
    ],
    "task_comments": [
        IndexModel([("task_id", ASCENDING), ("created_at", ASCENDING)]),
    ],
    "task_attachments": [
        IndexModel([("task_id", ASCENDING)]),
        IndexModel([("stored_filename", ASCENDING)], unique=True),
    ],
    "task_checklists": [
        IndexModel([("task_id", ASCENDING), ("sort_order", ASCENDING)]),
    ],
    "task_status_history": [
        IndexModel([("task_id", ASCENDING), ("created_at", DESCENDING)]),
    ],
    "task_time_logs": [
        IndexModel([("task_id", ASCENDING), ("work_date", DESCENDING)]),
        IndexModel([("user_id", ASCENDING), ("work_date", DESCENDING)]),
    ],
    "task_tags": [
        IndexModel([("task_id", ASCENDING), ("tag_id", ASCENDING)], unique=True),
        IndexModel([("tag_id", ASCENDING)]),
    ],
    "ticket_categories": [
        IndexModel([("slug", ASCENDING)], unique=True),
        IndexModel([("name", ASCENDING)], unique=True),
    ],
    "tickets": [
        IndexModel([("ticket_code", ASCENDING)], unique=True),
        IndexModel([("status", ASCENDING), ("priority", ASCENDING)]),
        IndexModel([("category_id", ASCENDING), ("status", ASCENDING)]),
        IndexModel([("reporter_id", ASCENDING)]),
        IndexModel([("is_escalated", ASCENDING)]),
        IndexModel([("created_at", DESCENDING)]),
    ],
    "ticket_assignees": [
        IndexModel([("ticket_id", ASCENDING), ("user_id", ASCENDING)], unique=True),
        IndexModel([("user_id", ASCENDING)]),
    ],
    "ticket_comments": [
        IndexModel([("ticket_id", ASCENDING), ("created_at", ASCENDING)]),
    ],
    "ticket_attachments": [
        IndexModel([("ticket_id", ASCENDING)]),
        IndexModel([("stored_filename", ASCENDING)], unique=True),
    ],
    "ticket_history": [
        IndexModel([("ticket_id", ASCENDING), ("created_at", DESCENDING)]),
    ],
    "ticket_task_links": [
        IndexModel([("ticket_id", ASCENDING), ("task_id", ASCENDING)], unique=True),
        IndexModel([("task_id", ASCENDING)]),
    ],
    "notifications": [
        IndexModel([("user_id", ASCENDING), ("is_read", ASCENDING), ("created_at", DESCENDING)]),
    ],
    "email_templates": [
        IndexModel([("key", ASCENDING)], unique=True),
    ],
    "email_logs": [
        IndexModel([("status", ASCENDING), ("retry_count", ASCENDING)]),
        IndexModel([("entity_type", ASCENDING), ("entity_id", ASCENDING)]),
        IndexModel([("recipient_email", ASCENDING)]),
        IndexModel([("created_at", DESCENDING)]),
    ],
    "notification_preferences": [
        IndexModel([("user_id", ASCENDING)], unique=True),
    ],
    "audit_logs": [
        IndexModel([("entity_type", ASCENDING), ("entity_id", ASCENDING)]),
        IndexModel([("actor_id", ASCENDING), ("created_at", DESCENDING)]),
        IndexModel([("action", ASCENDING)]),
        IndexModel([("created_at", DESCENDING)]),
    ],
}


async def ensure_indexes_async(db: AsyncIOMotorDatabase) -> None:
    for collection_name, models in COLLECTION_INDEXES.items():
        if models:
            await db[collection_name].create_indexes(models)


def ensure_indexes_sync(db: Database) -> None:
    for collection_name, models in COLLECTION_INDEXES.items():
        if models:
            db[collection_name].create_indexes(models)
