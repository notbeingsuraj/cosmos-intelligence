---
wave: 1
depends_on: []
files_modified:
  - "cosmos/anomaly/solar_wind.py"
  - "cosmos/anomaly/solar_correlation.py"
  - "cosmos/anomaly/schemas.py"
  - "cosmos/anomaly/pipeline.py"
  - "cosmos/db/models.py" (add solar wind anomaly fields if needed)
  - "alembic/versions/009_solar_wind_anomaly.py"
  - "cosmos/cli.py" (add solar wind commands)
autonomous: true
requirements: [ANOM-02, ANOM-12]
---

# Plan: 04-anomaly-02 — SolarWindAnalyzer (Solar Wind/Geomagnetic)

## Objective
Implement solar wind and geomagnetic anomaly detection using NOAA SWPC + ACE data. Change-point detection (ruptures), seasonal decomposition, correlation with Kp/Ap indices, geomagnetic storm precursors, and solar flare → TESS false positive correlation.

## Tasks

### Task 1: Create Solar Wind Data Models and Schema
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-07 to D-12)
  - cosmos/db/models.py (existing Anomaly model)
</read_first>
<action>
Create migration `alembic/versions/009_solar_wind_anomaly.py`:

```python
"""Add solar wind specific anomaly fields and tables."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '009_solar_wind_anomaly'
down_revision = '008_anomaly_schema'
branch_labels = None
depends_on = None

def upgrade():
    # Add solar wind specific columns to anomalies table
    op.add_column('anomalies', sa.Column('solar_wind_speed', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('solar_wind_density', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('solar_wind_temperature', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('imf_bz', sa.Float(), nullable=True), schema='anomaly')  # IMF Bz component
    op.add_column('anomalies', sa.Column('imf_bt', sa.Float(), nullable=True), schema='anomaly')  # IMF total
    op.add_column('anomalies', sa.Column('kp_index', sa.Float(), nullable=True), schema='anomaly')
    op.create_index('ix_anomalies_kp_index', 'anomalies', ['kp_index'], schema='anomaly')
    
    # Solar wind specific observations table (if needed beyond observations)
    op.create_table(
        'solar_wind_observations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('anomaly_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('anomaly.anomalies.id'), nullable=False),
        sa.Column('observation_time', sa.DateTime(), nullable=False),
        sa.Column('solar_wind_speed', sa.Float(), nullable=True),  # km/s
        sa.Column('proton_density', sa.Float(), nullable=True),    # cm^-3
        sa.Column('temperature', sa.Float(), nullable=True),       # K
        sa.Column('imf_bx', sa.Float(), nullable=True),            # nT
        sa.Column('imf_by', sa.Float(), nullable=True),            # nT
        sa.Column('imf_bz', sa.Float(), nullable=True),            # nT (critical for geomagnetic activity)
        sa.Column('imf_bt', sa.Float(), nullable=True),            # nT
        sa.Column('flow_pressure', sa.Float(), nullable=True),     # nPa
        sa.Column('kp_index', sa.Float(), nullable=True),
        sa.Column('ap_index', sa.Float(), nullable=True),
        sa.Column('dst_index', sa.Float(), nullable=True),
        sa.Column('ae_index', sa.Float(), nullable=True),
        sa.Column('source', sa.String(50), nullable=False),        # 'NOAA_SWPC', 'ACE', 'OMNI'
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_solar_wind_obs_time', 'solar_wind_observations', ['observation_time'], schema='anomaly')
    op.create_index('ix_solar_wind_bz', 'solar_wind_observations', ['imf_bz'], schema='anomaly')

    # Geomagnetic storm events table
    op.create_table(
        'geomagnetic_storms',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('start_time', sa.DateTime(), nullable=False),
        sa.Column('end_time', sa.DateTime(), nullable=True),
        sa.Column('peak_kp', sa.Float(), nullable=False),
        sa.Column('peak_dst', sa.Float(), nullable=True),
        sa.Column('peak_ap', sa.Float(), nullable=True),
        sa.Column('storm_type', sa.String(50), nullable=True),  # 'sudden_impulse', 'sudden_commencement', 'substorm'
        sa.Column('solar_wind_driver', postgresql.JSONB(), nullable=True),  # {speed, bz, density, etc.}
        sa.Column('associated_anomalies', postgresql.ARRAY(postgresql.UUID()), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_geomagnetic_storms_start', 'geomagnetic_storms', ['start_time'], schema='anomaly')
    op.create_index('ix_geomagnetic_storms_kp', 'geomagnetic_storms', ['peak_kp'], schema='anomaly')

def downgrade():
    op.drop_table('geomagnetic_storms', schema='anomaly')
    op.drop_table('solar_wind_observations', schema='anomaly')
    op.drop_column('anomalies', 'solar_wind_speed', schema='anomaly')
    op.drop_column('anomalies', 'solar_wind_density', schema='anomaly')
    op.drop_column('anomalies', 'solar_wind_temperature', schema='anomaly')
    op.drop_column('anomalies', 'imf_bz', schema='anomaly')
    op.drop_column('anomalies', 'imf_bt', schema='anomaly')
    op.drop_column('anomalies', 'kp_index', schema='anomaly')
</action>
<acceptance_criteria>
- Migration 009 creates solar_wind_observations and geomagnetic_storms tables
- Adds solar wind specific columns to anomalies table
- Proper indexes on time, Bz, Kp
- `alembic upgrade head` runs successfully
</acceptance_criteria>

### Task 2: Create Solar Wind Data Parser and Preprocessor
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-07 to D-12)
  - cosmos/ingestion/adapters/noaa_swpc.py (NoaaSwpcAdapter)
  - cosmos/ingestion/adapters/ (ACE adapter if exists)
</read_first>
<action>
Create `cosmos/anomaly/solar_preprocessing.py`:

```python
"""Solar wind and geomagnetic data preprocessing."""

from typing: List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class SolarWindData:
    time: np.ndarray              # datetime64[ns]
    speed: np.ndarray             # km/s
    density: np.ndarray           # cm^-3
    temperature: np.ndarray       # K
    imf_bx: np.ndarray            # nT
    imf_by: np.ndarray            # nT
    imf_bz: np.ndarray            # nT (critical for geomagnetic activity)
    imf_bt: np.ndarray            # nT
    density: np.ndarray           # cm^-3 (alias for density)
    temperature: np.ndarray       # K
    flow_pressure: np.ndarray     # nPa
    kp_index: np.ndarray          # 0-9 scale
    ap_index: np.ndarray          # planetary A index
    dst_index: np.ndarray         # Dst index nT
    ae_index: np.ndarray          # AE index nT
    source: str                   # 'NOAA_SWPC', 'ACE', 'OMNI'

@dataclass
class GeomagneticData:
    time: np.ndarray
    kp_index: np.ndarray
    ap_index: np.ndarray
    dst_index: np.ndarray
    ae_index: np.ndarray
    source: str

class SolarWindPreprocessor:
    """Preprocess solar wind and geomagnetic data for anomaly detection."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.resample_freq = self.config.get('resample_freq', '1min')
        self.max_gap_fill = self.config.get('max_gap_fill', 5)  # minutes
    
    def load_noaa_swpc(self, product: str = 'solar_wind') -> SolarWindData:
        """Load data from NOAA SWPC JSON products."""
        urls = {
            'solar_wind': 'https://services.swpc.noaa.gov/products/solar-wind/solar-wind.json',
            'kp_index': 'https://services.swpc.noaa.gov/products/noaa-k-index.json',
            'ap_index': 'https://services.swpc.noaa.gov/products/ap-index.json',
            'xray_flux': 'https://services.swpc.noaa.gov/products/goes/xray-flux.json',
            'proton_flux': 'https://services.swpc.noaa.gov/products/goes/proton-flux.json',
        }
        
        # This would fetch from NOAA - implementation in adapter
        pass
    
    def load_ace_data(self, filepath: str) -> SolarWindData:
        """Load ACE data from local file (JSON or CSV)."""
        # Implementation for local ACE data
        pass
    
    def load_omni_data(self, filepath: str) -> SolarWindData:
        """Load OMNIWeb data (hourly averages)."""
        pass
    
    def resample_to_grid(self, data: SolarWindData, freq: str = '1min') -> SolarWindData:
        """Resample to regular time grid using forward fill for small gaps."""
        df = pd.DataFrame({
            'speed': data.speed,
            'density': data.density,
            'temperature': data.temperature,
            'imf_bx': data.imf_bx,
            'imf_by': data.imf_by,
            'imf_bz': data.imf_bz,
            'imf_bt': data.imf_bt,
            'flow_pressure': data.flow_pressure,
        }, index=pd.DatetimeIndex(data.time))
        
        # Forward fill gaps up to max_gap_fill minutes
        df = df.resample(freq).ffill(limit=self.max_gap_fill)
        
        # Interpolate larger gaps (linear)
        df = df.interpolate(method='time', limit_direction='both')
        
        return SolarWindData(
            time=df.index.values,
            speed=df['speed'].values,
            density=df['density'].values,
            temperature=df['temperature'].values,
            imf_bx=df['imf_bx'].values,
            imf_by=df['imf_by'].values,
            imf_bz=df['imf_bz'].values,
            imf_bt=df['imf_bt'].values,
            flow_pressure=df['flow_pressure'].values,
            source=data.source,
        )
    
    def compute_derived_quantities(self, data: SolarWindData) -> Dict[str, np.ndarray]:
        """Compute derived physical quantities."""
        derived = {}
        
        # Dynamic pressure: P = 1.67e-6 * density * speed^2 (nPa)
        derived['dynamic_pressure'] = 1.67e-6 * data.density * data.speed**2
        
        # Alfven Mach number: M_A = v / (B / sqrt(mu_0 * rho))
        # Simplified: M_A ≈ v / (B / sqrt(rho))
        B_mag = np.sqrt(data.imf_bx**2 + data.imf_by**2 + data.imf_bz**2)
        rho = data.density * 1.67e-27  # kg/m^3 (proton mass * cm^-3)
        v_A = B_mag / np.sqrt(4 * np.pi * 1e-7 * rho)  # Alfven speed
        derived['alfven_mach'] = data.speed * 1000 / v_A  # v in km/s -> m/s
        
        # Plasma beta: ratio of thermal to magnetic pressure
        # beta = 2 * mu_0 * n * k_B * T / B^2
        k_B = 1.38e-23
        n = data.density * 1e6  # m^-3
        derived['plasma_beta'] = 2 * 4*np.pi*1e-7 * n * k_B * data.temperature / (B_mag**2 * 1e-18)
        
        # Epsilon parameter (solar wind-magnetosphere coupling)
        # epsilon = v * B^2 * sin^4(theta/2) * l_0^2
        clock_angle = np.arctan2(data.imf_by, data.imf_bz)
        derived['epsilon'] = data.speed * 1e3 * (B_mag * 1e-9)**2 * np.sin(clock_angle/2)**4 * (7*6.371e6)**2
        
        # Newell coupling function
        derived['newell_coupling'] = data.speed**(4/3) * (B_mag)**(2/3) * np.sin(clock_angle/2)**(8/3)
        
        return derived
    
    def detect_data_gaps(self, time: np.ndarray, max_gap_minutes: int = 60) -> List[Tuple]:
        """Identify gaps in time series."""
        gaps = []
        dt = np.diff(time).astype('timedelta64[m]').astype(int)
        gap_indices = np.where(dt > max_gap_minutes)[0]
        
        for idx in gap_indices:
            gap_start = time[idx]
            gap_end = time[idx + 1]
            gap_duration = (gap_end - gap_start).astype('timedelta64[m]').astype(int)
            gaps.append((gap_start, gap_end, gap_duration))
        
        return gaps
    
    def resample_geomagnetic(self, data: 'GeomagneticData', freq: str = '1min') -> 'GeomagneticData':
        """Resample geomagnetic indices to regular grid."""
        df = pd.DataFrame({
            'kp': data.kp_index,
            'ap': data.ap_index,
            'dst': data.dst_index,
            'ae': data.ae_index,
        }, index=pd.DatetimeIndex(data.time))
        
        df = df.resample(freq).ffill(limit=5).interpolate(method='time')
        
        return GeomagneticData(
            time=df.index.values,
            kp_index=df['kp'].values,
            ap_index=df['ap'].values,
            dst_index=df['dst'].values,
            ae_index=df['ae'].values,
            source=data.source,
        )
</action>
<acceptance_criteria>
- `cosmos/anomaly/solar_preprocessing.py` has SolarWindPreprocessor class
- Loads NOAA SWPC JSON products, ACE data, OMNI data
- Resamples to regular grid with configurable gap filling
- Computes derived quantities: dynamic pressure, Alfven Mach, plasma beta, epsilon, Newell coupling
- Detects data gaps
</acceptance_criteria>

### Task 3: Create Solar Wind Anomaly Detectors
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-09 to D-12)
  - cosmos/anomaly/detectors.py (base anomaly detectors)
</read_first>
<action>
Create `cosmos/anomaly/solar_detectors.py`:

```python
"""Anomaly detectors for solar wind and geomagnetic data."""

from typing: List, Dict, Any, Optional, Tuple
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
                        yield {
                            'anomaly_id': f"cp_{col}_{cp}",
                            'method': f'change_point_{method}',
                            'parameter': col,
                            'change_point_index': int(cp),
                            'change_point_time': str(data.time[cp]) if hasattr(data, 'time') else str(cp),
                            'before_mean': float(np.nanmean(signal[:cp])),
                            'after_mean': float(np.nanmean(signal[cp:])),
                            'jump_magnitude': float(np.abs(np.nanmean(signal[cp:]) - np.nanmean(signal[:cp]))),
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
    
    def detect_correlation_anomalies(self, solar_data: SolarWindData, 
                                     geo_data: 'GeomagneticData') -> List[Dict]:
        """Detect anomalies in solar wind - geomagnetic correlations."""
        results = []
        
        # Align time series
        # Cross-correlation between IMF Bz and Kp/Dst
        if hasattr(geo_data, 'kp_index') and hasattr(data, 'imf_bz'):
            # Align time series (simplified - would need proper time alignment)
            pass
        
        return results
    
    def detect_geomagnetic_storms(self, geo_data: GeomagneticData) -> List[Dict]:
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
        all_anomalies.extend(list(self.detect_change_points(solar_data)))
        
        # 3. Geomagnetic storms (if geo data available)
        if geo_data:
            all_anomalies.extend(list(self.detect_geomagnetic_storms(geo_data)))
            
            # Cross-correlation
            all_anomalies.extend(self.detect_correlation_anomalies(solar_data, geo_data))
        
        return all_anomalies
</action>
<acceptance_criteria>
- `cosmos/anomaly/solar_detectors.py` has SolarWindAnomalyDetector class
- Detects outliers in solar wind params (IsolationForest + LOF)
- Change point detection via ruptures (PELT, Binseg)
- Geomagnetic storm detection (Kp >= 5)
- Solar flare ↔ TESS artifact correlation
- Returns structured anomaly dicts
</acceptance_criteria>

### Task 4: Create Solar Wind Correlation Engine
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-18 to D-23)
  - cosmos/anomaly/correlation.py (if exists)
</read_first>
<action>
Create `cosmos/anomaly/solar_correlation.py`:

```python
"""Solar wind - geomagnetic correlation engine."""

from typing: List, Dict, Any, Optional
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
        max_lag_idx = self.config.get('max_lag_hours', 6) * 60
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
        for _ in range(100):
            np.random.shuffle(geo_shuffled)
            perm_corr = correlate(solar_norm, geo_shuffled, mode='full')
            perm_corrs.append(np.max(np.abs(perm_corr[valid_lags])))
        
        p_value = np.mean(np.array(perm_corrs) >= np.abs(peak_corr))
        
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
            if solar_col in solar.columns and geo_col in geo.columns:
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
                'start': solar.index[0].isoformat(),
                'end': solar.index[-1].isoformat(),
            }
        }
    
    def detect_correlation_anomalies(self, solar, geo, 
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
        theta = np.arctan2(solar.imf_by, solar.imf_bz)  # clock angle
        
        coupling = v**(4/3) * (B*1e9)**(2/3) * np.sin(np.abs(theta)/2)**(8/3)
        return coupling
    
    def compute_epsilon_parameter(self, solar: 'SolarWindData') -> np.ndarray:
        """Compute epsilon parameter: v * B^2 * sin^4(theta/2) * l0^2"""
        v = solar.speed * 1000  # m/s
        B = np.sqrt(solar.imf_bx**2 + solar.imf_by**2 + solar.imf_bz**2) * 1e-9  # T
        theta = np.arctan2(solar.imf_by, solar.imf_bz)
        l0 = 7 * 6.371e6  # Earth radii in meters
        
        epsilon = v * (B**2) * (np.sin(np.abs(theta)/2)**4) * (l0**2)
        return epsilon  # Watts
</action>
<acceptance_criteria>
- `cosmos/anomaly/solar_correlation.py` has SolarWindCorrelationEngine class
- Aligns solar wind and geomagnetic time series to common grid
- Cross-correlation with lag search and permutation test significance
- Computes key coupling functions: Newell coupling, epsilon parameter
- Detects coupling anomalies vs baseline
- Computes derived quantities: Newell coupling, epsilon parameter
</acceptance_criteria>

### Task 4: Create Solar Wind Anomaly Pipeline
<read_first>
  - cosmos/anomaly/pipeline.py (pattern from literature pipeline)
  - cosmos/ingestion/adapters/noaa_swpc.py (NoaaSwpcAdapter)
  - cosmos/anomaly/solar_preprocessing.py (SolarWindPreprocessor)
  - cosmos/anomaly/solar_detectors.py (SolarWindAnomalyDetector)
  - cosmos/anomaly/solar_correlation.py (SolarWindCorrelationEngine)
</read_first>
<action>
Create `cosmos/anomaly/solar_wind.py`:

```python
"""Solar wind anomaly detection pipeline."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
from datetime: datetime
import structlog
import time

from cosmos.anomaly.solar_preprocessing import SolarWindPreprocessor
from cosmos.anomaly.solar_detectors import SolarWindAnomalyDetector
from cosmos.anomaly.solar_correlation import SolarWindCorrelationEngine
from cosmos.anomaly.schemas import SolarAnomalyCreate, SolarAnomalyResponse
from cosmos.db.session import get_db
from cosmos.db.models import Anomaly, SolarWindObservation, GeomagneticStorm
from cosmos.ingestion.registry import create_adapter
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class SolarWindAnomalyResult:
    anomalies: List[Dict]
    correlations: Dict
    storms: List[Dict]
    processing_time: float

class SolarWindPipeline:
    """End-to-end solar wind anomaly detection pipeline."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.preprocessor = SolarWindPreprocessor()
        self.detector = SolarWindAnomalyDetector()
        self.correlation_engine = SolarWindCorrelationEngine()
    
    async def run_solar_wind_job(
        self,
        hours_back: int = 24,
        sources: List[str] = None,
        save_to_db: bool = True,
    ) -> SolarWindAnomalyResult:
        """Run solar wind anomaly detection for recent data."""
        start_time = time.time()
        
        sources = sources or ['NOAA_SWPC', 'ACE']
        
        all_anomalies = []
        all_correlations = {}
        all_storms = []
        
        # 1. Load solar wind data from sources
        solar_data_list = []
        for source in sources:
            adapter = await create_adapter(source.lower(), {})
            solar_data = await adapter.fetch_recent(hours=hours_back)
            solar_data_list.append(solar_data)
        
        # Merge data from multiple sources
        merged_solar = self._merge_solar_data(solar_data_list)
        
        # 2. Load geomagnetic data
        geo_adapter = await create_adapter('noaa_swpc', {})
        geo_data = await geo_adapter.fetch_geomagnetic(hours=hours_back)
        
        # 3. Preprocess
        solar_processed = self.preprocessor.resample_to_grid(merged_solar)
        solar_processed = self.preprocessor.compute_derived_quantities(solar_processed)
        
        geo_processed = self.preprocessor.resample_geomagnetic(geo_data)
        
        # 4. Detect anomalies
        solar_anomalies = self.detector.detect_all(solar_processed)
        
        # 3. Detect geomagnetic storms
        storms = list(self.detector.detect_geomagnetic_storms(geo_processed))
        
        # 4. Correlation analysis
        correlations = self.correlation_engine.analyze_solar_geomagnetic_coupling(
            solar_processed, geo_processed
        )
        
        # 5. Correlation anomalies (vs baseline)
        # Would need historical baseline
        correlation_anomalies = []
        
        # Combine all anomalies
        all_anomalies = solar_anomalies
        for storm in storms:
            all_anomalies.append({
                'anomaly_id': storm['anomaly_id'],
                'method': 'geomagnetic_storm',
                'start_time': storm['start_time'],
                'end_time': storm['end_time'],
                'storm_type': storm['storm_type'],
                'peak_kp': storm['peak_kp'],
                'duration_hours': storm['duration_hours'],
            })
        
        processing_time = time.time() - start_time
        
        # Save to database
        if save_to_db:
            await self._save_results(all_anomalies, storms, correlations)
        
        return SolarWindAnomalyResult(
            anomalies=all_anomalies,
            correlations=correlations,
            storms=storms,
            processing_time=time.time() - start_time,
        )
    
    def _merge_solar_data(self, data_list: List) -> 'SolarWindData':
        """Merge solar wind data from multiple sources."""
        # Concatenate and deduplicate by time
        pass
    
    async def _save_results(self, anomalies, storms, correlations):
        async for db in get_db():
            for anomaly in anomalies:
                anomaly_obj = Anomaly(
                    id=uuid.uuid4(),
                    detection_method=anomaly['method'],
                    dataset_id='solar_wind',
                    object_name=anomaly.get('object_name', 'solar_wind'),
                    expected_value=anomaly.get('expected_value', {}),
                    observed_value=anomaly.get('observed_value', {}),
                    deviation_score=str(anomaly.get('deviation', 0)),
                    significance=str(anomaly.get('significance', 0)),
                    anomaly_metadata=anomaly.get('metadata', {}),
                    status='new',
                    confidence='exploratory',
                    evidence=[],
                )
                db.add(anomaly_obj)
            
            for storm in storms:
                storm_obj = GeomagneticStorm(
                    id=uuid.uuid4(),
                    start_time=datetime.fromisoformat(storm['start_time']),
                    end_time=datetime.fromisoformat(storm['end_time']) if storm.get('end_time') else None,
                    peak_kp=storm['peak_kp'],
                    storm_type=storm['storm_type'],
                    solar_wind_driver=storm.get('solar_wind_driver', {}),
                    associated_anomalies=[],
                )
                db.add(storm_obj)
            
            await db.commit()
    
    async def run_historical_analysis(self, days_back: int = 365) -> Dict:
        """Run analysis on historical data for baseline building."""
        # Would process historical data to build baselines
        pass

async def run_solar_wind_anomaly_detection(hours_back: int = 24) -> Dict:
    """CLI entry point for solar wind anomaly detection."""
    pipeline = SolarWindPipeline()
    result = await pipeline.run_solar_wind_job(hours_back=hours_back)
    return {
        'anomalies_found': len(result.anomalies),
        'storms_detected': len(result.storms),
        'correlations_computed': len(result.correlations),
        'processing_time': result.processing_time,
    }
</action>
<acceptance_criteria>
- `cosmos/anomaly/solar_wind.py` has SolarWindPipeline class
- Fetches from NOAA SWPC and ACE adapters
- Detects outliers, change points, geomagnetic storms
- Computes solar wind - geomagnetic correlations
- Saves anomalies, storms, correlations to database
- CLI entry point works
</acceptance_criteria>

### Task 5: Create Solar Wind CLI Commands
<read_first>
  - cosmos/cli.py (anomaly command group)
</read_first>
<action>
Add to `cosmos/cli.py` - anomaly command group:

```python
@anomaly.group()
def solar():
    """Solar wind and geomagnetic anomaly commands."""
    pass

@solar.command()
@click.option("--hours", default=24, help="Hours of data to analyze")
@click.option("--source", multiple=True, default=['NOAA_SWPC'], help="Data source")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def run(hours: int, source: list, dry_run: bool):
    """Run solar wind anomaly detection."""
    async def _run():
        from cosmos.anomaly.solar_wind import SolarWindPipeline
        pipeline = SolarWindPipeline()
        result = await pipeline.run_solar_wind_job(hours_back=hours, sources=sources, dry_run=dry_run)
        
        console.print(f"[green]Solar wind analysis complete[/green]")
        console.print(f"Anomalies: {len(result.anomalies)}")
        console.print(f"Storms: {len(result.storms)}")
        console.print(f"Correlations: {len(result.correlations)}")
        console.print(f"Time: {result.processing_time:.1f}s")
    
    asyncio.run(_run())

@solar.command()
@click.option("--start", required=True, help="Start date (YYYY-MM-DD)")
@click.option("--end", required=True, help="End date (YYYY-MM-DD)")
def historical(start: str, end: str):
    """Run historical analysis for baseline building."""
    async def _historical():
        from cosmos.anomaly.solar_wind import SolarWindPipeline
        pipeline = SolarWindPipeline()
        result = await pipeline.run_historical_analysis(days_back=(end - start).days)
        console.print(f"[green]Historical analysis complete[/green]")
        console.print(f"Result: {result}")
    
    asyncio.run(_historical())

@solar.command()
@click.option("--start", required=True, help="Start date (YYYY-MM-DD)")
@click.option("--end", required=True, help="End date (YYYY-MM-DD)")
def storms(start: str, end: str):
    """List geomagnetic storms in date range."""
    async def _storms():
        from cosmos.db.session import get_db
        from cosmos.db.models import GeomagneticStorm
        from sqlalchemy import select, and_
        
        async for db in get_db():
            result = await db.execute(
                select(GeomagneticStorm).where(
                    and_(
                        GeomagneticStorm.start_time >= start,
                        GeomagneticStorm.start_time <= end
                    )
                ).order_by(GeomagneticStorm.start_time.desc())
            )
            storms = result.scalars().all()
            
            table = Table(title=f"Geomagnetic Storms ({start} to {end})")
            table.add_column("Start", style="cyan")
            table.add_column("End", style="white")
            table.add_column("Peak Kp", style="red")
            table.add_column("Type", style="yellow")
            table.add_column("Duration (h)", style="green")
            
            for storm in storms:
                table.add_row(
                    storm.start_time.isoformat(),
                    storm.end_time.isoformat() if storm.end_time else "Ongoing",
                    f"{storm.peak_kp:.1f}",
                    storm.storm_type,
                    str(storm.duration_hours) if storm.duration_hours else "N/A",
                )
            
            console.print(table)
    
    asyncio.run(_storms())

@solar.command()
@click.option("--solar-param", required=True, type=click.Choice(['speed', 'density', 'bz', 'bt', 'pressure']))
@click.option("--geo-param", required=True, type=click.Choice(['kp', 'dst', 'ap', 'ae']))
@click.option("--hours", default=168, help="Hours of data (default 1 week)")
def correlate(solar_param: str, geo_param: str, hours: int):
    """Compute solar wind - geomagnetic correlation."""
    async def _correlate():
        from cosmos.anomaly.solar_correlation import SolarWindCorrelationEngine
        from cosmos.anomaly.solar_preprocessing import SolarWindPreprocessor
        from cosmos.ingestion.adapters.noaa_swpc import NoaaSwpcAdapter
        
        preprocessor = SolarWindPreprocessor()
        adapter = NoaaSwpcAdapter('noaa_swpc', {})
        
        solar_data = await adapter.fetch_recent(hours=hours)
        solar_data = preprocessor.resample_to_grid(solar_data)
        solar_data = preprocessor.compute_derived_quantities(solar_data)
        
        geo_adapter = await create_adapter('noaa_swpc', {})
        geo_data = await geo_adapter.fetch_geomagnetic(hours=hours)
        geo_data = preprocessor.resample_geomagnetic(geo_data)
        
        engine = SolarWindCorrelationEngine()
        result = engine.analyze_solar_geomagnetic_coupling(solar_data, geo_data)
        
        console.print(f"[cyan]Solar Wind - Geomagnetic Coupling Analysis[/cyan]")
        for name, result in result['couplings'].items():
            if result.get('significant'):
                console.print(f"  {name}: r={result['peak_correlation']:.3f}, lag={result['peak_lag_minutes']}min, p={result['p_value']:.2e}")
        
        if 'strongest_coupling' in result:
            sc = result['strongest_coupling']
            console.print(f"[green]Strongest: {sc[0]} (r={sc[1]['peak_correlation']:.3f})[/green]")
    
    asyncio.run(_correlate())
```
</action>
<acceptance_criteria>
- `cosmos.cli` has `anomaly solar` command group with `run`, `historical`, `storms`, `correlate` subcommands
- `run` fetches recent data, detects anomalies, computes correlations
- `storms` lists geomagnetic storms from database
- `correlate` computes solar wind - geomagnetic coupling
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.anomaly solar run --hours 24` detects solar wind anomalies + storms
- `python -m cosmos.anomaly solar correlate` computes coupling functions
- `python -m cosmos.anomaly solar storms --start 2024-01-01 --end 2024-01-31` lists storms
- Solar wind data loaded from NOAA SWPC + ACE
- Geomagnetic storms detected (Kp >= 5)
- Correlation engine computes Newell coupling, epsilon parameter
- All results saved to database with provenance

## Must Haves (Goal-Backward Verification)
- [ ] SolarWindPreprocessor: NOAA SWPC + ACE + OMNI loading, resampling, derived quantities
- [ ] SolarWindAnomalyDetector: IsolationForest, LOF, change points (ruptures), geomagnetic storms
- [ ] SolarWindCorrelationEngine: alignment, cross-correlation, Newell coupling, epsilon parameter
- [ ] SolarWindPipeline: end-to-end ingestion → detection → correlation → storage
- [ ] Geomagnetic storm detection (Kp >= 5, major >= 7)
- [ ] Solar flare ↔ TESS artifact correlation
- [ ] CLI: `anomaly solar run`, `anomaly solar correlate`, `anomaly solar storms`