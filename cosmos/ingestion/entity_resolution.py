"""Cross-source entity resolution for astronomical objects."""

from typing import Optional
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
    match_type: str

class EntityResolver:
    EXACT_MATCH_ARCSEC = 1.0
    FUZZY_MATCH_ARCSEC = 10.0
    NAME_EXACT_THRESHOLD = 100
    NAME_FUZZY_THRESHOLD = 85
    
    @classmethod
    def match_by_coordinates(
        cls,
        coord_1: SkyCoord,
        coord_2: SkyCoord,
        max_separation_arcsec: float = FUZZY_MATCH_ARCSEC,
    ) -> tuple[bool, float]:
        separation = coord_1.separation(coord_2)
        arcsec = separation.to(u.arcsec).value
        return arcsec <= max_separation_arcsec, arcsec
    
    @classmethod
    def match_by_name(cls, name_1: str, name_2: str) -> tuple[bool, float]:
        if not name_1 or not name_2:
            return False, 0.0
        
        n1 = cls._normalize_name(name_1)
        n2 = cls._normalize_name(name_2)
        
        if n1 == n2:
            return True, 100.0
        
        ratio = fuzz.ratio(n1, n2)
        partial_ratio = fuzz.partial_ratio(n1, n2)
        token_sort = fuzz.token_sort_ratio(n1, n2)
        token_set = fuzz.token_set_ratio(n1, n2)
        
        max_score = max(ratio, partial_ratio, token_sort, token_set)
        return max_score >= cls.NAME_FUZZY_THRESHOLD, max_score
    
    @staticmethod
    def _normalize_name(name: str) -> str:
        import re
        name = name.strip()
        name = re.sub(r'^(HD|HIP|TYC|Gaia|WISE|2MASS|SDSS|PSR|FRB|GRB|SN|AT|ZTF)\s*', '', name, flags=re.IGNORECASE)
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
        matches = []
        
        for r1 in source_1_records:
            if not all(k in r1 for k in coord_fields):
                continue
            
            coord_1 = SkyCoord(ra=r1[coord_fields[0]] * u.deg, dec=r1[coord_fields[1]] * u.deg, frame="icrs")
            
            for r2 in source_2_records:
                if not all(k in r2 for k in coord_fields):
                    continue
                
                coord_2 = SkyCoord(ra=r2[coord_fields[0]] * u.deg, dec=r2[coord_fields[1]] * u.deg, frame="icrs")
                
                coord_match, distance = cls.match_by_coordinates(coord_1, coord_2)
                if not coord_match:
                    continue
                
                name_match, name_score = cls.match_by_name(r1.get(name_field, ""), r2.get(name_field, ""))
                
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
        
        matches.sort(key=lambda m: m.confidence, reverse=True)
        return matches