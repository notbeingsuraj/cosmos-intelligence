"""NASA ADS adapter."""

import httpx
from datetime import datetime
from typing import AsyncIterator, Optional
import structlog

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.parsers.xml_parser import XMLParser
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("nasa_ads")
class NasaAdsAdapter(AbstractBaseAdapter):
    BASE_URL = "https://api.adsabs.harvard.edu/v1"
    SEARCH_ENDPOINT = "/search/query"
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.api_key = config.get("nasa_api_key") or config.get("ads_api_token") or settings.ingestion.nasa_api_key
        self.parser = XMLParser()
        
        if not self.api_key:
            logger.warning("nasa_ads_no_api_key", source_id=source_id)
    
    @property
    def source_name(self) -> str:
        return "NASA ADS"
    
    def _get_headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/xml",
        }
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        if not self.api_key:
            raise ValueError("NASA ADS API key not configured")
        
        q_parts = ["database:astronomy"]
        if since:
            date_str = since.strftime("%Y-%m-%d")
            q_parts.append(f"pubdate:[{date_str} TO *]")
        
        q_parts.append("(astro-ph OR gr-qc OR hep-th OR physics.space-ph)")
        
        params = {
            "q": " ".join(q_parts),
            "fl": "bibcode,title,author,abstract,keyword,pubdate,doi",
            "rows": min(self.config.get("batch_size", 100), 200),
            "start": (page - 1) * self.config.get("batch_size", 100),
            "sort": "pubdate desc",
        }
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request(
                "GET",
                f"{self.BASE_URL}{self.SEARCH_ENDPOINT}",
                params=params,
                headers=self._get_headers(),
            )
            self.on_success()
            
            if response.status_code == 429:
                self.on_rate_limit()
                from cosmos.ingestion.exceptions import RateLimitExceededError
                raise RateLimitExceededError("ADS rate limit exceeded")
            
            response.raise_for_status()
            
            records = self.parser.parse_ads_response(response.content)
            
            metadata_list = []
            for record in records:
                if not record["record_id"]:
                    continue
                
                try:
                    pub_date = datetime.strptime(record["published_date"], "%Y-%m-%d") if record["published_date"] else None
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
                raise RateLimitExceededError("ADS rate limit exceeded")
            self.on_error()
            raise
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        await self.acquire_rate_limit()
        
        params = {
            "q": f"bibcode:{record_id}",
            "fl": "bibcode,title,author,abstract,keyword,pubdate,doi,affiliation,citation_count,read_count",
        }
        
        try:
            response = await self._make_request(
                "GET",
                f"{self.BASE_URL}{self.SEARCH_ENDPOINT}",
                params=params,
                headers=self._get_headers(),
            )
            self.on_success()
            response.raise_for_status()
            
            records = self.parser.parse_ads_response(response.content)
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
                raise RateLimitExceededError("ADS rate limit exceeded")
            self.on_error()
            raise
    
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        data = raw_record.data
        
        authors = data.get("author", [])
        if isinstance(authors, str):
            authors = [authors]
        
        return {
            "title": data.get("title", [""])[0] if isinstance(data.get("title"), list) else data.get("title", ""),
            "authors": authors,
            "abstract": data.get("abstract", ""),
            "categories": data.get("keyword", []),
            "published_date": data.get("pubdate"),
            "doi": data.get("doi", [""])[0] if isinstance(data.get("doi"), list) else data.get("doi"),
            "affiliation": data.get("affiliation", []),
            "citation_count": data.get("citation_count", 0),
            "read_count": data.get("read_count", 0),
        }
    
    async def _validate_record(self, parsed_data: dict) -> tuple[bool, list[str]]:
        errors = []
        
        if not parsed_data.get("title"):
            errors.append("Missing title")
        
        if not parsed_data.get("authors"):
            errors.append("Missing authors")
        
        if not parsed_data.get("published_date"):
            errors.append("Missing publication date")
        
        return len(errors) == 0, errors
    
    async def health_check(self) -> dict:
        try:
            await self.acquire_rate_limit()
            response = await self._make_request(
                "GET",
                f"{self.BASE_URL}{self.SEARCH_ENDPOINT}",
                params={"q": "database:astronomy", "rows": 1},
                headers=self._get_headers(),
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