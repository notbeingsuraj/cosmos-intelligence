"""Job checkpoint management for COSMOS INTELLIGENCE."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import Column, String, DateTime, JSON, select
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from cosmos.db.session import get_db
from cosmos.db.models import Checkpoint
from cosmos.logging import get_logger

logger = get_logger(__name__)


@dataclass
class JobCheckpoint:
    job_id: str
    phase: str
    progress: int  # 0-100, -1 for failed
    data: dict[str, Any]
    created_at: datetime
    updated_at: datetime


async def save_checkpoint(job_id: str, phase: str, progress: int, data: dict) -> None:
    """Save or update a checkpoint for a job phase."""
    async for db in get_db():
        from sqlalchemy.dialects.postgresql import insert
        
        stmt = insert(Checkpoint).values(
            job_id=job_id,
            phase=phase,
            progress=str(progress),
            data=data,
        ).on_conflict_do_update(
            index_elements=["job_id", "phase"],
            set_={"progress": str(progress), "data": data, "updated_at": datetime.utcnow()},
        )
        await db.execute(stmt)
        await db.commit()
    
    logger.debug("checkpoint_saved", job_id=job_id, phase=phase, progress=progress)


async def get_checkpoint(job_id: str, phase: str) -> Optional[JobCheckpoint]:
    """Get the latest checkpoint for a job phase."""
    async for db in get_db():
        result = await db.execute(
            select(Checkpoint)
            .where(Checkpoint.job_id == job_id)
            .where(Checkpoint.phase == phase)
            .order_by(Checkpoint.updated_at.desc())
            .limit(1)
        )
        cp = result.scalar_one_or_none()
        if cp:
            return JobCheckpoint(
                job_id=cp.job_id,
                phase=cp.phase,
                progress=int(cp.progress),
                data=cp.data,
                created_at=cp.created_at,
                updated_at=cp.updated_at,
            )
    return None


async def get_latest_checkpoint(job_id: str) -> Optional[JobCheckpoint]:
    """Get the latest checkpoint across all phases for a job."""
    async for db in get_db():
        result = await db.execute(
            select(Checkpoint)
            .where(Checkpoint.job_id == job_id)
            .order_by(Checkpoint.updated_at.desc())
            .limit(1)
        )
        cp = result.scalar_one_or_none()
        if cp:
            return JobCheckpoint(
                job_id=cp.job_id,
                phase=cp.phase,
                progress=int(cp.progress),
                data=cp.data,
                created_at=cp.created_at,
                updated_at=cp.updated_at,
            )
    return None