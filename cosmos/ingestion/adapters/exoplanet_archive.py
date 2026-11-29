"""NASA Exoplanet Archive adapter."""

import httpx
from datetime import datetime
from typing import AsyncIterator, Optional

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.parsers.json_parser import JSONParser
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("exoplanet_archive")
class ExoplanetArchiveAdapter(AbstractBaseAdapter):
    BASE_URL = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.parser = JSONParser()
        self.rate_limiter = AdaptiveTokenBucket(initial_rate=60, max_rate=120)
    
    @property
    def source_name(self) -> str:
        return "NASA Exoplanet Archive"
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        
        query_parts = [
            "SELECT pl_name, hostname, pl_orbper, pl_rade, pl_masse, pl_eqt,",
            "st_teff, st_rad, st_mass, sy_dist, disc_year, disc_facility,",
            "pl_tranmid, pl_trandur, pl_trandep, ra, dec",
            "FROM pscomppars",
        ]
        
        where_conditions = ["default_flag = 1"]
        if since:
            date_str = since.strftime("%Y-%m-%d")
            where_conditions.append(f"rowupdate >= '{date_str}'")
        
        query = " ".join(query_parts)
        if where_conditions:
            query += " WHERE " + " AND ".join(where_conditions)
        
        query += " ORDER BY rowupdate DESC"
        
        params = {
            "query": query,
            "format": "json",
            "maxrec": self.config.get("batch_size", 100),
            "offset": (page - 1) * self.config.get("batch_size", 100),
        }
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request("GET", self.BASE_URL, params=params)
            self.on_success()
            response.raise_for_status()
            
            records = self.parser.parse_json_response(response.content)
            
            metadata_list = []
            for record in records:
                if not record.get("pl_name"):
                    continue
                
                metadata_list.append(SourceMetadata(
                    record_id=record.get("pl_name", ""),
                    title=f"{record.get('pl_name', '')} ({record.get('hostname', '')})",
                    published_date=None,
                    categories=["exoplanet"],
                    url=f"https://exoplanetarchive.ipac.caltech.edu/overview/{record.get('pl_name', '')}",
                    raw_metadata=record,
                ))
            
            return metadata_list
            
        except httpx.HTTPStatusError as e:
            self.on_error()
            raise
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        query = f"SELECT * FROM pscomppars WHERE pl_name = '{record_id}'"
        
        params = {
            "query": query,
            "format": "json",
            "maxrec": 1,
        }
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request("GET", self.BASE_URL, params=params)
            self.on_success()
            response.raise_for_status()
            
            records = self.parser.parse_json_response(response.content)
            if not records:
                raise ValueError(f"Record not found: {record_id}")
            
            record = records[0]
            return SourceRecord(
                record_id=record_id,
                data=record,
                raw_content=str(record).encode(),
                content_hash="",
                fetched_at=datetime.utcnow(),
            )
            
        except httpx.HTTPStatusError as e:
            self.on_error()
            raise
    
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        data = raw_record.data
        
        coordinates = {}
        if data.get("ra") is not None and data.get("dec") is not None:
            coordinates = {
                "ra": data["ra"],
                "dec": data["dec"],
                "frame": "ICRS",
                "epoch": "J2000",
            }
        
        return {
            "object_name": data.get("pl_name"),
            "coordinates": coordinates,
            "observation_date": datetime.utcnow(),
            "instrument": data.get("disc_facility"),
            "wavelength": "optical",
            "metadata": {
                "hostname": data.get("hostname"),
                "orbital_period": data.get("pl_orbper"),
                "radius_earth": data.get("pl_rade"),
                "mass_earth": data.get("pl_masse"),
                "equilibrium_temp": data.get("pl_eqt"),
                "stellar_teff": data.get("st_teff"),
                "stellar_radius": data.get("st_rad"),
                "stellar_mass": data.get("st_mass"),
                "distance_pc": data.get("sy_dist"),
                "discovery_year": data.get("disc_year"),
                "discovery_facility": data.get("disc_facility"),
                "transit_midpoint": data.get("pl_tranmid"),
                "transit_duration": data.get("pl_trandur"),
                "transit_depth": data.get("pl_trandep"),
            },
        }
    
    async def _validate_record(self, parsed_data: dict) -> tuple[bool, list[str]]:
        errors = []
        
        if not parsed_data.get("object_name"):
            errors.append("Missing planet name")
        
        if not parsed_data.get("coordinates"):
            errors.append("Missing coordinates")
        
        return len(errors) == 0, errors
    
    async def health_check(self) -> dict:
        try:
            await self.acquire_rate_limit()
            response = await self._make_request(
                "GET",
                self.BASE_URL,
                params={"query": "SELECT TOP 1 pl_name FROM pscomppars", "format": "json"},
            )
            if response.status_code == 200:
                return {
                    "status": "healthy",
                    "rate_limit_remaining": self.rate_limiter.available(),
                }
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
        return {"status": "unhealthy"}