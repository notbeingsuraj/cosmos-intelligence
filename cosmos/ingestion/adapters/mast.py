"""MAST adapter."""

import httpx
from datetime import datetime
from typing import AsyncIterator, Optional

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.parsers.json_parser import JSONParser
from cosmos.ingestion.parsers.fits_parser import FITSParser
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("mast")
class MastAdapter(AbstractBaseAdapter):
    BASE_URL = "https://mast.stsci.edu/api/v0.1"
    
    MISSIONS = [
        "HST", "JWST", "TESS", "KEPLER", "K2", "GALEX", "FUSE", "IUE", "EUVE",
    ]
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.parser = JSONParser()
        self.fits_parser = FITSParser()
        self.missions = config.get("missions", self.MISSIONS)
        self.rate_limiter = AdaptiveTokenBucket(initial_rate=100, max_rate=200)
    
    @property
    def source_name(self) -> str:
        return "MAST"
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        
        query = {
            "service": "Mast.Caom.Filtered",
            "params": {
                "columns": "obs_id,target_name,ra,dec,instrument_name,filters,obs_collection,t_min,t_max,dataproduct_type,proposal_id",
                "filters": [{"paramName": "obs_collection", "values": self.missions}],
            }
        }
        
        if since:
            date_str = since.strftime("%Y-%m-%d")
            query["params"]["filters"].append({
                "paramName": "t_min",
                "values": [date_str],
            })
        
        params = {
            "request": query,
            "format": "json",
            "pagesize": self.config.get("batch_size", 100),
            "page": page,
        }
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request(
                "POST",
                f"{self.BASE_URL}/Mast.Caom.Filtered",
                json=params,
            )
            self.on_success()
            response.raise_for_status()
            
            data = response.json()
            records = data.get("data", [])
            
            metadata_list = []
            for record in records:
                if not record.get("obs_id"):
                    continue
                
                metadata_list.append(SourceMetadata(
                    record_id=record["obs_id"],
                    title=f"{record.get('target_name', 'Unknown')} ({record.get('obs_collection', '')})",
                    published_date=record.get("t_min"),
                    categories=[record.get("dataproduct_type", "observation")],
                    url=f"https://mast.stsci.edu/search/ui/#/{record.get('obs_id')}",
                    raw_metadata=record,
                ))
            
            return metadata_list
            
        except httpx.HTTPStatusError as e:
            self.on_error()
            raise
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        query = {
            "service": "Mast.Caom.Filtered",
            "params": {
                "columns": "*",
                "filters": [{"paramName": "obs_id", "values": [record_id]}],
            }
        }
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request(
                "POST",
                f"{self.BASE_URL}/Mast.Caom.Filtered",
                json={"request": query, "format": "json"},
            )
            self.on_success()
            response.raise_for_status()
            
            data = response.json()
            records = data.get("data", [])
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
    
    async def _fetch_fits_data(self, record_id: str) -> bytes:
        query = {
            "service": "Mast.Caom.Products",
            "params": {
                "obs_id": record_id,
                "columns": "dataURI,description,dataproduct_type,calib_level",
                "filters": [{"paramName": "obs_id", "values": [record_id]}],
            }
        }
        
        response = await self._make_request(
            "POST",
            f"{self.BASE_URL}/Mast.Caom.Products",
            json={"request": query, "format": "json"},
        )
        response.raise_for_status()
        
        data = response.json()
        products = data.get("data", [])
        
        for product in products:
            if product.get("dataURI", "").endswith(".fits"):
                fits_url = f"https://mast.stsci.edu{product['dataURI']}"
                response = await self.client.get(fits_url)
                response.raise_for_status()
                return response.content
        
        return b""
    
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
        
        fits_metadata = {}
        fits_data = await self._fetch_fits_data(data.get("obs_id", ""))
        if fits_data:
            fits_info = self.fits_parser.get_fits_info(fits_data)
            fits_metadata["fits_info"] = fits_info
            
            if "lightcurve" in str(fits_info).lower():
                lc_data = self.fits_parser.parse_light_curve(fits_data)
                fits_metadata["light_curve"] = lc_data
        
        return {
            "object_name": data.get("target_name"),
            "coordinates": coordinates,
            "observation_date": data.get("t_min"),
            "instrument": data.get("instrument_name"),
            "wavelength": data.get("filters"),
            "metadata": {
                "obs_collection": data.get("obs_collection"),
                "dataproduct_type": data.get("dataproduct_type"),
                "proposal_id": data.get("proposal_id"),
                "filters": data.get("filters"),
                "calib_level": data.get("calib_level"),
                **fits_metadata,
            },
        }
    
    async def _validate_record(self, parsed_data: dict) -> tuple[bool, list[str]]:
        errors = []
        
        if not parsed_data.get("object_name"):
            errors.append("Missing target name")
        
        if not parsed_data.get("coordinates"):
            errors.append("Missing coordinates")
        
        return len(errors) == 0, errors
    
    async def health_check(self) -> dict:
        try:
            await self.acquire_rate_limit()
            response = await self._make_request(
                "POST",
                f"{self.BASE_URL}/Mast.Caom.Filtered",
                json={"request": {"service": "Mast.Caom.Filtered", "params": {"columns": "obs_id", "filters": [], "pagesize": 1}}, "format": "json"},
            )
            if response.status_code == 200:
                return {
                    "status": "healthy",
                    "rate_limit_remaining": self.rate_limiter.available(),
                }
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
        return {"status": "unhealthy"}