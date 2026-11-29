"""Shared mixins for ingestion adapters."""

import asyncio
import xxhash
from datetime import datetime
from typing import Optional
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type
import httpx

from cosmos.ingestion.checkpoints import IngestionCheckpointManager
from cosmos.ingestion.raw_storage import RawStorage
from cosmos.ingestion.provenance import ProvenanceTracker
from cosmos.ingestion.rate_limiter import AdaptiveTokenBucket
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)


class RetryMixin:
    """Retry logic with exponential backoff and jitter."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_retries = settings.ingestion.max_retries
        self.backoff_factor = settings.ingestion.backoff_factor
    
    @retry(
        wait=wait_exponential_jitter(initial=1, max=30),
        stop=stop_after_attempt(3),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError))
    )
    async def _make_request(self, method: str, url: str, **kwargs):
        return await self.client.request(method, url, **kwargs)


class RateLimitMixin:
    """Adaptive token bucket rate limiting."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
    
    async def acquire_rate_limit(self, tokens: int = 1) -> bool:
        return await self.rate_limiter.acquire(tokens)
    
    async def wait_for_rate_limit(self, tokens: int = 1) -> None:
        await self.rate_limiter.wait_for_token(tokens)
    
    def on_success(self):
        self.rate_limiter.record_success()
    
    def on_rate_limit(self):
        self.rate_limiter.record_rate_limit()
    
    def on_error(self):
        self.rate_limiter.record_error()


class CheckpointMixin:
    """Per-batch checkpoint management."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._batch_buffer = []
        self._batch_size = 100
    
    async def maybe_checkpoint(self, source: str, record_id: str, timestamp: datetime, offset: int):
        self._batch_buffer.append({"record_id": record_id, "timestamp": timestamp.isoformat()})
        if len(self._batch_buffer) >= self._batch_size:
            await self.checkpoint_manager.save_checkpoint(
                source=source,
                last_record_id=record_id,
                last_timestamp=timestamp,
                batch_offset=offset,
                records_in_batch=len(self._batch_buffer),
            )
            self._batch_buffer = []
    
    async def flush_checkpoint(self, source: str, record_id: str, timestamp: datetime, offset: int):
        if self._batch_buffer:
            await self.checkpoint_manager.save_checkpoint(
                source=source,
                last_record_id=record_id,
                last_timestamp=timestamp,
                batch_offset=offset,
                records_in_batch=len(self._batch_buffer),
            )
            self._batch_buffer = []


class RawPreservationMixin:
    """Raw data preservation with Parquet + xxh3 manifest."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
    
    async def preserve_raw(self, record_id: str, raw_content: bytes, url: str, metadata: dict) -> str:
        content_hash = xxhash.xxh3_64_hexdigest(raw_content)
        manifest_entry = await self.raw_storage.write(
            record_id=record_id,
            raw_content=raw_content,
            content_hash=content_hash,
            url=url,
            metadata=metadata,
        )
        return content_hash