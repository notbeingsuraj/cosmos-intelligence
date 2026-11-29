"""Scientific validators for data plausibility."""

from typing import Optional
from dataclasses import dataclass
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
    @staticmethod
    def validate_coordinates(ra: float, dec: float) -> ValidationResult:
        return CoordinateNormalizer.validate_coordinates(ra, dec)
    
    @staticmethod
    def validate_proper_motion(pm_ra: float, pm_dec: float) -> ValidationResult:
        errors = []
        warnings = []
        
        if abs(pm_ra) > 1000:
            warnings.append(f"Unusually large pm_ra: {pm_ra} mas/yr")
        if abs(pm_dec) > 1000:
            warnings.append(f"Unusually large pm_dec: {pm_dec} mas/yr")
        if abs(pm_ra) > 5000 or abs(pm_dec) > 5000:
            errors.append(f"Extreme proper motion: pm_ra={pm_ra}, pm_dec={pm_dec} mas/yr")
        
        return ValidationResult(len(errors) == 0, errors, warnings)
    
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
            warnings.append(f"Parallax error > 2x parallax: {parallax_error} > {abs(parallax)*2}")
        
        return ValidationResult(len(errors) == 0, errors, warnings)
    
    @staticmethod
    def validate_radial_velocity(rv: float, rv_error: Optional[float] = None) -> ValidationResult:
        errors = []
        warnings = []
        
        if abs(rv) > 1000:
            warnings.append(f"High radial velocity: {rv} km/s")
        if abs(rv) > 5000:
            errors.append(f"Extreme radial velocity: {rv} km/s")
        
        return ValidationResult(len(errors) == 0, errors, warnings)
    
    @staticmethod
    def validate_magnitude(mag: float, band: str = "G") -> ValidationResult:
        errors = []
        warnings = []
        
        if band.upper() in ["G", "V", "R", "I"]:
            if mag < -10 or mag > 30:
                warnings.append(f"Unusual {band} magnitude: {mag}")
        elif band.upper() in ["BP", "RP"]:
            if mag < -5 or mag > 25:
                warnings.append(f"Unusual {band} magnitude: {mag}")
        
        return ValidationResult(len(errors) == 0, errors, warnings)
    
    @staticmethod
    def validate_temperature(teff: float) -> ValidationResult:
        errors = []
        warnings = []
        
        if teff < 1000 or teff > 100000:
            errors.append(f"Extreme temperature: {teff} K")
        elif teff < 2000 or teff > 50000:
            warnings.append(f"Unusual temperature: {teff} K")
        
        return ValidationResult(len(errors) == 0, errors, warnings)
    
    @staticmethod
    def validate_logg(logg: float) -> ValidationResult:
        errors = []
        warnings = []
        if logg < -1 or logg > 6:
            warnings.append(f"Unusual log g: {logg}")
        return ValidationResult(len(errors) == 0, errors, warnings)
    
    @staticmethod
    def validate_metallicity(fe_h: float) -> ValidationResult:
        errors = []
        warnings = []
        if fe_h < -5 or fe_h > 1:
            warnings.append(f"Unusual metallicity [Fe/H]: {fe_h}")
        return ValidationResult(len(errors) == 0, errors, warnings)
    
    @staticmethod
    def validate_exoplanet(params: dict) -> ValidationResult:
        errors = []
        warnings = []
        
        if "pl_orbper" in params:
            per = params["pl_orbper"]
            if per < 0.01 or per > 10000:
                warnings.append(f"Unusual orbital period: {per} days")
        if "pl_rade" in params:
            rad = params["pl_rade"]
            if rad < 0.1 or rad > 50:
                warnings.append(f"Unusual planet radius: {rad} Earth radii")
        if "pl_masse" in params:
            mass = params["pl_masse"]
            if mass < 0.01 or mass > 10000:
                warnings.append(f"Unusual planet mass: {mass} Earth masses")
        
        return ValidationResult(len(errors) == 0, errors, warnings)
    
    @staticmethod
    def validate_record(record_type: str, data: dict) -> ValidationResult:
        all_errors = []
        all_warnings = []
        
        if record_type == "publication":
            if not data.get("title"):
                all_errors.append("Missing title")
            if not data.get("authors"):
                all_errors.append("Missing authors")
        
        elif record_type == "observation":
            if "coordinates" in data and data["coordinates"]:
                coord_val = CoordinateNormalizer.validate_coordinates(
                    data["coordinates"].get("ra", 0), data["coordinates"].get("dec", 0)
                )
                all_errors.extend(coord_val.errors)
                all_warnings.extend(coord_val.warnings)
            
            if "pm_ra" in data and "pm_dec" in data:
                pm_val = ScientificValidator.validate_proper_motion(data["pm_ra"], data["pm_dec"])
                all_errors.extend(pm_val.errors)
                all_warnings.extend(pm_val.warnings)
            
            if "parallax" in data:
                par_val = ScientificValidator.validate_parallax(data["parallax"], data.get("parallax_error"))
                all_errors.extend(par_val.errors)
                all_warnings.extend(par_val.warnings)
        
        elif record_type == "exoplanet":
            exo_val = ScientificValidator.validate_exoplanet(data)
            all_errors.extend(exo_val.errors)
            all_warnings.extend(exo_val.warnings)
        
        return ValidationResult(len(all_errors) == 0, all_errors, all_warnings)