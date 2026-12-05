#it actually talks to PostgreSQL, saves the task, runs the business logic (and later, triggers LangGraph), and hands the finished result back to the receptionist(api).
#Keeps all database operations and future AI orchestration logic inside the services layer instead of cluttering our API routes.
import time
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import asyncio
import logging
from app.core.enums import ResearchStatus
from app.agents.research_graph import research_graph
from app.models.research import ResearchTask
from app.schemas.research import ResearchRequest


logger = logging.getLogger(__name__)

class ResearchService:

    @staticmethod
    async def create_task(
        db: AsyncSession,
        payload: ResearchRequest
    ) -> ResearchTask:

        # 1. Save the initial research task
        new_task = ResearchTask(
            query=payload.query,
            status=ResearchStatus.PENDING.value,
            sources=[],
        )

        db.add(new_task)
        await db.commit()
        await db.refresh(new_task)

        task_id = new_task.id

        start_time = time.perf_counter()

        try:

            # 2. Update status to processing
            new_task.status = ResearchStatus.PROCESSING.value
            await db.commit()

            # 3. Prepare LangGraph state
            initial_state = {
                "original_query": payload.query,
                "search_query": payload.query,
                "db": db,
                "context": [],
                "sources": [],
                "retry_count": 0,
                "is_relevant": False,
                "report": "",
                "status": ResearchStatus.PROCESSING.value,
            }

            # 4. Execute LangGraph
            final_state = await research_graph.ainvoke(
                initial_state
            )

            final_status = ResearchStatus(
                final_state["status"]
            )

            if final_status not in (
                ResearchStatus.COMPLETED,
                ResearchStatus.PARTIAL,
                ResearchStatus.FAILED,
            ):
                raise ValueError("Invalid final research status")

            # 5. Update the database record
            await db.refresh(new_task)

            new_task.status = final_status.value

            new_task.result = final_state.get("report")

            new_task.rewritten_query = final_state.get(
                "search_query",
                payload.query
            )

            new_task.sources = final_state.get(
                "sources", []
            )

            new_task.execution_time_seconds = round(
                time.perf_counter() - start_time, 2
            )

            await db.commit()

        except (Exception, asyncio.CancelledError) as e:

            # Recover the database transaction
            await db.rollback()

            logger.exception(
                "Research task %s failed",
                task_id
            )

            new_task = await db.get(
                ResearchTask,
                task_id
            )

            if new_task is None:
                raise RuntimeError(
                    "Research task no longer exists"
                ) from e

            new_task.status = ResearchStatus.FAILED.value

            new_task.result = (
                "Research could not be completed "
                "due to an unexpected error."
            )

            new_task.sources = []

            new_task.execution_time_seconds = round(
                time.perf_counter() - start_time, 2
            )

            await db.commit()

            # Do not suppress request cancellation
            if isinstance(e, asyncio.CancelledError):
                raise

        await db.refresh(new_task)

        return new_task


    @staticmethod
    async def get_task_by_id(db: AsyncSession, task_id: UUID) -> ResearchTask | None:
        stmt = select(ResearchTask).where(ResearchTask.id == task_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def list_tasks(db: AsyncSession, limit: int = 20) -> list[ResearchTask]:
        """Fetch the most recent research tasks for the history dashboard."""
        stmt = select(ResearchTask).order_by(ResearchTask.created_at.desc()).limit(limit)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def delete_task(db: AsyncSession, task_id: UUID) -> bool:
        stmt = select(ResearchTask).where(ResearchTask.id == task_id)
        result = await db.execute(stmt)
        task = result.scalar_one_or_none()
        
        if not task:
            return False
            
        await db.delete(task)
        await db.commit()
        return True