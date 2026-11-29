---
wave: 3
depends_on: ["02-ingestion-01", "02-ingestion-02", "02-ingestion-03"]
files_modified:
  - "cosmos/ingestion/normalization.py"
  - "cosmos/ingestion/deduplication.py"
  - "cosmos/ingestion/entity_resolution.py"
  - "cosmos/ingestion/validators.py"
  - "cosmos/ingestion/enrichment.py"
  - "cosmos/ingestion/__init__.py"
autonomous: true
requirements: [INGEST-03, INGEST-04, INGEST-05, INGEST-06, INGEST-07]
---

# Plan: 02-ingestion-04 — Normalization & Deduplication

## Objective
Implement coordinate normalization (ICRS/J2000 via Astropy), unit standardization (SI + original), content-hash deduplication (xxh3), provenance tagging per field, and cross-source entity resolution preparation. This completes the ingestion pipeline.

## Tasks

### Task 1: Create Coordinate Normalization with Astropy
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-13, D-14, D-15)
  - cosmos/ingestion/parsers/fits_parser.py (FITSParser for coordinate extraction)
</read_first>
<action>
Create `cosmos/ingestion/normalization.py`:

```python
from datetime import datetime
from typing: Optional, Any
from dataclasses import dataclass
from astropy.coordinates import SkyCoord, ICRS, FK5, Galactic, AltAz, EarthLocation
from astropy import units as u
from astropy.time import Time
from astropy.coordinates import match_coordinates_sky
import numpy as np
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class NormalizedCoordinates:
    """Normalized coordinate representation."""
    ra_deg: float
    dec_deg: float
    ra_hms: str
    dec_dms: str
    frame: str
    epoch: str
    equinox: str
    original_ra: Any
    original_dec: Any
    original_frame: str
    original_unit: str

@dataclass
class NormalizedQuantity:
    """Normalized physical quantity with SI value and original."""
    value_si: float
    unit_si: str
    value_original: float
    unit_original: str
    quantity_type: str  # length, mass, time, temperature, angle, etc.

class CoordinateNormalizer:
    """Normalize coordinates to ICRS/J2000 using Astropy."""
    
    SUPPORTED_FRAMES = {
        "icrs": ICRS,
        "fk5": FK5,
        "galactic": Galactic,
        "altaz": AltAz,
    }
    
    FRAME_ALIASES = {
        "icrs": ["icrs", "j2000", "j2000.0"],
        "fk5": ["fk5", "fk4", "b1950", "b1950.0"],
        "galactic": ["galactic", "gal"],
        "altaz": ["altaz", "horizontal", "hor"],
    }
    
    @classmethod
    def normalize_coordinates(
        cls,
        ra: Any,
        dec: Any,
        frame: str = "icrs",
        unit: str = "deg",
        epoch: Optional[str] = None,
        obstime: Optional[str] = None,
        location: Optional[EarthLocation] = None,
    ) -> NormalizedCoordinates:
        """Normalize coordinates to ICRS/J2000."""
        
        # Parse input values
        ra_val = float(ra) if ra is not None else 0.0
        dec_val = float(dec) if dec is not None else 0.0
        
        # Parse unit
        unit_obj = cls._parse_unit(unit)
        
        # Parse frame
        frame_cls = cls._get_frame_class(frame)
        
        # Parse epoch/obstime
        if obstime:
            time_obj = Time(obstime)
        elif epoch:
            time_obj = Time(epoch)
        else:
            time_obj = Time("J2000")
        
        # Create SkyCoord
        if frame_cls == AltAz and location is None:
            # Default to Greenwich for AltAz
            location = EarthLocation(lat=51.4769*u.deg, lon=-0.0005*u.deg, height=46*u.m)
        
        coord = SkyCoord(
            ra=ra_val * unit_obj,
            dec=dec_val * unit_obj,
            frame=frame_cls,
            obstime=time_obj,
            location=location,
        )
        
        # Transform to ICRS/J2000
        icrs_coord = coord.transform_to(ICRS())
        
        # Format outputs
        ra_hms = icrs_coord.ra.to_string(unit=u.hourangle, sep=":", pad=True)
        dec_dms = icrs_coord.dec.to_string(unit=u.deg, sep=":", pad=True, alwayssign=True)
        
        return NormalizedCoordinates(
            ra_deg=float(icrs_coord.ra.deg),
            dec_deg=float(icrs_coord.dec.deg),
            ra_hms=ra_hms,
            dec_dms=dec_dms,
            frame="icrs",
            epoch="J2000",
            equinox="J2000",
            original_ra=ra,
            original_dec=dec,
            original_frame=frame,
            original_unit=unit,
        )
    
    @classmethod
    def _parse_unit(cls, unit_str: str) -> u.Unit:
        """Parse unit string to Astropy unit."""
        unit_str = unit_str.lower().strip()
        unit_map = {
            "deg": u.deg,
            "degree": u.deg,
            "degrees": u.deg,
            "rad": u.rad,
            "radian": u.rad,
            "hour": u.hourangle,
            "hourangle": u.hourangle,
            "h": u.hourangle,
            "hms": u.hourangle,
            "dms": u.deg,
        }
        return unit_map.get(unit_str, u.deg)
    
    @classmethod
    def _get_frame_class(cls, frame_str: str):
        """Get Astropy frame class from string."""
        frame_str = frame_str.lower().strip()
        for canonical, aliases in cls.FRAME_ALIASES.items():
            if frame_str in aliases:
                return cls.SUPPORTED_FRAMES[canonical]
        # Default to ICRS
        return ICRS
    
    @classmethod
    def validate_coordinates(cls, ra: float, dec: float) -> tuple[bool, list[str]]:
        """Validate coordinate values."""
        errors = []
        
        if not (-360 <= ra <= 360):
            errors.append(f"RA out of range: {ra} (expected -360 to 360)")
        
        if not (-90 <= dec <= 90):
            errors.append(f"Dec out of range: {dec} (expected -90 to 90)")
        
        return len(errors) == 0, errors


class UnitNormalizer:
    """Normalize physical quantities to SI with original preserved."""
    
    # Quantity type detection patterns
    QUANTITY_PATTERNS = {
        "length": ["m", "km", "pc", "kpc", "ly", "au", "rsun", "m", "cm", "mm", "ft", "in", "lyr"],
        "mass": ["kg", "g", "msun", "mjup", "mearth", "me", "kg", "g"],
        "time": ["s", "d", "yr", "day", "year", "h", "hour", "min", "minute"],
        "temperature": ["k", "kelvin", "c", "celsius", "f", "fahrenheit"],
        "angle": ["deg", "rad", "arcsec", "arcmin", "mas", "uas"],
        "velocity": ["km/s", "m/s", "c", "kms"],
        "frequency": ["hz", "ghz", "mhz", "khz"],
        "flux": ["jy", "jansky", "w/m2", "erg/s/cm2"],
        "magnitude": ["mag", "abmag", "vegamag"],
    }
    
    SI_UNITS = {
        "length": "m",
        "mass": "kg",
        "time": "s",
        "temperature": "K",
        "angle": "rad",
        "velocity": "m/s",
        "frequency": "Hz",
        "flux": "W/m^2",
        "magnitude": "mag",
    }
    
    @classmethod
    def detect_quantity_type(cls, unit: str) -> str:
        """Detect quantity type from unit string."""
        unit = unit.lower().strip()
        for qtype, units in cls.QUANTITY_PATTERNS.items():
            if unit in units:
                return qtype
        return "unknown"
    
    @classmethod
    def normalize_to_si(cls, value: float, unit: str) -> NormalizedQuantity:
        """Convert value to SI units."""
        qtype = cls.detect_quantity_type(unit)
        si_unit = cls.SI_UNITS.get(qtype, unit)
        
        # Use Astropy for conversion
        try:
            q = value * u.Unit(unit)
            si_value = q.to(si_unit).value
            return NormalizedQuantity(
                value_si=float(si_value),
                unit_si=str(si_unit),
                value_original=value,
                unit_original=unit,
                quantity_type=qtype,
            )
        except Exception as e:
            logger.warning("unit_conversion_failed", value=value, unit=unit, error=str(e))
            return NormalizedQuantity(
                value_si=value,
                unit_si=unit,
                value_original=value,
                unit_original=unit,
                quantity_type=qtype,
            )
    
    @classmethod
    def normalize_quantity_dict(cls, data: dict, unit_fields: list[str]) -> dict:
        """Normalize specific fields in a dictionary."""
        result = data.copy()
        for field in unit_fields:
            if field in data and isinstance(data[field], (int, float)):
                # Assume field has unit in metadata or field name
                # For now, just pass through - real implementation would need unit info
                pass
        return result


class EpochConverter:
    """Convert between coordinate epochs."""
    
    @staticmethod
    def convert_epoch(coord: SkyCoord, from_epoch: str, to_epoch: str = "J2000") -> SkyCoord:
        """Convert coordinate from one epoch to another."""
        from_time = Time(from_epoch)
        to_time = Time(to_epoch)
        
        # Apply proper motion if available
        if hasattr(coord, "pm_ra_cosdec") and hasattr(coord, "pm_dec"):
            # Use apply_space_motion
            return coord.apply_space_motion(to_time)
        else:
            # Simple precession
            return coord.transform_to(ICRS(obstime=to_time))
    
    @staticmethod
    def j2000_to_b1950(coord: SkyCoord) -> SkyCoord:
        """Convert J2000 to B1950 (FK5)."""
        return coord.transform_to(FK5(equinox="B1950"))
    
    @staticmethod
    def b1950_to_j2000(coord: SkyCoord) -> SkyCoord:
        """Convert B1950 to J2000 (ICRS)."""
        return coord.transform_to(ICRS())
</action>
<acceptance_criteria>
- `cosmos/ingestion/normalization.py` has CoordinateNormalizer, UnitNormalizer, EpochConverter
- CoordinateNormalizer uses Astropy SkyCoord, transforms to ICRS/J2000
- Supports ICRS, FK5, Galactic, AltAz frames with aliases
- Handles HMS/DMS, degrees, radians, hourangle units
- Validates coordinate ranges (RA: -360 to 360, Dec: -90 to 90)
- UnitNormalizer detects quantity type, converts to SI with Astropy
- EpochConverter handles J2000/B1950 conversions with proper motion
</acceptance_criteria>

### Task 2: Create Content-Hash Deduplication
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-16, D-17, D-18)
  - cosmos/ingestion/raw_storage.py (RawStorage with xxh3)
</read_first>
<action>
Create `cosmos/ingestion/deduplication.py`:

```python
import xxhash
from typing: Optional
from dataclasses import dataclass
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert

from cosmos.db.session import get_db
from cosmos.db.models import Publication, Observation
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class DeduplicationResult:
    is_duplicate: bool
    existing_id: Optional[str]
    existing_source: Optional[str]
    match_type: str  # "content_hash", "source_id", "coordinates", "fuzzy"

class DeduplicationManager:
    """Manage deduplication using content hashes and composite keys."""
    
    def __init__(self):
        pass
    
    @staticmethod
    def compute_content_hash(data: dict) -> str:
        """Compute xxh3_64 hash of normalized data."""
        # Create deterministic string representation
        import json
        normalized = DeduplicationManager._normalize_for_hash(data)
        content_str = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
        return xxhash.xxh3_64_hexdigest(content_str)
    
    @staticmethod
    def _normalize_for_hash(data: dict) -> dict:
        """Normalize data for consistent hashing."""
        normalized = {}
        for key, value in data.items():
            if isinstance(value, float):
                # Round floats to avoid precision issues
                normalized[key] = round(value, 10)
            elif isinstance(value, (list, tuple)):
                # Sort lists for consistency
                normalized[key] = sorted([DeduplicationManager._normalize_for_hash(v) if isinstance(v, dict) else v for v in value])
            elif isinstance(value, dict):
                normalized[key] = DeduplicationManager._normalize_for_hash(value)
            else:
                normalized[key] = value
        return normalized
    
    async def check_duplicate_publication(
        self,
        content_hash: str,
        source_id: str,
        source_record_id: str,
        doi: Optional[str] = None,
        arxiv_id: Optional[str] = None,
    ) -> DeduplicationResult:
        """Check if publication already exists."""
        
        # 1. Check by content hash (primary)
        async for db in get_db():
            result = await db.execute(
                select(Publication)
                .where(Publication.raw_metadata.op("->>")("content_hash") == content_hash)
            )
            existing = result.scalar_one_or_none()
            if existing:
                return DeduplicationResult(
                    is_duplicate=True,
                    existing_id=existing.id,
                    existing_source=existing.source_id,
                    match_type="content_hash",
                )
        
        # 2. Check by DOI
        if doi:
            async for db in get_db():
                result = await db.execute(
                    select(Publication).where(Publication.doi == doi)
                )
                existing = result.scalar_one_or_none()
                if existing:
                    return DeduplicationResult(
                        is_duplicate=True,
                        existing_id=existing.id,
                        existing_source=existing.source_id,
                        match_type="doi",
                    )
        
        # 3. Check by arXiv ID
        if arxiv_id:
            async for db in get_db():
                result = await db.execute(
                    select(Publication).where(Publication.id == arxiv_id)
                )
                existing = result.scalar_one_or_none()
                if existing:
                    return DeduplicationResult(
                        is_duplicate=True,
                        existing_id=existing.id,
                        existing_source=existing.source_id,
                        match_type="arxiv_id",
                    )
        
        # 4. Check by source-specific ID (composite key)
        async for db in get_db():
            result = await db.execute(
                select(Publication)
                .where(Publication.source_id == source_id)
                .where(Publication.id == source_record_id)
            )
            existing = result.scalar_one_or_none()
            if existing:
                return DeduplicationResult(
                    is_duplicate=True,
                    existing_id=existing.id,
                    existing_source=existing.source_id,
                    match_type="source_id",
                )
        
        return DeduplicationResult(
            is_duplicate=False,
            existing_id=None,
            existing_source=None,
            match_type="none",
        )
    
    async def check_duplicate_observation(
        self,
        content_hash: str,
        source_id: str,
        source_record_id: str,
        coordinates: Optional[dict] = None,
    ) -> DeduplicationResult:
        """Check if observation already exists."""
        
        # 1. Check by content hash
        async for db in get_db():
            result = await db.execute(
                select(Observation)
                .where(Observation.raw_metadata.op("->>")("content_hash") == content_hash)
            )
            existing = result.scalar_one_or_none()
            if existing:
                return DeduplicationResult(
                    is_duplicate=True,
                    existing_id=existing.id,
                    existing_source=existing.source_id,
                    match_type="content_hash",
                )
        
        # 2. Check by source-specific ID
        async for db in get_db():
            result = await db.execute(
                select(Observation)
                .where(Observation.source_id == source_id)
                .where(Observation.id == source_record_id)
            )
            existing = result.scalar_one_or_none()
            if existing:
                return DeduplicationResult(
                    is_duplicate=True,
                    existing_id=existing.id,
                    existing_source=existing.source_id,
                    match_type="source_id",
                )
        
        # 3. Check by coordinates (if provided) - exact match
        if coordinates and coordinates.get("ra") is not None and coordinates.get("dec") is not None:
            from astropy.coordinates import SkyCoord
            import astropy.units as u
            
            coord = SkyCoord(
                ra=coordinates["ra"] * u.deg,
                dec=coordinates["dec"] * u.deg,
                frame="icrs",
            )
            
            # Query observations within 1 arcsecond
            async for db in get_db():
                # This would need a spatial index - for now, skip
                pass
        
        return DeduplicationResult(
            is_duplicate=False,
            existing_id=None,
            existing_source=None,
            match_type="none",
        )
    
    async def register_publication(
        self,
        publication_id: str,
        source_id: str,
        source_record_id: str,
        content_hash: str,
        doi: Optional[str] = None,
        arxiv_id: Optional[str] = None,
    ) -> None:
        """Register publication for future deduplication."""
        # Content hash is stored in raw_metadata JSONB
        # The actual storage happens in pipeline.py _store_publication
        pass
    
    async def register_observation(
        self,
        observation_id: str,
        source_id: str,
        source_record_id: str,
        content_hash: str,
    ) -> None:
        """Register observation for future deduplication."""
        pass
</action>
<acceptance_criteria>
- `cosmos/ingestion/deduplication.py` has DeduplicationManager
- compute_content_hash uses xxh3_64 with normalized JSON
- check_duplicate_publication checks: content_hash, DOI, arXiv ID, source_record_id
- check_duplicate_observation checks: content_hash, source_record_id
- Uses xxhash for content hashing
- Returns DeduplicationResult with match_type
</acceptance_criteria>

### Task 3: Create Cross-Source Entity Resolution (Preparation for Phase 3)
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-18)
  - cosmos/ingestion/normalization.py (CoordinateNormalizer)
</read_first>
<action>
Create `cosmos/ingestion/entity_resolution.py`:

```python
from typing: Optional
from dataclasses import dataclass
from astropy.coordinates import SkyCoord, match_coordinates_sky
import astropy.units as u
from fuzzywuzzy import fuzz
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class EntityMatch:
    source_1_id: str
    source_1_record_id: str
    source_2_id: str
    source_2_record_id: str
    coordinate_distance_arcsec: float
    name_similarity: float
    confidence: float
    match_type: str  # "exact_coordinate", "fuzzy_coordinate", "name_fuzzy"

class EntityResolver:
    """Cross-source entity resolution for astronomical objects."""
    
    # Coordinate matching thresholds
    EXACT_MATCH_ARCSEC = 1.0
    FUZZY_MATCH_ARCSEC = 10.0
    
    # Name matching thresholds
    NAME_EXACT_THRESHOLD = 100
    NAME_FUZZY_THRESHOLD = 85
    
    @classmethod
    def match_by_coordinates(
        cls,
        coord_1: SkyCoord,
        coord_2: SkyCoord,
        max_separation_arcsec: float = FUZZY_MATCH_ARCSEC,
    ) -> tuple[bool, float]:
        """Match two coordinates within separation threshold."""
        separation = coord_1.separation(coord_2)
        arcsec = separation.to(u.arcsec).value
        return arcsec <= max_separation_arcsec, arcsec
    
    @classmethod
    def match_by_name(cls, name_1: str, name_2: str) -> tuple[bool, float]:
        """Match object names using fuzzy matching."""
        if not name_1 or not name_2:
            return False, 0.0
        
        # Normalize names
        n1 = cls._normalize_name(name_1)
        n2 = cls._normalize_name(name_2)
        
        if n1 == n2:
            return True, 100.0
        
        # Fuzzy matching
        ratio = fuzz.ratio(n1, n2)
        partial_ratio = fuzz.partial_ratio(n1, n2)
        token_sort = fuzz.token_sort_ratio(n1, n2)
        token_set = fuzz.token_set_ratio(n1, n2)
        
        max_score = max(ratio, partial_ratio, token_sort, token_set)
        return max_score >= cls.NAME_FUZZY_THRESHOLD, max_score
    
    @staticmethod
    def _normalize_name(name: str) -> str:
        """Normalize object name for comparison."""
        import re
        # Remove common prefixes/suffixes
        name = name.strip()
        # Remove common designations
        name = re.sub(r'^(HD|HIP|TYC|Gaia|WISE|2MASS|SDSS|PSR|FRB|GRB|SN|AT|ZTF)\s*', '', name, flags=re.IGNORECASE)
        # Remove spaces, hyphens, underscores
        name = re.sub(r'[\s\-_]+', '', name)
        return name.upper()
    
    @classmethod
    def find_matches(
        cls,
        source_1_records: list[dict],
        source_2_records: list[dict],
        coord_fields: tuple[str, str] = ("ra", "dec"),
        name_field: str = "object_name",
    ) -> list[EntityMatch]:
        """Find matches between two source record sets."""
        matches = []
        
        for r1 in source_1_records:
            if not all(k in r1 for k in coord_fields):
                continue
            
            coord_1 = SkyCoord(
                ra=r1[coord_fields[0]] * u.deg,
                dec=r1[coord_fields[1]] * u.deg,
                frame="icrs",
            )
            
            for r2 in source_2_records:
                if not all(k in r2 for k in coord_fields):
                    continue
                
                coord_2 = SkyCoord(
                    ra=r2[coord_fields[0]] * u.deg,
                    dec=r2[coord_fields[1]] * u.deg,
                    frame="icrs",
                )
                
                # Coordinate match
                coord_match, distance = cls.match_by_coordinates(coord_1, coord_2)
                
                if not coord_match:
                    continue
                
                # Name match
                name_match, name_score = cls.match_by_name(
                    r1.get(name_field, ""),
                    r2.get(name_field, ""),
                )
                
                # Determine match type and confidence
                if distance <= cls.EXACT_MATCH_ARCSEC:
                    match_type = "exact_coordinate"
                    confidence = 0.95
                elif name_match:
                    match_type = "fuzzy_coordinate"
                    confidence = 0.8 * (name_score / 100.0)
                else:
                    match_type = "fuzzy_coordinate"
                    confidence = 0.6
                
                matches.append(EntityMatch(
                    source_1_id=r1.get("source_id", ""),
                    source_1_record_id=r1.get("record_id", ""),
                    source_2_id=r2.get("source_id", ""),
                    source_2_record_id=r2.get("record_id", ""),
                    coordinate_distance_arcsec=distance,
                    name_similarity=name_score,
                    confidence=confidence,
                    match_type=match_type,
                ))
        
        # Sort by confidence descending
        matches.sort(key=lambda m: m.confidence, reverse=True)
        return matches
    
    @classmethod
    def resolve_entities(
        cls,
        all_records: list[dict],
        coord_fields: tuple[str, str] = ("ra", "dec"),
        name_field: str = "object_name",
    ) -> dict[str, list[dict]]:
        """Group records by resolved entity."""
        # This is a simplified clustering - Phase 3 will use more sophisticated methods
        from collections import defaultdict
        
        entity_groups = defaultdict(list)
        assigned = set()
        
        for i, record in enumerate(all_records):
            if i in assigned:
                continue
            
            entity_id = f"entity_{len(entity_groups)}"
            entity_groups[entity_id].append(record)
            assigned.add(i)
            
            # Find matches
            coord_1 = SkyCoord(
                ra=record.get("ra", 0) * u.deg,
                dec=record.get("dec", 0) * u.deg,
                frame="icrs",
            ) if all(k in record for k in coord_fields) else None
            
            if coord_1 is None:
                continue
            
            for j, other in enumerate(all_records):
                if j in assigned or i == j:
                    continue
                
                if not all(k in other for k in coord_fields):
                    continue
                
                coord_2 = SkyCoord(
                    ra=other[coord_fields[0]] * u.deg,
                    dec=other[coord_fields[1]] * u.deg,
                    frame="icrs",
                )
                
                match, distance = cls.match_by_coordinates(coord_1, coord_2, max_separation_arcsec=5.0)
                if match:
                    entity_groups[entity_id].append(other)
                    assigned.add(j)
        
        return dict(entity_groups)
</action>
<acceptance_criteria>
- `cosmos/ingestion/entity_resolution.py` has EntityResolver class
- match_by_coordinates uses Astropy SkyCoord separation
- match_by_name uses fuzzywuzzy with multiple algorithms
- find_matches compares two record sets
- resolve_entities does simple clustering
- Uses thresholds: exact 1", fuzzy 10", name fuzzy 85%
- Returns EntityMatch with confidence scores
</acceptance_criteria>

### Task 4: Create Validators
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-26)
  - cosmos/ingestion/normalization.py (CoordinateNormalizer.validate_coordinates)
</read_first>
<action>
Create `cosmos/ingestion/validators.py`:

```python
from typing: Any
from dataclasses import dataclass
import re
import structlog

from cosmos.ingestion.normalization import CoordinateNormalizer
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class ValidationResult:
    is_valid: bool
    errors: list[str]
    warnings: list[str]

class ScientificValidator:
    """Validate scientific data for plausibility."""
    
    # Coordinate validation
    @staticmethod
    def validate_coordinates(ra: float, dec: float) -> ValidationResult:
        return CoordinateNormalizer.validate_coordinates(ra, dec)
    
    # Proper motion validation
    @staticmethod
    def validate_proper_motion(pm_ra: float, pm_dec: float) -> ValidationResult:
        errors = []
        warnings = []
        
        # Typical proper motions < 10 arcsec/yr
        if abs(pm_ra) > 1000:  # mas/yr
            warnings.append(f"Unusually large pm_ra: {pm_ra} mas/yr")
        if abs(pm_dec) > 1000:
            warnings.append(f"Unusually large pm_dec: {pm_dec} mas/yr")
        
        # Extreme values
        if abs(pm_ra) > 5000 or abs(pm_dec) > 5000:
            errors.append(f"Extreme proper motion: pm_ra={pm_ra}, pm_dec={pm_dec} mas/yr")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )
    
    # Parallax validation
    @staticmethod
    def validate_parallax(parallax: float, parallax_error: Optional[float] = None) -> ValidationResult:
        errors = []
        warnings = []
        
        if parallax < -10:
            errors.append(f"Negative parallax too large: {parallax} mas")
        elif parallax < 0:
            warnings.append(f"Negative parallax: {parallax} mas")
        
        if parallax > 1000:
            errors.append(f"Parallax too large: {parallax} mas")
        
        if parallax_error and parallax_error > abs(parallax) * 2:
            warnings.append(f"Parallax error larger than parallax: {parallax_error} > {abs(parallax)*2}")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )
    
    # Radial velocity validation
    @staticmethod
    def validate_radial_velocity(rv: float, rv_error: Optional[float] = None) -> ValidationResult:
        errors = []
        warnings = []
        
        if abs(rv) > 1000:
            warnings.append(f"High radial velocity: {rv} km/s")
        
        if abs(rv) > 5000:
            errors.append(f"Extreme radial velocity: {rv} km/s")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )
    
    # Photometry validation
    @staticmethod
    def validate_magnitude(mag: float, band: str = "G") -> ValidationResult:
        errors = []
        warnings = []
        
        # Typical magnitude ranges
        if band.upper() in ["G", "V", "R", "I"]:
            if mag < -10 or mag > 30:
                warnings.append(f"Unusual {band} magnitude: {mag}")
        elif band.upper() in ["BP", "RP"]:
            if mag < -5 or mag > 25:
                warnings.append(f"Unusual {band} magnitude: {mag}")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )
    
    # Temperature validation
    @staticmethod
    def validate_temperature(teff: float) -> ValidationResult:
        errors = []
        warnings = []
        
        if teff < 1000 or teff > 100000:
            errors.append(f"Extreme temperature: {teff} K")
        elif teff < 2000 or teff > 50000:
            warnings.append(f"Unusual temperature: {teff} K")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )
    
    # Log g validation
    @staticmethod
    def validate_logg(logg: float) -> ValidationResult:
        errors = []
        warnings = []
        
        if logg < -1 or logg > 6:
            warnings.append(f"Unusual log g: {logg}")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )
    
    # Metallicity validation
    @staticmethod
    def validate_metallicity(fe_h: float) -> ValidationResult:
        errors = []
        warnings = []
        
        if fe_h < -5 or fe_h > 1:
            warnings.append(f"Unusual metallicity [Fe/H]: {fe_h}")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )
    
    # Exoplanet parameter validation
    @staticmethod
    def validate_exoplanet(params: dict) -> ValidationResult:
        errors = []
        warnings = []
        
        # Orbital period
        if "pl_orbper" in params:
            per = params["pl_orbper"]
            if per < 0.01 or per > 10000:
                warnings.append(f"Unusual orbital period: {per} days")
        
        # Radius
        if "pl_rade" in params:
            rad = params["pl_rade"]
            if rad < 0.1 or rad > 50:
                warnings.append(f"Unusual planet radius: {rad} Earth radii")
        
        # Mass
        if "pl_masse" in params:
            mass = params["pl_masse"]
            if mass < 0.01 or mass > 10000:
                warnings.append(f"Unusual planet mass: {mass} Earth masses")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )
    
    # Comprehensive record validation
    @staticmethod
    def validate_record(record_type: str, data: dict) -> ValidationResult:
        """Validate a complete record based on type."""
        all_errors = []
        all_warnings = []
        
        if record_type == "publication":
            # Check required fields
            if not data.get("title"):
                all_errors.append("Missing title")
            if not data.get("authors"):
                all_errors.append("Missing authors")
        
        elif record_type == "observation":
            # Validate coordinates
            if "coordinates" in data and data["coordinates"]:
                coord_val = CoordinateNormalizer.validate_coordinates(
                    data["coordinates"].get("ra", 0),
                    data["coordinates"].get("dec", 0),
                )
                all_errors.extend(coord_val.errors)
                all_warnings.extend(coord_val.warnings)
            
            # Validate proper motion if present
            if "pm_ra" in data and "pm_dec" in data:
                pm_val = ScientificValidator.validate_proper_motion(
                    data["pm_ra"], data["pm_dec"]
                )
                all_errors.extend(pm_val.errors)
                all_warnings.extend(pm_val.warnings)
            
            # Validate parallax
            if "parallax" in data:
                par_val = ScientificValidator.validate_parallax(
                    data["parallax"], data.get("parallax_error")
                )
                all_errors.extend(par_val.errors)
                all_warnings.extend(par_val.warnings)
        
        elif record_type == "exoplanet":
            exo_val = ScientificValidator.validate_exoplanet(data)
            all_errors.extend(exo_val.errors)
            all_warnings.extend(exo_val.warnings)
        
        return ValidationResult(
            is_valid=len(all_errors) == 0,
            errors=all_errors,
            warnings=all_warnings,
        )
</action>
<acceptance_criteria>
- `cosmos/ingestion/validators.py` has ScientificValidator class
- Validates coordinates, proper motion, parallax, radial velocity
- Validates magnitude, temperature, log g, metallicity
- Validates exoplanet parameters (period, radius, mass)
- Comprehensive validate_record for publication/observation/exoplanet
- Returns ValidationResult with errors and warnings
</acceptance_criteria>

### Task 5: Create Enrichment Pipeline
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-06, D-27)
  - cosmos/ingestion/normalization.py (CoordinateNormalizer, UnitNormalizer)
</read_first>
<action>
Create `cosmos/ingestion/enrichment.py`:

```python
from typing: Any
from datetime import datetime
from dataclasses import dataclass
import structlog

from cosmos.ingestion.normalization import CoordinateNormalizer, UnitNormalizer, EpochConverter
from cosmos.ingestion.validators import ScientificValidator
from cosmos.ingestion.provenance import ProvenanceTracker, ProvenanceType
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class EnrichedRecord:
    data: dict
    normalized_coordinates: Optional[Any] = None
    normalized_units: dict = None
    validation_result: Optional[Any] = None
    provenance: dict = None

class EnrichmentPipeline:
    """Enrich records with normalized coordinates, units, validation, provenance."""
    
    def __init__(self, source_id: str, job_id: str):
        self.source_id = source_id
        self.job_id = job_id
        self.provenance_tracker = ProvenanceTracker(source_id)
    
    async def enrich_publication(self, record: dict) -> EnrichedRecord:
        """Enrich a publication record."""
        enriched = record.copy()
        
        # Normalize dates
        if "published_date" in enriched and enriched["published_date"]:
            enriched["published_date"] = self._normalize_date(enriched["published_date"])
        
        # Normalize authors
        if "authors" in enriched:
            enriched["authors"] = self._normalize_authors(enriched["authors"])
        
        # Normalize categories
        if "categories" in enriched:
            enriched["categories"] = self._normalize_categories(enriched["categories"])
        
        # Create provenance for identified fields
        provenance = self.provenance_tracker.create_provenance_jsonb({
            "title": ProvenanceType.IDENTIFIED,
            "authors": ProvenanceType.IDENTIFIED,
            "abstract": ProvenanceType.IDENTIFIED,
            "categories": ProvenanceType.IDENTIFIED,
            "published_date": ProvenanceType.IDENTIFIED,
            "doi": ProvenanceType.IDENTIFIED,
        })
        
        return EnrichedRecord(
            data=enriched,
            provenance=provenance,
        )
    
    async def enrich_observation(self, record: dict) -> EnrichedRecord:
        """Enrich an observation record with coordinates, units, validation."""
        enriched = record.copy()
        
        # 1. Normalize coordinates
        if "coordinates" in enriched and enriched["coordinates"]:
            coord_data = enriched["coordinates"]
            try:
                norm_coord = CoordinateNormalizer.normalize_coordinates(
                    ra=coord_data.get("ra"),
                    dec=coord_data.get("dec"),
                    frame=coord_data.get("frame", "icrs"),
                    unit=coord_data.get("unit", "deg"),
                    epoch=coord_data.get("epoch"),
                    obstime=coord_data.get("obstime"),
                )
                enriched["normalized_coordinates"] = {
                    "ra_deg": norm_coord.ra_deg,
                    "dec_deg": norm_coord.dec_deg,
                    "ra_hms": norm_coord.ra_hms,
                    "dec_dms": norm_coord.dec_dms,
                    "frame": norm_coord.frame,
                    "epoch": norm_coord.epoch,
                }
            except Exception as e:
                logger.warning("coordinate_normalization_failed", error=str(e))
        
        # 2. Normalize units for known quantity fields
        quantity_fields = {
            "parallax": "mas",
            "parallax_error": "mas",
            "pm_ra": "mas/yr",
            "pm_dec": "mas/yr",
            "radial_velocity": "km/s",
            "radial_velocity_error": "km/s",
            "teff_val": "K",
            "logg_val": "dex",
            "mh_val": "dex",
            "phot_g_mean_mag": "mag",
            "phot_bp_mean_mag": "mag",
            "phot_rp_mean_mag": "mag",
            "pl_orbper": "day",
            "pl_rade": "earth_radius",
            "pl_masse": "earth_mass",
            "pl_eqt": "K",
            "st_teff": "K",
            "st_rad": "solRad",
            "st_mass": "solMass",
            "sy_dist": "pc",
        }
        
        normalized_units = {}
        for field, default_unit in quantity_fields.items():
            if field in enriched and enriched[field] is not None:
                try:
                    norm_qty = UnitNormalizer.normalize_to_si(enriched[field], default_unit)
                    enriched[f"{field}_si"] = norm_qty.value_si
                    enriched[f"{field}_si_unit"] = norm_qty.unit_si
                    normalized_units[field] = {
                        "value_si": norm_qty.value_si,
                        "unit_si": norm_qty.unit_si,
                        "value_original": norm_qty.value_original,
                        "unit_original": norm_qty.unit_original,
                    }
                except Exception as e:
                    logger.warning("unit_normalization_failed", field=field, error=str(e))
        
        # 3. Validate scientific plausibility
        validation = ScientificValidator.validate_record("observation", enriched)
        
        # 4. Create provenance
        provenance = self.provenance_tracker.create_provenance_jsonb({
            "coordinates": ProvenanceType.IDENTIFIED,
            "normalized_coordinates": ProvenanceType.DISCOVERED,
            "normalized_units": ProvenanceType.DISCOVERED,
            "validation": ProvenanceType.VERIFIED,
        })
        
        return EnrichedRecord(
            data=enriched,
            normalized_coordinates=enriched.get("normalized_coordinates"),
            normalized_units=normalized_units,
            validation_result=validation,
            provenance=provenance,
        )
    
    async def enrich_exoplanet(self, record: dict) -> EnrichedRecord:
        """Enrich exoplanet record."""
        enriched = record.copy()
        
        # Normalize units
        # ... similar to observation
        
        # Validate
        validation = ScientificValidator.validate_exoplanet(enriched)
        
        provenance = self.provenance_tracker.create_provenance_jsonb({
            "exoplanet_params": ProvenanceType.IDENTIFIED,
            "validation": ProvenanceType.VERIFIED,
        })
        
        return EnrichedRecord(
            data=enriched,
            validation_result=validation,
            provenance=provenance,
        )
    
    def _normalize_date(self, date_str: str) -> str:
        """Normalize date string to ISO format."""
        if not date_str:
            return None
        
        formats = [
            "%Y-%m-%d",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d",
            "%Y%m%d",
        ]
        
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt).date().isoformat()
            except ValueError:
                continue
        
        return date_str  # Return as-is if no format matches
    
    def _normalize_authors(self, authors: Any) -> list[str]:
        """Normalize author list to list of strings."""
        if isinstance(authors, str):
            return [authors.strip()]
        elif isinstance(authors, list):
            return [str(a).strip() for a in authors if a]
        return []
    
    def _normalize_categories(self, categories: Any) -> list[str]:
        """Normalize categories to list of strings."""
        if isinstance(categories, str):
            return [c.strip() for c in categories.split(",") if c.strip()]
        elif isinstance(categories, list):
            return [str(c).strip() for c in categories if c]
        return []
</action>
<acceptance_criteria>
- `cosmos/ingestion/enrichment.py` has EnrichmentPipeline class
- enrich_publication normalizes dates, authors, categories
- enrich_observation normalizes coordinates (ICRS/J2000), units (SI), validates
- enrich_exoplanet validates exoplanet parameters
- Uses CoordinateNormalizer, UnitNormalizer, ScientificValidator
- Creates provenance for each enrichment step
- Handles date parsing with multiple formats
</acceptance_criteria>

### Task 6: Update Pipeline to Use Enrichment
<read_first>
  - cosmos/ingestion/pipeline.py
  - cosmos/ingestion/enrichment.py (EnrichmentPipeline)
</read_first>
<action>
Update `cosmos/ingestion/pipeline.py` - modify _ingest_source to use EnrichmentPipeline:

```python
# Add import
from cosmos.ingestion.enrichment import EnrichmentPipeline

# In _ingest_source, after parsing and validation:
async def _ingest_source(self, source_id: str, dry_run: bool, limit: Optional[int]) -> dict:
    # ... existing code ...
    
    # Create enrichment pipeline
    enrichment = EnrichmentPipeline(source_id, f"ingestion_{source_id}")
    
    async for metadata in adapter.fetch_metadata(since=since, limit=limit):
        # ... existing fetch, parse, validate ...
        
        # Enrich the parsed record
        if record_type == "publication":
            enriched = await enrichment.enrich_publication(parsed)
        elif record_type == "observation":
            enriched = await enrichment.enrich_observation(parsed)
        elif record_type == "exoplanet":
            enriched = await enrichment.enrich_exoplanet(parsed)
        else:
            enriched = EnrichedRecord(data=parsed)
        
        # Use enriched.data for storage
        enriched_data = enriched.data
        provenance = enriched.provenance
        
        # Check duplicate on enriched data
        content_hash = DeduplicationManager.compute_content_hash(enriched_data)
        # ... rest of duplicate check and storage ...
```

Update `cosmos/ingestion/__init__.py` to export new modules:

```python
from cosmos.ingestion.normalization import CoordinateNormalizer, UnitNormalizer, EpochConverter
from cosmos.ingestion.deduplication import DeduplicationManager, DeduplicationResult
from cosmos.ingestion.entity_resolution import EntityResolver, EntityMatch
from cosmos.ingestion.validators import ScientificValidator, ValidationResult
from cosmos.ingestion.enrichment import EnrichmentPipeline, EnrichedRecord

__all__ = [
    # ... existing ...
    "CoordinateNormalizer",
    "UnitNormalizer", 
    "EpochConverter",
    "DeduplicationManager",
    "DeduplicationResult",
    "EntityResolver",
    "EntityMatch",
    "ScientificValidator",
    "ValidationResult",
    "EnrichmentPipeline",
    "EnrichedRecord",
]
```
</action>
<acceptance_criteria>
- Pipeline uses EnrichmentPipeline for coordinate/unit normalization
- Scientific validation runs on enriched records
- Provenance tracked for all enrichment steps
- Exports all new classes in __init__.py
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.cli ingest --all` runs full pipeline with normalization
- Coordinates normalized to ICRS/J2000 with validation
- Units converted to SI with original preserved
- Content-hash deduplication works (xxh3)
- Provenance tracked per field (identified/discovered/verified)
- Scientific validation catches implausible values
- Cross-source entity resolution ready for Phase 3

## Must Haves (Goal-Backward Verification)
- [ ] CoordinateNormalizer: ICRS/J2000, frame conversion, validation
- [ ] UnitNormalizer: SI conversion with Astropy, quantity detection
- [ ] DeduplicationManager: xxh3 content hash, DOI/arXiv/source_id checks
- [ ] EntityResolver: coordinate matching (1"/10"), name fuzzy matching
- [ ] ScientificValidator: coordinates, pm, parallax, RV, mag, Teff, logg, [Fe/H], exoplanet
- [ ] EnrichmentPipeline: coordinates, units, validation, provenance
- [ ] Provenance per field: identified/discovered/verified/user_provided/inferred
- [ ] Pipeline integrates all components end-to-end