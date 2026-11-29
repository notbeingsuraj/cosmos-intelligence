"""Record enrichment with normalization, validation, provenance."""

from typing import Optional, Any
from datetime import datetime
from dataclasses import dataclass
import structlog

from cosmos.ingestion.normalization import CoordinateNormalizer, UnitNormalizer
from cosmos.ingestion.validators import ScientificValidator
from cosmos.ingestion.provenance import ProvenanceTracker, ProvenanceType
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class EnrichedRecord:
    data: dict
    normalized_coordinates: Optional[dict] = None
    normalized_units: dict = None
    validation_result: Optional[Any] = None
    provenance: dict = None

class EnrichmentPipeline:
    def __init__(self, source_id: str, job_id: str):
        self.source_id = source_id
        self.job_id = job_id
        self.provenance_tracker = ProvenanceTracker(source_id)
    
    async def enrich_publication(self, record: dict) -> EnrichedRecord:
        enriched = record.copy()
        
        if "published_date" in enriched and enriched["published_date"]:
            enriched["published_date"] = self._normalize_date(enriched["published_date"])
        
        if "authors" in enriched:
            enriched["authors"] = self._normalize_authors(enriched["authors"])
        
        if "categories" in enriched:
            enriched["categories"] = self._normalize_categories(enriched["categories"])
        
        provenance = self.provenance_tracker.create_provenance_jsonb({
            "title": ProvenanceType.IDENTIFIED,
            "authors": ProvenanceType.IDENTIFIED,
            "abstract": ProvenanceType.IDENTIFIED,
            "categories": ProvenanceType.IDENTIFIED,
            "published_date": ProvenanceType.IDENTIFIED,
            "doi": ProvenanceType.IDENTIFIED,
        })
        
        return EnrichedRecord(data=enriched, provenance=provenance)
    
    async def enrich_observation(self, record: dict) -> EnrichedRecord:
        enriched = record.copy()
        
        # Normalize coordinates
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
        
        # Normalize units
        quantity_fields = {
            "parallax": "mas", "parallax_error": "mas",
            "pm_ra": "mas/yr", "pm_dec": "mas/yr",
            "radial_velocity": "km/s", "radial_velocity_error": "km/s",
            "teff_val": "K", "logg_val": "dex", "mh_val": "dex",
            "phot_g_mean_mag": "mag", "phot_bp_mean_mag": "mag", "phot_rp_mean_mag": "mag",
            "pl_orbper": "day", "pl_rade": "earth_radius", "pl_masse": "earth_mass", "pl_eqt": "K",
            "st_teff": "K", "st_rad": "solRad", "st_mass": "solMass", "sy_dist": "pc",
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
        
        # Validate
        validation = ScientificValidator.validate_record("observation", enriched)
        
        # Provenance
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
    
    def _normalize_date(self, date_str: str) -> str:
        if not date_str:
            return None
        formats = [
            "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S", "%Y/%m/%d", "%Y%m%d",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt).date().isoformat()
            except ValueError:
                continue
        return date_str
    
    def _normalize_authors(self, authors: Any) -> list[str]:
        if isinstance(authors, str):
            return [authors.strip()]
        elif isinstance(authors, list):
            return [str(a).strip() for a in authors if a]
        return []
    
    def _normalize_categories(self, categories: Any) -> list[str]:
        if isinstance(categories, str):
            return [c.strip() for c in categories.split(",") if c.strip()]
        elif isinstance(categories, list):
            return [str(c).strip() for c in categories if c]
        return []