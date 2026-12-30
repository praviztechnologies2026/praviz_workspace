"""Domain models package (MongoDB collections managed via Motor/PyMongo + Pydantic v2)."""

from app.models.enums import (
    EmailStatus,
    EmploymentType,
    NotificationType,
    PriorityLevel,
    ProjectStatus,
    TaskStatus,
    TicketStatus,
)

__all__ = [
    "EmailStatus",
    "EmploymentType",
    "NotificationType",
    "PriorityLevel",
    "ProjectStatus",
    "TaskStatus",
    "TicketStatus",
]
