import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.v1 import documents, health, research
from app.db.base import Base
from app.db.session import engine
from app.models import research as research_model  # noqa: F401
from app.models import document as document_model  # noqa:
from app.core.provider_health import provider_health
from app.services.llm_service import gemini_circuit
from app.services.task_recovery_service import recover_stuck_tasks
from app.db.session import AsyncSessionLocal
from app.core.config import settings
from app.core.logging_config import setup_logging
from app.middleware.request_id import RequestIDMiddleware
from app.core.provider_health import provider_health

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- Runs right BEFORE the server starts taking requests ---
    async with engine.begin() as conn:
        # 1. Turn on the pgvector extension inside PostgreSQL
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        # 2. Create all tables (research_tasks and document_chunks)
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as db:
        await recover_stuck_tasks(db)
    yield
    # --- Runs right AFTER the server shuts down ---
    await engine.dispose()

setup_logging(settings.LOG_LEVEL)

def create_application() -> FastAPI:
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    application.add_middleware(RequestIDMiddleware)
    # Plug in the v1 routers
    application.include_router(
        health.router,
        prefix=settings.API_V1_PREFIX,
        tags=["System Health"],
    )
    application.include_router(
        research.router,
        prefix=settings.API_V1_PREFIX,
        tags=["Research Intelligence"],
    )
    application.include_router(
        documents.router,
        prefix=settings.API_V1_PREFIX,
        tags=["Knowledge Base (RAG)"],
    )

    return application



app = create_application()

@app.get("/api/v1/health/providers", tags=["Health"])
async def get_provider_health():

    metrics = provider_health.get_all_metrics()

    metrics["gemini"]["circuit_state"] = (
        gemini_circuit.state.value
    )

    metrics["groq"]["circuit_state"] = None
    log_provider_metrics()
    return {
        "providers": metrics
    }

def log_provider_metrics() -> None:
    """
    Log the current Gemini and Groq health metrics.
    """

    metrics = provider_health.get_all_metrics()

    for provider_name, provider_metrics in metrics.items():
        logger.info(
            "Provider health: provider=%s metrics=%s",
            provider_name,
            provider_metrics
        )

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)