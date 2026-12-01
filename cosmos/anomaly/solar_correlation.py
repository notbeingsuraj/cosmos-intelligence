"""Solar wind - geomagnetic correlation engine."""

from typing import List, Dict, Any, Optional, Tuple
import numpy as np
import pandas as pd
from scipy.signal import correlate, correlation_lags
from scipy.stats import pearsonr, spearmanr
import structlog

from cosmos.anomaly.solar_preprocessing import SolarWindData, GeomagneticData
from cosmos.logging import get_logger

logger = get_logger(__name__)

class SolarWindCorrelationEngine:
    """Compute and analyze solar wind - geomagnetic correlations."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.max_lag_hours = self.config.get('max_lag_hours', 6)
        self.min_overlap_hours = self.config.get('min_overlap_hours', 1)
    
    def align_time_series(self, solar: 'SolarWindData', geo: 'GeomagneticData',
                         freq: str = '1min') -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Align solar wind and geomagnetic time series to common grid."""
        # Create DataFrames
        solar_df = pd.DataFrame({
            'speed': solar.speed,
            'density': solar.density,
            'imf_bz': solar.imf_bz,
            'imf_bt': solar.imf_bt,
            'flow_pressure': solar.flow_pressure,
        }, index=pd.DatetimeIndex(solar.time))
        
        geo_df = pd.DataFrame({
            'kp': geo.kp_index,
            'ap': geo.ap_index,
            'dst': geo.dst_index,
            'ae': geo.ae_index,
        }, index=pd.DatetimeIndex(geo.time))
        
        # Resample to common frequency
        solar_resampled = solar_df.resample('1min').ffill(limit=5).interpolate()
        geo_resampled = geo_df.resample('1min').ffill(limit=5).interpolate()
        
        # Align on common time range
        common_start = max(solar_resampled.index[0], geo_resampled.index[0])
        common_end = min(solar_resampled.index[-1], geo_resampled.index[-1])
        
        solar_aligned = solar_resampled.loc[common_start:common_end]
        geo_aligned = geo_resampled.loc[common_start:common_end]
        
        return solar_aligned, geo_aligned
    
    def cross_correlation(self, solar: pd.Series, geo: pd.Series, 
                         max_lag_minutes: int = 360) -> Dict:
        """Compute cross-correlation with lag search."""
        # Remove NaN
        valid = ~(np.isnan(solar) | np.isnan(geo))
        if np.sum(valid) < 100:
            return {'error': 'Insufficient overlapping data'}
        
        solar_clean = solar[valid].values
        geo_clean = geo[valid].values
        
        # Normalize
        solar_norm = (solar_clean - np.mean(solar_clean)) / np.std(solar_clean)
        geo_norm = (geo_clean - np.mean(geo_clean)) / np.std(geo_clean)
        
        # Cross-correlation
        corr = correlate(solar_norm, geo_norm, mode='full')
        lags = correlation_lags(len(solar_norm), len(geo_norm), mode='full')
        
        # Convert lags to minutes
        lag_minutes = lags * 1  # 1 minute resolution
        
        # Find peak within reasonable lag range
        max_lag_idx = self.max_lag_hours * 60
        valid_lags = np.abs(lags) <= max_lag_idx
        
        if np.any(valid_lags):
            peak_idx = np.argmax(np.abs(corr[valid_lags]))
            peak_lag = lags[valid_lags][peak_idx]
            peak_corr = corr[valid_lags][peak_idx]
        else:
            peak_lag = 0
            peak_corr = 0
        
        # Significance via permutation test
        n_permutations = 1000
        perm_corrs = []
        geo_shuffled = geo_norm.copy()
        for _ in range(n_permutations):
            np.random.shuffle(geo_shuffled)
            perm_corr = correlate(solar_norm, geo_shuffled, mode='full')
            perm_corrs.append(np.max(np.abs(perm_corr[valid_lags])))
        
        p_value = np.mean(np.abs(np.array(perm_corrs)) >= abs(peak_corr))
        
        return {
            'peak_correlation': float(peak_corr),
            'peak_lag_minutes': int(peak_lag),
            'p_value': float(p_value),
            'significant': p_value < 0.01,
            'n_overlapping': int(np.sum(valid)),
        }
    
    def analyze_solar_geomagnetic_coupling(self, solar: 'SolarWindData', 
                                          geo: 'GeomagneticData') -> Dict:
        """Comprehensive solar wind - geomagnetic coupling analysis."""
        solar_df, geo_df = self.align_time_series(solar, geo)
        
        results = {}
        
        # Key coupling parameters
        couplings = [
            ('imf_bz', 'kp', 'IMF Bz vs Kp'),
            ('imf_bz', 'dst', 'IMF Bz vs Dst'),
            ('imf_bz', 'ap', 'IMF Bz vs Ap'),
            ('imf_bt', 'kp', 'IMF Bt vs Kp'),
            ('flow_pressure', 'kp', 'Dynamic Pressure vs Kp'),
            ('speed', 'kp', 'Solar Wind Speed vs Kp'),
            ('density', 'kp', 'Density vs Kp'),
            ('newell_coupling', 'kp', 'Newell Coupling vs Kp'),
            ('epsilon', 'kp', 'Epsilon Parameter vs Kp'),
        ]
        
        for solar_col, geo_col, name in couplings:
            if solar_col in solar_df.columns and geo_col in geo_df.columns:
                result = self.cross_correlation(solar_df[solar_col], geo_df[geo_col])
                results[name] = result
        
        # Identify strongest coupling
        significant = {k: v for k, v in results.items() if v.get('significant', False)}
        if significant:
            strongest = max(significant.items(), key=lambda x: abs(x[1]['peak_correlation']))
            results['strongest_coupling'] = strongest
        
        return {
            'couplings': results,
            'n_overlapping_minutes': len(solar_df),
            'time_range': {
                'start': solar_df.index[0].isoformat(),
                'end': solar_df.index[-1].isoformat(),
            }
        }
    
    def detect_correlation_anomalies(self, solar: 'SolarWindData', 
                                    geo: 'GeomagneticData',
                                    baseline_results: Dict = None) -> List[Dict]:
        """Detect anomalies in coupling behavior."""
        current = self.analyze_solar_geomagnetic_coupling(solar, geo)
        
        anomalies = []
        
        if baseline_results:
            for key in current['couplings']:
                if key in baseline_results:
                    current_corr = current['couplings'][key].get('peak_correlation', 0)
                    baseline_corr = baseline_results[key].get('peak_correlation', 0)
                    
                    # Significant change in coupling
                    if abs(current_corr - baseline_corr) > 0.3:
                        yield {
                            'anomaly_id': f"corr_change_{key}",
                            'method': 'coupling_change',
                            'coupling': key,
                            'current_correlation': current_corr,
                            'baseline_correlation': baseline_corr,
                            'change': current_corr - baseline_corr,
                            'method': 'coupling_change',
                        }
        
        return list(anomalies)
    
    def compute_newell_coupling(self, solar: 'SolarWindData') -> np.ndarray:
        """Compute Newell coupling function: v^(4/3) * B^(2/3) * sin^8(theta/2)"""
        v = solar.speed * 1000  # m/s
        B = np.sqrt(solar.imf_bx**2 + solar.imf_by**2 + solar.imf_bz**2) * 1e-9  # T
        theta = np.arctan2(solar.imf_by, solar.imf_bz)
        
        coupling = v**(4/3) * (solar.imf_bt * 1e-9)**(2/3) * np.sin(np.abs(theta)/2)**(8/3)
        return coupling
    
    def compute_epsilon_parameter(self, solar: 'SolarWindData') -> np.ndarray:
        """Compute epsilon parameter: v * B^2 * sin^4(theta/2) * l0^2"""
        v = solar.speed * 1000  # m/s
        B = np.sqrt(solar.imf_bx**2 + solar.imf_by**2 + solar.imf_bz**2) * 1e-9  # T
        theta = np.arctan2(solar.imf_by, solar.imf_bz)
        l0 = 7 * 6.371e6  # 7 Earth radii in meters
        
        epsilon = v * (B**2) * (np.sin(np.abs(theta)/2)**4) * (l0**2)
        return epsilon  # Watts