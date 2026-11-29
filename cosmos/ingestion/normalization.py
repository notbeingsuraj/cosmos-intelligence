"""Coordinate and unit normalization using Astropy."""

from datetime import datetime
from typing import Optional, Any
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
    value_si: float
    unit_si: str
    value_original: float
    unit_original: str
    quantity_type: str

class CoordinateNormalizer:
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
        
        ra_val = float(ra) if ra is not None else 0.0
        dec_val = float(dec) if dec is not None else 0.0
        
        unit_obj = cls._parse_unit(unit)
        frame_cls = cls._get_frame_class(frame)
        
        if epoch:
            time_obj = Time(epoch)
        else:
            time_obj = Time("J2000")
        
        if obstime:
            time_obj = Time(obstime)
        
        coord = SkyCoord(
            ra=ra_val * unit_obj,
            dec=dec_val * unit_obj,
            frame=cls._get_frame_class(frame),
            obstime=time_obj,
        )
        
        icrs_coord = coord.transform_to(ICRS())
        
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
        unit_str = unit_str.lower().strip()
        unit_map = {
            "deg": u.deg, "degree": u.deg, "degrees": u.deg,
            "rad": u.rad, "radian": u.rad,
            "hour": u.hourangle, "hourangle": u.hourangle, "h": u.hourangle,
        }
        return unit_map.get(unit_str, u.deg)
    
    @classmethod
    def _get_frame_class(cls, frame_str: str):
        frame_str = frame_str.lower().strip()
        for canonical, aliases in cls.FRAME_ALIASES.items():
            if frame_str in aliases:
                return cls.SUPPORTED_FRAMES[canonical]
        return ICRS
    
    @classmethod
    def validate_coordinates(cls, ra: float, dec: float) -> tuple[bool, list[str]]:
        errors = []
        if not (-360 <= ra <= 360):
            errors.append(f"RA out of range: {ra}")
        if not (-90 <= dec <= 90):
            errors.append(f"Dec out of range: {dec}")
        return len(errors) == 0, errors


class UnitNormalizer:
    QUANTITY_PATTERNS = {
        "length": ["m", "km", "pc", "kpc", "ly", "au", "rsun", "cm", "mm"],
        "mass": ["kg", "g", "msun", "mjup", "mearth"],
        "time": ["s", "d", "yr", "day", "year", "h", "hour", "min"],
        "temperature": ["k", "kelvin", "c", "celsius", "f", "fahrenheit"],
        "angle": ["deg", "rad", "arcsec", "arcmin", "mas", "uas"],
        "velocity": ["km/s", "m/s", "c", "kms"],
        "frequency": ["hz", "ghz", "mhz", "khz"],
        "flux": ["jy", "jansky", "w/m2", "erg/s/cm2"],
        "magnitude": ["mag", "abmag", "vegamag"],
    }
    
    SI_UNITS = {
        "length": "m", "mass": "kg", "time": "s", "temperature": "K",
        "angle": "rad", "velocity": "m/s", "frequency": "Hz",
        "flux": "W/m^2", "magnitude": "mag",
    }
    
    @classmethod
    def detect_quantity_type(cls, unit: str) -> str:
        unit = unit.lower().strip()
        for qtype, units in cls.QUANTITY_PATTERNS.items():
            if unit in units:
                return qtype
        return "unknown"
    
    @classmethod
    def normalize_to_si(cls, value: float, unit: str) -> "NormalizedQuantity":
        qtype = cls.detect_quantity_type(unit)
        si_unit = cls.SI_UNITS.get(qtype, unit)
        
        try:
            from astropy import units as u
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
            from cosmos.logging import get_logger
            logger = get_logger(__name__)
            logger.warning("unit_conversion_failed", value=value, unit=unit, error=str(e))
            return NormalizedQuantity(
                value_si=value, unit_si=unit, value_original=value,
                unit_original=unit, quantity_type=qtype,
            )


class EpochConverter:
    @staticmethod
    def convert_epoch(coord, from_epoch: str, to_epoch: str = "J2000"):
        from_time = Time(from_epoch)
        to_time = Time(to_epoch)
        return coord.transform_to(ICRS(obstime=to_time))
    
    @staticmethod
    def j2000_to_b1950(coord):
        from astropy.coordinates import FK5
        return coord.transform_to(FK5(equinox="B1950"))
    
    @staticmethod
    def b1950_to_j2000(coord):
        return coord.transform_to(ICRS())