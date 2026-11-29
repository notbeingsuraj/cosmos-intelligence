"""JPL Horizons adapter."""

import httpx
from datetime import datetime, timedelta
from typing import AsyncIterator, Optional

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("jpl_horizons")
class JplHorizonsAdapter(AbstractBaseAdapter):
    BASE_URL = "https://ssd.jpl.nasa.gov/api/horizons.api"
    
    DEFAULT_OBJECTS = [
        "Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune",
        "Pluto", "Ceres", "Vesta", "Pallas", "Hygiea",
        "1P/Halley", "2P/Encke", "67P/Churyumov-Gerasimenko",
    ]
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.objects = config.get("objects", self.DEFAULT_OBJECTS)
        self.rate_limiter = AdaptiveTokenBucket(initial_rate=60, max_rate=120)
    
    @property
    def source_name(self) -> str:
        return "JPL Horizons"
    
    def _build_horizons_request(self, object_name: str, epochs: list[str]) -> str:
        return f"""!$$SOF
COMMAND='{object_name}'
EPHEM_TYPE='VECTORS'
CENTER='@0'
REF_PLANE='ECLIPTIC'
COORD_TYPE='GEOMETRIC'
OUT_UNITS='KM-S'
VEC_TABLE='2'
REF_SYSTEM='J2000'
CSV_FORMAT='YES'
TLIST='{",".join(epochs)}
!$$EOF"""
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        metadata_list = []
        
        for obj in self.objects:
            metadata_list.append(SourceMetadata(
                record_id=f"horizons_{obj.replace('/', '_').replace(' ', '_')}",
                title=f"JPL Horizons Ephemeris: {obj}",
                published_date=datetime.utcnow(),
                categories=["ephemeris", "solar_system"],
                url=f"https://ssd.jpl.nasa.gov/horizons/app.html#/object/{obj}",
                raw_metadata={"object": obj, "source": "JPL Horizons"},
            ))
        
        return metadata_list
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        obj = record_id.replace("horizons_", "").replace("_", "/").replace("_", " ")
        
        epochs = []
        base = datetime.utcnow()
        for i in range(0, 30):
            epochs.append((base + timedelta(days=i)).strftime("%Y-%m-%d"))
        
        request_body = self._build_horizons_request(obj, epochs)
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request(
                "POST",
                self.BASE_URL,
                data=request_body,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.on_success()
            response.raise_for_status()
            
            ephemeris_data = self._parse_horizons_output(response.text)
            
            return SourceRecord(
                record_id=record_id,
                data={"object": obj, "ephemeris": ephemeris_data},
                raw_content=response.text.encode(),
                content_hash="",
                fetched_at=datetime.utcnow(),
            )
            
        except httpx.HTTPStatusError as e:
            self.on_error()
            raise
    
    def _parse_horizons_output(self, text: str) -> list[dict]:
        lines = text.strip().split("\n")
        data_lines = []
        in_data = False
        
        for line in lines:
            if line.startswith("$$SOE"):
                in_data = True
                continue
            elif line.startswith("$$EOE"):
                break
            elif in_data and line.strip():
                data_lines.append(line)
        
        if not data_lines:
            return []
        
        import csv
        import io
        reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
        return list(reader)
    
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        data = raw_record.data
        obj = data.get("object", "")
        ephemeris = data.get("ephemeris", [])
        
        observations = []
        for eph in ephemeris:
            try:
                x = float(eph.get("X", 0))
                y = float(eph.get("Y", 0))
                z = float(eph.get("Z", 0))
                vx = float(eph.get("VX", 0))
                vy = float(eph.get("VY", 0))
                vz = float(eph.get("VZ", 0))
                
                ra = eph.get("RA")
                dec = eph.get("DEC")
                
                observations.append({
                    "datetime": eph.get("JDTDB") or eph.get("Calendar Date"),
                    "position": {"x": x, "y": y, "z": z},
                    "velocity": {"vx": vx, "vy": vy, "vz": vz},
                    "ra": ra,
                    "dec": dec,
                })
            except (ValueError, TypeError):
                continue
        
        return {
            "object_name": obj,
            "coordinates": {"ra": None, "dec": None, "frame": "ICRS", "epoch": "J2000"},
            "observation_date": datetime.utcnow(),
            "instrument": "JPL Horizons",
            "wavelength": "radio/optical",
            "metadata": {
                "ephemeris_type": "vectors",
                "center": "@0",
                "ref_plane": "ECLIPTIC",
                "ref_system": "J2000",
                "out_units": "KM-S",
                "observations": observations,
            },
        }
    
    async def _validate_record(self, parsed_data: dict) -> tuple[bool, list[str]]:
        errors = []
        
        if not parsed_data.get("object_name"):
            errors.append("Missing object name")
        
        if not parsed_data.get("metadata", {}).get("observations"):
            errors.append("No ephemeris data")
        
        return len(errors) == 0, errors
    
    async def health_check(self) -> dict:
        try:
            await self.acquire_rate_limit()
            request = "!$$SOF\nCOMMAND='Earth'\nEPHEM_TYPE='VECTORS'\nTLIST='2024-01-01'\n!$$EOF"
            response = await self._make_request("POST", self.BASE_URL, data=request)
            if response.status_code == 200:
                return {"status": "healthy", "rate_limit_remaining": self.rate_limiter.available()}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
        return {"status": "unhealthy"}