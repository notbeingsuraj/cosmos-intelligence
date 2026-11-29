"""Protocol definitions for ingestion adapters."""

from typing import Protocol, AsyncIterator, Optional, Any
from dataclasses import dataclass
from datetime import datetime


@dataclass
class SourceMetadata:
    """Lightweight metadata for record discovery."""
    record_id: str
    title: Optional[str] = None
    published_date: Optional[datetime] = None
    categories: list[str] = None
    url: Optional[str] = None
    raw_metadata: dict = None


@dataclass
class SourceRecord:
    """Full record with raw content."""
    record_id: str
    data: dict
    raw_content: bytes
    content_hash: str
    fetched_at: datetime


class SourceAdapter(Protocol):
    """Protocol for all source adapters."""
    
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