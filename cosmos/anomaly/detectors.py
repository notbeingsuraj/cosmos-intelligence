"""Anomaly detectors for light curves."""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.cluster import DBSCAN
from sklearn.covariance import EllipticEnvelope
from scipy.signal import find_peaks
from scipy.stats import median_abs_deviation, ks_2samp
import structlog

from cosmos.anomaly.preprocessing import LightCurveData
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class AnomalyResult:
    anomaly_id: str
    method: str
    indices: np.ndarray  # indices of anomalous points
    scores: np.ndarray   # anomaly scores
    metadata: Dict

class LightCurveAnomalyDetector:
    """Detect anomalies in TESS/Kepler light curves."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.contamination = self.config.get('contamination', 0.01)
        self.n_estimators = self.config.get('n_estimators', 200)
        self.max_samples = self.config.get('max_samples', 'auto')
    
    def detect_isolation_forest(self, features: np.ndarray) -> AnomalyResult:
        """Isolation Forest for multivariate anomaly detection."""
        clf = IsolationForest(
            contamination=self.contamination,
            n_estimators=self.n_estimators,
            max_samples=self.max_samples,
            random_state=42,
            n_jobs=-1
        )
        scores = clf.fit_predict(features)
        scores_raw = clf.score_samples(features)
        
        return AnomalyResult(
            anomaly_id=f"iso_{hash(str(features.shape))}",
            method="isolation_forest",
            indices=np.where(scores == -1)[0],
            scores=-scores_raw,  # Higher = more anomalous
            metadata={'contamination': self.contamination}
        )
    
    def detect_lof(self, features: np.ndarray, n_neighbors: int = 20) -> AnomalyResult:
        """Local Outlier Factor for local density anomalies."""
        clf = LocalOutlierFactor(n_neighbors=20, contamination='auto', n_jobs=-1)
        scores = clf.fit_predict(features)
        scores_raw = -clf.negative_outlier_factor_
        
        return AnomalyResult(
            anomaly_id=f"lof_{hash(str(features.shape))}",
            method="lof",
            indices=np.where(scores == -1)[0],
            scores=scores_raw,
            metadata={'n_neighbors': 20}
        )
    
    def detect_dbscan(self, features: np.ndarray, eps: float = 0.5, min_samples: int = 5) -> AnomalyResult:
        """DBSCAN for clustering-based anomaly detection."""
        clf = DBSCAN(eps=eps, min_samples=min_samples)
        labels = clf.fit_predict(features)
        
        anomaly_indices = np.where(labels == -1)[0]
        
        return AnomalyResult(
            anomaly_id=f"dbscan_{hash(str(features.shape))}",
            method="dbscan",
            indices=anomaly_indices,
            scores=np.ones(len(features)) * (labels == -1).astype(float),
            metadata={'eps': eps, 'min_samples': min_samples}
        )
    
    def detect_transit_outliers(self, lc_data, period: float, duration: float = 0.1) -> AnomalyResult:
        """Detect outliers in transit regions vs out-of-transit."""
        # Phase fold
        phase = ((lc_data.time - lc_data.time[0]) / period) % 1.0
        
        # Define transit window (centered at phase 0)
        transit_width = duration / period
        in_transit = (np.abs(phase) < transit_width/2) | (np.abs(phase - 1) < transit_width/2)
        
        # Compare in-transit vs out-of-transit flux distribution
        in_flux = lc_data.flux[in_transit]
        out_flux = lc_data.flux[~in_transit]
        
        # KS test or Mann-Whitney U test
        stat, p_value = ks_2samp(lc_data.flux[in_transit], lc_data.flux[~in_transit])
        
        # Find specific outlier points in transit
        in_transit_indices = np.where(in_transit)[0]
        transit_flux = lc_data.flux[in_transit]
        median_oof = np.nanmedian(lc_data.flux[~in_transit])
        mad = median_abs_deviation(lc_data.flux[~in_transit])
        
        # Flag points > 5 MAD from out-of-transit median
        anomaly_indices = in_transit_indices[np.abs(lc_data.flux[in_transit] - median_oof) > 5 * mad]
        
        return AnomalyResult(
            anomaly_id=f"transit_outlier_{hash(str(lc_data.target_id))}",
            method="transit_outlier",
            indices=anomaly_indices,
            scores=np.ones(len(anomaly_indices)),
            metadata={'p_value_ks': p_value, 'method': 'ks_test'}
        )
    
    def detect_stellar_variability(self, lc_data) -> AnomalyResult:
        """Detect anomalous stellar variability patterns."""
        # Compute periodogram
        from astropy.timeseries import LombScargle
        ls = LombScargle(lc_data.time, lc_data.flux, lc_data.flux_err)
        freq, power = ls.autopower(
            minimum_frequency=1/50,  # 50 days
            maximum_frequency=1/0.1,  # 0.1 days
            samples_per_peak=10
        )
        
        # Find significant peaks
        from scipy.signal import find_peaks
        peaks, _ = find_peaks(power, height=np.max(power)*0.1, distance=100)
        
        if len(peaks) > 10:  # Unusually many peaks
            return AnomalyResult(
                anomaly_id=f"var_{hash(str(lc_data.target_id))}",
                method="stellar_variability",
                indices=np.array([]),  # Whole light curve
                scores=np.array([1.0]),
                metadata={'n_peaks': len(peaks), 'method': 'lomb_scargle'}
            )
        
        return AnomalyResult(
            anomaly_id="",
            method="stellar_variability",
            indices=np.array([]),
            scores=np.array([]),
            metadata={'n_peaks': len(peaks)}
        )
    
    def detect_artifacts(self, lc_data) -> AnomalyResult:
        """Detect known instrumental artifacts (TESS systematics, etc.)."""
        # Template matching against known instrumental artifacts
        # This would use the ArtifactTemplateLibrary
        return AnomalyResult(
            anomaly_id="",
            method="artifact_template",
            indices=np.array([]),
            scores=np.array([]),
            metadata={'templates_checked': 0}
        )
    
    def detect_all(self, lc_data) -> List[AnomalyResult]:
        """Run all detectors and return combined results."""
        results = []
        
        # Extract features for ML detectors
        features = self._extract_ml_features(lc_data)
        
        if len(features) > 10:
            results.append(self.detect_isolation_forest(features))
            results.append(self.detect_lof(features))
            results.append(self.detect_dbscan(features))
        
        if hasattr(lc_data, 'period') and lc_data.period:
            results.append(self.detect_transit_outliers(lc_data, lc_data.period))
        
        results.append(self.detect_stellar_variability(lc_data))
        results.append(self.detect_artifacts(lc_data))
        
        return [r for r in results if r.anomaly_id]
    
    def _extract_ml_features(self, lc_data) -> np.ndarray:
        """Extract features for ML detectors."""
        flux = lc_data.flux
        # Statistical features
        features = [
            np.nanmean(lc_data.flux),
            np.nanstd(lc_data.flux),
            np.nanmedian(lc_data.flux),
            np.nanpercentile(lc_data.flux, 5),
            np.nanpercentile(lc_data.flux, 95),
            np.nanpercentile(lc_data.flux, 99),
            np.nanpercentile(lc_data.flux, 1),
            np.nanmedian(np.abs(lc_data.flux - np.nanmedian(lc_data.flux))),  # MAD
        ]
        return np.array(features).reshape(1, -1)
    
    def detect_lof(self, features: np.ndarray, n_neighbors: int = 20) -> 'AnomalyResult':
        """Local Outlier Factor for local density anomalies."""
        clf = LocalOutlierFactor(n_neighbors=20, contamination='auto', n_jobs=-1)
        scores = clf.fit_predict(features)
        scores_raw = -clf.negative_outlier_factor_
        
        return AnomalyResult(
            anomaly_id=f"lof_{hash(str(features.shape))}",
            method="lof",
            indices=np.where(scores == -1)[0],
            scores=scores_raw,
            metadata={'n_neighbors': 20}
        )
    
    def detect_dbscan(self, features: np.ndarray, eps: float = 0.5, min_samples: int = 5) -> 'AnomalyResult':
        clf = DBSCAN(eps=eps, min_samples=min_samples)
        labels = clf.fit_predict(features)
        
        anomaly_indices = np.where(labels == -1)[0]
        
        return AnomalyResult(
            anomaly_id=f"dbscan_{hash(str(features.shape))}",
            method="dbscan",
            indices=anomaly_indices,
            scores=np.ones(len(features)) * (labels == -1).astype(float),
            metadata={'eps': eps, 'min_samples': min_samples}
        )
    
    def detect_isolation_forest(self, features: np.ndarray) -> 'AnomalyResult':
        clf = IsolationForest(
            contamination=self.contamination,
            n_estimators=self.n_estimators,
            max_samples=self.max_samples,
            random_state=42,
            n_jobs=-1
        )
        scores = clf.fit_predict(features)
        scores_raw = clf.score_samples(features)
        
        return AnomalyResult(
            anomaly_id=f"iso_{hash(str(features.shape))}",
            method="isolation_forest",
            indices=np.where(scores == -1)[0],
            scores=-scores_raw,  # Higher = more anomalous
            metadata={'contamination': self.contamination}
        )


# Need imports
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.cluster import DBSCAN
from sklearn.covariance import EllipticEnvelope
from scipy.signal import find_peaks
from scipy.stats import median_abs_deviation, ks_2samp
import structlog
import lightkurve as lk

from cosmos.anomaly.preprocessing import LightCurveData
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class AnomalyResult:
    anomaly_id: str
    method: str
    indices: np.ndarray  # indices of anomalous points
    scores: np.ndarray   # anomaly scores
    metadata: Dict