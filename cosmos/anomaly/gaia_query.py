"""Gaia Archive TAP/ADQL query module for anomaly detection."""

from typing import List, Dict, Any, Optional, AsyncIterator
from dataclasses import dataclass
from datetime import datetime
import structlog
import asyncio

from cosmos.ingestion.adapters.gaia_archive import GaiaArchiveAdapter
from cosmos.ingestion.registry import create_adapter
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class GaiaQueryConfig:
    magnitude_limit: float = 20.0
    parallax_snr_min: float = 10.0
    ruwe_max: float = 1.4
    ipd_gof_max: float = 10.0
    batch_size: int = 1000
    max_rows: int = 100000

@dataclass
class GaiaStar:
    source_id: str
    ra: float
    dec: float
    parallax: float
    parallax_error: float
    pmra: float
    pmra_error: float
    pmdec: float
    pmdec_error: float
    phot_g_mean_mag: float
    phot_bp_mean_mag: float
    phot_rp_mean_mag: float
    ruwe: float
    ipd_gof_harmonic_amplitude: float
    radial_velocity: float
    radial_velocity_error: float
    teff_val: float
    logg_val: float
    mh_val: float
    ruwe: float
    ipd_gof_harmonic_amplitude: float
    ref_epoch: float

class GaiaQueryEngine:
    """Execute ADQL queries against Gaia Archive TAP service."""
    
    def __init__(self, config: Optional[GaiaQueryConfig] = None):
        self.config = config or GaiaQueryConfig()
        self.adapter: Optional[GaiaArchiveAdapter] = None
    
    async def initialize(self):
        self.adapter = await create_adapter('gaia_archive', {})
    
    def _build_base_query(self, where_clauses: List[str] = None, 
                          limit: int = None, offset: int = 0) -> str:
        """Build ADQL query for Gaia DR3 source catalog."""
        select_cols = """
            SELECT TOP {limit}
                source_id, ra, dec, parallax, pmra, pmdec,
                phot_g_mean_mag, phot_bp_mean_mag, phot_rp_mean_mag,
                ruwe, ipd_gof_harmonic_amplitude,
                radial_velocity, radial_velocity_error,
                teff_val, logg_val, mh_val,
                ref_epoch
        """.strip()
        
        query = f"{select_cols} FROM gaiadr3.gaia_source"
        
        where_clauses = []
        if self.config.parallax_snr_min:
            where_clauses.append(f"parallax/parallax_error > {self.config.parallax_snr_min}")
        if self.config.magnitude_limit:
            where_clauses.append(f"phot_g_mean_mag < {self.config.magnitude_limit}")
        if self.config.ruwe_max:
            where_clauses.append(f"ruwe < {self.config.ruwe_max}")
        if self.config.ipd_gof_max:
            where_clauses.append(f"ipd_gof_harmonic_amplitude < {self.config.ipd_gof_max}")
        
        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)
        
        query += " ORDER BY random_index"
        
        if self.config.max_rows:
            limit = min(self.config.max_rows, self.config.batch_size)
            query = query.replace("TOP {limit}", f"TOP {limit}")
        
        if offset:
            query += f" OFFSET {offset}"
        
        return query
    
    async def fetch_stars(self, 
                         where_clauses: List[str] = None,
                         limit: int = None,
                         offset: int = 0) -> List[GaiaStar]:
        """Execute ADQL query and return GaiaStar objects."""
        if not self.adapter:
            await self.initialize()
        
        query = self._build_base_query(where_clauses, limit, offset)
        
        params = {
            "REQUEST": "doQuery",
            "LANG": "ADQL",
            "FORMAT": "votable",
            "QUERY": query,
        }
        
        try:
            response = await self.adapter._make_request(
                "POST",
                self.adapter.BASE_URL,
                data=params,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            response.raise_for_status()
            
            # Parse VOTable response
            from cosmos.ingestion.parsers.votable_parser import VOTableParser
            records = VOTableParser.parse_votable(response.content)
            
            stars = []
            for record in records:
                source_id = record.get("source_id")
                if not source_id:
                    continue
                
                stars.append(GaiaStar(
                    source_id=str(source_id),
                    ra=record.get("ra", 0),
                    dec=record.get("dec", 0),
                    parallax=record.get("parallax"),
                    parallax_error=record.get("parallax_error"),
                    pmra=record.get("pmra"),
                    pmra_error=record.get("pmra_error"),
                    pmdec=record.get("pmdec"),
                    pmdec_error=record.get("pmdec_error"),
                    phot_g_mean_mag=record.get("phot_g_mean_mag"),
                    phot_bp_mean_mag=record.get("phot_bp_mean_mag"),
                    phot_rp_mean_mag=record.get("phot_rp_mean_mag"),
                    ruwe=record.get("ruwe"),
                    ipd_gof_harmonic_amplitude=record.get("ipd_gof_harmonic_amplitude"),
                    radial_velocity=record.get("radial_velocity"),
                    radial_velocity_error=record.get("radial_velocity_error"),
                    teff_val=record.get("teff_val"),
                    logg_val=record.get("logg_val"),
                    mh_val=record.get("mh_val"),
                    ruwe=record.get("ruwe"),
                    ipd_gof_harmonic_amplitude=record.get("ipd_gof_harmonic_amplitude"),
                    ref_epoch=record.get("ref_epoch"),
                ))
            
            return stars
            
        except Exception as e:
            logger.error("gaia_query_failed", error=str(e))
            raise
    
    async def fetch_all_stars(self, 
                             where_clauses: List[str] = None,
                             max_rows: int = None) -> AsyncIterator[GaiaStar]:
        """Fetch all matching stars in batches."""
        offset = 0
        batch_size = self.config.batch_size
        total = 0
        max_rows = self.config.max_rows or self.config.max_rows
        
        while True:
            if self.config.max_rows and total >= self.config.max_rows:
                break
            
            limit = min(self.config.batch_size, self.config.max_rows - total) if self.config.max_rows else self.config.batch_size
            stars = await self.fetch_stars(where_clauses, limit, offset)
            
            if not stars:
                break
            
            for star in stars:
                yield star
                total += 1
            
            offset += len(stars)
            
            if len(stars) < self.config.batch_size:
                break
            
            # Rate limiting
            await asyncio.sleep(0.1)
    
    async def query_bright_stars(self, max_mag: float = 10.0) -> AsyncIterator[GaiaStar]:
        """Query bright stars (for validation)."""
        where_clauses = [f"phot_g_mean_mag < {max_mag}"]
        async for star in self.fetch_all_stars(where_clauses=where_clauses):
            yield star
    
    async def query_cone_search(self, ra: float, dec: float, radius_deg: float = 1.0) -> List[Dict]:
        """Cone search around coordinates."""
        query = f"""
            SELECT TOP 1000
                source_id, ra, dec, parallax, pmra, pmdec,
                phot_g_mean_mag, phot_bp_mean_mag, phot_rp_mean_mag,
                radial_velocity, teff_val, logg_val, mh_val,
                ruwe, ipd_gof_harmonic_amplitude,
                ref_epoch
            FROM gaiadr3.gaia_source
            WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra}, {dec}, {radius_deg})) = 1
            AND parallax/parallax_error > 10
        """
        
        # Execute via adapter
        params = {
            "REQUEST": "doQuery",
            "LANG": "ADQL",
            "FORMAT": "votable",
            "QUERY": query,
        }
        
        response = await self.adapter._make_request(
            "POST",
            self.adapter.BASE_URL,
            data=params,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        
        # Parse VOTable response
        records = VOTableParser.parse_votable(response.content)
        return records
    
    async def query_region(self, ra: float, dec: float, radius_arcsec: float = 10.0) -> List[Dict]:
        """Query small region around coordinates."""
        radius_deg = radius_arcsec / 3600.0
        query = f"""
            SELECT source_id, ra, dec, parallax, pmra, pmdec,
                   phot_g_mean_mag, phot_bp_mean_mag, phot_rp_mean_mag,
                   radial_velocity, teff_val, logg_val, mh_val,
                   ruwe, ipd_gof_harmonic_amplitude,
                   ref_epoch
            FROM gaiadr3.gaia_source
            WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra}, {dec}, {radius_deg})) = 1
        """
        
        params = {
            "REQUEST": "doQuery",
            "LANG": "ADQL",
            "FORMAT": "votable",
            "QUERY": query,
        }
        
        response = await self.adapter._make_request(
            "POST",
            self.adapter.BASE_URL,
            data=params,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        
        records = VOTableParser.parse_votable(response.content)
        return records