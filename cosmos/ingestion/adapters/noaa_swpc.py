"""NOAA SWPC adapter."""

import httpx
from datetime import datetime
from typing import AsyncIterator, Optional

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.parsers.csv_parser import CSVParser
from cosmos.ingestion.parsers.json_parser import JSONParser
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("noaa_swpc")
class NoaaSwpcAdapter(AbstractBaseAdapter):
    BASE_URL = "https://services.swpc.noaa.gov"
    
    PRODUCTS = {
        "solar_wind": "/products/solar-wind/solar-wind.json",
        "kp_index": "/products/noaa-k-index.json",
        "ap_index": "/products/ap-index.json",
        "xray_flux": "/products/goes/xray-flux.json",
        "proton_flux": "/products/goes/proton-flux.json",
        "ace_mag": "/products/ace/mag.json",
        "ace_swepam": "/products/ace/swepam.json",
    }
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.csv_parser = CSVParser()
        self.json_parser = JSONParser()
        self.products = config.get("products", list(self.PRODUCTS.keys()))
        self.rate_limiter = AdaptiveTokenBucket(initial_rate=120, max_rate=240)
    
    @property
    def source_name(self) -> str:
        return "NOAA SWPC"
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        metadata_list = []
        
        for product in self.products:
            metadata_list.append(SourceMetadata(
                record_id=f"swpc_{product}",
                title=f"NOAA SWPC: {product.replace('_', ' ').title()}",
                published_date=datetime.utcnow(),
                categories=["space_weather", product],
                url=f"{self.BASE_URL}{self.PRODUCTS[product]}",
                raw_metadata={"product": product, "source": "NOAA SWPC"},
            ))
        
        return metadata_list
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        product = record_id.replace("swpc_", "")
        
        if product not in self.PRODUCTS:
            raise ValueError(f"Unknown product: {product}")
        
        url = f"{self.BASE_URL}{self.PRODUCTS[product]}"
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request("GET", url)
            self.on_success()
            response.raise_for_status()
            
            if product in ["solar_wind", "kp_index", "ap_index", "xray_flux", "proton_flux"]:
                records = self.json_parser.parse_json_response(response.content)
            else:
                records = self.csv_parser.parse_noaa_swpc(response.content)
            
            return SourceRecord(
                record_id=record_id,
                data={"product": product, "records": records},
                raw_content=response.content,
                content_hash="",
                fetched_at=datetime.utcnow(),
            )
            
        except httpx.HTTPStatusError as e:
            self.on_error()
            raise
    
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        data = raw_record.data
        product = data.get("product", "")
        records = data.get("records", [])
        
        observations = []
        for rec in records:
            timestamp = rec.get("time_tag") or rec.get("time") or rec.get("datetime")
            if timestamp:
                try:
                    obs_time = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                except (ValueError, TypeError):
                    obs_time = datetime.utcnow()
            else:
                obs_time = datetime.utcnow()
            
            observations.append({
                "timestamp": obs_time.isoformat(),
                "data": rec,
            })
        
        return {
            "object_name": f"Space Weather: {product}",
            "coordinates": None,
            "observation_date": datetime.utcnow(),
            "instrument": "NOAA SWPC",
            "wavelength": "multi",
            "metadata": {
                "product": product,
                "source": "NOAA SWPC",
                "observations": observations,
                "observation_count": len(observations),
            },
        }
    
    async def _validate_record(self, parsed_data: dict) -> tuple[bool, list[str]]:
        errors = []
        
        if not parsed_data.get("metadata", {}).get("observations"):
            errors.append("No observations in data")
        
        return len(errors) == 0, errors
    
    async def health_check(self) -> dict:
        try:
            await self.acquire_rate_limit()
            response = await self._make_request("GET", f"{self.BASE_URL}{self.PRODUCTS['kp_index']}")
            if response.status_code == 200:
                return {"status": "healthy", "rate_limit_remaining": self.rate_limiter.available()}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
        return {"status": "unhealthy"}