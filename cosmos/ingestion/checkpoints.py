"""Ingestion checkpoint management."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from cosmos.db.session import get_db
from cosmos.db.models import Checkpoint
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class IngestionCheckpoint:
    source: str
    last_record_id: str
    last_timestamp: datetime
    batch_offset: int
    records_in_batch: int
    created_at: datetime
    updated_at: datetime

class IngestionCheckpointManager:
    def __init__(self, source_id: str):
        self.source_id = source_id
    
    async def save_checkpoint(
        self,
        source: str,
        last_record_id: str,
        last_timestamp: datetime,
        batch_offset: int,
        records_in_batch: int,
    ) -> None:
        async for db in get_db():
            stmt = insert(Checkpoint).values(
                job_id=f"ingestion_{source}",
                phase=source,
                progress="0",
                data={
                    "last_record_id": last_record_id,
                    "last_timestamp": last_timestamp.isoformat(),
                    "batch_offset": batch_offset,
                    "records_in_batch": records_in_batch,
                },
            ).on_conflict_do_update(
                index_elements=["job_id", "phase"],
                set_={
                    "progress": "0",
                    "data": {
                        "last_record_id": last_record_id,
                        "last_timestamp": last_timestamp.isoformat(),
                        "batch_offset": batch_offset,
                        "records_in_batch": records_in_batch,
                    },
                    "updated_at": datetime.utcnow(),
                },
            )
            await db.execute(stmt)
            await db.commit()
    
    async def get_checkpoint(self, source: str) -> Optional["IngestionCheckpoint"]:
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Checkpoint)
                .where(Checkpoint.job_id == f"ingestion_{source}")
                .where(Checkpoint.phase == source)
                .order_by(Checkpoint.updated_at.desc())
                .limit(1)
            )
            cp = result.scalar_one_or_none()
            if cp:
                data = cp.data
                return IngestionCheckpoint(
                    source=cp.phase,
                    last_record_id=data.get("last_record_id", ""),
                    last_timestamp=datetime.fromisoformat(data.get("last_timestamp", datetime.utcnow().isoformat())),
                    batch_offset=data.get("batch_offset", 0),
                    records_in_batch=data.get("records_in_batch", 0),
                    created_at=cp.created_at,
                    updated_at=cp.updated_at,
                )
        return None
    
    async def clear_checkpoint(self, source: str) -> None:
        async for db in get_db():
            from sqlalchemy import delete
            await db.execute(
                delete(Checkpoint).where(
                    Checkpoint.job_id == f"ingestion_{source}"
                ).where(Checkpoint.phase == source)
            )
            await db.commit()