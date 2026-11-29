---
wave: 2
depends_on: ["02-ingestion-01"]
files_modified:
  - "cosmos/ingestion/adapters/nasa_ads.py"
  - "cosmos/ingestion/adapters/arxiv.py"
  - "cosmos/ingestion/adapters/__init__.py"
  - "cosmos/ingestion/parsers/xml_parser.py"
  - "cosmos/ingestion/parsers/json_parser.py"
  - "cosmos/config.py" (add NASA/ADS specific settings)
autonomous: true
requirements: [INGEST-01, INGEST-02, INGEST-03, INGEST-04, INGEST-05, INGEST-06, INGEST-07]
---

# Plan: 02-ingestion-02 — NASA ADS + arXiv Adapters

## Objective
Implement NASA ADS and arXiv adapters with metadata discovery, incremental paper fetching, XML/JSON parsing, unified Publication model. Both adapters use the framework from Plan 01.

## Tasks

### Task 1: Create XML Parser for ADS/arXiv
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-25)
  - cosmos/ingestion/base.py (AbstractBaseAdapter)
</read_first>
<action>
Create `cosmos/ingestion/parsers/xml_parser.py`:

```python
import xml.etree.ElementTree as ET
from typing import Optional
import httpx
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class XMLParser:
    """Parser for XML-based APIs (NASA ADS, arXiv)."""
    
    @staticmethod
    def parse_ads_response(xml_content: bytes) -> list[dict]:
        """Parse NASA ADS XML response into list of publication metadata."""
        root = ET.fromstring(xml_content)
        records = []
        
        for doc in root.findall(".//doc"):
            record = {}
            for field in doc.findall("str"):
                name = field.get("name")
                if name:
                    record[name] = field.text
            for field in doc.findall("arr"):
                name = field.get("name")
                if name:
                    record[name] = [str.text for str in field.findall("str")]
            
            # Extract key fields
            records.append({
                "record_id": record.get("bibcode", ""),
                "title": record.get("title", [""])[0] if isinstance(record.get("title"), list) else record.get("title", ""),
                "authors": record.get("author", []),
                "abstract": record.get("abstract", ""),
                "categories": record.get("keyword", []),
                "published_date": record.get("pubdate", ""),
                "doi": record.get("doi", [""])[0] if isinstance(record.get("doi"), list) else record.get("doi", ""),
                "url": f"https://ui.adsabs.harvard.edu/abs/{record.get('bibcode', '')}/abstract",
                "raw_metadata": record,
            })
        
        return records
    
    @staticmethod
    def parse_arxiv_response(xml_content: bytes) -> list[dict]:
        """Parse arXiv Atom/XML response into list of publication metadata."""
        # arXiv uses Atom format with namespaces
        namespaces = {
            "atom": "http://www.w3.org/2005/Atom",
            "arxiv": "http://arxiv.org/schemas/atom",
        }
        root = ET.fromstring(xml_content)
        records = []
        
        for entry in root.findall("atom:entry", namespaces):
            record = {}
            record["record_id"] = entry.find("atom:id", namespaces).text.split("/")[-1]
            record["title"] = entry.find("atom:title", namespaces).text.strip()
            record["authors"] = [
                author.find("atom:name", namespaces).text
                for author in entry.findall("atom:author", namespaces)
            ]
            record["abstract"] = entry.find("atom:summary", namespaces).text.strip()
            record["categories"] = [
                cat.get("term") for cat in entry.findall("atom:category", namespaces)
            ]
            record["published_date"] = entry.find("atom:published", namespaces).text
            record["updated_date"] = entry.find("atom:updated", namespaces).text
            
            # arXiv-specific fields
            arxiv_doi = entry.find("arxiv:doi", namespaces)
            record["doi"] = arxiv_doi.text if arxiv_doi is not None else None
            
            record["url"] = entry.find("atom:id", namespaces).text
            record["raw_metadata"] = {k: v for k, v in record.items() if k != "raw_metadata"}
            
            records.append(record)
        
        return records
    
    @staticmethod
    def parse_generic_xml(xml_content: bytes, xpath: str, field_mapping: dict) -> list[dict]:
        """Generic XML parser with configurable field mapping."""
        root = ET.fromstring(xml_content)
        records = []
        
        for elem in root.findall(xpath):
            record = {}
            for field_name, field_xpath in field_mapping.items():
                found = elem.find(field_xpath)
                if found is not None:
                    record[field_name] = found.text
            records.append(record)
        
        return records
</action>
<acceptance_criteria>
- `cosmos/ingestion/parsers/xml_parser.py` has XMLParser class
- parse_ads_response extracts bibcode, title, authors, abstract, categories, pubdate, doi
- parse_arxiv_response handles Atom namespace, extracts arxiv:id, authors, summary, categories, published, doi
- Both return normalized dicts matching Publication model fields
</acceptance_criteria>

### Task 2: Create NASA ADS Adapter
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02, D-04, D-07, D-25)
  - cosmos/ingestion/base.py (AbstractBaseAdapter)
  - cosmos/ingestion/parsers/xml_parser.py (XMLParser)
  - cosmos/config.py (IngestionSettings with nasa_api_key, ads_api_token)
</read_first>
<action>
Create `cosmos/ingestion/adapters/nasa_ads.py`:

```python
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
    """NASA ADS (Astrophysics Data System) adapter."""
    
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
        """Fetch a page of publication metadata from ADS."""
        if not self.api_key:
            raise ValueError("NASA ADS API key not configured")
        
        # Build query
        q_parts = ["database:astronomy"]
        if since:
            date_str = since.strftime("%Y-%m-%d")
            q_parts.append(f"pubdate:[{date_str} TO *]")
        
        # Add astronomy categories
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
                raise RateLimitExceededError("ADS rate limit exceeded")
            
            response.raise_for_status()
            
            # Parse XML response
            records = self.parser.parse_ads_response(response.content)
            
            # Convert to SourceMetadata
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
                raise RateLimitExceededError("ADS rate limit exceeded")
            self.on_error()
            raise
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        """Fetch full record from ADS."""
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
                raw_content=record["raw_metadata"].encode() if isinstance(record["raw_metadata"], str) else str(record["raw_metadata"]).encode(),
                content_hash="",  # Will be computed by raw storage
                fetched_at=datetime.utcnow(),
            )
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                self.on_rate_limit()
                raise RateLimitExceededError("ADS rate limit exceeded")
            self.on_error()
            raise
    
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        """Parse ADS record into unified Publication format."""
        data = raw_record.data
        
        # Handle authors - ADS returns list of strings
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
        """Check ADS API health."""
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
</action>
<acceptance_criteria>
- `cosmos/ingestion/adapters/nasa_ads.py` has NasaAdsAdapter class registered with @register_adapter("nasa_ads")
- Inherits from AbstractBaseAdapter, uses XMLParser
- fetch_metadata_page queries ADS API with proper parameters (astro-ph, gr-qc, hep-th, physics.space-ph)
- fetch_record gets full record by bibcode
- parse_record normalizes to Publication fields
- validate_record checks title, authors, pubdate
- health_check returns status + rate_limit_remaining
- Uses adaptive rate limiter from base class
</acceptance_criteria>

### Task 3: Create arXiv Adapter
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02, D-04, D-07, D-25)
  - cosmos/ingestion/base.py (AbstractBaseAdapter)
  - cosmos/ingestion/parsers/xml_parser.py (XMLParser)
</read_first>
<action>
Create `cosmos/ingestion/adapters/arxiv.py`:

```python
import httpx
from datetime import datetime
from typing import AsyncIterator, Optional
import structlog
import urllib.parse

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.parsers.xml_parser import XMLParser
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("arxiv")
class ArxivAdapter(AbstractBaseAdapter):
    """arXiv preprint server adapter."""
    
    BASE_URL = "http://export.arxiv.org/api/query"
    
    # arXiv categories to monitor
    CATEGORIES = [
        "astro-ph",      # Astrophysics
        "astro-ph.CO",   # Cosmology
        "astro-ph.EP",   # Earth and Planetary Astrophysics
        "astro-ph.GA",   # Astrophysics of Galaxies
        "astro-ph.HE",   # High Energy Astrophysics
        "astro-ph.IM",   # Instrumentation and Methods
        "astro-ph.SR",   # Solar and Stellar Astrophysics
        "gr-qc",         # General Relativity
        "hep-th",        # High Energy Physics - Theory
        "physics.space-ph",  # Space Physics
    ]
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.parser = XMLParser()
        # arXiv is rate limited to 1 request per 3 seconds
        self.rate_limiter = AdaptiveTokenBucket(
            initial_rate=10,  # ~10 rpm = 1 per 6 seconds (conservative)
            max_rate=20,      # max 20 rpm = 1 per 3 seconds
        )
    
    @property
    def source_name(self) -> str:
        return "arXiv"
    
    def _build_query(self, since: Optional[datetime] = None) -> str:
        """Build arXiv API query string."""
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
        """Fetch a page of publication metadata from arXiv."""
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
        
        # arXiv requires minimum 3 seconds between requests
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
                raise RateLimitExceededError("arXiv rate limit exceeded")
            
            response.raise_for_status()
            
            # Parse Atom/XML response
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
                raise RateLimitExceededError("arXiv rate limit exceeded")
            self.on_error()
            raise
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        """Fetch full record from arXiv by ID."""
        # arXiv ID format: YYMM.NNNNN or arxiv:YYMM.NNNNN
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
                raise RateLimitExceededError("arXiv rate limit exceeded")
            self.on_error()
            raise
    
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        """Parse arXiv record into unified Publication format."""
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
        """Check arXiv API health."""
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
</action>
<acceptance_criteria>
- `cosmos/ingestion/adapters/arxiv.py` has ArxivAdapter class registered with @register_adapter("arxiv")
- Monitors 11 arXiv categories (astro-ph.*, gr-qc, hep-th, physics.space-ph)
- Respects 3-second minimum between requests
- fetch_metadata_page queries with category OR logic + date range
- fetch_record gets full record by arXiv ID
- parse_record normalizes to Publication fields
- validate_record checks title, authors, categories
- health_check returns status + rate_limit_remaining
</acceptance_criteria>

### Task 4: Create Adapter Init and Update Config
<read_first>
  - cosmos/ingestion/adapters/__init__.py
  - cosmos/config.py
</read_first>
<action>
Update `cosmos/ingestion/adapters/__init__.py`:

```python
"""Ingestion adapters for COSMOS INTELLIGENCE."""

# Import all adapters to register them
from cosmos.ingestion.adapters.nasa_ads import NasaAdsAdapter
from cosmos.ingestion.adapters.arxiv import ArxivAdapter
# Future adapters will be imported here:
# from cosmos.ingestion.adapters.exoplanet_archive import ExoplanetArchiveAdapter
# from cosmos.ingestion.adapters.mast import MastAdapter
# from cosmos.ingestion.adapters.jpl_horizons import JplHorizonsAdapter
# from cosmos.ingestion.adapters.gaia_archive import GaiaArchiveAdapter
# from cosmos.ingestion.adapters.noaa_swpc import NoaaSwpcAdapter

__all__ = [
    "NasaAdsAdapter",
    "ArxivAdapter",
]
```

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
    manifest_compression: str = "snappy"
    
    model_config = SettingsConfigDict(env_prefix="INGEST_")
```
</action>
<acceptance_criteria>
- `cosmos/ingestion/adapters/__init__.py` imports and exports both adapters
- Adapters auto-register via @register_adador decorator on import
- Config has nasa_api_key/ads_api_token in IngestionSettings
</acceptance_criteria>

### Task 5: Create JSON Parser for Future Use
<read_first>
  - cosmos/ingestion/parsers/xml_parser.py
</read_first>
<action>
Create `cosmos/ingestion/parsers/json_parser.py`:

```python
import json
from typing import Any
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class JSONParser:
    """Parser for JSON-based APIs (Exoplanet Archive, MAST, JPL Horizons, NOAA)."""
    
    @staticmethod
    def parse_json_response(content: bytes) -> list[dict]:
        """Parse JSON response into list of records."""
        data = json.loads(content.decode("utf-8"))
        
        # Handle different JSON structures
        if isinstance(data, list):
            return data
        elif isinstance(data, dict):
            # Common patterns: {"data": [...], "results": [...], "records": [...]}
            for key in ["data", "results", "records", "items", "objects"]:
                if key in data and isinstance(data[key], list):
                    return data[key]
            # Single record
            return [data]
        return []
    
    @staticmethod
    def extract_fields(records: list[dict], field_mapping: dict[str, str]) -> list[dict]:
        """Extract and rename fields from records."""
        result = []
        for record in records:
            extracted = {}
            for target_field, source_field in field_mapping.items():
                # Support nested fields with dot notation
                value = record
                for part in source_field.split("."):
                    if isinstance(value, dict):
                        value = value.get(part)
                    else:
                        value = None
                        break
                extracted[target_field] = value
            result.append(extracted)
        return result
    
    @staticmethod
    def flatten_record(record: dict, parent_key: str = "", sep: str = ".") -> dict:
        """Flatten nested dictionary."""
        items = []
        for k, v in record.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(JSONParser.flatten_record(v, new_key, sep=sep).items())
            else:
                items.append((new_key, v))
        return dict(items)
</action>
<acceptance_criteria>
- `cosmos/ingestion/parsers/json_parser.py` has JSONParser class
- parse_json_response handles list, dict with data/results/records keys
- extract_fields supports dot notation for nested fields
- flatten_record flattens nested dicts with configurable separator
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.cli ingest --source nasa_ads --dry-run` discovers papers from ADS
- `python -m cosmos.cli ingest --source arxiv --dry-run` discovers papers from arXiv
- Both adapters respect rate limits (ADS: configurable, arXiv: 3+ seconds)
- Metadata includes: title, authors, abstract, categories, publication date, DOI, URL
- Raw responses preserved in Parquet with xxh3 manifest
- Checkpoints saved every 100 records
- Provenance tracked for each field (identified)

## Must Haves (Goal-Backward Verification)
- [ ] NasaAdsAdapter registered, queries ADS API with astro-ph/gr-qc/hep-th/physics.space-ph
- [ ] ArxivAdapter registered, monitors 11 arXiv categories with 3.1s delay
- [ ] Both inherit AbstractBaseAdapter, use XMLParser
- [ ] Metadata discovery works with date range filtering
- [ ] Raw responses preserved in Parquet + xxh3 manifest
- [ ] Checkpoints saved every 100 records with resume offset
- [ ] Provenance tracked as "identified" for all source fields
- [ ] Rate limiting: ADS adaptive, arXiv 3.1s minimum delay
- [ ] Health checks return status + rate_limit_remaining