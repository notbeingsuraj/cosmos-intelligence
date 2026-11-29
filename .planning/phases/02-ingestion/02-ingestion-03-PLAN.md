---
wave: 2
depends_on: ["02-ingestion-01"]
files_modified:
  - "cosmos/ingestion/adapters/exoplanet_archive.py"
  - "cosmos/ingestion/adapters/mast.py"
  - "cosmos/ingestion/adapters/jpl_horizons.py"
  - "cosmos/ingestion/adapters/gaia_archive.py"
  - "cosmos/ingestion/adapters/noaa_swpc.py"
  - "cosmos/ingestion/parsers/votable_parser.py"
  - "cosmos/ingestion/parsers/fits_parser.py"
  - "cosmos/ingestion/parsers/csv_parser.py"
  - "cosmos/ingestion/adapters/__init__.py"
  - "cosmos/config.py"
autonomous: true
requirements: [INGEST-01, INGEST-02, INGEST-03, INGEST-04, INGEST-05, INGEST-06, INGEST-07]
---

# Plan: 02-ingestion-03 — Observatory Adapters

## Objective
Implement 5 observatory adapters: NASA Exoplanet Archive, MAST, JPL Horizons, ESA Gaia Archive, NOAA SWPC. Each uses metadata-first query, selective download, and appropriate parsers (JSON, VOTable, FITS, CSV). Output unified Observation model.

## Tasks

### Task 1: Create Specialized Parsers
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-25)
  - cosmos/ingestion/parsers/json_parser.py (JSONParser)
</read_first>
<action>
Create `cosmos/ingestion/parsers/votable_parser.py`:

```python
import io
from typing: Any
from astropy.table import Table
from astropy.io.votable import parse_single_table
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class VOTableParser:
    """Parser for VOTable format (used by Gaia, MAST, etc.)."""
    
    @staticmethod
    def parse_votable(content: bytes) -> list[dict]:
        """Parse VOTable content into list of records."""
        try:
            table = parse_single_table(io.BytesIO(content))
            df = table.to_table().to_pandas()
            return df.to_dict("records")
        except Exception as e:
            logger.error("votable_parse_failed", error=str(e))
            # Fallback: try astropy Table directly
            try:
                table = Table.read(io.BytesIO(content), format="votable")
                return table.to_pandas().to_dict("records")
            except Exception as e2:
                logger.error("votable_fallback_failed", error=str(e2))
                return []
    
    @staticmethod
    def parse_votable_streaming(content: bytes, batch_size: int = 1000) -> list[dict]:
        """Parse large VOTable in batches to manage memory."""
        # For very large VOTables, use iterative parsing
        # This is a simplified version - production would use iterparse
        return VOTableParser.parse_votable(content)
```

Create `cosmos/ingestion/parsers/fits_parser.py`:

```python
import io
from typing import Any
from astropy.io import fits
from astropy.table import Table
import numpy as np
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class FITSParser:
    """Parser for FITS files (used by MAST for light curves, images)."""
    
    @staticmethod
    def parse_fits_table(content: bytes, hdu_index: int = 1) -> list[dict]:
        """Parse FITS binary table HDU into list of records."""
        try:
            with fits.open(io.BytesIO(content)) as hdul:
                if len(hdul) <= hdu_index:
                    logger.warning("fits_hdu_not_found", hdu_index=hdu_index, total=len(hdul))
                    return []
                
                hdu = hdul[hdu_index]
                if hdu.data is None:
                    return []
                
                # Convert to astropy Table then to pandas
                table = Table(hdu.data)
                return table.to_pandas().to_dict("records")
        except Exception as e:
            logger.error("fits_parse_failed", error=str(e), hdu_index=hdu_index)
            return []
    
    @staticmethod
    def parse_fits_header(content: bytes, hdu_index: int = 0) -> dict:
        """Parse FITS header for metadata."""
        try:
            with fits.open(io.BytesIO(content)) as hdul:
                if len(hdul) > hdu_index:
                    return dict(hdul[hdu_index].header)
        except Exception as e:
            logger.error("fits_header_parse_failed", error=str(e))
        return {}
    
    @staticmethod
    def parse_light_curve(content: bytes) -> dict:
        """Parse Kepler/TESS light curve FITS file."""
        try:
            with fits.open(io.BytesIO(content)) as hdul:
                # Primary HDU has metadata
                header = dict(hdul[0].header)
                
                # Light curve data usually in HDU 1
                lc_data = {}
                if len(hdul) > 1 and hdul[1].data is not None:
                    table = Table(hdul[1].data)
                    df = table.to_pandas()
                    lc_data = {
                        "time": df.get("TIME", np.array([])).tolist(),
                        "flux": df.get("PDCSAP_FLUX", df.get("SAP_FLUX", np.array([]))).tolist(),
                        "flux_err": df.get("PDCSAP_FLUX_ERR", df.get("SAP_FLUX_ERR", np.array([]))).tolist(),
                        "quality": df.get("QUALITY", np.array([])).tolist(),
                    }
                
                return {
                    "header": header,
                    "light_curve": lc_data,
                }
        except Exception as e:
            logger.error("fits_light_curve_parse_failed", error=str(e))
            return {}
    
    @staticmethod
    def get_fits_info(content: bytes) -> dict:
        """Get basic info about FITS file without loading all data."""
        try:
            with fits.open(io.BytesIO(content)) as hdul:
                info = {
                    "num_hdus": len(hdul),
                    "hdus": [],
                }
                for i, hdu in enumerate(hdul):
                    hdu_info = {
                        "index": i,
                        "name": hdu.name,
                        "type": type(hdu).__name__,
                        "shape": hdu.data.shape if hdu.data is not None else None,
                        "dtype": str(hdu.data.dtype) if hdu.data is not None else None,
                    }
                    info["hdus"].append(hdu_info)
                return info
        except Exception as e:
            logger.error("fits_info_failed", error=str(e))
            return {"error": str(e)}
```

Create `cosmos/ingestion/parsers/csv_parser.py`:

```python
import io
import csv
from typing: Any
import polars as pl
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class CSVParser:
    """Parser for CSV files (used by NOAA SWPC, some catalog exports)."""
    
    @staticmethod
    def parse_csv(content: bytes, **kwargs) -> list[dict]:
        """Parse CSV content into list of records using Polars."""
        try:
            df = pl.read_csv(io.BytesIO(content), **kwargs)
            return df.to_dicts()
        except Exception as e:
            logger.error("csv_parse_failed", error=str(e))
            return []
    
    @staticmethod
    def parse_csv_streaming(content: bytes, batch_size: int = 10000, **kwargs):
        """Parse large CSV in batches."""
        try:
            # Polars streaming
            df = pl.read_csv(io.BytesIO(content), **kwargs)
            for i in range(0, len(df), batch_size):
                yield df.slice(i, batch_size).to_dicts()
        except Exception as e:
            logger.error("csv_stream_parse_failed", error=str(e))
            yield []
    
    @staticmethod
    def parse_noaa_swpc(content: bytes) -> list[dict]:
        """Parse NOAA SWPC specific CSV formats."""
        # NOAA has various formats - try to detect
        text = content.decode("utf-8", errors="ignore")
        lines = text.strip().split("\n")
        
        # Skip comment lines
        data_lines = [line for line in lines if not line.startswith("#") and line.strip()]
        if not data_lines:
            return []
        
        # Try to parse as CSV
        try:
            df = pl.read_csv(io.BytesIO("\n".join(data_lines).encode()))
            return df.to_dicts()
        except Exception:
            # Fallback: simple space/tab delimited
            return CSVParser._parse_delimited(data_lines)
    
    @staticmethod
    def _parse_delimited(lines: list[str]) -> list[dict]:
        """Parse space/tab delimited lines."""
        if not lines:
            return []
        
        # Detect delimiter
        first_line = lines[0]
        if "\t" in first_line:
            delimiter = "\t"
        else:
            delimiter = None  # whitespace
        
        reader = csv.DictReader(lines, delimiter=delimiter, skipinitialspace=True)
        return list(reader)
</action>
<acceptance_criteria>
- `cosmos/ingestion/parsers/votable_parser.py` has VOTableParser with parse_votable using astropy
- `cosmos/ingestion/parsers/fits_parser.py` has FITSParser with parse_fits_table, parse_light_curve, get_fits_info
- `cosmos/ingestion/parsers/csv_parser.py` has CSVParser with parse_csv, parse_noaa_swpc
- All use astropy/polars for robust parsing
- Error handling with logging
</acceptance_criteria>

### Task 2: Create Exoplanet Archive Adapter
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02, D-07, D-25)
  - cosmos/ingestion/base.py (AbstractBaseAdapter)
  - cosmos/ingestion/parsers/json_parser.py (JSONParser)
</read_first>
<action>
Create `cosmos/ingestion/adapters/exoplanet_archive.py`:

```python
import httpx
from datetime import datetime
from typing: AsyncIterator, Optional
import structlog

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.parsers.json_parser import JSONParser
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("exoplanet_archive")
class ExoplanetArchiveAdapter(AbstractBaseAdapter):
    """NASA Exoplanet Archive adapter."""
    
    BASE_URL = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
    
    # Key tables to monitor
    TABLES = {
        "ps": "Planetary Systems",
        "pscomppars": "Planetary System Composite Parameters",
    }
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.parser = JSONParser()
        # Exoplanet Archive uses TAP/ADQL - rate limit generous
        self.rate_limiter = AdaptiveTokenBucket(
            initial_rate=60,
            max_rate=120,
        )
    
    @property
    def source_name(self) -> str:
        return "NASA Exoplanet Archive"
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        """Fetch metadata from Exoplanet Archive via TAP query."""
        
        # Build ADQL query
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
            response = await self._make_request(
                "GET",
                self.BASE_URL,
                params=params,
            )
            self.on_success()
            response.raise_for_status()
            
            # Parse JSON response
            records = self.parser.parse_json_response(response.content)
            
            metadata_list = []
            for record in records:
                if not record.get("pl_name"):
                    continue
                
                metadata_list.append(SourceMetadata(
                    record_id=record.get("pl_name", ""),
                    title=f"{record.get('pl_name')} ({record.get('hostname', '')})",
                    published_date=None,  # Exoplanet Archive doesn't have pub dates
                    categories=["exoplanet"],
                    url=f"https://exoplanetarchive.ipac.caltech.edu/overview/{record.get('pl_name', '')}",
                    raw_metadata=record,
                ))
            
            return metadata_list
            
        except httpx.HTTPStatusError as e:
            self.on_error()
            raise
    
    async def _fetch_record(self, record_id: str) -> SourceRecord:
        """Fetch full exoplanet record."""
        query = f"SELECT * FROM pscomppars WHERE pl_name = '{record_id}'"
        
        params = {
            "query": query,
            "format": "json",
            "maxrec": 1,
        }
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request(
                "GET",
                self.BASE_URL,
                params=params,
            )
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
        """Parse Exoplanet Archive record into unified Observation format."""
        data = raw_record.data
        
        # Build coordinates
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
            "observation_date": datetime.utcnow(),  # Archive record date
            "instrument": data.get("disc_facility"),
            "wavelength": "optical",  # Most transit discoveries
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
</action>
<acceptance_criteria>
- `cosmos/ingestion/adapters/exoplanet_archive.py` has ExoplanetArchiveAdapter registered
- Uses TAP/ADQL queries via JSON API
- Queries pscomppars table with key exoplanet parameters
- parse_record normalizes to Observation with coordinates, orbital params, stellar params
- Health check works
</acceptance_criteria>

### Task 3: Create MAST Adapter
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02, D-07, D-25)
  - cosmos/ingestion/base.py (AbstractBaseAdapter)
  - cosmos/ingestion/parsers/json_parser.py (JSONParser)
  - cosmos/ingestion/parsers/fits_parser.py (FITSParser)
</read_first>
<action>
Create `cosmos/ingestion/adapters/mast.py`:

```python
import httpx
from datetime import datetime
from typing: AsyncIterator, Optional
import structlog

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
    """MAST (Mikulski Archive for Space Telescopes) adapter."""
    
    BASE_URL = "https://mast.stsci.edu/api/v0.1"
    
    # Supported missions
    MISSIONS = [
        "HST", "JWST", "TESS", "KEPLER", "K2", "GALEX", "FUSE", "IUE", "EUVE",
    ]
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.parser = JSONParser()
        self.fits_parser = FITSParser()
        self.missions = config.get("missions", self.MISSIONS)
        # MAST has generous rate limits
        self.rate_limiter = AdaptiveTokenBucket(
            initial_rate=100,
            max_rate=200,
        )
    
    @property
    def source_name(self) -> str:
        return "MAST"
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        """Fetch metadata from MAST CAOM (Common Archive Observation Model)."""
        
        # Use MAST's CAOM query
        query = {
            "service": "Mast.Caom.Filtered",
            "params": {
                "columns": "obs_id,target_name,ra,dec,instrument_name,filters,obs_collection,t_min,t_max,dataproduct_type,proposal_id",
                "filters": [
                    {"paramName": "obs_collection", "values": self.missions},
                ],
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
        """Fetch full observation record from MAST."""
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
        """Fetch FITS file data for an observation."""
        # Get data URI from MAST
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
        
        # Find first FITS product
        for product in products:
            if product.get("dataURI", "").endswith(".fits"):
                fits_url = f"https://mast.stsci.edu{product['dataURI']}"
                response = await self.client.get(fits_url)
                response.raise_for_status()
                return response.content
        
        return b""
    
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        """Parse MAST record into unified Observation format."""
        data = raw_record.data
        
        coordinates = {}
        if data.get("ra") is not None and data.get("dec") is not None:
            coordinates = {
                "ra": data["ra"],
                "dec": data["dec"],
                "frame": "ICRS",
                "epoch": "J2000",
            }
        
        # Try to fetch and parse FITS for light curve metadata
        fits_metadata = {}
        fits_data = await self._fetch_fits_data(data.get("obs_id", ""))
        if fits_data:
            fits_info = self.fits_parser.get_fits_info(fits_data)
            fits_metadata["fits_info"] = fits_info
            
            # Check for light curve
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
</action>
<acceptance_criteria>
- `cosmos/ingestion/adapters/mast.py` has MastAdapter registered
- Uses MAST CAOM API for metadata queries
- Supports HST, JWST, TESS, KEPLER, etc. missions
- Fetches FITS files and parses with FITSParser
- Extracts light curve metadata from FITS
- Health check works
</acceptance_criteria>

### Task 4: Create JPL Horizons Adapter
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02, D-07, D-25)
  - cosmos/ingestion/base.py (AbstractBaseAdapter)
</read_first>
<action>
Create `cosmos/ingestion/adapters/jpl_horizons.py`:

```python
import httpx
from datetime import datetime
from typing: AsyncIterator, Optional
import structlog
import re

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("jpl_horizons")
class JplHorizonsAdapter(AbstractBaseAdapter):
    """JPL Horizons ephemeris adapter for solar system objects."""
    
    BASE_URL = "https://ssd.jpl.nasa.gov/api/horizons.api"
    
    # Major solar system objects to track
    DEFAULT_OBJECTS = [
        "Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune",
        "Pluto", "Ceres", "Vesta", "Pallas", "Hygiea",
        "1P/Halley", "2P/Encke", "67P/Churyumov-Gerasimenko",
    ]
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.objects = config.get("objects", self.DEFAULT_OBJECTS)
        self.rate_limiter = AdaptiveTokenBucket(
            initial_rate=60,
            max_rate=120,
        )
    
    @property
    def source_name(self) -> str:
        return "JPL Horizons"
    
    def _build_horizons_request(self, object_name: str, epochs: list[str]) -> str:
        """Build Horizons API request."""
        # Horizons uses a specific command format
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
        """Fetch metadata - for Horizons, we generate ephemerides for configured objects."""
        # Horizons doesn't have "new records" - we generate ephemerides on schedule
        # Return metadata for each object we're tracking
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
        """Fetch ephemeris data for a solar system object."""
        # Extract object name from record_id
        obj = record_id.replace("horizons_", "").replace("_", "/").replace("_", " ")
        
        # Generate epochs for next 30 days
        epochs = []
        base = datetime.utcnow()
        for i in range(0, 30):
            epochs.append((base.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=i)).strftime("%Y-%m-%d"))
        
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
            
            # Parse Horizons text output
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
        """Parse Horizons CSV/text output into structured data."""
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
        
        # Parse CSV data
        if not data_lines:
            return []
        
        # Horizons CSV format
        import csv
        import io
        reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
        return list(reader)
    
    async def _parse_record(self, raw_record: SourceRecord) -> dict:
        """Parse Horizons ephemeris into unified Observation format."""
        data = raw_record.data
        obj = data.get("object", "")
        ephemeris = data.get("ephemeris", [])
        
        observations = []
        for eph in ephemeris:
            # Convert Cartesian to RA/Dec if needed
            # Horizons returns X,Y,Z in km
            try:
                x = float(eph.get("X", 0))
                y = float(eph.get("Y", 0))
                z = float(eph.get("Z", 0))
                vx = float(eph.get("VX", 0))
                vy = float(eph.get("VY", 0))
                vz = float(eph.get("VZ", 0))
                
                # Also get RA/Dec if available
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
            "coordinates": {"ra": None, "dec": None, "frame": "ICRS", "epoch": "J2000"},  # Would need conversion
            "observation_date": datetime.utcnow(),
            "instrument": "JPL Horizons",
            "wavelength": "radio/optical",
            "metadata": {
                "ephemeris_type": "vectors",
                "center": "@0 (Solar System Barycenter)",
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
            # Test with a simple request
            request = "!$$SOF\nCOMMAND='Earth'\nEPHEM_TYPE='VECTORS'\nTLIST='2024-01-01'\n!$$EOF"
            response = await self._make_request("POST", self.BASE_URL, data=request)
            if response.status_code == 200:
                return {"status": "healthy", "rate_limit_remaining": self.rate_limiter.available()}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
        return {"status": "unhealthy"}
</action>
<acceptance_criteria>
- `cosmos/ingestion/adapters/jpl_horizons.py` has JplHorizonsAdapter registered
- Tracks 15+ solar system objects by default
- Uses Horizons API format with VECTORS ephemeris type
- Parses CSV output from Horizons
- Returns ephemeris data as structured observations
- Health check works
</acceptance_criteria>

### Task 5: Create ESA Gaia Archive Adapter
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02, D-07, D-25)
  - cosmos/ingestion/base.py (AbstractBaseAdapter)
  - cosmos/ingestion/parsers/votable_parser.py (VOTableParser)
</read_first>
<action>
Create `cosmos/ingestion/adapters/gaia_archive.py`:

```python
import httpx
from datetime import datetime
from typing: AsyncIterator, Optional
import structlog

from cosmos.ingestion.base import AbstractBaseAdapter
from cosmos.ingestion.parsers.votable_parser import VOTableParser
from cosmos.ingestion.registry import register_adapter
from cosmos.ingestion.protocol import SourceMetadata, SourceRecord
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@register_adapter("gaia_archive")
class GaiaArchiveAdapter(AbstractBaseAdapter):
    """ESA Gaia Archive adapter using TAP/ADQL."""
    
    BASE_URL = "https://gea.esac.esa.int/tap-server/tap"
    
    # Gaia DR3 tables of interest
    TABLES = {
        "gaia_source": "Gaia DR3 Source Catalog",
        "gaia_dr3_astrometry": "DR3 Astrometry",
    }
    
    def __init__(self, source_id: str, config: dict):
        super().__init__(source_id, config)
        self.parser = VOTableParser()
        self.query_region = config.get("query_region")  # Optional: cone search region
        self.magnitude_limit = config.get("magnitude_limit", 20)  # G mag limit
        self.rate_limiter = AdaptiveTokenBucket(
            initial_rate=30,
            max_rate=60,
        )
    
    @property
    def source_name(self) -> str:
        return "ESA Gaia Archive"
    
    def _build_adql_query(self, since: Optional[datetime] = None, limit: int = 100, offset: int = 0) -> str:
        """Build ADQL query for Gaia DR3."""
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
        """Fetch metadata from Gaia Archive via TAP/ADQL."""
        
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
            
            # Parse VOTable response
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
        """Fetch full Gaia source record."""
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
        """Parse Gaia record into unified Observation format."""
        data = raw_record.data
        
        coordinates = {}
        if data.get("ra") is not None and data.get("dec") is not None:
            coordinates = {
                "ra": data["ra"],
                "dec": data["dec"],
                "frame": "ICRS",
                "epoch": "J2016.0",  # Gaia DR3 reference epoch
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
</action>
<acceptance_criteria>
- `cosmos/ingestion/adapters/gaia_archive.py` has GaiaArchiveAdapter registered
- Uses TAP/ADQL with VOTable output
- Queries gaiadr3.gaia_source with magnitude limit
- Parses VOTable with VOTableParser
- Returns astrometry, photometry, radial velocity, astrophysical parameters
- Health check works
</acceptance_criteria>

### Task 6: Create NOAA SWPC Adapter
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02, D-07, D-25)
  - cosmos/ingestion/base.py (AbstractBaseAdapter)
  - cosmos/ingestion/parsers/csv_parser.py (CSVParser)
  - cosmos/ingestion/parsers/json_parser.py (JSONParser)
</read_first>
<action>
Create `cosmos/ingestion/adapters/noaa_swpc.py`:

```python
import httpx
from datetime import datetime, timedelta
from typing: AsyncIterator, Optional
import structlog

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
    """NOAA Space Weather Prediction Center adapter."""
    
    BASE_URL = "https://services.swpc.noaa.gov"
    
    # Data products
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
        self.rate_limiter = AdaptiveTokenBucket(
            initial_rate=120,  # NOAA has generous limits
            max_rate=240,
        )
    
    @property
    def source_name(self) -> str:
        return "NOAA SWPC"
    
    async def _fetch_metadata_page(
        self, 
        page: int, 
        since: Optional[datetime] = None
    ) -> list[SourceMetadata]:
        """Fetch metadata - for SWPC, each product is a 'record'."""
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
        """Fetch space weather data product."""
        # Extract product name from record_id
        product = record_id.replace("swpc_", "")
        
        if product not in self.PRODUCTS:
            raise ValueError(f"Unknown product: {product}")
        
        url = f"{self.BASE_URL}{self.PRODUCTS[product]}"
        
        await self.acquire_rate_limit()
        
        try:
            response = await self._make_request("GET", url)
            self.on_success()
            response.raise_for_status()
            
            # Parse based on product type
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
        """Parse SWPC data into unified Observation format."""
        data = raw_record.data
        product = data.get("product", "")
        records = data.get("records", [])
        
        observations = []
        for rec in records:
            # Normalize timestamps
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
            # Test with a simple product
            response = await self._make_request("GET", f"{self.BASE_URL}{self.PRODUCTS['kp_index']}")
            if response.status_code == 200:
                return {"status": "healthy", "rate_limit_remaining": self.rate_limiter.available()}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
        return {"status": "unhealthy"}
</action>
<acceptance_criteria>
- `cosmos/ingestion/adapters/noaa_swpc.py` has NoaaSwpcAdapter registered
- Fetches 7 space weather products (solar wind, Kp/Ap indices, X-ray/proton flux, ACE data)
- Uses JSON parser for JSON products, CSV parser for CSV products
- Normalizes timestamps to ISO format
- Returns structured observations per product
- Health check works
</acceptance_criteria>

### Task 7: Update Adapter Init and Config
<read_first>
  - cosmos/ingestion/adapters/__init__.py
  - cosmos/config.py
</read_first>
<action>
Update `cosmos/ingestion/adapters/__init__.py`:

```python
"""Ingestion adapters for COSMOS INTELLIGENCE."""

from cosmos.ingestion.adapters.nasa_ads import NasaAdsAdapter
from cosmos.ingestion.adapters.arxiv import ArxivAdapter
from cosmos.ingestion.adapters.exoplanet_archive import ExoplanetArchiveAdapter
from cosmos.ingestion.adapters.mast import MastAdapter
from cosmos.ingestion.adapters.jpl_horizons import JplHorizonsAdapter
from cosmos.ingestion.adapters.gaia_archive import GaiaArchiveAdapter
from cosmos.ingestion.adapters.noaa_swpc import NoaaSwpcAdapter

__all__ = [
    "NasaAdsAdapter",
    "ArxivAdapter",
    "ExoplanetArchiveAdapter",
    "MastAdapter",
    "JplHorizonsAdapter",
    "GaiaArchiveAdapter",
    "NoaaSwpcAdapter",
]
```

Update `cosmos/config.py` - no new settings needed (all adapters use existing IngestionSettings)
</action>
<acceptance_criteria>
- `cosmos/ingestion/adapters/__init__.py` imports and exports all 7 adapters
- All 7 adapters auto-register on import
- No new config settings needed
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.cli ingest --source exoplanet_archive --dry-run` discovers exoplanets
- `python -m cosmos.cli ingest --source mast --dry-run` discovers MAST observations
- `python -m cosmos.cli ingest --source jpl_horizons --dry-run` generates ephemerides
- `python -m cosmos.cli ingest --source gaia_archive --dry-run` discovers Gaia sources
- `python -m cosmos.cli ingest --source noaa_swpc --dry-run` fetches space weather
- All adapters respect rate limits
- Raw responses preserved in Parquet + xxh3 manifest
- Checkpoints saved every 100 records
- Provenance tracked as "identified"
- FITS light curves parsed from MAST, VOTable parsed from Gaia, CSV parsed from NOAA

## Must Haves (Goal-Backward Verification)
- [ ] ExoplanetArchiveAdapter: TAP/ADQL queries, exoplanet parameters, coordinates
- [ ] MastAdapter: CAOM API, 9 missions, FITS light curve parsing
- [ ] JplHorizonsAdapter: 15 objects, VECTORS ephemeris, CSV parsing
- [ ] GaiaArchiveAdapter: TAP/ADQL, VOTable parsing, astrometry+photometry
- [ ] NoaaSwpcAdapter: 7 products, JSON+CSV parsing, space weather data
- [ ] All 7 registered in adapters/__init__.py
- [ ] Raw responses preserved in Parquet + xxh3 manifest
- [ ] Checkpoints every 100 records with resume
- [ ] Provenance "identified" for all fields
- [ ] Rate limiting: adaptive per source