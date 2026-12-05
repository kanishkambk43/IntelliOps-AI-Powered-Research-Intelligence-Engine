
from sqlalchemy import Column, String, Text, DateTime, Float
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from datetime import datetime
import uuid

from app.db.base import Base
from app.core.enums import ResearchStatus


class ResearchTask(Base):

    __tablename__ = "research_tasks"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    query = Column(String, nullable=False)

    rewritten_query = Column(String, nullable=True)

    status = Column(
        String,
        default=ResearchStatus.PENDING.value
    )

    result = Column(Text, nullable=True)

    sources = Column(ARRAY(String), default=list)

    execution_time_seconds = Column(Float, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
