from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin


class IdSequence(Base, TimestampMixin):
    """Yearly atomic sequence counter for PRV-TASK-YYYY-0001 and PRV-ISS-YYYY-0001."""

    __tablename__ = "id_sequences"
    __table_args__ = (
        UniqueConstraint("entity_type", "year", name="uq_id_sequences_entity_year"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
