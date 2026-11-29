"""Content-hash deduplication with xxh3."""

import xxhash
import json
from typing import Optional
from dataclasses import dataclass
from sqlalchemy import select

from cosmos.db.session import get_db
from cosmos.db.models import Publication, Observation
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class DeduplicationResult:
    is_duplicate: bool
    existing_id: Optional[str]
    existing_source: Optional[str]
    match_type: str

class DeduplicationManager:
    @staticmethod
    def compute_content_hash(data: dict) -> str:
        normalized = DeduplicationManager._normalize_for_hash(data)
        content_str = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
        return xxhash.xxh3_64_hexdigest(content_str)
    
    @staticmethod
    def _normalize_for_hash(data: dict) -> dict:
        normalized = {}
        for key, value in data.items():
            if isinstance(value, float):
                normalized[key] = round(value, 10)
            elif isinstance(value, (list, tuple)):
                normalized[key] = sorted([
                    DeduplicationManager._normalize_for_hash(v) if isinstance(v, dict) else v
                    for v in value
                ])
            elif isinstance(value, dict):
                normalized[key] = DeduplicationManager._normalize_for_hash(value)
            else:
                normalized[key] = value
        return normalized
    
    async def check_duplicate_publication(
        self,
        content_hash: str,
        source_id: str,
        source_record_id: str,
        doi: Optional[str] = None,
        arxiv_id: Optional[str] = None,
    ) -> "DeduplicationResult":
        
        # 1. Check by content hash
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Publication).where(
                    Publication.raw_metadata.op("->>")("content_hash") == content_hash
                )
            )
            existing = result.scalar_one_or_none()
            if existing:
                return DeduplicationResult(True, existing.id, existing.source_id, "content_hash")
        
        # Check by DOI
        if doi:
            async for db in get_db():
                result = await db.execute(
                    select(Publication).where(Publication.doi == doi)
                )
                existing = result.scalar_one_or_none()
                if existing:
                    return DeduplicationResult(True, existing.id, existing.source_id, "doi")
        
        # Check by arXiv ID
        if arxiv_id:
            async for db in get_db():
                result = await db.execute(
                    select(Publication).where(Publication.id == arxiv_id)
                )
                existing = result.scalar_one_or_none()
                if existing:
                    return DeduplicationResult(True, existing.id, existing.source_id, "arxiv_id")
        
        # Check by source-specific ID
        async for db in get_db():
            result = await db.execute(
                select(Publication)
                .where(Publication.source_id == source_id)
                .where(Publication.id == source_record_id)
            )
            existing = result.scalar_one_or_none()
            if existing:
                return DeduplicationResult(True, existing.id, existing.source_id, "source_id")
        
        return DeduplicationResult(False, None, None, "none")
    
    async def check_duplicate_observation(
        self,
        content_hash: str,
        source_id: str,
        source_record_id: str,
        coordinates: Optional[dict] = None,
    ) -> "DeduplicationResult":
        
        # Check by content hash
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Observation).where(
                    Observation.raw_metadata.op("->>")("content_hash") == content_hash
                )
            )
            existing = result.scalar_one_or_none()
            if existing:
                return DeduplicationResult(True, existing.id, existing.source_id, "content_hash")
        
        # Check by source-specific ID
        async for db in get_db():
            result = await db.execute(
                select(Observation)
                .where(Observation.source_id == source_id)
                .where(Observation.id == source_record_id)
            )
            existing = result.scalar_one_or_none()
            if existing:
                return DeduplicationResult(True, existing.id, existing.source_id, "source_id")
        
        return DeduplicationResult(False, None, None, "none")