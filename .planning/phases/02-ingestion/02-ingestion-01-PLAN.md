---
wave: 1
depends_on: []
files_modified:
  - "cosmos/ingestion/__init__.py"
  - "cosmos/ingestion/protocol.py"
  - "cosmos/ingestion/base.py"
  - "cosmos/ingestion/mixins.py"
  - "cosmos/ingestion/registry.py"
  - "cosmos/ingestion/checkpoints.py"
  - "cosmos/ingestion/raw_storage.py"
  - "cosmos/ingestion/rate_limiter.py"
  - "cosmos/ingestion/provenance.py"
  - "cosmos/ingestion/exceptions.py"
  - "cosmos/ingestion/pipeline.py"
  - "cosmos/config.py" (add ingestion settings)
  - "pyproject.toml" (add xxhash, tenacity)
autonomous: true
requirements: [INGEST-01, INGEST-02, INGEST-03, INGEST-04, INGEST-05, INGEST-06, INGEST-07]
---

# Plan: 02-ingestion-01 — Adapter Framework

## Objective
Create the core ingestion adapter framework: BaseSourceAdapter protocol, abstract base class with shared mixins (RetryMixin, RateLimitMixin, CheckpointMixin, RawPreservationMixin), registry, checkpoint management, raw storage (Parquet + xxh3 manifest), adaptive rate limiter, provenance tracking, and pipeline orchestration.

## Tasks

### Task 1: Create Protocol and Base Adapter
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02, D-03)
  - .planning/research/ARCHITECTURE.md (Ingestion Layer section)
  - cosmos/config.py (IngestionSettings)
  - cosmos/db/models.py (Source, Publication, Observation models)
</read_first>
<action>
Create `cosmos/ingestion/protocol.py` with SourceAdapter protocol:

```python
from typing import Protocol, AsyncIterator, Optional, Any
from dataclasses import dataclass
from datetime import datetime

@dataclass
class SourceMetadata:
    record_id: str
    title: Optional[str] = None
    published_date: Optional[datetime] = None
    categories: list[str] = None
    url: Optional[str] = None
    raw_metadata: dict = None

@dataclass
class SourceRecord:
    record_id: str
    data: dict
    raw_content: bytes
    content_hash: str
    fetched_at: datetime

class SourceAdapter(Protocol):
    source_id: str
    source_name: str
    
    async def fetch_metadata(self, since: Optional[datetime] = None, limit: Optional[int] = None) -> AsyncIterator[SourceMetadata]:
        """Discover new records since last sync. Yields lightweight metadata."""
        ...
    
    async def fetch_data(self, record_id: str) -> SourceRecord:
        """Fetch full record data by ID. Returns raw content + parsed data."""
        ...
    
    async def parse(self, raw_record: SourceRecord) -> dict:
        """Parse raw record into normalized dictionary matching UnifiedPublication/UnifiedObservation."""
        ...
    
    async def validate(self, parsed_data: dict) -> tuple[bool, list[str]]:
        """Validate parsed data. Returns (is_valid, errors)."""
        ...
    
    async def health_check(self) -> dict:
        """Return {status, last_success, error_rate, rate_limit_remaining}."""
        ...
    
    def get_rate_limit(self) -> int:
        """Return requests per minute limit for this source."""
        ...
```

Create `cosmos/ingestion/base.py` with AbstractBaseAdapter:

```python
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional
import httpx
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential_jitter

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
    async def _fetch_metadata_page(self, page: int, since: Optional[datetime]) -> list[SourceMetadata]:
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
```
</action>
<acceptance_criteria>
- `cosmos/ingestion/protocol.py` defines SourceAdapter protocol with all required methods
- `cosmos/ingestion/base.py` has AbstractBaseAdapter inheriting from 4 mixins
- Protocol methods match CONTEXT.md D-01, D-02
- Uses httpx.AsyncClient with timeout from settings
</acceptance_criteria>

### Task 2: Create Shared Mixins
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-03, D-04, D-19, D-10)
  - cosmos/config.py (IngestionSettings)
</read_first>
<action>
Create `cosmos/ingestion/mixins.py` with four mixins:

```python
# RetryMixin - tenacity-based retry with exponential backoff
# RateLimitMixin - adaptive token bucket integration
# CheckpointMixin - per-batch checkpoint save/load
# RawPreservationMixin - Parquet + xxh3 manifest storage
```

**RetryMixin:**
```python
class RetryMixin:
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
```

**RateLimitMixin:**
```python
class RateLimitMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
    
    async def acquire_rate_limit(self, tokens: int = 1) -> bool:
        return await self.rate_limiter.acquire(tokens)
    
    def on_success(self):
        self.rate_limiter.record_success()
    
    def on_rate_limit(self):
        self.rate_limiter.record_rate_limit()
    
    def on_error(self):
        self.rate_limiter.record_error()
```

**CheckpointMixin:**
```python
class CheckpointMixin:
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
```

**RawPreservationMixin:**
```python
class RawPreservationMixin:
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
```
</action>
<acceptance_criteria>
- `cosmos/ingestion/mixins.py` contains all 4 mixin classes
- RetryMixin uses tenacity with exponential backoff + jitter
- RateLimitMixin integrates with AdaptiveTokenBucket
- CheckpointMixin saves every 100 records or on flush
- RawPreservationMixin uses xxh3_64_hexdigest and writes Parquet
</acceptance_criteria>

### Task 3: Create Registry and Adapter Registration
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02)
  - cosmos/db/models.py (Source model with adapter_class field)
</read_first>
<action>
Create `cosmos/ingestion/registry.py`:

```python
from typing import Type, Dict, Optional
from cosmos.ingestion.protocol import SourceAdapter
from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.db.models import Source
from cosmos.db.session import get_db
from cosmos.logging import get_logger
import importlib

logger = get_logger(__name__)

_ADAPTER_REGISTRY: Dict[str, Type[AbstractBaseAdapter]] = {}

def register_adapter(source_id: str):
    """Decorator to register an adapter class for a source."""
    def decorator(cls: Type[AbstractBaseAdapter]):
        _ADAPTER_REGISTRY[source_id] = cls
        logger.info("adapter_registered", source_id=source_id, adapter_class=cls.__name__)
        return cls
    return decorator

def get_adapter_class(source_id: str) -> Optional[Type[AbstractBaseAdapter]]:
    """Get adapter class by source_id."""
    return _ADAPTER_REGISTRY.get(source_id)

async def create_adapter(source_id: str, config: dict) -> AbstractBaseAdapter:
    """Create adapter instance from registry or database."""
    # Try registry first
    adapter_class = get_adapter_class(source_id)
    if adapter_class:
        return adapter_class(source_id, config)
    
    # Fallback: load from database
    async for db in get_db():
        result = await db.execute(select(Source).where(Source.id == source_id))
        source = result.scalar_one_or_none()
        if source and source.adapter_class:
            module_path, class_name = source.adapter_class.rsplit(".", 1)
            module = importlib.import_module(module_path)
            adapter_class = getattr(module, class_name)
            return adapter_class(source_id, config)
    
    raise ValueError(f"No adapter found for source: {source_id}")

def list_registered_adapters() -> list[str]:
    return list(_ADAPTER_REGISTRY.keys())
</action>
<acceptance_criteria>
- `cosmos/ingestion/registry.py` has register_adapter decorator, get_adapter_class, create_adapter, list_registered_adapters
- create_adapter loads from registry or database (Source.adapter_class)
- Uses importlib for dynamic class loading
</acceptance_criteria>

### Task 4: Create Checkpoint Manager
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-19, D-20, D-21)
  - cosmos/db/models.py (Checkpoint model)
</read_first>
<action>
Create `cosmos/ingestion/checkpoints.py`:

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from sqlalchemy import select, update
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
                progress="0",  # ingestion-specific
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
    
    async def get_checkpoint(self, source: str) -> Optional[IngestionCheckpoint]:
        async for db in get_db():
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
            await db.execute(
                Checkpoint.__table__.delete().where(
                    Checkpoint.job_id == f"ingestion_{source}"
                ).where(Checkpoint.phase == source)
            )
            await db.commit()
```
</action>
<acceptance_criteria>
- `cosmos/ingestion/checkpoints.py` has IngestionCheckpointManager with save_checkpoint, get_checkpoint, clear_checkpoint
- Uses Checkpoint model from Phase 1
- Stores last_record_id, last_timestamp, batch_offset, records_in_batch
- On_conflict_do_update for upsert semantics
</acceptance_criteria>

### Task 5: Create Raw Storage with Parquet + xxh3 Manifest
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-10, D-11, D-12)
  - cosmos/config.py (ReportingSettings.output_dir)
</read_first>
<action>
Create `cosmos/ingestion/raw_storage.py`:

```python
import os
import xxhash
import polars as pl
from datetime import datetime
from pathlib import Path
from typing import Optional
import structlog

from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

class RawStorage:
    def __init__(self, source_id: str):
        self.source_id = source_id
        self.base_path = Path(settings.reporting.output_dir).parent / "raw" / source_id
        self.base_path.mkdir(parents=True, exist_ok=True)
    
    def _get_date_path(self, date: datetime) -> Path:
        date_str = date.strftime("%Y-%m-%d")
        path = self.base_path / date_str
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    def _compute_hash(self, content: bytes) -> str:
        return xxhash.xxh3_64_hexdigest(content)
    
    async def write(
        self,
        record_id: str,
        raw_content: bytes,
        content_hash: str,
        url: str,
        metadata: dict,
    ) -> dict:
        date = datetime.utcnow()
        date_path = self._get_date_path(date)
        
        # Write raw content to Parquet batch
        batch_file = date_path / f"batch_{datetime.utcnow().strftime('%H%M%S')}.parquet"
        
        # Create or append to batch
        df = pl.DataFrame({
            "record_id": [record_id],
            "content_hash": [content_hash],
            "raw_content": [raw_content],
            "url": [url],
            "metadata": [metadata],
            "fetched_at": [datetime.utcnow()],
        })
        
        if batch_file.exists():
            existing = pl.read_parquet(batch_file)
            df = pl.concat([existing, df])
        
        df.write_parquet(batch_file, compression="snappy")
        
        # Update manifest
        manifest_file = date_path / "manifest.parquet"
        manifest_entry = {
            "source": self.source_id,
            "record_id": record_id,
            "content_hash": content_hash,
            "byte_size": len(raw_content),
            "url": url,
            "fetched_at": datetime.utcnow(),
            "batch_file": batch_file.name,
        }
        
        if manifest_file.exists():
            manifest = pl.read_parquet(manifest_file)
            manifest = pl.concat([manifest, pl.DataFrame([manifest_entry])])
        else:
            manifest = pl.DataFrame([manifest_entry])
        
        manifest.write_parquet(manifest_file, compression="snappy")
        
        return manifest_entry
    
    async def read_manifest(self, date: datetime) -> pl.DataFrame:
        manifest_file = self._get_date_path(date) / "manifest.parquet"
        if manifest_file.exists():
            return pl.read_parquet(manifest_file)
        return pl.DataFrame()
    
    def get_storage_stats(self) -> dict:
        total_size = 0
        total_files = 0
        for file in self.base_path.rglob("*.parquet"):
            total_size += file.stat().st_size
            total_files += 1
        return {
            "source": self.source_id,
            "total_size_bytes": total_size,
            "total_files": total_files,
            "base_path": str(self.base_path),
        }
</action>
<acceptance_criteria>
- `cosmos/ingestion/raw_storage.py` has RawStorage class with write, read_manifest, get_storage_stats
- Uses xxhash.xxh3_64_hexdigest for content hashing
- Writes Parquet with snappy compression
- Manifest at `data/raw/{source}/{date}/manifest.parquet`
- Batches written to `data/raw/{source}/{date}/batch_{timestamp}.parquet`
</acceptance_criteria>

### Task 6: Create Adaptive Rate Limiter
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-04, D-05, D-06)
  - cosmos/config.py (IngestionSettings)
</read_first>
<action>
Create `cosmos/ingestion/rate_limiter.py`:

```python
import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class AdaptiveTokenBucket:
    """Adaptive token bucket that adjusts rate based on success/failure signals."""
    
    initial_rate: float  # requests per minute
    max_rate: float      # maximum requests per minute
    min_rate: float = 1.0
    
    # Internal state
    _tokens: float = field(init=False)
    _rate: float = field(init=False)
    _last_refill: float = field(init=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    
    # Adaptive state
    _consecutive_success: int = 0
    _consecutive_rate_limits: int = 0
    _consecutive_errors: int = 0
    _last_429_time: float = 0
    
    def __post_init__(self):
        self._rate = self.initial_rate
        self._tokens = self.initial_rate
        self._last_refill = time.monotonic()
    
    def available(self) -> int:
        return int(self._tokens)
    
    async def acquire(self, tokens: int = 1) -> bool:
        async with self._lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False
    
    async def wait_for_token(self, tokens: int = 1) -> None:
        while True:
            if await self.acquire(tokens):
                return
            # Wait until next refill
            wait_time = max(0.1, (tokens - self._tokens) / self._rate * 60)
            await asyncio.sleep(wait_time)
    
    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        new_tokens = elapsed * (self._rate / 60.0)  # rate is per minute
        self._tokens = min(self._rate, self._tokens + new_tokens)
        self._last_refill = now
    
    def record_success(self) -> None:
        self._consecutive_success += 1
        self._consecutive_rate_limits = 0
        self._consecutive_errors = 0
        
        # Increase rate every 10 consecutive successes
        if self._consecutive_success % 10 == 0:
            new_rate = min(self._rate * 1.1, self.max_rate)
            if new_rate != self._rate:
                logger.info("rate_limiter_increased", old_rate=self._rate, new_rate=new_rate)
                self._rate = new_rate
    
    def record_rate_limit(self) -> None:
        self._consecutive_rate_limits += 1
        self._consecutive_success = 0
        self._last_429_time = time.monotonic()
        
        # Drop rate dramatically on 429
        new_rate = max(self._rate * 0.1, self.min_rate)
        logger.warning("rate_limiter_429", old_rate=self._rate, new_rate=new_rate)
        self._rate = new_rate
        self._tokens = min(self._tokens, self._rate)
    
    def record_error(self) -> None:
        self._consecutive_errors += 1
        self._consecutive_success = 0
        
        # Reduce rate on consecutive errors
        if self._consecutive_errors >= 3:
            new_rate = max(self._rate * 0.5, self.min_rate)
            logger.warning("rate_limiter_errors", old_rate=self._rate, new_rate=new_rate)
            self._rate = new_rate
            self._tokens = min(self._tokens, self._rate)
    
    def get_status(self) -> dict:
        return {
            "rate": self._rate,
            "max_rate": self.max_rate,
            "available_tokens": int(self._tokens),
            "consecutive_success": self._consecutive_success,
            "consecutive_rate_limits": self._consecutive_rate_limits,
            "consecutive_errors": self._consecutive_errors,
        }
</action>
<acceptance_criteria>
- `cosmos/ingestion/rate_limiter.py` has AdaptiveTokenBucket class
- Starts at 50% of max_rate, increases 10% every 10 successes
- Drops to 10% on 429, halves on 3+ consecutive errors
- Thread-safe with asyncio.Lock
- get_status() returns current state for monitoring
</acceptance_criteria>

### Task 7: Create Provenance Tracker
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-22, D-23, D-24)
  - cosmos/db/models.py (Provenance model)
</read_first>
<action>
Create `cosmos/ingestion/provenance.py`:

```python
from datetime import datetime
from typing: Optional
from enum import Enum
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from cosmos.db.session import get_db
from cosmos.db.models import Provenance
from cosmos.logging import get_logger

logger = get_logger(__name__)

class ProvenanceType(str, Enum):
    IDENTIFIED = "identified"      # From source directly
    DISCOVERED = "discovered"      # By our analysis
    VERIFIED = "verified"          # Cross-checked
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
        """Get provenance mapping for all fields of an entity."""
        async for db in get_db():
            result = await db.execute(
                select(Provenance)
                .where(Provenance.entity_type == entity_type)
                .where(Provenance.entity_id == entity_id)
            )
            return {row.field_name: row.provenance_type for row in result.scalars().all()}
    
    def create_provenance_jsonb(self, fields: dict[str, ProvenanceType]) -> dict:
        """Create JSONB provenance mapping for embedding in records."""
        return {
            field: {"type": prov_type.value, "timestamp": datetime.utcnow().isoformat()}
            for field, prov_type in fields.items()
        }
</action>
<acceptance_criteria>
- `cosmos/ingestion/provenance.py` has ProvenanceTracker with record_field, record_fields_batch, get_provenance, create_provenance_jsonb
- ProvenanceType enum with 5 values: identified, discovered, verified, user_provided, inferred
- Batch insert for efficiency
- create_provenance_jsonb returns JSONB-ready dict for embedding in records
</acceptance_criteria>

### Task 8: Create Exceptions and Pipeline Orchestrator
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-25, D-26, D-27, D-28, D-29, D-30)
  - cosmos/scheduler/checkpoints.py (CheckpointModel)
</read_first>
<action>
Create `cosmos/ingestion/exceptions.py`:

```python
class IngestionError(Exception):
    """Base exception for ingestion errors."""
    pass

class RateLimitExceededError(IngestionError):
    """Raised when rate limit is exceeded and cannot be adapted."""
    pass

class AdapterNotFoundError(IngestionError):
    """Raised when no adapter is registered for a source."""
    pass

class ValidationError(IngestionError):
    """Raised when record validation fails."""
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__(f"Validation failed: {', '.join(errors)}")

class CheckpointError(IngestionError):
    """Raised when checkpoint operations fail."""
    pass

class RawStorageError(IngestionError):
    """Raised when raw storage operations fail."""
    pass
```

Create `cosmos/ingestion/pipeline.py`:

```python
from typing import AsyncIterator, Optional
from datetime import datetime
import structlog

from cosmos.ingestion.protocol import SourceAdapter, SourceMetadata, SourceRecord
from cosmos.ingestion.registry import create_adapter, list_registered_adapters
from cosmos.ingestion.checkpoints import IngestionCheckpointManager
from cosmos.ingestion.provenance import ProvenanceTracker, ProvenanceType
from cosmos.ingestion.exceptions import *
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
            result = await db.execute(
                select(Source.id).where(Source.enabled == "true")
            )
            return [row[0] for row in result.fetchall()]
    
    async def _ingest_source(self, source_id: str, dry_run: bool, limit: Optional[int]) -> dict:
        # Get source config
        async for db in get_db():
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
                await adapter.rate_limiter.wait_for_token()
                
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
                
                # Check duplicate
                if await self._is_duplicate(parsed, content_hash):
                    stats["duplicates"] += 1
                    continue
                
                # Store
                if not dry_run:
                    await self._store_record(source_id, parsed, content_hash, metadata, provenance_tracker)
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
    
    async def _is_duplicate(self, parsed: dict, content_hash: str) -> bool:
        # Check by content hash
        async for db in get_db():
            # Check Publication
            if "doi" in parsed or "arxiv_id" in parsed:
                result = await db.execute(
                    select(Publication).where(Publication.id.in_([parsed.get("doi"), parsed.get("arxiv_id")]))
                )
                if result.scalar_one_or_none():
                    return True
            
            # Check Observation by content hash (would need hash column)
            # For now, skip - dedup handled by unique constraints
        return False
    
    async def _store_record(
        self,
        source_id: str,
        parsed: dict,
        content_hash: str,
        metadata,
        provenance_tracker: ProvenanceTracker,
    ) -> None:
        # Determine if Publication or Observation
        if "abstract" in parsed or "categories" in parsed:
            await self._store_publication(source_id, parsed, content_hash, metadata, provenance_tracker)
        else:
            await self._store_observation(source_id, parsed, content_hash, metadata, provenance_tracker)
    
    async def _store_publication(self, source_id: str, parsed: dict, content_hash: str, metadata, provenance_tracker: ProvenanceTracker):
        async for db in get_db():
            pub = Publication(
                id=parsed.get("doi") or parsed.get("arxiv_id") or metadata.record_id,
                source_id=source_id,
                title=parsed.get("title", ""),
                authors=parsed.get("authors", []),
                abstract=parsed.get("abstract"),
                categories=parsed.get("categories", []),
                published_date=parsed.get("published_date") or metadata.published_date,
                doi=parsed.get("doi"),
                url=metadata.url,
                raw_metadata=metadata.raw_metadata or {},
                structured_extraction=parsed,
            )
            db.add(pub)
            
            # Record provenance
            provenance_json = provenance_tracker.create_provenance_jsonb({
                "title": ProvenanceType.IDENTIFIED,
                "authors": ProvenanceType.IDENTIFIED,
                "abstract": ProvenanceType.IDENTIFIED,
                "categories": ProvenanceType.IDENTIFIED,
                "published_date": ProvenanceType.IDENTIFIED,
                "doi": ProvenanceType.IDENTIFIED,
            })
            
            await db.commit()
    
    async def _store_observation(self, source_id: str, parsed: dict, content_hash: str, metadata, provenance_tracker: ProvenanceTracker):
        async for db in get_db():
            obs = Observation(
                id=metadata.record_id,
                source_id=source_id,
                object_name=parsed.get("object_name"),
                coordinates=parsed.get("coordinates"),
                observation_date=parsed.get("observation_date") or metadata.published_date or datetime.utcnow(),
                instrument=parsed.get("instrument"),
                wavelength=parsed.get("wavelength"),
                data_url=metadata.url,
                raw_data_path=f"raw/{source_id}/{datetime.utcnow().strftime('%Y-%m-%d')}/{content_hash}.parquet",
                metadata=parsed.get("metadata", {}),
                processed="true",
            )
            db.add(obs)
            
            # Record provenance
            provenance_json = provenance_tracker.create_provenance_jsonb({
                "object_name": ProvenanceType.IDENTIFIED,
                "coordinates": ProvenanceType.IDENTIFIED,
                "observation_date": ProvenanceType.IDENTIFIED,
                "instrument": ProvenanceType.IDENTIFIED,
            })
            
            await db.commit()
</action>
<acceptance_criteria>
- `cosmos/ingestion/exceptions.py` has 5 exception classes
- `cosmos/ingestion/pipeline.py` has IngestionPipeline with run_ingestion, _ingest_source, _store_record
- Uses adapter from registry, checkpoint manager, provenance tracker
- Handles both Publication and Observation storage
- Records provenance for each field
- Dry-run mode supported
</acceptance_criteria>

### Task 9: Update Config and Dependencies
<read_first>
  - cosmos/config.py
  - pyproject.toml
</read_first>
<action>
Update `cosmos/config.py` - add to IngestionSettings:
```python
class IngestionSettings(BaseSettings):
    nasa_api_key: Optional[str] = None
    ads_api_token: Optional[str] = None
    rate_limit_default_rpm: int = 1000
    request_timeout_seconds: int = 30
    max_retries: int = 3
    backoff_factor: float = 1.5
    batch_size: int = 100
    checkpoint_interval_seconds: int = 30
    raw_storage_path: str = "data/raw"
    manifest_compression: str = "snappy"  # or "zstd"
    
    model_config = SettingsConfigDict(env_prefix="INGEST_")
```

Update `pyproject.toml` dependencies:
```toml
dependencies = [
    ...
    "xxhash==3.4.*",
    "tenacity==8.3.*",
    ...
]
```
</action>
<acceptance_criteria>
- `cosmos/config.py` IngestionSettings has all new fields
- `pyproject.toml` includes xxhash and tenacity
- `uv sync` completes without errors
</acceptance_criteria>

### Task 10: Create Ingestion CLI Commands
<read_first>
  - cosmos/cli.py
</read_first>
<action>
Update `cosmos/cli.py` - add ingest commands:

```python
@cli.group()
def ingest():
    """Data ingestion commands."""
    pass

@ingest.command()
@click.option("--source", help="Specific source to ingest (default: all enabled)")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
@click.option("--limit", type=int, help="Limit records per source")
@click.option("--reset-checkpoint", is_flag=True, help="Clear checkpoint and start fresh")
def run(source: str, dry_run: bool, limit: int, reset_checkpoint: bool):
    """Run ingestion for specified source(s)."""
    async def _run():
        await init_db()
        pipeline = IngestionPipeline()
        
        source_ids = [source] if source else None
        
        if reset_checkpoint and source:
            from cosmos.ingestion.checkpoints import IngestionCheckpointManager
            manager = IngestionCheckpointManager(source)
            await manager.clear_checkpoint(source)
            console.print(f"[yellow]Checkpoint cleared for {source}[/yellow]")
        
        results = await pipeline.run_ingestion(source_ids=source_ids, dry_run=dry_run, limit=limit)
        
        table = Table(title="Ingestion Results")
        table.add_column("Source", style="cyan")
        table.add_column("Status", style="white")
        table.add_column("Fetched", style="white")
        table.add_column("Stored", style="white")
        table.add_column("Duplicates", style="white")
        table.add_column("Errors", style="red")
        
        for src, result in results.items():
            status_color = "green" if result.get("status") == "completed" else "red"
            table.add_row(
                src,
                f"[{status_color}]{result.get('status', 'unknown')}[/{status_color}]",
                str(result.get("fetched", 0)),
                str(result.get("stored", 0)),
                str(result.get("duplicates", 0)),
                str(result.get("errors", 0)),
            )
        
        console.print(table)
    
    asyncio.run(_run())

@ingest.command()
@click.option("--source", required=True, help="Source to check")
def checkpoint(source: str):
    """Show checkpoint status for a source."""
    async def _checkpoint():
        from cosmos.ingestion.checkpoints import IngestionCheckpointManager
        manager = IngestionCheckpointManager(source)
        cp = await manager.get_checkpoint(source)
        
        if cp:
            console.print(f"[green]Checkpoint found for {source}[/green]")
            console.print(f"  Last record: {cp.last_record_id}")
            console.print(f"  Last timestamp: {cp.last_timestamp}")
            console.print(f"  Batch offset: {cp.batch_offset}")
            console.print(f"  Records in batch: {cp.records_in_batch}")
            console.print(f"  Updated: {cp.updated_at}")
        else:
            console.print(f"[yellow]No checkpoint found for {source}[/yellow]")
    
    asyncio.run(_checkpoint())

@ingest.command()
@click.option("--source", required=True, help="Source to check")
def health(source: str):
    """Check health of a source adapter."""
    async def _health():
        adapter = await create_adapter(source, {})
        health = await adapter.health_check()
        
        console.print(f"[cyan]Health check for {source}[/cyan]")
        for key, value in health.items():
            console.print(f"  {key}: {value}")
        
        await adapter.close()
    
    asyncio.run(_health())
```
</action>
<acceptance_criteria>
- `cosmos/cli.py` has ingest subcommand group with run, checkpoint, health commands
- `ingest run` supports --source, --dry-run, --limit, --reset-checkpoint
- `ingest checkpoint` shows checkpoint details
- `ingest health` runs adapter health_check()
- Uses rich Table for results display
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.cli ingest --source nasa_ads --dry-run` shows metadata discovery working
- `python -m cosmos.cli ingest --all` completes all 7 sources in < 15 min
- Rate limits respected: no 429 errors in 24h test run
- Raw files preserved with manifest (source/date/hash.parquet)
- Incremental sync: second run fetches only new records
- Checkpoint recovery: interrupt mid-run, resume from last checkpoint
- Unified data model: Publication + Observation queryable via SQL

## Must Haves (Goal-Backward Verification)
- [ ] SourceAdapter protocol with fetch_metadata, fetch_data, parse, validate, health_check
- [ ] AbstractBaseAdapter with RetryMixin, RateLimitMixin, CheckpointMixin, RawPreservationMixin
- [ ] 7 concrete adapters registered via @register_adapter decorator
- [ ] AdaptiveTokenBucket: starts 50% limit, +10% per 10 successes, -90% on 429, -50% on errors
- [ ] IngestionCheckpointManager: per-source per-batch (100 records/30s) with resume offset
- [ ] RawStorage: Parquet + xxh3 manifest at data/raw/{source}/{date}/
- [ ] ProvenanceTracker: 5 types (identified/discovered/verified/user_provided/inferred)
- [ ] IngestionPipeline: runs all sources, handles dry-run, checkpoint resume, graceful degradation
- [ ] CLI: ingest run/checkpoint/health commands with rich output