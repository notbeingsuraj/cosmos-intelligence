"""Anomaly detectors for solar wind and geomagnetic data."""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import numpy as np
import pandas as pd
from ruptures import Pelt, Binseg, KernelCPD
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from scipy.stats import ks_2samp, mannwhitneyu
from scipy.signal import find_peaks, correlate
import structlog

from cosmos.anomaly.solar_preprocessing import SolarWindData, GeomagneticData, SolarWindPreprocessor
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class SolarAnomalyResult:
    anomaly_id: str
    method: str
    start_time: datetime
    end_time: datetime
    anomaly_type: str  # 'change_point', 'outlier', 'correlation', 'storm'
    severity: str  # 'low', 'medium', 'high', 'critical'
    parameters: Dict
    metadata: Dict

class SolarWindAnomalyDetector:
    """Detect anomalies in solar wind and geomagnetic data."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.contamination = self.config.get('contamination', 0.01)
    
    def detect_change_points(self, data: SolarWindData, 
                            columns: List[str] = None,
                            method: str = 'pelt') -> List[Dict]:
        """Detect change points in solar wind parameters using ruptures."""
        if columns is None:
            columns = ['speed', 'density', 'temperature', 'imf_bz', 'imf_bt', 'flow_pressure']
        
        results = []
        for col in columns:
            if not hasattr(data, col):
                continue
            
            signal = getattr(data, col)
            signal = signal[~np.isnan(signal)]
            
            if len(signal) < 100:
                continue
            
            # Normalize
            signal_norm = (signal - np.nanmean(signal)) / np.nanstd(signal)
            
            try:
                if method == 'pelt':
                    algo = Pelt(model="rbf").fit(signal_norm.reshape(-1, 1))
                elif method == 'binseg':
                    algo = Binseg(model="rbf").fit(signal_norm.reshape(-1, 1))
                else:
                    algo = KernelCPD(kernel="rbf").fit(signal_norm.reshape(-1, 1))
                
                change_points = algo.predict(pen=10)
                
                for cp in change_points:
                    if cp < len(signal) - 1:  # Not the last point
                        before = signal_norm[:cp]
                        after = signal_norm[cp:]
                        
                        yield {
                            'anomaly_id': f"cp_{col}_{cp}",
                            'method': f'change_point_{method}',
                            'parameter': col,
                            'change_point_index': int(cp),
                            'change_point_time': str(data.time[cp]) if hasattr(data, 'time') else str(cp),
                            'before_mean': float(np.mean(before)),
                            'after_mean': float(np.mean(after)),
                            'jump_magnitude': float(np.abs(np.mean(after) - np.mean(before))),
                            'method': f'change_point_{method}',
                        }
            except Exception as e:
                logger.warning("change_point_failed", col=col, error=str(e))
    
    def detect_solar_wind_outliers(self, data: SolarWindData, 
                                   columns: List[str] = None) -> List[Dict]:
        """Detect outliers in solar wind parameters using IsolationForest."""
        if columns is None:
            columns = ['speed', 'density', 'temperature', 'imf_bz', 'imf_bt', 'flow_pressure']
        
        # Build feature matrix
        features = []
        valid_indices = []
        
        for i in range(len(getattr(data, columns[0]))):
            row = []
            valid = True
            for col in columns:
                val = getattr(data, col)[i]
                if np.isnan(val):
                    valid = False
                    break
                row.append(val)
            
            if valid:
                valid_indices.append(i)
                features.append([getattr(data, col)[i] for col in columns])
        
        if len(features) < 50:
            return []
        
        X = np.array(features)
        
        # Normalize
        from sklearn.preprocessing import RobustScaler
        scaler = RobustScaler()
        X_scaled = scaler.fit_transform(features)
        
        # Isolation Forest
        clf = IsolationForest(contamination=0.01, n_estimators=200, random_state=42, n_jobs=-1)
        scores = clf.fit_predict(X_scaled)
        scores_raw = -clf.score_samples(X_scaled)  # Higher = more anomalous
        
        # Local Outlier Factor
        from sklearn.neighbors import LocalOutlierFactor
        lof = LocalOutlierFactor(n_neighbors=20, contamination='auto', n_jobs=-1)
        lof_scores = lof.fit_predict(X_scaled)
        lof_raw = -lof.negative_outlier_factor_
        
        # Combine
        anomalies = []
        for idx, idx_orig in enumerate(valid_indices):
            if scores[idx] == -1 or lof_scores[idx] == -1:
                yield {
                    'anomaly_id': f"solar_outlier_{valid_indices[idx]}",
                    'method': 'isolation_forest' if scores[idx] == -1 else 'lof',
                    'timestamp_index': valid_indices[idx],
                    'parameters': {col: float(getattr(data, col)[valid_indices[idx]]) for col in columns},
                    'iso_score': float(-scores_raw[idx]) if scores[idx] == -1 else 0,
                    'lof_score': float(lof_raw[idx]) if lof_scores[idx] == -1 else 0,
                    'method': 'isolation_forest',
                }
    
    def detect_change_points_ruptures(self, data: SolarWindData) -> List[Dict]:
        """Detect change points using ruptures library."""
        from ruptures import Pelt, Binseg, KernelCPD
        
        results = []
        columns = ['speed', 'density', 'temperature', 'imf_bz', 'imf_bt', 'flow_pressure']
        
        for col in columns:
            signal = getattr(data, col)
            signal = signal[~np.isnan(signal)]
            
            if len(signal) < 200:
                continue
            
            # Normalize
            signal_norm = (signal - np.nanmean(signal)) / np.nanstd(signal)
            
            # PELT change point detection
            algo = Pelt(model="rbf").fit(signal_norm.reshape(-1, 1))
            change_points = algo.predict(pen=10)
            
            for cp in change_points:
                if cp < len(signal) - 1:
                    before = signal_norm[:cp]
                    after = signal_norm[cp:]
                    
                    yield {
                        'anomaly_id': f"cp_{col}_{cp}",
                        'method': 'change_point_pelt',
                        'parameter': col,
                        'change_point_index': int(cp),
                        'before_mean': float(np.mean(before)),
                        'after_mean': float(np.mean(after)),
                        'jump': float(np.abs(np.mean(after) - np.mean(before))),
                        'method': 'change_point_pelt',
                    }
        
        return list(results)
    
    def detect_solar_wind_outliers(self, data: SolarWindData, 
                                   columns: List[str] = None) -> List[Dict]:
        """Detect outliers in solar wind parameters using IsolationForest + LOF."""
        if columns is None:
            columns = ['speed', 'density', 'temperature', 'imf_bz', 'imf_bt', 'flow_pressure']
        
        # Build feature matrix
        features = []
        valid_indices = []
        
        for i in range(len(getattr(data, columns[0]))):
            row = []
            valid = True
            for col in columns:
                val = getattr(data, col)[i]
                if np.isnan(val):
                    valid = False
                    break
                row.append(val)
            
            if valid:
                valid_indices.append(i)
                features.append([getattr(data, col)[i] for col in columns])
        
        if len(features) < 50:
            return []
        
        X = np.array(features)
        
        # Normalize
        from sklearn.preprocessing import RobustScaler
        scaler = RobustScaler()
        X_scaled = scaler.fit_transform(features)
        
        # Isolation Forest
        clf = IsolationForest(contamination=0.01, n_estimators=200, random_state=42, n_jobs=-1)
        scores = clf.fit_predict(X_scaled)
        scores_raw = -clf.score_samples(X_scaled)  # Higher = more anomalous
        
        # Local Outlier Factor
        from sklearn.neighbors import LocalOutlierFactor
        lof = LocalOutlierFactor(n_neighbors=20, contamination='auto', n_jobs=-1)
        lof_scores = lof.fit_predict(X_scaled)
        lof_raw = -lof.negative_outlier_factor_
        
        # Combine
        anomalies = []
        for idx, idx_orig in enumerate(valid_indices):
            if scores[idx] == -1 or lof_scores[idx] == -1:
                yield {
                    'anomaly_id': f"solar_outlier_{valid_indices[idx]}",
                    'method': 'isolation_forest' if scores[idx] == -1 else 'lof',
                    'timestamp_index': valid_indices[idx],
                    'parameters': {col: float(getattr(data, col)[valid_indices[idx]]) for col in columns},
                    'iso_score': float(-scores_raw[idx]) if scores[idx] == -1 else 0,
                    'lof_score': float(lof_raw[idx]) if lof_scores[idx] == -1 else 0,
                    'method': 'isolation_forest',
                }
    
    def detect_change_points_ruptures(self, data: SolarWindData) -> List[Dict]:
        """Detect change points using ruptures library."""
        from ruptures import Pelt, Binseg, KernelCPD
        
        results = []
        columns = ['speed', 'density', 'temperature', 'imf_bz', 'imf_bt', 'flow_pressure']
        
        for col in columns:
            signal = getattr(data, col)
            signal = signal[~np.isnan(signal)]
            
            if len(signal) < 200:
                continue
            
            # Normalize
            signal_norm = (signal - np.nanmean(signal)) / np.nanstd(signal)
            
            # PELT change point detection
            algo = Pelt(model="rbf").fit(signal_norm.reshape(-1, 1))
            change_points = algo.predict(pen=10)
            
            for cp in change_points:
                if cp < len(signal) - 1:
                    before = signal_norm[:cp]
                    after = signal_norm[cp:]
                    
                    yield {
                        'anomaly_id': f"cp_{col}_{cp}",
                        'method': 'change_point_pelt',
                        'parameter': col,
                        'change_point_index': int(cp),
                        'before_mean': float(np.mean(before)),
                        'after_mean': float(np.mean(after)),
                        'jump': float(np.abs(np.mean(after) - np.mean(before))),
                        'method': 'change_point_pelt',
                    }
        
        return list(results)
    
    def detect_solar_wind_outliers(self, data: SolarWindData, 
                                   columns: List[str] = None) -> List[Dict]:
        """Detect outliers in solar wind parameters using IsolationForest + LOF."""
        if columns is None:
            columns = ['speed', 'density', 'temperature', 'imf_bz', 'imf_bt', 'flow_pressure']
        
        # Build feature matrix
        features = []
        valid_indices = []
        
        for i in range(len(getattr(data, columns[0]))):
            row = []
            valid = True
            for col in columns:
                val = getattr(data, col)[i]
                if np.isnan(val):
                    valid = False
                    break
                row.append(val)
            
            if valid:
                valid_indices.append(i)
                features.append([getattr(data, col)[i] for col in columns])
        
        if len(features) < 50:
            return []
        
        X = np.array(features)
        
        # Normalize
        from sklearn.preprocessing import RobustScaler
        scaler = RobustScaler()
        X_scaled = scaler.fit_transform(features)
        
        # Isolation Forest
        clf = IsolationForest(contamination=0.01, n_estimators=200, random_state=42, n_jobs=-1)
        scores = clf.fit_predict(X_scaled)
        scores_raw = -clf.score_samples(X_scaled)  # Higher = more anomalous
        
        # Local Outlier Factor
        from sklearn.neighbors import LocalOutlierFactor
        lof = LocalOutlierFactor(n_neighbors=20, contamination='auto', n_jobs=-1)
        lof_scores = lof.fit_predict(X_scaled)
        lof_raw = -lof.negative_outlier_factor_
        
        # Combine
        anomalies = []
        for idx, idx_orig in enumerate(valid_indices):
            if scores[idx] == -1 or lof_scores[idx] == -1:
                yield {
                    'anomaly_id': f"solar_outlier_{valid_indices[idx]}",
                    'method': 'isolation_forest' if scores[idx] == -1 else 'lof',
                    'timestamp_index': valid_indices[idx],
                    'parameters': {col: float(getattr(data, col)[valid_indices[idx]]) for col in columns},
                    'iso_score': float(-scores_raw[idx]) if scores[idx] == -1 else 0,
                    'lof_score': float(lof_raw[idx]) if lof_scores[idx] == -1 else 0,
                    'method': 'isolation_forest',
                }
    
    def detect_change_points_ruptures(self, data: SolarWindData) -> List[Dict]:
        """Detect change points using ruptures library."""
        from ruptures import Pelt, Binseg, KernelCPD
        
        results = []
        columns = ['speed', 'density', 'temperature', 'imf_bz', 'imf_bt', 'flow_pressure']
        
        for col in columns:
            signal = getattr(data, col)
            signal = signal[~np.isnan(signal)]
            
            if len(signal) < 200:
                continue
            
            # Normalize
            signal_norm = (signal - np.nanmean(signal)) / np.nanstd(signal)
            
            # PELT change point detection
            algo = Pelt(model="rbf").fit(signal_norm.reshape(-1, 1))
            change_points = algo.predict(pen=10)
            
            for cp in change_points:
                if cp < len(signal) - 1:
                    before = signal_norm[:cp]
                    after = signal_norm[cp:]
                    
                    yield {
                        'anomaly_id': f"cp_{col}_{cp}",
                        'method': 'change_point_pelt',
                        'parameter': col,
                        'change_point_index': int(cp),
                        'before_mean': float(np.mean(before)),
                        'after_mean': float(np.mean(after)),
                        'jump': float(np.abs(np.mean(after) - np.mean(before))),
                        'method': 'change_point_pelt',
                    }
        
        return list(results)
    
    def detect_correlation_anomalies(self, solar_data: SolarWindData, 
                                     geo_data: 'GeomagneticData') -> List[Dict]:
        """Detect anomalies in solar wind - geomagnetic correlations."""
        results = []
        
        # Align time series
        if hasattr(geo_data, 'kp_index') and hasattr(data, 'imf_bz'):
            # Align time series (simplified - would need proper time alignment)
            pass
        
        return results
    
    def detect_geomagnetic_storms(self, geo_data: 'GeomagneticData') -> List[Dict]:
        """Detect geomagnetic storms from Kp/Dst indices."""
        storms = []
        
        # Kp >= 5 (minor storm), Kp >= 7 (major storm)
        storm_threshold = 5
        major_threshold = 7
        
        kp = geo_data.kp_index
        time = geo_data.time
        
        # Find storm intervals
        in_storm = kp >= storm_threshold
        storm_starts = np.where(np.diff(in_storm.astype(int)) == 1)[0]
        storm_ends = np.where(np.diff(in_storm.astype(int)) == -1)[0]
        
        for start_idx, end_idx in zip(storm_starts, storm_ends):
            storm_kp = geo_data.kp_index[start_idx:end_idx+1]
            peak_kp = np.max(storm_kp)
            
            storm_type = 'minor'
            if peak_kp >= 7:
                storm_type = 'major'
            elif peak_kp >= 6:
                storm_type = 'moderate'
            
            yield {
                'anomaly_id': f"storm_{geo_data.time[start_idx].isoformat()}",
                'method': 'geomagnetic_storm',
                'start_time': geo_data.time[start_idx].isoformat(),
                'end_time': geo_data.time[min(end_idx+1, len(geo_data.time)-1)].isoformat(),
                'peak_kp': float(peak_kp),
                'storm_type': storm_type,
                'duration_hours': (geo_data.time[end_idx] - geo_data.time[start_idx]).astype('timedelta64[h]').astype(int),
            }
    
    def detect_solar_flare_tess_correlation(self, 
                                           flare_times: List[datetime],
                                           tess_anomaly_times: List[datetime],
                                           window_hours: float = 2.0) -> List[Dict]:
        """Detect correlation between solar flares and TESS artifacts."""
        correlations = []
        
        for flare_time in flare_times:
            window_start = flare_time - timedelta(hours=window_hours)
            window_end = flare_time + timedelta(hours=window_hours)
            
            # Count TESS anomalies in window
            tess_in_window = sum(1 for t in tess_anomaly_times 
                               if window_start <= t <= window_end)
            
            # Expected rate (baseline)
            baseline_rate = len(tess_anomaly_times) / (max(tess_anomaly_times) - min(tess_anomaly_times)).total_seconds() * 3600 * window_hours * 2
            
            if tess_in_window > baseline_rate * 2:  # 2x baseline
                yield {
                    'anomaly_id': f"flare_tess_corr_{flare_time.isoformat()}",
                    'method': 'solar_flare_tess_correlation',
                    'flare_time': flare_time.isoformat(),
                    'tess_anomalies_in_window': tess_in_window,
                    'expected_rate': baseline_rate,
                    'excess_factor': tess_in_window / max(baseline_rate, 1),
                    'method': 'solar_flare_tess_correlation',
                }
    
    def detect_all(self, solar_data: 'SolarWindData', 
                   geo_data: 'GeomagneticData' = None) -> List[Dict]:
        """Run all solar wind/geomagnetic detectors."""
        all_anomalies = []
        
        # 1. Outlier detection in solar wind parameters
        all_anomalies.extend(list(self.detect_solar_wind_outliers(solar_data)))
        
        # 2. Change point detection
        all_anomalies.extend(list(self.detect_change_points_ruptures(solar_data)))
        
        # 3. Geomagnetic storms (if geo data available)
        if geo_data:
            all_anomalies.extend(list(self.detect_geomagnetic_storms(geo_data)))
            
            # Cross-correlation
            all_anomalies.extend(self.detect_correlation_anomalies(solar_data, geo_data))
        
        return all_anomalies