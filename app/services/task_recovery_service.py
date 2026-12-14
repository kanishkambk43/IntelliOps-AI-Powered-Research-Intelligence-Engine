import logging

from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import ResearchStatus
from app.models.research import ResearchTask

logger = logging.getLogger(__name__)

async def recover_stuck_tasks(db: AsyncSession) -> int:

    cutoff_time = (
        datetime.now(timezone.utc).replace(tzinfo=None)
        - timedelta(
            seconds=settings.STALE_TASK_TIMEOUT_SECONDS
        )
    )

    stmt = (
        update(ResearchTask)
        .where(
            ResearchTask.status.in_([
                ResearchStatus.PENDING.value,
                ResearchStatus.PROCESSING.value
            ]),
            ResearchTask.created_at < cutoff_time
        )
        .values(
            status=ResearchStatus.FAILED.value,
            result=(
                "Research was interrupted before completion. "
                "Please submit the query again."
            ),
            sources=[]
        )
    )

    result = await db.execute(stmt)

    await db.commit()

    recovered_count = result.rowcount

    logger.info(
        "Recovered %s stuck research tasks.",
        recovered_count
    )

    return recovered_count