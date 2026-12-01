"""Gaia stellar parameter outlier detection."""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.covariance import EllipticEnvelope
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler
import structlog
from itertools import combinations

from cosmos.anomaly.gaia_query import GaiaQueryEngine, GaiaStar, GaiaQueryConfig
from cosmos.anomaly.detectors import AnomalyResult
from cosmos.anomaly.schemas import AnomalyCreate
from cosmos.db.session import get_db
from cosmos.db.models import Anomaly, GaiaBinary
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class GaiaOutlierConfig:
    contamination: float = 0.01
    n_estimators: int = 200
    contamination_iforest: float = 0.01
    contamination_elliptic: float = 0.01
    n_neighbors_lof: int = 20
    ruwe_threshold: float = 1.4
    ipd_gof_threshold: float = 5.0

@dataclass
class GaiaOutlier:
    source_id: str
    anomaly_type: str  # 'astrometric_outlier', 'photometric_outlier', 'ruwe_high', 'ipd_gof_high', 'astrometric_binary', 'contaminated_source', 'duplicate_source'
    coordinates: Dict  # ra, dec
    outlier_scores: Dict
    details: Dict
    confidence: float

class GaiaOutlierAnalyzer:
    """Detect outliers in Gaia stellar parameters."""
    
    def __init__(self, config: Optional[GaiaOutlierConfig] = None):
        self.config = config or GaiaOutlierConfig()
        self.query_engine = GaiaQueryEngine()
    
    async def initialize(self):
        await self.query_engine.initialize()
    
    async def analyze_region(self, 
                            ra: float, dec: float, radius_deg: float = 1.0,
                            max_stars: int = 10000) -> List[Dict]:
        """Analyze a sky region for Gaia outliers."""
        logger.info("analyzing_region", ra=ra, dec=dec, radius_deg=radius_deg)
        
        # Query stars in region
        stars = await self._fetch_region_stars(ra, dec, radius_deg, max_stars)
        
        if len(stars) < 100:
            logger.warning("insufficient_stars", count=len(stars))
            return []
        
        # Convert to DataFrame for analysis
        df = self._stars_to_dataframe(stars)
        
        # Run all outlier detectors
        all_outliers = []
        
        # 1. 5D Astrometric outliers (IsolationForest)
        outliers_5d = await self._detect_5d_astrometric_outliers(stars)
        all_outliers.extend(outliers_5d)
        
        # 2. Photometric outliers
        outliers_photo = await self._detect_photometric_outliers(stars)
        all_outliers.extend(outliers_photo)
        
        # 3. RUWE > 1.4 (astrometric binaries)
        outliers_ruwe = self._detect_high_ruwe(stars)
        all_outliers.extend(outliers_ruwe)
        
        # 4. IPD GOF high (contaminated sources)
        outliers_ipd = self._detect_high_ipd_gof(stars)
        all_outliers.extend(outliers_ipd)
        
        # 5. Astrometric binary detection (high RUWE + high IPD)
        outliers_binary = self._detect_astrometric_binaries(stars)
        all_outliers.extend(outliers_binary)
        
        # 5. Contaminated sources (high IPD GOF)
        outliers_contam = self._detect_contaminated_sources(stars)
        all_outliers.extend(outliers_contam)
        
        # 6. Duplicate source detection
        outliers_dup = await self._detect_duplicate_sources(stars)
        all_outliers.extend(outliers_dup)
        
        # Save to database
        saved = await self._save_outliers(all_outliers)
        
        return all_outliers
    
    def _stars_to_dataframe(self, stars: List) -> pd.DataFrame:
        """Convert GaiaStar list to DataFrame."""
        data = []
        for star in stars:
            data.append({
                'source_id': star.source_id,
                'ra': star.ra,
                'dec': star.dec,
                'parallax': star.parallax,
                'parallax_error': star.parallax_error,
                'pmra': star.pmra,
                'pmra_error': star.pmra_error,
                'pmdec': star.pmdec,
                'pmdec_error': star.pmdec_error,
                'g_mag': star.phot_g_mean_mag,
                'bp_mag': star.phot_bp_mean_mag,
                'rp_mag': star.phot_rp_mean_mag,
                'ruwe': star.ruwe,
                'ipd_gof': star.ipd_gof_harmonic_amplitude,
                'radial_velocity': star.radial_velocity,
                'radial_velocity_error': star.radial_velocity_error,
                'teff': star.teff_val,
                'logg': star.logg_val,
                'feh': star.mh_val,
            })
        return pd.DataFrame(data)
    
    async def _fetch_region_stars(self, ra: float, dec: float, 
                                  radius_deg: float, max_stars: int) -> List:
        """Fetch stars in a circular region."""
        config = GaiaQueryConfig(max_rows=max_stars)
        self.query_engine.config = self.query_engine.config._replace(max_rows=max_stars)
        
        query = f"""
            SELECT source_id, ra, dec, parallax, pmra, pmdec,
                   phot_g_mean_mag, phot_bp_mean_mag, phot_rp_mean_mag,
                   ruwe, ipd_gof_harmonic_amplitude,
                   radial_velocity, teff_val, logg_val, mh_val,
                   ref_epoch
            FROM gaiadr3.gaia_source
            WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra}, {dec}, {radius_deg})) = 1
            AND parallax/parallax_error > 10
            AND phot_g_mean_mag < {self.config.magnitude_limit}
        """
        
        # This would use the GaiaQueryEngine to fetch
        # For now return empty - would be implemented with actual TAP query
        return []
    
    def _detect_5d_astrometric_outliers(self, stars: List) -> List[Dict]:
        """IsolationForest on 5D astrometry (ra, dec, parallax, pmra, pmdec)."""
        df = self._stars_to_dataframe(stars)
        
        # Prepare features: ra, dec, parallax, pmra, pmdec
        features = ['ra', 'dec', 'parallax', 'pmra', 'pmdec']
        df_clean = df[features].dropna()
        
        if len(df_clean) < 100:
            return []
        
        X = df_clean[features].values
        scaler = RobustScaler()
        X_scaled = scaler.fit_transform(X)
        
        # Isolation Forest
        clf = IsolationForest(contamination=0.01, n_estimators=200, random_state=42, n_jobs=-1)
        scores = clf.fit_predict(X_scaled)
        scores_raw = clf.score_samples(X_scaled)
        
        outliers = df_clean[scores == -1].copy()
        outliers['anomaly_score'] = -clf.score_samples(scaler.transform(outliers[['ra', 'dec', 'parallax', 'pmra', 'pmdec']].values))
        
        return [
            {
                'anomaly_type': 'astrometric_outlier',
                'source_id': row['source_id'],
                'coordinates': {'ra': row['ra'], 'dec': row['dec']},
                'method': 'isolation_forest_5d',
                'score': float(row['anomaly_score']),
                'details': {
                    'features_used': ['ra', 'dec', 'parallax', 'pmra', 'pmdec'],
                    'n_samples': len(X),
                    'n_outliers': len(outliers),
                },
                'confidence': 0.8,
            }
            for _, row in outliers.iterrows()
        ]
    
    def _detect_photometric_outliers(self, stars: List) -> List[Dict]:
        """Detect photometric outliers (G, BP, RP magnitudes)."""
        df = self._stars_to_dataframe(stars)
        quantity_fields = ['phot_g_mean_mag', 'phot_bp_mean_mag', 'phot_rp_mean_mag']
        df_clean = df[quantity_fields].dropna()
        
        if len(df_clean) < 100:
            return []
        
        X = df_clean[quantity_fields].values
        scaler = RobustScaler()
        X_scaled = scaler.fit_transform(X)
        
        clf = IsolationForest(contamination=0.01, n_estimators=200, random_state=42)
        scores = clf.fit_predict(X_scaled)
        scores_raw = clf.score_samples(X_scaled)
        
        outliers = df_clean[scores == -1].copy()
        outliers['anomaly_score'] = -clf.score_samples(scaler.transform(outliers[quantity_fields].values))
        
        return [
            {
                'anomaly_type': 'photometric_outlier',
                'source_id': row['source_id'],
                'coordinates': {'ra': row['ra'], 'dec': row['dec']},
                'method': 'isolation_forest_photometric',
                'score': float(row['anomaly_score']),
                'details': {
                    'g_mag': row['phot_g_mean_mag'],
                    'bp_mag': row['phot_bp_mean_mag'],
                    'rp_mag': row['phot_rp_mean_mag'],
                },
                'confidence': 0.7,
            }
            for _, row in outliers.iterrows()
        ]
    
    def _detect_high_ruwe(self, stars: List) -> List[Dict]:
        """Flag sources with RUWE > 1.4 (astrometric binaries)."""
        outliers = []
        for star in stars:
            if star.ruwe and star.ruwe > 1.4:
                # Also check IPD GOF for confirmation
                confidence = 0.9 if (star.ipd_gof_harmonic_amplitude and star.ipd_gof_harmonic_amplitude > 5) else 0.7
                outliers.append({
                    'anomaly_type': 'high_ruwe',
                    'source_id': star.source_id,
                    'coordinates': {'ra': star.ra, 'dec': star.dec},
                    'method': 'ruwe_threshold',
                    'ruwe': star.ruwe,
                    'ipd_gof': star.ipd_gof_harmonic_amplitude,
                    'confidence': confidence,
                    'details': {'ruwe_threshold': 1.4, 'ruwe_value': star.ruwe},
                })
        return outliers
    
    def _detect_high_ipd_gof(self, stars: List) -> List[Dict]:
        """Flag sources with high IPD GOF (contaminated sources)."""
        outliers = []
        for star in stars:
            if star.ipd_gof_harmonic_amplitude and star.ipd_gof_harmonic_amplitude > 5.0:
                outliers.append({
                    'anomaly_type': 'high_ipd_gof',
                    'source_id': star.source_id,
                    'coordinates': {'ra': star.ra, 'dec': star.dec},
                    'method': 'ipd_gof_threshold',
                    'ipd_gof': star.ipd_gof_harmonic_amplitude,
                    'ruwe': star.ruwe,
                    'confidence': 0.8,
                    'details': {'ipd_gof_threshold': 5.0, 'ipd_gof_value': star.ipd_gof_harmonic_amplitude},
                })
        return outliers
    
    def _detect_astrometric_binaries(self, stars: List) -> List[Dict]:
        """Detect likely astrometric binaries (high RUWE + high IPD GOF)."""
        outliers = []
        for star in stars:
            if star.ruwe and star.ruwe > 1.4 and star.ipd_gof_harmonic_amplitude and star.ipd_gof_harmonic_amplitude > 5:
                outliers.append({
                    'anomaly_type': 'astrometric_binary',
                    'source_id': star.source_id,
                    'coordinates': {'ra': star.ra, 'dec': star.dec},
                    'method': 'ruwe_ipd_combined',
                    'ruwe': star.ruwe,
                    'ipd_gof': star.ipd_gof_harmonic_amplitude,
                    'confidence': 0.95,
                    'details': {
                        'ruwe_threshold': 1.4,
                        'ipd_gof_threshold': 5.0,
                        'ruwe_value': star.ruwe,
                        'ipd_gof_value': star.ipd_gof_harmonic_amplitude,
                    },
                })
        return outliers
    
    def _detect_contaminated_sources(self, stars: List) -> List[Dict]:
        """Detect contaminated sources (high IPD GOF but normal RUWE)."""
        outliers = []
        for star in stars:
            if (star.ipd_gof_harmonic_amplitude and star.ipd_gof_harmonic_amplitude > 5 and 
                (not star.ruwe or star.ruwe <= 1.4)):
                outliers.append({
                    'anomaly_type': 'contaminated_source',
                    'source_id': star.source_id,
                    'coordinates': {'ra': star.ra, 'dec': star.dec},
                    'method': 'ipd_gof_high_ruwe_normal',
                    'ipd_gof': star.ipd_gof_harmonic_amplitude,
                    'ruwe': star.ruwe,
                    'confidence': 0.7,
                    'details': {
                        'ipd_gof_threshold': 5.0,
                        'ipd_gof_value': star.ipd_gof_harmonic_amplitude,
                        'ruwe_value': star.ruwe,
                    },
                })
        return outliers
    
    async def _detect_duplicate_sources(self, stars: List) -> List[Dict]:
        """Detect duplicate sources (same coordinates within 0.5\")."""
        from astropy.coordinates import SkyCoord
        import astropy.units as u
        
        coords = SkyCoord(
            ra=[s.ra for s in stars],
            dec=[s.dec for s in stars],
            unit=(u.deg, u.deg)
        )
        
        # Match coordinates
        idx1, idx2, d2d, d3d = coords.match_to_catalog_sky(coords)
        
        duplicates = []
        for i, j, dist in zip(idx1, idx2, d2d):
            if i < j and dist.arcsec < 0.5:  # Within 0.5 arcsec
                duplicates.append({
                    'anomaly_type': 'duplicate_source',
                    'source_id_1': stars[i].source_id,
                    'source_id_2': stars[j].source_id,
                    'coordinates': {'ra': stars[i].ra, 'dec': stars[i].dec},
                    'separation_arcsec': dist.arcsec,
                    'method': 'coordinate_match',
                    'confidence': 0.9,
                    'details': {'separation_arcsec': float(dist.arcsec)},
                })
        
        return duplicates
    
    async def _save_outliers(self, outliers: List[Dict]) -> int:
        """Save outliers to database."""
        saved = 0
        async for db in get_db():
            for outlier in outliers:
                anomaly = Anomaly(
                    id=uuid.uuid4(),
                    detection_method=outlier.get('method', 'gaia_outlier'),
                    dataset_id=f"gaia_dr3_{outlier.get('source_id', 'unknown')}",
                    object_name=f"Gaia DR3 {outlier.get('source_id', '')}",
                    coordinates=outlier.get('coordinates'),
                    expected_value=outlier.get('details', {}),
                    observed_value=outlier.get('coordinates', {}),
                    deviation_score=str(outlier.get('confidence', 0.5)),
                    significance=str(outlier.get('confidence', 0.5)),
                    anomaly_metadata=outlier.get('details', {}),
                    status='new',
                    confidence='exploratory',
                    evidence=[],
                )
                db.add(outlier)
                saved += 1
            await db.commit()
        return saved