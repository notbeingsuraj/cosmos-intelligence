"""APScheduler configuration for COSMOS INTELLIGENCE."""

from contextlib import asynccontextmanager
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.executors.pool import ThreadPoolExecutor
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
import structlog

from cosmos.config import settings
from cosmos.db.session import get_async_engine
from cosmos.logging import get_logger

logger = get_logger(__name__)

# Job store configuration
jobstores = {
    "default": SQLAlchemyJobStore(
        engine=create_async_engine(settings.database.url, future=True),
        tablename="apscheduler_jobs",
    )
}

executors = {
    "default": ThreadPoolExecutor(max_workers=4),
}

job_defaults = {
    "coalesce": True,
    "max_instances": 1,
    "misfire_grace_time": 30 * 60,  # 30 minutes
}

scheduler = AsyncIOScheduler(
    jobstores=jobstores,
    executors=executors,
    job_defaults=job_defaults,
    timezone=settings.scheduler.timezone,
)


async def init_scheduler() -> None:
    """Initialize scheduler and create job store tables."""
    # Create apscheduler_jobs table if not exists
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS apscheduler_jobs (
                id VARCHAR(191) NOT NULL PRIMARY KEY,
                next_run_time DOUBLE PRECISION,
                job_state BYTEA NOT NULL
            )
        """))
        # Create index for performance
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_apscheduler_jobs_next_run_time 
            ON apscheduler_jobs (next_run_time)
        """))
    
    scheduler.start()
    logger.info("scheduler_started", timezone=settings.scheduler.timezone)


async def shutdown_scheduler() -> None:
    """Shutdown scheduler gracefully."""
    scheduler.shutdown(wait=True)
    logger.info("scheduler_shutdown")


def get_scheduler() -> AsyncIOScheduler:
    return scheduler