"""Solar wind and geomagnetic data preprocessing."""

from typing import List, Dict, Any, Optional, Tuple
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
            'ace_mag': 'https://services.swpc.noaa.gov/products/ace/mag.json',
            'ace_swepam': 'https://services.swpc.noaa.gov/products/ace/swepam.json',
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
        derived['newell_coupling'] = data.speed**(4/3) * (B_mag*1e-9)**(2/3) * np.sin(clock_angle/2)**(8/3)
        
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


# Need imports
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import numpy as np
import pandas as pd
import structlog
import io

from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class SolarWindData:
    time: np.ndarray
    speed: np.ndarray
    density: np.ndarray
    temperature: np.ndarray
    imf_bx: np.ndarray
    imf_by: np.ndarray
    imf_bz: np.ndarray
    imf_bt: np.ndarray
    flow_pressure: np.ndarray
    source: str

@dataclass
class GeomagneticData:
    time: np.ndarray
    kp_index: np.ndarray
    ap_index: np.ndarray
    dst_index: np.ndarray
    ae_index: np.ndarray
    source: str