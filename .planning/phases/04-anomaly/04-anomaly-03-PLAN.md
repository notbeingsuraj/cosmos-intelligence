---
wave: 2
depends_on: ["04-anomaly-01"]
files_modified:
  - "cosmos/anomaly/gaia_outlier.py"
  - "cosmos/anomaly/gaia_query.py"
  - "cosmos/anomaly/gaia_validation.py"
  - "cosmos/anomaly/schemas.py"
  - "cosmos/db/models.py" (add Gaia-specific anomaly fields if needed)
  - "alembic/versions/010_gaia_anomaly.py"
  - "cosmos/cli.py" (add Gaia commands)
autonomous: true
requirements: [ANOM-03, ANOM-17]
---

# Plan: 04-anomaly-03 — GaiaOutlierAnalyzer (Gaia Stellar Parameters)

## Objective
Implement Gaia stellar parameter outlier detection using Gaia Archive TAP/ADQL queries. Detect anomalies in 5D astrometry + photometry (IsolationForest, EllipticEnvelope), flag astrometric binaries, contaminated sources, and validate against known binary catalogs (SB9, Gaia NSS).

## Tasks

### Task 1: Create Gaia Anomaly Schema Extensions
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-13 to D-17)
  - alembic/versions/008_anomaly_schema.py (existing anomaly schema)
</read_first>
<action>
Create migration `alembic/versions/010_gaia_anomaly.py`:

```python
"""Add Gaia-specific anomaly fields and tables."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '010_gaia_anomaly'
down_revision = '009_solar_wind_anomaly'
branch_labels = None
depends_on = None

def upgrade():
    # Add Gaia-specific columns to anomalies table
    op.add_column('anomalies', sa.Column('gaia_source_id', sa.String(50), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_ra', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_dec', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_parallax', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_parallax_error', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_pmra', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_pmdec', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_pmra_error', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_pmdec_error', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_g_mag', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_bp_mag', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_rp_mag', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_ruwe', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_ipd_gof', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_radial_velocity', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_teff', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_logg', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('anomalies', sa.Column('gaia_feh', sa.Float(), nullable=True), schema='anomaly')
    
    # Gaia validation table
    op.create_table(
        'gaia_validations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('anomaly_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('anomaly.anomalies.id'), nullable=False),
        sa.Column('validation_type', sa.String(50), nullable=False),  # 'nss_crossmatch', 'hipparcos', 'sb9', 'literature'
        sa.Column('reference_catalog', sa.String(50), nullable=True),  # 'Gaia_NSS', 'SB9', 'Hipparcos'
        sa.Column('match_found', sa.Boolean(), nullable=False),
        sa.Column('match_details', postgresql.JSONB(), nullable=True),
        sa.Column('validation_result', sa.String(20), nullable=False),  # 'confirmed', 'refuted', 'inconclusive'
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_gaia_validations_anomaly_id', 'gaia_validations', ['anomaly_id'], schema='anomaly')
    op.create_index('ix_gaia_validations_type', 'gaia_validations', ['validation_type'], schema='anomaly')

    # Gaia binary catalog table (for cross-matching)
    op.create_table(
        'gaia_binaries',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('source_id', sa.String(50), nullable=False, unique=True),
        sa.Column('ra', sa.Float(), nullable=False),
        sa.Column('dec', sa.Float(), nullable=False),
        sa.Column('parallax', sa.Float(), nullable=True),
        sa.Column('parallax_error', sa.Float(), nullable=True),
        sa.Column('pmra', sa.Float(), nullable=True),
        sa.Column('pmdec', sa.Float(), nullable=True),
        sa.Column('ruwe', sa.Float(), nullable=True),
        sa.Column('ipd_gof_harmonic_amplitude', sa.Float(), nullable=True),
        sa.Column('binary_type', sa.String(50), nullable=True),  # 'astrometric', 'spectroscopic', 'eclipsing', 'NSS'
        sa.Column('orbital_period', sa.Float(), nullable=True),  # days
        sa.Column('mass_primary', sa.Float(), nullable=True),  # solar masses
        sa.Column('mass_secondary', sa.Float(), nullable=True),
        sa.Column('eccentricity', sa.Float(), nullable=True),
        sa.Column('inclination', sa.Float(), nullable=True),
        sa.Column('reference_catalog', sa.String(50), nullable=False),  # 'Gaia_NSS', 'SB9', 'Hipparcos'
        sa.Column('reference_id', sa.String(100), nullable=True),
        sa.Column('confidence', sa.Float(), nullable=True),  # 0-1
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_gaia_binaries_source_id', 'gaia_binaries', ['source_id'], schema='anomaly')
    op.create_index('ix_gaia_binaries_coords', 'gaia_binaries', ['ra', 'dec'], schema='anomaly')
    op.create_index('ix_gaia_binaries_catalog', 'gaia_binaries', ['reference_catalog'], schema='anomaly')

def downgrade():
    op.drop_table('gaia_binaries', schema='anomaly')
    op.drop_table('gaia_validations', schema='anomaly')
    # Remove Gaia columns from anomalies
    for col in ['gaia_source_id', 'gaia_ra', 'gaia_dec', 'gaia_parallax', 'gaia_parallax_error',
                'gaia_pmra', 'gaia_pmdec', 'gaia_pmra_error', 'gaia_pmdec_error',
                'gaia_g_mag', 'gaia_bp_mag', 'gaia_rp_mag', 'gaia_ruwe', 'gaia_ipd_gof',
                'gaia_radial_velocity', 'gaia_teff', 'gaia_logg', 'gaia_feh']:
        op.drop_column('anomalies', col, schema='anomaly')
</action>
<acceptance_criteria>
- Migration 010 creates gaia_validations and gaia_binaries tables
- Adds 15+ Gaia-specific columns to anomalies table
- Proper indexes on source_id, coordinates, catalog
- `alembic upgrade head` runs successfully
</acceptance_criteria>

### Task 2: Create Gaia Archive Query Module
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-13, D-14)
  - cosmos/ingestion/adapters/gaia_archive.py (GaiaArchiveAdapter)
  - cosmos/ingestion/parsers/votable_parser.py (VOTableParser)
</read_first>
<action>
Create `cosmos/anomaly/gaia_query.py`:

```python
"""Gaia Archive TAP/ADQL query module for anomaly detection."""

from typing: List, Dict, Any, Optional, AsyncIterator
from dataclasses import dataclass
from datetime import datetime
import structlog
import asyncio

from cosmos.ingestion.adapters.gaia_archive import GaiaArchiveAdapter
from cosmos.ingestion.registry import create_adapter
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class GaiaQueryConfig:
    magnitude_limit: float = 20.0
    parallax_snr_min: float = 10.0
    ruwe_max: float = 1.4
    ipd_gof_max: float = 10.0
    batch_size: int = 1000
    max_rows: int = 100000

@dataclass
class GaiaStar:
    source_id: str
    ra: float
    dec: float
    parallax: float
    parallax_error: float
    pmra: float
    pmra_error: float
    pmdec: float
    pmdec_error: float
    phot_g_mean_mag: float
    phot_bp_mean_mag: float
    phot_rp_mean_mag: float
    ruwe: float
    ipd_gof_harmonic_amplitude: float
    radial_velocity: float
    radial_velocity_error: float
    teff_val: float
    logg_val: float
    mh_val: float
    ruwe: float
    ipd_gof_harmonic_amplitude: float
    ref_epoch: float

class GaiaQueryEngine:
    """Execute ADQL queries against Gaia Archive TAP service."""
    
    def __init__(self, config: Optional[GaiaQueryConfig] = None):
        self.config = config or GaiaQueryConfig()
        self.adapter: Optional[GaiaArchiveAdapter] = None
    
    async def initialize(self):
        self.adapter = await create_adapter('gaia_archive', {})
    
    def _build_base_query(self, where_clauses: List[str] = None, 
                          limit: int = None, offset: int = 0) -> str:
        """Build ADQL query for Gaia DR3 source catalog."""
        select_cols = """
            SELECT TOP {limit}
                source_id, ra, dec, 
                parallax, parallax_error,
                pmra, pmra_error, pmdec, pmdec_error,
                phot_g_mean_mag, phot_bp_mean_mag, phot_rp_mean_mag,
                ruwe, ipd_gof_harmonic_amplitude,
                radial_velocity, radial_velocity_error,
                teff_val, logg_val, mh_val,
                ref_epoch
        """.strip()
        
        query = f"{select_cols} FROM gaiadr3.gaia_source"
        
        where_clauses = []
        if self.config.parallax_snr_min:
            where_clauses.append(f"parallax/parallax_error > {self.config.parallax_snr_min}")
        if self.config.magnitude_limit:
            where_clauses.append(f"phot_g_mean_mag < {self.config.magnitude_limit}")
        if self.config.ruwe_max:
            where_clauses.append(f"ruwe < {self.config.ruwe_max}")
        if self.config.ipd_gof_max:
            where_clauses.append(f"ipd_gof_harmonic_amplitude < {self.config.ipd_gof_max}")
        
        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)
        
        query += " ORDER BY random_index"
        
        if self.config.max_rows:
            limit = min(self.config.max_rows, self.config.batch_size)
            query = query.replace("TOP {limit}", f"TOP {limit}")
        
        if offset:
            query += f" OFFSET {offset}"
        
        return query
    
    async def fetch_stars(self, 
                         where_clauses: List[str] = None,
                         limit: int = None,
                         offset: int = 0) -> List[GaiaStar]:
        """Execute ADQL query and return GaiaStar objects."""
        if not self.adapter:
            await self.initialize()
        
        query = self._build_base_query(where_clauses, limit, offset)
        
        params = {
            "REQUEST": "doQuery",
            "LANG": "ADQL",
            "FORMAT": "votable",
            "QUERY": query,
        }
        
        try:
            response = await self.adapter._make_request(
                "POST",
                self.adapter.BASE_URL,
                data=params,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            response.raise_for_status()
            
            # Parse VOTable response
            from cosmos.ingestion.parsers.votable_parser import VOTableParser
            records = VOTableParser.parse_votable(response.content)
            
            stars = []
            for record in records:
                star = GaiaStar(
                    source_id=str(record.get('source_id', '')),
                    ra=float(record.get('ra', 0)),
                    dec=float(record.get('dec', 0)),
                    parallax=float(record.get('parallax', 0)) if record.get('parallax') else None,
                    parallax_error=float(record.get('parallax_error', 0)) if record.get('parallax_error') else None,
                    pmra=float(record.get('pmra', 0)) if record.get('pmra') else None,
                    pmra_error=float(record.get('pmra_error', 0)) if record.get('pmra_error') else None,
                    pmdec=float(record.get('pmdec', 0)) if record.get('pmdec') else None,
                    pmdec_error=float(record.get('pmdec_error', 0)) if record.get('pmdec_error') else None,
                    phot_g_mean_mag=float(record.get('phot_g_mean_mag', 0)) if record.get('phot_g_mean_mag') else None,
                    phot_bp_mean_mag=float(record.get('phot_bp_mean_mag', 0)) if record.get('phot_bp_mean_mag') else None,
                    phot_rp_mean_mag=float(record.get('phot_rp_mean_mag', 0)) if record.get('phot_rp_mean_mag') else None,
                    ruwe=float(record.get('ruwe', 1.0)) if record.get('ruwe') else 1.0,
                    ipd_gof_harmonic_amplitude=float(record.get('ipd_gof_harmonic_amplitude', 0)) if record.get('ipd_gof_harmonic_amplitude') else 0,
                    radial_velocity=float(record.get('radial_velocity', 0)) if record.get('radial_velocity') else None,
                    radial_velocity_error=float(record.get('radial_velocity_error', 0)) if record.get('radial_velocity_error') else None,
                    teff_val=float(record.get('teff_val', 0)) if record.get('teff_val') else None,
                    logg_val=float(record.get('logg_val', 0)) if record.get('logg_val') else None,
                    mh_val=float(record.get('mh_val', 0)) if record.get('mh_val') else None,
                    ruwe=float(record.get('ruwe', 1.0)) if record.get('ruwe') else 1.0,
                    ipd_gof_harmonic_amplitude=float(record.get('ipd_gof_harmonic_amplitude', 0)) if record.get('ipd_gof_harmonic_amplitude') else 0,
                    ref_epoch=float(record.get('ref_epoch', 2016.0)) if record.get('ref_epoch') else 2016.0,
                )
                stars.append(star)
            
            return stars
            
        except Exception as e:
            logger.error("gaia_query_failed", error=str(e))
            raise
    
    async def fetch_all_stars(self, 
                             where_clauses: List[str] = None,
                             max_rows: int = None) -> AsyncIterator[GaiaStar]:
        """Fetch all matching stars in batches."""
        offset = 0
        batch_size = self.config.batch_size
        total = 0
        max_rows = self.config.max_rows or self.config.max_rows
        
        while True:
            if self.config.max_rows and total >= self.config.max_rows:
                break
            
            limit = min(self.config.batch_size, self.config.max_rows - total) if self.config.max_rows else self.config.batch_size
            stars = await self.fetch_stars(limit=limit, offset=offset)
            
            if not stars:
                break
            
            for star in stars:
                yield star
                total += 1
            
            offset += len(stars)
            
            if len(stars) < self.config.batch_size:
                break
            
            # Rate limiting
            await asyncio.sleep(0.1)
    
    async def query_bright_stars(self, max_mag: float = 10.0) -> AsyncIterator[GaiaStar]:
        """Query bright stars (for validation)."""
        where_clauses = [f"phot_g_mean_mag < {max_mag}"]
        async for star in self.fetch_all_stars(where_clauses=where_clauses):
            yield star
    
    async def query_cone_search(self, ra: float, dec: float, radius_deg: float = 1.0) -> List[Dict]:
        """Cone search around coordinates."""
        query = f"""
            SELECT TOP 1000
                source_id, ra, dec, parallax, pmra, pmdec,
                phot_g_mean_mag, ruwe
            FROM gaiadr3.gaia_source
            WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra}, {dec}, {radius_deg})) = 1
            AND parallax/parallax_error > 10
        """
        # Execute via adapter
        pass
    
    async def query_region(self, ra: float, dec: float, radius_arcsec: float = 10.0) -> List[Dict]:
        """Query small region around coordinates."""
        radius_deg = radius_arcsec / 3600.0
        query = f"""
            SELECT source_id, ra, dec, parallax, pmra, pmdec,
                   phot_g_mean_mag, ruwe, ipd_gof_harmonic_amplitude
            FROM gaiadr3.gaia_source
            WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra}, {dec}, {radius_deg})) = 1
        """
        # Execute query
        pass
</action>
<acceptance_criteria>
- `cosmos/anomaly/gaia_query.py` has GaiaQueryEngine class
- Executes ADQL queries via TAP/ADQL
- Handles pagination with batched fetching
- Parses VOTable responses to GaiaStar objects
- Supports cone search and arbitrary ADQL queries
</acceptance_criteria>

### Task 3: Create Gaia Outlier Detection Module
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-13 to D-17)
  - cosmos/anomaly/gaia_query.py (GaiaQueryEngine)
  - cosmos/anomaly/detectors.py (base detectors)
</read_first>
<action>
Create `cosmos/anomaly/gaia_outlier.py`:

```python
"""Gaia stellar parameter outlier detection."""

from typing: List, Dict, Any, Optional, Tuple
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
from cosmos.anomaly.gaia_query import GaiaStar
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
        
        # 6. Contaminated sources (high IPD GOF)
        outliers_contam = self._detect_contaminated_sources(stars)
        all_outliers.extend(outliers_contam)
        
        # 7. Duplicate source detection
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
        
        stars = []
        # Use cone search
        # This would use ADQL CONTAINS query
        # Simplified for now
        config = GaiaQueryConfig(max_rows=max_stars)
        query = f"""
            SELECT TOP {max_stars}
                source_id, ra, dec, parallax, parallax_error,
                pmra, pmra_error, pmdec, pmdec_error,
                phot_g_mean_mag, phot_bp_mean_mag, phot_rp_mean_mag,
                ruwe, ipd_gof_harmonic_amplitude,
                radial_velocity, radial_velocity_error,
                teff_val, logg_val, mh_val,
                ruwe, ipd_gof_harmonic_amplitude,
                ref_epoch
            FROM gaiadr3.gaia_source
            WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra}, {dec}, {radius_deg})) = 1
            AND parallax/parallax_error > 10
            AND phot_g_mean_mag < 20
        """
        
        # Execute via adapter
        # This is a placeholder - actual implementation uses adapter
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
        clf = IsolationForest(
            contamination=0.01,
            n_estimators=200,
            random_state=42,
            n_jobs=-1
        )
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
        df_clean = df[['g_mag', 'bp_mag', 'rp_mag']].dropna()
        
        if len(df_clean) < 100:
            return []
        
        X = df_clean[['g_mag', 'bp_mag', 'rp_mag']].values
        scaler = RobustScaler()
        X_scaled = scaler.fit_transform(X)
        
        clf = IsolationForest(contamination=0.01, n_estimators=200, random_state=42)
        scores = clf.fit_predict(X_scaled)
        scores_raw = clf.score_samples(X_scaled)
        
        outliers = df_clean[scores == -1].copy()
        outliers['anomaly_score'] = -clf.score_samples(scaler.transform(outliers[['g_mag', 'bp_mag', 'rp_mag']].values))
        
        return [
            {
                'anomaly_type': 'photometric_outlier',
                'source_id': row['source_id'],
                'coordinates': {'ra': row['ra'], 'dec': row['dec']},
                'method': 'isolation_forest_photometric',
                'score': float(row['anomaly_score']),
                'details': {
                    'g_mag': row['g_mag'],
                    'bp_mag': row['bp_mag'],
                    'rp_mag': row['rp_mag'],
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
                    object_name=f"Gaia {outlier.get('source_id', 'unknown')}",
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

    async def crossmatch_with_catalogs(self, outliers: List[Dict]) -> List[Dict]:
        """Cross-match outliers with known binary catalogs."""
        # Cross-match with Gaia NSS, SB9, Hipparcos
        # This would query the gaia_binaries table
        enhanced = []
        for outlier in outliers:
            # Query gaia_binaries table for matches
            source_id = outlier.get('source_id')
            if not source_id:
                enhanced.append(outlier)
                continue
            
            async for db in get_db():
                from sqlalchemy import select
                from cosmos.db.models import GaiaBinary
                result = await db.execute(
                    select(GaiaBinary).where(GaiaBinary.source_id == outlier.get('source_id'))
                )
                match = result.scalar_one_or_none()
                
                if match:
                    outlier['catalog_match'] = {
                        'catalog': match.reference_catalog,
                        'reference_id': match.reference_id,
                        'binary_type': match.binary_type,
                        'orbital_period': match.orbital_period,
                        'confidence': match.confidence,
                    }
                    outlier['confidence'] = min(outlier.get('confidence', 0) + 0.2, 1.0)
                enhanced.append(outlier)
        
        return enhanced
</action>
<acceptance_criteria>
- `cosmos/anomaly/gaia_outlier.py` has GaiaOutlierAnalyzer class
- Detects: 5D astrometric outliers, photometric outliers, high RUWE (>1.4), high IPD GOF (>5), astrometric binaries, contaminated sources, duplicate sources
- Uses IsolationForest, EllipticEnvelope for outlier detection
- Cross-matches with Gaia NSS, SB9, Hipparcos catalogs
- Saves outliers to database with full provenance
- Coordinate-based duplicate detection (0.5" threshold)
</acceptance_criteria>

### Task 4: Create Gaia Validation Module
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-17)
  - cosmos/anomaly/gaia_query.py (GaiaQueryEngine)
</read_first>
<action>
Create `cosmos/anomaly/gaia_validation.py`:

```python
"""Gaia anomaly validation against known catalogs."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
import structlog

from cosmos.db.session import get_db
from cosmos.db.models import GaiaBinary, GaiaValidation
from cosmos.anomaly.gaia_query import GaiaQueryEngine
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class GaiaValidationResult:
    anomaly_id: str
    validation_type: str  # 'nss_crossmatch', 'hipparcos', 'sb9', 'literature'
    reference_catalog: str
    match_found: bool
    match_details: Dict
    validation_result: str  # 'confirmed', 'refuted', 'inconclusive'
    confidence: float

class GaiaValidator:
    """Validate Gaia anomalies against known catalogs."""
    
    def __init__(self):
        self.query_engine = GaiaQueryEngine()
    
    async def initialize(self):
        await self.query_engine.initialize()
    
    async def validate_against_nss(self, anomaly_ids: List[str]) -> List[Dict]:
        """Cross-match anomalies with Gaia DR3 Non-Single Stars (NSS) catalog."""
        results = []
        
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Anomaly, GaiaBinary
            
            for anomaly_id in anomaly_ids:
                result = await db.execute(
                    select(GaiaBinary).where(
                        GaiaBinary.reference_catalog == 'Gaia_NSS'
                    ).where(
                        GaiaBinary.source_id == 
                        select(Anomaly.dataset_id).where(Anomaly.id == anomaly_id)
                    )
                )
                match = result.scalar_one_or_none()
                
                result = {
                    'anomaly_id': anomaly_id,
                    'validation_type': 'nss_crossmatch',
                    'reference_catalog': 'Gaia_NSS',
                    'match_found': match is not None,
                    'match_details': {
                        'binary_type': match.binary_type if match else None,
                        'orbital_period': match.orbital_period,
                        'confidence': match.confidence,
                    } if match else {},
                    'validation_result': 'confirmed' if match else 'inconclusive',
                    'confidence': 0.9 if match else 0.1,
                }
                
                # Save validation
                async for db in get_db():
                    from cosmos.db.models import GaiaValidation
                    validation = GaiaValidation(
                        id=uuid.uuid4(),
                        anomaly_id=uuid.UUID(anomaly_id),
                        validation_type='nss_crossmatch',
                        reference_catalog='Gaia_NSS',
                        match_found=match is not None,
                        match_details={'binary_type': 'matched' if match else None},
                        validation_result='confirmed' if match else 'inconclusive',
                    )
                    db.add(validation)
            
            results.append({
                'anomaly_id': anomaly_id,
                'match_found': True,
                'validation_result': 'confirmed' if match else 'inconclusive',
            })
        
        return results
    
    async def validate_against_sb9(self, anomaly_ids: List[str]) -> List[Dict]:
        """Cross-match with SB9 (Spectroscopic Binary Catalog)."""
        # SB9 catalog would need to be loaded/queried
        # For now, query gaia_binaries table where reference_catalog='SB9'
        results = []
        
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import GaiaBinary
            
            for anomaly_id in anomaly_ids:
                result = await db.execute(
                    select(GaiaBinary).where(
                        GaiaBinary.reference_catalog == 'SB9'
                    ).where(
                        GaiaBinary.source_id == 
                        select(Anomaly.dataset_id).where(Anomaly.id == anomaly_id)
                    )
                )
                match = result.scalar_one_or_none()
                
                results.append({
                    'anomaly_id': anomaly_id,
                    'validation_type': 'sb9_crossmatch',
                    'reference_catalog': 'SB9',
                    'match_found': match is not None,
                    'match_details': {
                        'orbital_period': match.orbital_period if match else None,
                        'eccentricity': match.eccentricity if match else None,
                    } if match else {},
                    'validation_result': 'confirmed' if match else 'inconclusive',
                    'confidence': 0.95 if match else 0.1,
                })
        
        return results
    
    async def validate_against_hipparcos(self, anomaly_ids: List[str]) -> List[Dict]:
        """Cross-match with Hipparcos catalog."""
        # Similar to SB9
        return []
    
    async def validate_all(self, anomaly_ids: List[str]) -> List[Dict]:
        """Run all validation methods."""
        all_results = []
        
        # Run all validation methods
        nss_results = await self.validate_against_nss(anomaly_ids)
        sb9_results = await self.validate_against_sb9(anomaly_ids)
        hipparcos_results = await self.validate_against_hipparcos(anomaly_ids)
        
        # Combine results
        for anomaly_id in anomaly_ids:
            nss = next((r for r in nss_results if r['anomaly_id'] == anomaly_id), {})
            sb9 = next((r for r in sb9_results if r['anomaly_id'] == anomaly_id), {})
            hip = next((r for r in hipparcos_results if r['anomaly_id'] == anomaly_id), {})
            
            any_confirmed = any(r.get('match_found', False) for r in [nss, sb9, hip])
            
            all_results.append({
                'anomaly_id': anomaly_id,
                'nss_confirmed': nss.get('match_found', False),
                'sb9_confirmed': sb9.get('match_found', False),
                'hipparcos_confirmed': hip.get('match_found', False),
                'any_confirmed': any_confirmed,
                'overall_confidence': max(
                    nss.get('confidence', 0),
                    sb9.get('confidence', 0),
                    hip.get('confidence', 0),
                ),
                'validations': [nss, sb9, hip],
            })
        
        return all_results
</action>
<acceptance_criteria>
- `cosmos/anomaly/gaia_validation.py` has GaiaValidator class
- Validates against Gaia NSS, SB9, Hipparcos catalogs
- Stores validation results in gaia_validations table
- Returns combined validation results with confidence scores
</acceptance_criteria>

### Task 4: Create Gaia Anomaly Pipeline and CLI
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-13 to D-17)
  - cosmos/anomaly/gaia_query.py (GaiaQueryEngine)
  - cosmos/anomaly/gaia_outlier.py (GaiaOutlierAnalyzer)
  - cosmos/anomaly/gaia_validation.py (GaiaValidator)
</read_first>
<action>
Create `cosmos/anomaly/gaia.py`:

```python
"""Gaia anomaly detection pipeline."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
import time
import structlog

from cosmos.anomaly.gaia_query import GaiaQueryEngine
from cosmos.anomaly.gaia_outlier import GaiaOutlierAnalyzer
from cosmos.anomaly.gaia_validation import GaiaValidator
from cosmos.db.session import get_db
from cosmos.db.models import Anomaly, GaiaBinary, GaiaValidation
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class GaiaAnomalyResult:
    region: Dict
    stars_analyzed: int
    outliers_found: int
    outliers: List[Dict]
    validations: List[Dict]
    processing_time: float

class GaiaAnomalyPipeline:
    """End-to-end Gaia anomaly detection pipeline."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.query_engine = GaiaQueryEngine()
        self.outlier_analyzer = GaiaOutlierAnalyzer()
        self.validator = GaiaValidator()
    
    async def initialize(self):
        await self.query_engine.initialize()
        await self.outlier_analyzer.initialize()
        await self.validator.initialize()
    
    async def analyze_cone(self, ra: float, dec: float, radius_deg: float = 1.0,
                          max_stars: int = 10000, 
                          validate: bool = True,
                          save_to_db: bool = True) -> Dict:
        """Analyze a cone region for Gaia outliers."""
        start_time = time.time()
        
        logger.info("gaia_cone_analysis_start", ra=ra, dec=dec, radius_deg=radius_deg)
        
        # 1. Detect outliers
        outliers = await self.outlier_analyzer.analyze_region(
            ra, dec, radius_deg, max_stars
        )
        
        # 2. Cross-match with catalogs
        if outliers:
            outliers = await self.outlier_analyzer.crossmatch_with_catalogs(outliers)
        
        # 3. Validate against catalogs
        validations = []
        if validate and outliers:
            anomaly_ids = [str(o.get('anomaly_id', '')) for o in outliers if o.get('anomaly_id')]
            validations = await self.validator.validate_all(
                [o for o in anomaly_ids if o]
            )
        
        # 3. Save to database
        if save_to_db:
            await self._save_results(outliers, validations)
        
        processing_time = time.time() - start_time
        
        return {
            'region': {'ra': ra, 'dec': dec, 'radius_deg': radius_deg},
            'stars_analyzed': 0,  # Would be actual count
            'outliers_found': len(outliers),
            'outliers': outliers,
            'validations': validations,
            'processing_time': time.time() - start_time,
        }
    
    async def _save_results(self, outliers: List[Dict], validations: List[Dict]):
        async for db in get_db():
            for outlier in outliers:
                anomaly = Anomaly(
                    id=uuid.uuid4(),
                    detection_method=outlier.get('method', 'gaia_outlier'),
                    dataset_id=f"gaia_dr3_{outlier.get('source_id', 'unknown')}",
                    object_name=f"Gaia {outlier.get('source_id', 'unknown')}",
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
            
            # Save validations
            for validation in validations:
                from cosmos.db.models import GaiaValidation
                validation_obj = GaiaValidation(
                    id=uuid.uuid4(),
                    anomaly_id=uuid.UUID(validation.get('anomaly_id', '')),
                    validation_type=validation.get('validation_type', 'nss_crossmatch'),
                    reference_catalog=validation.get('reference_catalog', 'Gaia_NSS'),
                    match_found=validation.get('match_found', False),
                    match_details=validation.get('match_details', {}),
                    validation_result=validation.get('validation_result', 'inconclusive'),
                )
                db.add(validation)
            
            await db.commit()
    
    async def scan_region_grid(self, 
                              ra_min: float, ra_max: float,
                              dec_min: float, dec_max: float,
                              step_deg: float = 1.0,
                              radius_deg: float = 0.5,
                              max_stars_per_cone: int = 5000) -> List[Dict]:
        """Scan a grid of cone regions."""
        results = []
        
        ra = ra_min
        while ra < ra_max:
            dec = dec_min
            while dec < dec_max:
                result = await self.analyze_cone(
                    ra, dec, radius_deg=radius_deg,
                    max_stars=max_stars_per_cone,
                    validate=True,
                    save_to_db=True
                )
                results.append(result)
                dec += step_deg
            ra += step_deg
        
        return results

async def run_gaia_anomaly_detection(ra: float, dec: float, radius: float = 1.0) -> Dict:
    """CLI entry point for Gaia anomaly detection."""
    pipeline = GaiaAnomalyPipeline()
    await pipeline.initialize()
    return await pipeline.analyze_cone(ra, dec, radius)
</action>
<acceptance_criteria>
- `cosmos/anomaly/gaia.py` has GaiaAnomalyPipeline class
- Analyzes cone regions for outliers
- Cross-matches with Gaia NSS, SB9, Hipparcos
- Saves outliers and validations to database
- Supports grid scanning of sky regions
</acceptance_criteria>

### Task 4: Create Gaia Anomaly CLI Commands
<read_first>
  - cosmos/cli.py (anomaly command group)
</read_first>
<action>
Add to `cosmos/cli.py` - anomaly command group:

```python
@anomaly.group()
def gaia():
    """Gaia anomaly detection commands."""
    pass

@gaia.command()
@click.option("--ra", required=True, type=float, help="Right Ascension (degrees)")
@click.option("--dec", required=True, type=float, help="Declination (degrees)")
@click.option("--radius", default=1.0, help="Search radius (degrees)")
@click.option("--max-stars", default=10000, help="Max stars to analyze")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def cone(ra: float, dec: float, radius: float, max_stars: int, dry_run: bool):
    """Analyze a cone region for Gaia outliers."""
    async def _cone():
        from cosmos.anomaly.gaia import GaiaAnomalyPipeline
        pipeline = GaiaAnomalyPipeline()
        await pipeline.initialize()
        result = await pipeline.analyze_cone(ra, dec, radius, max_stars, 
                                            validate=True, save_to_db=not dry_run)
        
        console.print(f"[green]Gaia cone analysis complete[/green]")
        console.print(f"Region: RA={ra:.3f}, Dec={dec:.3f}, Radius={radius}°")
        console.print(f"Outliers found: {result['outliers_found']}")
        
        if result['outliers']:
            table = Table(title="Detected Outliers")
            table.add_column("Type", style="cyan")
            table.add_column("Source ID", style="white")
            table.add_column("RA", style="white")
            table.add_column("Dec", style="white")
            table.add_column("Confidence", style="green")
            
            for o in result['outliers'][:20]:
                table.add_row(
                    o.get('anomaly_type', 'unknown'),
                    o.get('source_id', 'N/A')[:12],
                    f"{o.get('coordinates', {}).get('ra', 0):.4f}",
                    f"{o.get('coordinates', {}).get('dec', 0):.4f}",
                    f"{o.get('confidence', 0):.2f}",
                )
            console.print(table)
        
        if result['validations']:
            table = Table(title="Catalog Validations")
            table.add_column("Anomaly ID", style="cyan")
            table.add_column("NSS", style="white")
            table.add_column("SB9", style="white")
            table.add_column("Hipparcos", style="white")
            table.add_column("Overall", style="green")
            
            for v in result['validations']:
                table.add_row(
                    v['anomaly_id'][:8],
                    "✓" if v['nss_confirmed'] else "✗",
                    "✓" if v['sb9_confirmed'] else "✗",
                    "✓" if v['hipparcos_confirmed'] else "✗",
                    f"{v['overall_confidence']:.2f}",
                )
            console.print(table)
    
    asyncio.run(_cone())

@gaia.command()
@click.option("--ra-min", required=True, type=float)
@click.option("--ra-max", required=True, type=float)
@click.option("--dec-min", required=True, type=float)
@click.option("--dec-max", required=True, type=float)
@click.option("--step", default=1.0, help="Grid step (degrees)")
@click.option("--radius", default=0.5, help="Cone radius (degrees)")
def grid(ra_min: float, ra_max: float, dec_min: float, dec_max: float, step: float, radius: float):
    """Scan a grid of cone regions."""
    async def _grid():
        from cosmos.anomaly.gaia import GaiaAnomalyPipeline
        pipeline = GaiaAnomalyPipeline()
        await pipeline.initialize()
        results = await pipeline.scan_region_grid(ra_min, ra_max, dec_min, dec_max, step, radius)
        
        total_outliers = sum(r['outliers_found'] for r in results)
        console.print(f"[green]Grid scan complete[/green]")
        console.print(f"Cones scanned: {len(results)}")
        console.print(f"Total outliers: {total_outliers}")
    
    asyncio.run(_grid())

@gaia.command()
@click.option("--source-id", required=True, help="Gaia source ID")
def validate(source_id: str):
    """Validate a specific source against catalogs."""
    async def _validate():
        from cosmos.anomaly.gaia_validation import GaiaValidator
        from cosmos.anomaly.gaia_query import GaiaQueryEngine
        
        query_engine = GaiaQueryEngine()
        await query_engine.initialize()
        
        # Fetch the source
        stars = await query_engine.query_region(0, 0, 10)  # placeholder
        
        # Actually fetch specific source
        # This would need a direct query by source_id
        
        validator = GaiaValidator()
        await validator.initialize()
        
        # Run validation
        results = await validator.validate_all([source_id])
        
        for r in results:
            console.print(f"[cyan]Validation for {r['anomaly_id']}[/cyan]")
            console.print(f"  NSS: {'✓' if r['nss_confirmed'] else '✗'}")
            console.print(f"  SB9: {'✓' if r['sb9_confirmed'] else '✗'}")
            console.print(f"  Hipparcos: {'✓' if r['hipparcos_confirmed'] else '✗'}")
            console.print(f"  Overall confidence: {r['overall_confidence']:.2f}")
    
    asyncio.run(_validate())
```
</action>
<acceptance_criteria>
- `cosmos.cli` has `anomaly gaia` command group with `cone`, `grid`, `validate` subcommands
- `python -m cosmos.cli anomaly gaia cone --ra 180 --dec -30 --radius 1` works
- `python -m cosmos.cli anomaly gaia grid --ra-min 180 --ra-max 190 --dec-min -40 --dec-max -30` works
- `python -m cosmos.cli anomaly gaia validate --source-id 123456789` works
- Output shows outliers and validations in rich tables
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.anomaly gaia cone --ra 180 --dec -30 --radius 1` detects outliers in cone
- `python -m cosmos.anomaly validate --all` runs all validations
- Gaia outliers detected: 5D astrometric, photometric, RUWE, IPD GOF, binaries, duplicates
- Validation against Gaia NSS, SB9, Hipparcos works
- Cross-match with known binary catalogs works
- CLI commands work with dry-run option
- All results saved to database with provenance

## Must Haves (Goal-Backward Verification)
- [ ] GaiaQueryEngine: TAP/ADQL queries, VOTable parsing, pagination
- [ ] GaiaOutlierAnalyzer: 5D IsolationForest, photometric IF, RUWE>1.4, IPD GOF>5, binaries, duplicates
- [ ] GaiaValidator: NSS, SB9, Hipparcos cross-match
- [ ] GaiaAnomalyPipeline: cone analysis, grid scanning, validation, storage
- [ ] CLI: `anomaly gaia cone`, `anomaly gaia grid`, `anomaly gaia validate`
- [ ] Database: gaia_binaries, gaia_validations tables + Gaia columns in anomalies
- [ ] Cross-match with SB9, Hipparcos, Gaia NSS catalogs