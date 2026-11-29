"""arXiv adapter."""

import httpx
from datetime import datetime
from typing import AsyncIterator, Optional
import asyncio

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.parsers.xml_parser import XMLParser
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("arxiv")
class ArxivAdapter(AbstractBaseAdapter):
    BASE_URL = "http://export.arxiv.org/api/query"
    
    CATEGORIES = [
        "astro-ph", "astro-ph.CO", "astro-ph.EP", "astro-ph.GA",
        "astro-ph.HE", "astro-ph.IM", "astro-ph.SR",
        "gr-qc", "hep-th", "physics.space-ph",
    ]
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.parser = XMLParser()
        self.rate_limiter = AdaptiveTokenBucket(
            initial_rate=10,
            max_rate=20,
        )
    
    @property
    def source_name(self) -> str:
        return "arXiv"
    
    def _build_query(self, since: Optional[datetime] = None) -> str:
        cat_query = " OR ".join(f"cat:{cat}" for cat in self.CATEGORIES)
        
        if since:
            date_str = since.strftime("%Y%m%d")
            return f"({cat_query}) AND submittedDate:[{date_str} TO *]"
        
        return cat_query
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        query = self._build_query(since)
        start = (page - 1) * self.config.get("batch_size", 100)
        max_results = self.config.get("batch_size", 100)
        
        params = {
            "search_query": query,
            "start": start,
            "max_results": max_results,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        
        await asyncio.sleep(3.1)
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request(
                "GET",
                self.BASE_URL,
                params=params,
            )
            self.on_success()
            
            if response.status_code == 429:
                self.on_rate_limit()
                from cosmos.ingestion.exceptions import RateLimitExceededError
                raise RateLimitExceededError("arXiv rate limit exceeded")
            
            response.raise_for_status()
            
            records = self.parser.parse_arxiv_response(response.content)
            
            metadata_list = []
            for record in records:
                if not record["record_id"]:
                    continue
                
                try:
                    pub_date = datetime.fromisoformat(record["published_date"].replace("Z", "+00:00"))
                except (ValueError, TypeError):
                    pub_date = None
                
                metadata_list.append(SourceMetadata(
                    record_id=record["record_id"],
                    title=record["title"],
                    published_date=pub_date,
                    categories=record["categories"],
                    url=record["url"],
                    raw_metadata=record["raw_metadata"],
                ))
            
            return metadata_list
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                self.on_rate_limit()
                from cosmos.ingestion.exceptions import RateLimitExceededError
                raise RateLimitExceededError("arXiv rate limit exceeded")
            self.on_error()
            raise
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        clean_id = record_id.replace("arxiv:", "")
        
        params = {
            "search_query": f"id:{clean_id}",
            "max_results": 1,
        }
        
        await asyncio.sleep(3.1)
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request(
                "GET",
                self.BASE_URL,
                params=params,
            )
            self.on_success()
            response.raise_for_status()
            
            records = self.parser.parse_arxiv_response(response.content)
            if not records:
                raise ValueError(f"Record not found: {record_id}")
            
            record = records[0]
            return SourceRecord(
                record_id=record_id,
                data=record,
                raw_content=str(record["raw_metadata"]).encode(),
                content_hash="",
                fetched_at=datetime.utcnow(),
            )
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                self.on_rate_limit()
                from cosmos.ingestion.exceptions import RateLimitExceededError
                raise RateLimitExceededError("arXiv rate limit exceeded")
            self.on_error()
            raise
    
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        data = raw_record.data
        
        return {
            "title": data.get("title", ""),
            "authors": data.get("authors", []),
            "abstract": data.get("abstract", ""),
            "categories": data.get("categories", []),
            "published_date": data.get("published_date"),
            "doi": data.get("doi"),
            "updated_date": data.get("updated_date"),
        }
    
    async def _validate_record(self, parsed_data: dict) -> tuple[bool, list[str]]:
        errors = []
        
        if not parsed_data.get("title"):
            errors.append("Missing title")
        
        if not parsed_data.get("authors"):
            errors.append("Missing authors")
        
        if not parsed_data.get("categories"):
            errors.append("Missing categories")
        
        return len(errors) == 0, errors
    
    async def health_check(self) -> dict:
        try:
            await asyncio.sleep(3.1)
            await self.acquire_rate_limit()
            response = await self._make_request(
                "GET",
                self.BASE_URL,
                params={"search_query": "cat:astro-ph", "max_results": 1},
            )
            
            if response.status_code == 200:
                return {
                    "status": "healthy",
                    "rate_limit_remaining": self.rate_limiter.available(),
                }
            else:
                return {"status": "degraded", "error": f"HTTP {response.status_code}"}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}