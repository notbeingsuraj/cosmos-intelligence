"""Provenance tracking for ingestion."""

from datetime import datetime
from typing import Optional
from enum import Enum
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from cosmos.db.session import get_db
from cosmos.db.models import Provenance
from cosmos.logging import get_logger

logger = get_logger(__name__)

class ProvenanceType(str, Enum):
    IDENTIFIED = "identified"
    DISCOVERED = "discovered"
    VERIFIED = "verified"
    USER_PROVIDED = "user_provided"
    INFERRED = "inferred"

class ProvenanceTracker:
    def __init__(self, source_id: str):
        self.source_id = source_id
    
    async def record_field(
        self,
        entity_type: str,
        entity_id: str,
        field_name: str,
        provenance_type: ProvenanceType,
        source_job_id: Optional[str] = None,
        source_record_id: Optional[str] = None,
    ) -> None:
        async for db in get_db():
            from sqlalchemy.dialects.postgresql import insert
            stmt = insert(Provenance).values(
                entity_type=entity_type,
                entity_id=entity_id,
                field_name=field_name,
                provenance_type=provenance_type.value,
                source_job_id=source_job_id,
                source_record_id=source_record_id,
                created_at=datetime.utcnow(),
            )
            await db.execute(stmt)
            await db.commit()
    
    async def record_fields_batch(
        self,
        entity_type: str,
        entity_id: str,
        fields: dict[str, ProvenanceType],
        source_job_id: Optional[str] = None,
        source_record_id: Optional[str] = None,
    ) -> None:
        async for db in get_db():
            from sqlalchemy.dialects.postgresql import insert
            for field_name, prov_type in fields.items():
                stmt = insert(Provenance).values(
                    entity_type=entity_type,
                    entity_id=entity_id,
                    field_name=field_name,
                    provenance_type=prov_type.value,
                    source_job_id=source_job_id,
                    source_record_id=source_record_id,
                    created_at=datetime.utcnow(),
                )
                await db.execute(stmt)
            await db.commit()
    
    async def get_provenance(self, entity_type: str, entity_id: str) -> dict[str, str]:
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Provenance)
                .where(Provenance.entity_type == entity_type)
                .where(Provenance.entity_id == entity_id)
            )
            return {row.field_name: row.provenance_type for row in result.scalars().all()}
    
    def create_provenance_jsonb(self, fields: dict[str, "ProvenanceType"]) -> dict:
        return {
            field: {"type": prov_type.value, "timestamp": datetime.utcnow().isoformat()}
            for field, prov_type in fields.items()
        }