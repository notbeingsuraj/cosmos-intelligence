"""ESA Gaia Archive adapter."""

import httpx
from datetime import datetime
from typing import AsyncIterator, Optional

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.parsers.votable_parser import VOTableParser
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("gaia_archive")
class GaiaArchiveAdapter(AbstractBaseAdapter):
    BASE_URL = "https://gea.esac.esa.int/tap-server/tap"
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.parser = VOTableParser()
        self.query_region = config.get("query_region")
        self.magnitude_limit = config.get("magnitude_limit", 20)
        self.rate_limiter = AdaptiveTokenBucket(initial_rate=30, max_rate=60)
    
    @property
    def source_name(self) -> str:
        return "ESA Gaia Archive"
    
    def _build_adql_query(self, since: Optional[datetime] = None, limit: int = 100, offset: int = 0) -> str:
        query = f"""
        SELECT TOP {limit}
            source_id, ra, dec, parallax, pmra, pmdec,
            phot_g_mean_mag, phot_bp_mean_mag, phot_rp_mean_mag,
            radial_velocity, teff_val, logg_val, mh_val,
            ruwe, ipd_gof_harmonic_amplitude,
            ref_epoch
        FROM gaiadr3.gaia_source
        WHERE phot_g_mean_mag < {self.magnitude_limit}
        """
        
        if since:
            date_str = since.strftime("%Y-%m-%d")
            query += f" AND ref_epoch > {date_str}"
        
        query += f" ORDER BY ref_epoch DESC OFFSET {offset}"
        return query.strip()
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        
        limit = self.config.get("batch_size", 100)
        offset = (page - 1) * limit
        
        query = self._build_adql_query(since, limit, offset)
        
        params = {
            "REQUEST": "doQuery",
            "LANG": "ADQL",
            "FORMAT": "votable",
            "QUERY": query,
        }
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request(
                "POST",
                self.BASE_URL,
                data=params,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.on_success()
            response.raise_for_status()
            
            records = self.parser.parse_votable(response.content)
            
            metadata_list = []
            for record in records:
                source_id = record.get("source_id")
                if not source_id:
                    continue
                
                metadata_list.append(SourceMetadata(
                    record_id=str(source_id),
                    title=f"Gaia DR3 Source {source_id}",
                    published_date=None,
                    categories=["gaia_dr3", "star"],
                    url=f"https://gea.esac.esa.int/archive/?source_id={source_id}",
                    raw_metadata=record,
                ))
            
            return metadata_list
            
        except httpx.HTTPStatusError as e:
            self.on_error()
            raise
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        query = f"""
        SELECT * FROM gaiadr3.gaia_source WHERE source_id = {record_id}
        """
        
        params = {
            "REQUEST": "doQuery",
            "LANG": "ADQL",
            "FORMAT": "votable",
            "QUERY": query,
        }
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request(
                "POST",
                self.BASE_URL,
                data=params,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.on_success()
            response.raise_for_status()
            
            records = self.parser.parse_votable(response.content)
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
                "epoch": "J2016.0",
            }
        
        return {
            "object_name": f"Gaia DR3 {data.get('source_id', '')}",
            "coordinates": coordinates,
            "observation_date": datetime.utcnow(),
            "instrument": "Gaia",
            "wavelength": "optical",
            "metadata": {
                "source_id": data.get("source_id"),
                "parallax": data.get("parallax"),
                "parallax_error": data.get("parallax_error"),
                "pmra": data.get("pmra"),
                "pmra_error": data.get("pmra_error"),
                "pmdec": data.get("pmdec"),
                "pmdec_error": data.get("pmdec_error"),
                "g_mag": data.get("phot_g_mean_mag"),
                "bp_mag": data.get("phot_bp_mean_mag"),
                "rp_mag": data.get("phot_rp_mean_mag"),
                "radial_velocity": data.get("radial_velocity"),
                "radial_velocity_error": data.get("radial_velocity_error"),
                "teff": data.get("teff_val"),
                "logg": data.get("logg_val"),
                "fe_h": data.get("mh_val"),
                "ruwe": data.get("ruwe"),
                "ipd_gof": data.get("ipd_gof_harmonic_amplitude"),
                "ref_epoch": data.get("ref_epoch"),
            },
        }
    
    async def _validate_record(self, parsed_data: dict) -> tuple[bool, list[str]]:
        errors = []
        
        if not parsed_data.get("object_name"):
            errors.append("Missing source_id")
        
        if not parsed_data.get("coordinates"):
            errors.append("Missing coordinates")
        
        return len(errors) == 0, errors
    
    async def health_check(self) -> dict:
        try:
            await self.acquire_rate_limit()
            query = "SELECT TOP 1 source_id FROM gaiadr3.gaia_source"
            params = {"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "votable", "QUERY": query}
            response = await self._make_request("POST", self.BASE_URL, data=params)
            if response.status_code == 200:
                return {"status": "healthy", "rate_limit_remaining": self.rate_limiter.available()}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
        return {"status": "unhealthy"}