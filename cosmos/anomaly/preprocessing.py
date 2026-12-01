"""Light curve preprocessing for TESS/Kepler anomaly detection."""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import numpy as np
import pandas as pd
import lightkurve as lk
from astropy.timeseries import LombScargle
from scipy.signal import find_peaks
import structlog

from cosmos.ingestion.normalization import CoordinateNormalizer
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class LightCurveData:
    time: np.ndarray          # days (BJD)
    flux: np.ndarray          # normalized flux
    flux_err: np.ndarray      # flux uncertainties
    quality: np.ndarray       # quality flags
    cadence: float            # seconds
    sector: int
    target_id: str
    ra: float
    dec: float
    period: Optional[float] = None  # known period (days)


class LightCurvePreprocessor:
    """Preprocess TESS/Kepler light curves for anomaly detection."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.detrend_window = self.config.get('detrend_window', 401)  # lightkurve default
        self.sigma_clip = self.config.get('sigma_clip', 5.0)
        self.min_points = self.config.get('min_points', 100)
    
    def load_from_mast(self, target_id: str, mission: str = 'TESS', 
                       sector: Optional[int] = None) -> List[LightCurveData]:
        """Download and load light curves from MAST via lightkurve."""
        search_result = lk.search_lightcurve(target_id, mission=mission)
        if sector:
            search_result = search_result.filter(sector=sector)
        
        light_curves = search_result.download_all()
        results = []
        
        for lc in light_curves:
            # Remove NaNs and bad quality flags
            clean_lc = lc.remove_nans().remove_outliers(sigma=20)
            
            # Detrend
            flat_lc = clean_lc.flatten(window_length=401, polyorder=2)
            
            # Normalize flux to median = 1
            flux_norm = flat_lc.flux / np.nanmedian(flat_lc.flux)
            
            lc_data = LightCurveData(
                time=clean_lc.time.value,
                flux=flux_norm,
                flux_err=flat_lc.flux_err.value if flat_lc.flux_err is not None else np.ones_like(flux_norm) * 0.001,
                quality=clean_lc.quality.value if clean_lc.quality is not None else np.zeros_like(flux_norm, dtype=int),
                cadence=float(np.nanmedian(np.diff(clean_lc.time.value))) * 86400,  # seconds
                sector=clean_lc.sector if hasattr(clean_lc, 'sector') else 0,
                target_id=str(clean_lc.targetid) if hasattr(clean_lc, 'targetid') else 'unknown',
                ra=float(clean_lc.ra) if hasattr(clean_lc, 'ra') else 0.0,
                dec=float(clean_lc.dec) if hasattr(clean_lc, 'dec') else 0.0,
            )
            results.append(lc_data)
        
        return results
    
    def load_from_fits(self, filepath: str) -> LightCurveData:
        """Load light curve from local FITS file."""
        lc = lk.read(filepath)
        # Same preprocessing as above...
        pass
    
    def detrend(self, lc_data: LightCurveData, window: int = 401) -> LightCurveData:
        """Apply flattening/detrending using lightkurve."""
        lc = lk.LightCurve(time=lc_data.time, flux=lc_data.flux, flux_err=lc_data.flux_err)
        flat_lc = lc.flatten(window_length=self.detrend_window, polyorder=2)
        
        # Update flux with detrended version
        lc_data.flux = flat_lc.flux
        lc_data.flux_err = flat_lc.flux_err if flat_lc.flux_err is not None else lc_data.flux_err
        return lc_data
    
    def sigma_clip(self, lc_data: LightCurveData, sigma: float = 5.0) -> LightCurveData:
        """Remove outliers via sigma clipping."""
        flux = lc_data.flux
        median = np.nanmedian(lc_data.flux)
        std = np.nanstd(lc_data.flux)
        mask = np.abs(lc_data.flux - median) < self.sigma_clip * std
        
        return LightCurveData(
            time=lc_data.time[mask],
            flux=lc_data.flux[mask],
            flux_err=lc_data.flux_err[mask],
            quality=lc_data.quality[mask],
            cadence=lc_data.cadence,
            sector=lc_data.sector,
            target_id=lc_data.target_id,
            ra=lc_data.ra,
            dec=lc_data.dec,
            period=lc_data.period,
        )
    
    def phase_fold(self, lc_data: LightCurveData, period: float, epoch: float = 0.0) -> LightCurveData:
        """Phase-fold light curve on given period."""
        phase = ((lc_data.time - epoch) / lc_data.period) % 1.0
        sort_idx = np.argsort(phase)
        
        return LightCurveData(
            time=lc_data.time[sort_idx],
            flux=lc_data.flux[sort_idx],
            flux_err=lc_data.flux_err[sort_idx],
            quality=lc_data.quality[sort_idx],
            cadence=lc_data.cadence,
            sector=lc_data.sector,
            target_id=lc_data.target_id,
            ra=lc_data.ra,
            dec=lc_data.dec,
            period=lc_data.period,
        )
    
    def compute_periodogram(self, lc_data: LightCurveData, 
                           min_period: float = 0.1, max_period: float = 50.0) -> Dict:
        """Compute Lomb-Scargle periodogram."""
        ls = LombScargle(lc_data.time, lc_data.flux, lc_data.flux_err)
        frequency, power = ls.autopower(
            minimum_frequency=1.0/max_period,
            maximum_frequency=1.0/min_period,
            samples_per_peak=10
        )
        
        # Find peaks
        from scipy.signal import find_peaks
        peaks, _ = find_peaks(power, height=np.max(power)*0.1, distance=100)
        
        periods = 1.0 / frequency[peaks]
        powers = power[peaks]
        
        return {
            'periods': periods,
            'powers': powers,
            'best_period': periods[np.argmax(powers)] if len(periods) > 0 else None,
            'frequency': frequency,
            'power': power,
        }
    
    def detect_transits_bls(self, lc_data: LightCurveData,
                           min_period: float = 0.5, max_period: float = 50.0) -> Dict:
        """Box Least Squares transit search."""
        try:
            from astropy.timeseries import BoxLeastSquares
            model = BoxLeastSquares(lc_data.time, lc_data.flux, lc_data.flux_err)
            period_grid = np.linspace(0.5, 50, 10000)
            results = model.power(period_grid, duration=0.1)
            
            best_idx = np.argmax(results.power)
            return {
                'period': results.period[best_idx],
                'power': results.power[best_idx],
                'depth': results.depth[best_idx],
                'duration': results.duration[best_idx],
                'transit_time': results.transit_time[best_idx],
            }
        except ImportError:
            logger.warning("bls_not_available", message="astropy.timeseries.BoxLeastSquares not available")
            return {}
    
    def extract_features(self, lc_data: LightCurveData) -> Dict:
        """Extract statistical features for ML anomaly detection."""
        flux = lc_data.flux
        time = lc_data.time
        
        features = {
            'mean_flux': np.nanmean(lc_data.flux),
            'std_flux': np.nanstd(lc_data.flux),
            'skew': self._skew(lc_data.flux),
            'kurtosis': self._kurtosis(lc_data.flux),
            'mad': np.nanmedian(np.abs(lc_data.flux - np.nanmedian(lc_data.flux))),
            'rms': np.sqrt(np.nanmean(lc_data.flux**2)),
            'percentile_5': np.nanpercentile(lc_data.flux, 5),
            'percentile_95': np.nanpercentile(lc_data.flux, 95),
            'cadence': lc_data.cadence,
            'duration': lc_data.time[-1] - lc_data.time[0],
            'n_points': len(lc_data.time),
            'duty_cycle': len(lc_data.time) / (lc_data.time[-1] - lc_data.time[0]) * lc_data.cadence / 86400,
        }
        
        # Add periodogram features if period known
        if lc_data.period:
            pg = self.compute_periodogram(lc_data)
            if pg['best_period']:
                features['period'] = lc_data.period
                features['ls_best_period'] = pg['best_period']
                features['ls_max_power'] = np.max(pg['power']) if pg['power'] is not None else 0
        
        return features
    
    def _skew(self, data: np.ndarray) -> float:
        from scipy.stats import skew
        return float(skew(data, nan_policy='omit'))
    
    def _kurtosis(self, data: np.ndarray) -> float:
        from scipy.stats import kurtosis
        return float(kurtosis(data, nan_policy='omit'))


# Need to add imports at top
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import numpy as np
import pandas as pd
import lightkurve as lk
from astropy.timeseries import LombScargle
from scipy.signal import find_peaks
import structlog
import lightkurve as lk

from cosmos.ingestion.normalization import CoordinateNormalizer
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class LightCurveData:
    time: np.ndarray          # days (BJD)
    flux: np.ndarray          # normalized flux
    flux_err: np.ndarray      # flux uncertainties
    quality: np.ndarray       # quality flags
    cadence: float            # seconds
    sector: int
    target_id: str
    ra: float
    dec: float
    period: Optional[float] = None  # known period (days)