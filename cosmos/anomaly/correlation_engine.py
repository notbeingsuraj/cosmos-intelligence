"""General-purpose cross-dataset correlation engine."""

from typing import List, Dict, Any, Optional, Tuple, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from scipy.signal import correlate, correlation_lags
from scipy.stats import pearsonr, spearmanr
from scipy.stats import permutation_test
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class AlignmentConfig:
    resample_freq: str = '1min'
    max_gap_fill: int = 5  # minutes
    interpolation_method: str = 'time'

@dataclass
class CorrelationConfig:
    max_lag_minutes: int = 360  # 6 hours
    min_overlap_points: int = 100
    permutation_tests: int = 1000
    significance_level: float = 0.01
    bonferroni_correction: bool = True

@dataclass
class CorrelationResult:
    dataset_1: str
    param_1: str
    dataset_2: str
    param_2: str
    correlation: float
    lag_minutes: int
    p_value: float
    significant: bool
    n_overlapping: int
    lag_at_peak: int
    method: str  # 'pearson', 'spearman', 'cross_correlation'

class CorrelationEngine:
    """General cross-dataset correlation engine."""
    
    def __init__(self, align_config: Optional[AlignmentConfig] = None,
                 corr_config: Optional[CorrelationConfig] = None):
        self.align_config = align_config or AlignmentConfig()
        self.corr_config = corr_config or CorrelationConfig()
    
    def align_time_series(self, 
                         data_1: pd.DataFrame, 
                         data_2: pd.DataFrame,
                         time_col: str = 'time',
                         freq: str = None) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Align two time series to common grid."""
        freq = freq or self.align_config.resample_freq
        
        # Ensure datetime index
        df1 = data_1.copy()
        df2 = data_2.copy()
        
        if not isinstance(df1.index, pd.DatetimeIndex):
            df1 = df1.set_index(pd.to_datetime(df1[time_col]))
        if not isinstance(df2.index, pd.DatetimeIndex):
            df2 = df2.set_index(pd.to_datetime(df2[time_col]))
        
        # Resample
        df1_resampled = df1.resample(self.align_config.resample_freq).ffill(
            limit=self.align_config.max_gap_fill
        ).interpolate(method=self.align_config.interpolation_method)
        
        df2_resampled = df2.resample(self.align_config.resample_freq).ffill(
            limit=self.align_config.max_gap_fill
        ).interpolate(method=self.align_config.interpolation_method)
        
        # Find common time range
        common_start = max(df1_resampled.index[0], df2_resampled.index[0])
        common_end = min(df1_resampled.index[-1], df2_resampled.index[-1])
        
        if common_start >= common_end:
            raise ValueError("No overlapping time range")
        
        df1_aligned = df1_resampled.loc[common_start:common_end]
        df2_aligned = df2_resampled.loc[common_start:common_end]
        
        return df1_aligned, df2_aligned
    
    def cross_correlation(self, 
                         series_1: pd.Series, 
                         series_2: pd.Series,
                         max_lag: int = None) -> CorrelationResult:
        """Compute cross-correlation with lag search and permutation test."""
        max_lag = max_lag or self.corr_config.max_lag_minutes
        
        # Align and drop NaN
        valid = ~(series_1.isna() | series_2.isna())
        if valid.sum() < self.corr_config.min_overlap_points:
            raise ValueError(f"Insufficient overlap: {valid.sum()} points")
        
        s1 = series_1[valid].values
        s2 = series_2[valid].values
        
        # Normalize
        s1_norm = (s1 - s1.mean()) / s1.std()
        s2_norm = (s2 - s2.mean()) / s2.std()
        
        # Cross-correlation
        corr = correlate(s1_norm, s2_norm, mode='full')
        lags = correlation_lags(len(s1_norm), len(s2_norm), mode='full')
        
        # Limit to max lag
        max_lag_idx = min(self.corr_config.max_lag_minutes, len(corr) // 2)
        center = len(corr) // 2
        start = max(0, center - max_lag_idx)
        end = min(len(corr), center + max_lag_idx + 1)
        
        corr_window = corr[start:end]
        lags_window = lags[start:end]
        
        # Find peak
        peak_idx = np.argmax(np.abs(corr[start:end]))
        peak_lag = lags[start:end][peak_idx]
        peak_corr = corr[start:end][peak_idx]
        
        # Permutation test for significance
        n_perms = self.corr_config.permutation_tests
        perm_corrs = []
        
        s2_shuffled = s2_norm.copy()
        for _ in range(self.corr_config.permutation_tests):
            np.random.shuffle(s2_shuffled)
            perm_corr = correlate(s1_norm, s2_shuffled, mode='full')
            perm_corrs.append(np.max(np.abs(perm_corr[start:end])))
        
        p_value = np.mean(np.abs(np.array(perm_corrs)) >= abs(peak_corr))
        
        # Bonferroni correction
        if self.corr_config.bonferroni_correction:
            # Would need to know number of tests - placeholder
            p_value_adj = min(p_value * 10, 1.0)  # Conservative
        else:
            p_value_adj = p_value
        
        return CorrelationResult(
            dataset_1="",  # To be filled by caller
            param_1="",
            dataset_2="",
            param_2="",
            correlation=float(peak_corr),
            lag_minutes=int(peak_lag),
            p_value=float(p_value_adj),
            significant=p_value_adj < self.corr_config.significance_level,
            n_overlapping=valid.sum(),
            lag_at_peak=int(peak_lag),
            method='cross_correlation'
        )
    
    def compute_correlation_matrix(self, 
                                  df1: pd.DataFrame, 
                                  df2: pd.DataFrame,
                                  cols_1: List[str],
                                  cols_2: List[str]) -> List[CorrelationResult]:
        """Compute all pairwise correlations between two DataFrames."""
        df1_aligned, df2_aligned = self.align_time_series(df1, df2)
        
        results = []
        for col1 in cols_1:
            for col2 in cols_2:
                if col1 not in df1_aligned.columns or col2 not in df2_aligned.columns:
                    continue
                
                try:
                    result = self.cross_correlation(
                        df1_aligned[col1], 
                        df2_aligned[col2]
                    )
                    result.dataset_1 = "df1"
                    result.param_1 = col1
                    result.dataset_2 = "df2"
                    result.param_2 = col2
                    results.append(result)
                except Exception as e:
                    logger.warning("correlation_failed", col1=col1, col2=col2, error=str(e))
        
        return results
    
    def detect_coupling_change(self, 
                              current_results: List[CorrelationResult],
                              baseline_results: List[CorrelationResult],
                              threshold: float = 0.3) -> List[Dict]:
        """Detect significant changes in coupling vs baseline."""
        changes = []
        
        for curr in current_results:
            for base in baseline_results:
                if (curr.param_1 == base.param_1 and curr.param_2 == base.param_2 and
                    curr.dataset_1 == base.dataset_1 and curr.dataset_2 == base.dataset_2):
                    
                    change = abs(curr.correlation - base.correlation)
                    if change > threshold:
                        changes.append({
                            'type': 'coupling_change',
                            'param_1': curr.param_1,
                            'param_2': curr.param_2,
                            'current_correlation': curr.correlation,
                            'baseline_correlation': base.correlation,
                            'change': curr.correlation - base.correlation,
                            'current_lag': curr.lag_minutes,
                            'baseline_lag': base.lag_minutes,
                            'significance_change': curr.significant != base.significant,
                        })
        
        return changes
    
    def compute_newell_coupling(self, solar_wind_data: pd.DataFrame) -> pd.Series:
        """Compute Newell coupling function: v^(4/3) * B^(2/3) * sin^8(theta/2)"""
        # v in km/s, B in nT
        v = solar_wind_data['speed'] * 1000  # m/s
        B = np.sqrt(solar_wind_data['imf_bx']**2 + 
                   solar_wind_data['imf_by']**2 + 
                   solar_wind_data['imf_bz']**2) * 1e-9  # T
        theta = np.arctan2(solar_wind_data['imf_by'], solar_wind_data['imf_bz'])
        
        coupling = v**(4/3) * (solar_wind_data['imf_bt'] * 1e-9)**(2/3) * np.sin(np.abs(theta)/2)**(8/3)
        return pd.Series(coupling, index=solar_wind_data.index, name='newell_coupling')
    
    def compute_epsilon_parameter(self, solar_wind_data: pd.DataFrame) -> pd.Series:
        """Compute epsilon parameter: v * B^2 * sin^4(theta/2) * l0^2"""
        v = solar_wind_data['speed'] * 1000  # m/s
        B = np.sqrt(solar_wind_data['imf_bx']**2 + 
                   solar_wind_data['imf_by']**2 + 
                   solar_wind_data['imf_bz']**2) * 1e-9  # T
        theta = np.arctan2(solar_wind_data['imf_by'], solar_wind_data['imf_bz'])
        l0 = 7 * 6.371e6  # 7 Earth radii in meters
        
        epsilon = v * (B**2) * np.sin(np.abs(theta)/2)**4 * (7 * 6.371e6)**2
        return pd.Series(epsilon, index=solar_wind_data.index, name='epsilon_parameter')