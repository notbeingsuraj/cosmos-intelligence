"""Ingestion pipeline orchestration."""

from typing import AsyncIterator, Optional
from datetime import datetime
import structlog

from cosmos.ingestion.protocol import SourceAdapter, SourceMetadata, SourceRecord
from cosmos.ingestion.registry import create_adapter, list_registered_adapters
from cosmos.ingestion.checkpoints import IngestionCheckpointManager
from cosmos.ingestion.provenance import ProvenanceTracker, ProvenanceType
from cosmos.ingestion.exceptions import *
from cosmos.ingestion.deduplication import DeduplicationManager
from cosmos.ingestion.enrichment import EnrichmentPipeline
from cosmos.db.session import get_db
from cosmos.db.models import Source, Publication, Observation, Provenance
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

class IngestionPipeline:
    def __init__(self):
        self.checkpoint_managers = {}
        self.provenance_trackers = {}
    
    async def run_ingestion(
        self,
        source_ids: Optional[list[str]] = None,
        dry_run: bool = False,
        limit: Optional[int] = None,
    ) -> dict:
        """Run ingestion for specified sources or all enabled sources."""
        if source_ids is None:
            source_ids = await self._get_enabled_sources()
        
        results = {}
        for source_id in source_ids:
            logger.info("ingestion_started", source=source_id)
            try:
                result = await self._ingest_source(source_id, dry_run, limit)
                results[source_id] = result
                logger.info("ingestion_completed", source=source_id, **result)
            except Exception as e:
                logger.error("ingestion_failed", source=source_id, error=str(e))
                results[source_id] = {"status": "failed", "error": str(e)}
        
        return results
    
    async def _get_enabled_sources(self) -> list[str]:
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Source.id).where(Source.enabled == "true")
            )
            return [row[0] for row in result.fetchall()]
    
    async def _ingest_source(self, source_id: str, dry_run: bool, limit: Optional[int]) -> dict:
        # Get source config
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(select(Source).where(Source.id == source_id))
            source = result.scalar_one_or_none()
            if not source:
                raise AdapterNotFoundError(f"Source not found: {source_id}")
            config = source.config or {}
        
        # Create adapter
        adapter = await create_adapter(source_id, config)
        
        # Initialize trackers
        checkpoint_manager = IngestionCheckpointManager(source_id)
        provenance_tracker = ProvenanceTracker(source_id)
        enrichment = EnrichmentPipeline(source_id, f"ingestion_{source_id}")
        
        # Load checkpoint for resume
        checkpoint = await checkpoint_manager.get_checkpoint(source_id)
        since = checkpoint.last_timestamp if checkpoint else None
        
        stats = {
            "source": source_id,
            "fetched": 0,
            "parsed": 0,
            "validated": 0,
            "stored": 0,
            "duplicates": 0,
            "errors": 0,
            "started_at": datetime.utcnow().isoformat(),
        }
        
        try:
            async for metadata in adapter.fetch_metadata(since=since, limit=limit):
                # Check rate limit
                await adapter.wait_for_rate_limit()
                
                # Fetch full record
                raw_record = await adapter.fetch_data(metadata.record_id)
                
                # Preserve raw
                content_hash = await adapter.preserve_raw(
                    record_id=raw_record.record_id,
                    raw_content=raw_record.raw_content,
                    url=metadata.url or "",
                    metadata=raw_record.data,
                )
                
                # Parse
                parsed = await adapter.parse(raw_record)
                stats["parsed"] += 1
                
                # Validate
                is_valid, errors = await adapter.validate(parsed)
                if not is_valid:
                    logger.warning("validation_failed", source=source_id, record=metadata.record_id, errors=errors)
                    stats["errors"] += 1
                    continue
                stats["validated"] += 1
                
                # Enrich
                if "abstract" in parsed or "categories" in parsed:
                    enriched = await enrichment.enrich_publication(parsed)
                else:
                    enriched = await enrichment.enrich_observation(parsed)
                
                enriched_data = enriched.data
                provenance = enriched.provenance
                
                # Check duplicate
                content_hash = DeduplicationManager.compute_content_hash(enriched_data)
                is_dup = await self._check_duplicate(source_id, enriched_data, content_hash)
                if is_dup:
                    stats["duplicates"] += 1
                    continue
                
                # Store
                if not dry_run:
                    await self._store_record(source_id, enriched_data, content_hash, metadata, provenance)
                stats["stored"] += 1
                stats["fetched"] += 1
                
                # Checkpoint
                await checkpoint_manager.save_checkpoint(
                    source=source_id,
                    last_record_id=metadata.record_id,
                    last_timestamp=metadata.published_date or datetime.utcnow(),
                    batch_offset=stats["fetched"],
                    records_in_batch=1,
                )
                
            stats["completed_at"] = datetime.utcnow().isoformat()
            stats["status"] = "completed"
            return stats
            
        except Exception as e:
            logger.error("source_ingestion_failed", source=source_id, error=str(e))
            stats["status"] = "failed"
            stats["error"] = str(e)
            stats["completed_at"] = datetime.utcnow().isoformat()
            raise
        finally:
            await adapter.close()
    
    async def _check_duplicate(self, source_id: str, enriched_data: dict, content_hash: str) -> bool:
        # Check by content hash
        from cosmos.db.session import get_db
        from cosmos.db.models import Publication, Observation
        from sqlalchemy import select
        
        async for db in get_db():
            # Check Publication
            if "abstract" in enriched_data or "categories" in enriched_data:
                result = await db.execute(
                    select(Publication).where(
                        Publication.raw_metadata.op("->>")("content_hash") == content_hash
                    )
                )
                if result.scalar_one_or_none():
                    return True
            
            # Check Observation
            result = await db.execute(
                select(Observation).where(
                    Observation.raw_metadata.op("->>")("content_hash") == content_hash
                )
            )
            if result.scalar_one_or_none():
                return True
        
        return False
    
    async def _store_record(
        self,
        source_id: str,
        enriched_data: dict,
        content_hash: str,
        metadata,
        provenance: dict,
    ) -> None:
        if "abstract" in enriched_data or "categories" in enriched_data:
            await self._store_publication(source_id, enriched_data, content_hash, provenance)
        else:
            await self._store_observation(source_id, enriched_data, content_hash, provenance)
    
    async def _store_publication(self, source_id: str, enriched: dict, content_hash: str, provenance: dict):
        from cosmos.db.session import get_db
        from cosmos.db.models import Publication
        
        async for db in get_db():
            pub = Publication(
                id=enriched.get("doi") or enriched.get("arxiv_id") or enriched.get("record_id", ""),
                source_id=source_id,
                title=enriched.get("title", ""),
                authors=enriched.get("authors", []),
                abstract=enriched.get("abstract"),
                categories=enriched.get("categories", []),
                published_date=enriched.get("published_date"),
                doi=enriched.get("doi"),
                url=enriched.get("url"),
                raw_metadata=enriched.get("raw_metadata", {}),
                structured_extraction=enriched,
            )
            db.add(pub)
            await db.commit()
    
    async def _store_observation(self, source_id: str, enriched: dict, content_hash: str, provenance: dict):
        from cosmos.db.session import get_db
        from cosmos.db.models import Observation
        
        async for db in get_db():
            obs = Observation(
                id=enriched.get("record_id", ""),
                source_id=source_id,
                object_name=enriched.get("object_name"),
                coordinates=enriched.get("coordinates"),
                observation_date=enriched.get("observation_date") or datetime.utcnow(),
                instrument=enriched.get("instrument"),
                wavelength=enriched.get("wavelength"),
                data_url=enriched.get("url"),
                raw_data_path=f"raw/{source_id}/{datetime.utcnow().strftime('%Y-%m-%d')}/{content_hash}.parquet",
                metadata=enriched.get("metadata", {}),
                processed="true",
            )
            db.add(obs)
            await db.commit()