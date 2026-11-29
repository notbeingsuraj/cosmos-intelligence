"""Abstract base adapter with shared functionality via mixins."""

from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional
import httpx
import asyncio
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type

from cosmos.ingestion.protocol import SourceAdapter, SourceMetadata, SourceRecord
from cosmos.ingestion.mixins import RetryMixin, RateLimitMixin, CheckpointMixin, RawPreservationMixin
from cosmos.ingestion.rate_limiter import AdaptiveTokenBucket
from cosmos.ingestion.checkpoints import IngestionCheckpointManager
from cosmos.ingestion.raw_storage import RawStorage
from cosmos.ingestion.provenance import ProvenanceTracker
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)


class AbstractBaseAdapter(ABC, RetryMixin, RateLimitMixin, CheckpointMixin, RawPreservationMixin):
    """Abstract base adapter with shared functionality via mixins."""
    
    def __init__(self, source_id: str, config: dict):
        self.source_id = source_id
        self.config = config
        self.client = httpx.AsyncClient(timeout=settings.ingestion.request_timeout_seconds)
        self.rate_limiter = AdaptiveTokenBucket(
            initial_rate=config.get("rate_limit_rpm", settings.ingestion.rate_limit_default_rpm) * 0.5,
            max_rate=config.get("rate_limit_rpm", settings.ingestion.rate_limit_default_rpm),
        )
        self.checkpoint_manager = IngestionCheckpointManager(source_id)
        self.raw_storage = RawStorage(source_id)
        self.provenance_tracker = ProvenanceTracker(source_id)
    
    @property
    @abstractmethod
    def source_name(self) -> str:
        pass
    
    @abstractmethod
    async def _fetch_metadata_page(self, page: int, since: Optional[datetime] = None) -> list[SourceMetadata]:
        pass
    
    @abstractmethod
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        pass
    
    @abstractmethod
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        pass
    
    @abstractmethod
    async def _validate_record(self, parsed_data: dict) -> tuple[bool, list[str]]:
        pass
    
    async def fetch_metadata(self, since: Optional[datetime] = None, limit: Optional[int] = None) -> AsyncIterator[SourceMetadata]:
        page = 1
        count = 0
        while True:
            if limit and count >= limit:
                break
            records = await self._fetch_metadata_page(page, since)
            if not records:
                break
            for record in records:
                if limit and count >= limit:
                    break
                yield record
                count += 1
            page += 1
    
    async def fetch_data(self, record_id: str) -> SourceRecord:
        return await self._fetch_record(record_id)
    
    async def parse(self, raw_record: SourceRecord) -> dict:
        return await self._parse_record(raw_record)
    
    async def validate(self, parsed_data: dict) -> tuple[bool, list[str]]:
        return await self._validate_record(parsed_data)
    
    async def health_check(self) -> dict:
        return {
            "status": "healthy",
            "last_success": getattr(self, "_last_success", None),
            "error_rate": getattr(self, "_error_rate", 0.0),
            "rate_limit_remaining": self.rate_limiter.available(),
        }
    
    def get_rate_limit(self) -> int:
        return self.config.get("rate_limit_rpm", settings.ingestion.rate_limit_default_rpm)
    
    async def close(self):
        await self.client.aclose()