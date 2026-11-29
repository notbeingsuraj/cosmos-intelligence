"""FITS parser for MAST light curves, images."""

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
                header = dict(hdul[0].header)
                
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