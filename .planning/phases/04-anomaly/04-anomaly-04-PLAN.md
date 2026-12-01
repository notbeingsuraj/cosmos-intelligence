---
wave: 2
depends_on: ["04-anomaly-01", "04-anomaly-02", "04-anomaly-03"]
files_modified:
  - "cosmos/anomaly/correlation.py"
  - "cosmos/anomaly/correlation_engine.py"
  - "cosmos/anomaly/cross_match.py"
  - "cosmos/anomaly/pipeline.py"
  - "cosmos/db/models.py" (add correlation fields if needed)
  - "alembic/versions/011_correlation_schema.py"
  - "cosmos/cli.py" (add correlation commands)
autonomous: true
requirements: [ANOM-04, ANOM-23]
---

# Plan: 04-anomaly-04 — CorrelationEngine (Cross-Dataset Correlation)

## Objective
Build cross-dataset correlation engine that aligns observations across TESS/Kepler, solar wind, Gaia, and other sources. Implements temporal alignment (resample/common grid), spatial alignment (Astropy coordinate matching with adaptive radius), unit harmonization, uncertainty propagation, and statistical significance testing (permutation test).

## Tasks

### Task 1: Create Correlation Database Schema
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-18 to D-23)
  - alembic/versions/008_anomaly_schema.py (existing correlations table)
</read_first>
<action>
Create migration `alembic/versions/011_correlation_schema.py`:

```python
"""Add cross-dataset correlation tables and fields."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '011_correlation_schema'
down_revision = '010_gaia_anomaly'
branch_labels = None
depends_on = None

def upgrade():
    # Enhance correlations table with cross-dataset fields
    op.add_column('correlations', sa.Column('dataset_1', sa.String(50), nullable=False), schema='anomaly')
    op.add_column('correlations', sa.Column('dataset_2', sa.String(50), nullable=False), schema='anomaly')
    op.add_column('correlations', sa.Column('alignment_method', sa.String(50), nullable=True), schema='anomaly')  # 'temporal_resample', 'spatial_match', 'both'
    op.add_column('correlations', sa.Column('temporal_overlap_hours', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('correlations', sa.Column('spatial_separation_arcsec', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('correlations', sa.Column('lag_minutes', sa.Integer(), nullable=True), schema='anomaly')
    op.add_column('correlations', sa.Column('permutation_p_value', sa.Float(), nullable=True), schema='anomaly')
    op.add_column('correlations', sa.Column('bonferroni_corrected', sa.Boolean(), nullable=True), schema='anomaly')
    op.add_column('correlations', sa.Column('n_overlapping_points', sa.Integer(), nullable=True), schema='anomaly')
    
    # Cross-dataset anomaly links
    op.create_table(
        'anomaly_cross_links',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('anomaly_id_1', postgresql.UUID(as_uuid=True), sa.ForeignKey('anomaly.anomalies.id'), nullable=False),
        sa.Column('anomaly_id_2', postgresql.UUID(as_uuid=True), sa.ForeignKey('anomaly.anomalies.id'), nullable=False),
        sa.Column('link_type', sa.String(50), nullable=False),  # 'temporal', 'spatial', 'physical', 'causal'
        sa.Column('correlation_strength', sa.Float(), nullable=True),
        sa.Column('lag_minutes', sa.Integer(), nullable=True),
        sa.Column('spatial_separation_arcsec', sa.Float(), nullable=True),
        sa.Column('evidence', postgresql.JSONB(), nullable=False, default={}),
        sa.Column('confidence', sa.Float(), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, default='candidate'),  # candidate, confirmed, refuted
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_anomaly_links_anomaly_1', 'anomaly_cross_links', ['anomaly_id_1'], schema='anomaly')
    op.create_index('ix_anomaly_links_anomaly_2', 'anomaly_cross_links', ['anomaly_id_2'], schema='anomaly')
    op.create_index('ix_anomaly_links_type', 'anomaly_cross_links', ['link_type'], schema='anomaly')

    # Correlation baseline table (for detecting coupling changes)
    op.create_table(
        'correlation_baselines',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('dataset_1', sa.String(50), nullable=False),
        sa.Column('parameter_1', sa.String(100), nullable=False),
        sa.Column('dataset_2', sa.String(50), nullable=False),
        sa.Column('parameter_2', sa.String(100), nullable=False),
        sa.Column('baseline_correlation', sa.Float(), nullable=False),
        sa.Column('baseline_lag_minutes', sa.Integer(), nullable=True),
        sa.Column('baseline_p_value', sa.Float(), nullable=True),
        sa.Column('n_samples', sa.Integer(), nullable=False),
        sa.Column('time_range_start', sa.DateTime(), nullable=False),
        sa.Column('time_range_end', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_baseline_datasets', 'correlation_baselines', ['dataset_1', 'dataset_2'], schema='anomaly')

def downgrade():
    op.drop_table('correlation_baselines', schema='anomaly')
    op.drop_table('anomaly_cross_links', schema='anomaly')
    for col in ['dataset_1', 'dataset_2', 'alignment_method', 'temporal_overlap_hours',
                'spatial_separation_arcsec', 'lag_minutes', 'permutation_p_value',
                'bonferroni_corrected', 'n_overlapping_points']:
        op.drop_column('correlations', col, schema='anomaly')
</action>
<acceptance_criteria>
- Migration 011 creates anomaly_cross_links and correlation_baselines tables
- Enhances correlations table with cross-dataset fields
- Proper indexes for query performance
- `alembic upgrade head` runs successfully
</acceptance_criteria>

### Task 2: Create Core Correlation Engine
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-18 to D-23)
  - cosmos/anomaly/solar_correlation.py (SolarWindCorrelationEngine - adapt for general use)
</read_first>
<action>
Create `cosmos/anomaly/correlation_engine.py`:

```python
"""General-purpose cross-dataset correlation engine."""

from typing: List, Dict, Any, Optional, Tuple, Callable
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
        s1_norm = (series_1[valid] - series_1[valid].mean()) / series_1[valid].std()
        s2_norm = (series_2[valid] - series_2[valid].mean()) / series_2[valid].std()
        
        # Cross-correlation
        corr = correlate(s1_norm, series_2[valid].values, mode='full')
        lags = correlation_lags(len(series_1[valid]), len(series_2[valid]), mode='full')
        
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
        
        s2_shuffled = series_2[valid].values.copy()
        for _ in range(self.corr_config.permutation_tests):
            np.random.shuffle(s2_shuffled)
            perm_corr = correlate(
                (series_1[valid] - series_1[valid].mean()) / series_1[valid].std(),
                s2_shuffled,
                mode='full'
            )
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
                        return {
                            'type': 'coupling_change',
                            'param_1': curr.param_1,
                            'param_2': curr.param_2,
                            'current_correlation': curr.correlation,
                            'baseline_correlation': base.correlation,
                            'change': curr.correlation - base.correlation,
                            'current_lag': curr.lag_minutes,
                            'baseline_lag': base.lag_minutes,
                            'significance_change': curr.significant != base.significant,
                        }
        
        return []
    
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
        
        epsilon = v * (B**2) * np.sin(theta/2)**4 * (7 * 6.371e6)**2
        return pd.Series(epsilon, index=solar_wind_data.index, name='epsilon_parameter')
</action>
<acceptance_criteria>
- `cosmos/anomaly/correlation_engine.py` has CorrelationEngine class
- Aligns time series with configurable resampling and gap filling
- Cross-correlation with lag search and permutation test significance
- Computes coupling functions: Newell coupling, epsilon parameter
- Detects coupling changes vs baseline
- Handles multiple parameter pairs with batch processing
</acceptance_criteria>

### Task 3: Create Cross-Dataset Matching Module
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-18 to D-23)
  - cosmos/anomaly/gaia_outlier.py (EntityResolver for coordinate matching)
</read_first>
<action>
Create `cosmos/anomaly/cross_match.py`:

```python
"""Cross-dataset anomaly matching and linking."""

from typing: List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from astropy.coordinates import SkyCoord
import astropy.units as u
from scipy.spatial import cKDTree
import structlog

from cosmos.logging import get_logger
from cosmos.db.session import get_db
from cosmos.db.models import Anomaly

logger = get_logger(__name__)

@dataclass
class CrossMatchConfig:
    spatial_threshold_arcsec: float = 10.0  # arcseconds
    temporal_threshold_minutes: int = 60
    coordinate_system: str = 'icrs'  # icrs, galactic

@dataclass
class CrossMatch:
    anomaly_id_1: str
    anomaly_id_2: str
    match_type: str  # 'spatial', 'temporal', 'spatiotemporal', 'physical'
    spatial_separation_arcsec: Optional[float] = None
    temporal_separation_minutes: Optional[float] = None
    correlation: Optional[float] = None
    lag_minutes: Optional[int] = None
    confidence: float = 0.0
    evidence: Dict = None

class CrossDatasetMatcher:
    """Match anomalies across different datasets."""
    
    def __init__(self, config: Optional[CrossMatchConfig] = None):
        self.config = config or CrossMatchConfig()
    
    def match_by_coordinates(self, 
                            anomalies_1: List[Dict], 
                            anomalies_2: List[Dict],
                            coord_keys: Tuple[str, str] = ('ra', 'dec'),
                            max_separation_arcsec: float = None) -> List[Dict]:
        """Match anomalies by sky coordinates using KD-tree."""
        max_sep = max_separation_arcsec or self.config.spatial_threshold_arcsec
        
        # Build coordinate arrays
        coords_1 = []
        ids_1 = []
        for a in anomalies_1:
            coords = a.get('coordinates', {})
            ra = coords.get('ra')
            dec = coords.get('dec')
            if ra is not None and dec is not None:
                ids_1.append(a['anomaly_id'])
                coords_1.append([coords['ra'], coords['dec']])
        
        coords_2 = []
        ids_2 = []
        for a in anomalies_2:
            coords = a.get('coordinates', {})
            ra = coords.get('ra')
            dec = coords.get('dec')
            if ra is not None and dec is not None:
                ids_2.append(a['anomaly_id'])
                coords_2.append([coords['ra'], coords['dec']])
        
        if not coords_1 or not coords_2:
            return []
        
        # Build KD-tree for efficient nearest neighbor search
        tree = cKDTree(np.array(coords_2))
        coords_1_arr = np.array(coords_1)
        
        # Query within radius (convert arcsec to degrees)
        radius_deg = max_separation_arcsec / 3600.0
        distances, indices = tree.query(np.array(coords_1), k=1, distance_upper_bound=radius_deg)
        
        matches = []
        for i, (dist, idx) in enumerate(zip(distances, indices)):
            if idx < len(coords_2) and dist < radius_deg:
                dist_arcsec = dist * 3600
                matches.append({
                    'anomaly_id_1': anomalies_1[i]['anomaly_id'],
                    'anomaly_id_2': anomalies_2[idx]['anomaly_id'],
                    'match_type': 'spatial',
                    'spatial_separation_arcsec': float(dist * 3600),
                    'confidence': max(0, 1 - dist / (max_separation_arcsec / 3600)),
                    'match_type': 'spatial',
                })
        
        return matches
    
    def match_by_time(self,
                     anomalies_1: List[Dict],
                     anomalies_2: List[Dict],
                     time_key: str = 'observation_date',
                     max_dt_minutes: int = 60) -> List[Dict]:
        """Match anomalies by temporal proximity."""
        matches = []
        
        for a1 in anomalies_1:
            t1 = a1.get('observation_date')
            if not t1:
                continue
                
            for a2 in anomalies_2:
                t2 = a2.get('observation_date')
                if not t2:
                    continue
                
                dt_minutes = abs((t1 - t2).total_seconds()) / 60
                if dt_minutes <= max_dt_minutes:
                    confidence = max(0, 1 - dt_minutes / max_dt_minutes)
                    return {
                        'anomaly_id_1': a1['anomaly_id'],
                        'anomaly_id_2': anomalies_2[idx]['anomaly_id'],
                        'match_type': 'temporal',
                        'temporal_separation_minutes': dt_minutes,
                        'confidence': confidence,
                        'match_type': 'temporal',
                    }
        
        return []
    
    def match_spatiotemporal(self,
                            anomalies_1: List[Dict],
                            anomalies_2: List[Dict],
                            max_separation_arcsec: float = 10.0,
                            max_dt_minutes: int = 60) -> List[Dict]:
        """Match by both space and time."""
        spatial_matches = self.match_by_coordinates(anomalies_1, anomalies_2, 
                                                   max_separation_arcsec=max_separation_arcsec)
        temporal_matches = self.match_by_time(anomalies_1, anomalies_2, max_dt_minutes=max_dt_minutes)
        
        # Intersection: must match both spatially and temporally
        spatial_pairs = {(m['anomaly_id_1'], m['anomaly_id_2']) for m in spatial_matches}
        temporal_pairs = {(m['anomaly_id_1'], m['anomaly_id_2']) for m in temporal_matches}
        
        matched_pairs = spatial_pairs.intersection(temporal_pairs)
        
        # Combine info
        combined = []
        for aid1, aid2 in matched_pairs:
            spatial = next(m for m in spatial_matches if (m['anomaly_id_1'], m['anomaly_id_2']) == (aid1, aid2))
            temporal = next(m for m in temporal_matches if (m['anomaly_id_1'], m['anomaly_id_2']) == (aid1, aid2))
            
            combined = {
                'anomaly_id_1': aid1,
                'anomaly_id_2': aid2,
                'match_type': 'spatiotemporal',
                'spatial_separation_arcsec': spatial['spatial_separation_arcsec'],
                'temporal_separation_minutes': temporal['temporal_separation_minutes'],
                'confidence': (spatial['confidence'] + temporal['confidence']) / 2,
                'evidence': {
                    'spatial': spatial,
                    'temporal': temporal,
                }
            }
            combined.append(combined)
        
        return combined
    
    def match_by_physical_correlation(self,
                                     anomalies_1: List[Dict],
                                     anomalies_2: List[Dict],
                                     param_1: str,
                                     param_2: str,
                                     max_lag_minutes: int = 360) -> List[Dict]:
        """Match anomalies by correlated physical parameters."""
        # This would extract time series from anomalies and compute cross-correlation
        # For now, placeholder
        return []
    
    def link_anomalies(self, anomaly_id_1: str, anomaly_id_2: str,
                      link_type: str, correlation: float = None,
                      lag_minutes: int = None,
                      spatial_sep_arcsec: float = None,
                      confidence: float = 0.5,
                      evidence: Dict = None) -> bool:
        """Create explicit link between two anomalies."""
        async for db in get_db():
            from sqlalchemy.dialects.postgresql import insert
            from cosmos.db.models import Anomaly
            from cosmos.db.session import get_db
            
            stmt = insert(AnomalyCrossLink).values(
                anomaly_id_1=anomaly_id_1,
                anomaly_id_2=anomaly_id_2,
                link_type=link_type,
                correlation_strength=correlation,
                lag_minutes=lag_minutes,
                spatial_separation_arcsec=spatial_sep_arcsec,
                confidence=confidence,
                evidence=evidence or {},
                status='candidate',
            ).on_conflict_do_nothing(
                index_elements=['anomaly_id_1', 'anomaly_id_2']
            )
            await db.execute(stmt)
            await db.commit()
        
        return True
    
    async def find_related_anomalies(self, anomaly_id: str, 
                                    max_links: int = 10) -> List[Dict]:
        """Find all anomalies linked to a given anomaly."""
        async for db in get_db():
            from sqlalchemy import select, or_
            from cosmos.db.models import AnomalyCrossLink, Anomaly
            
            # Find links where this anomaly is either source or target
            result = await db.execute(
                select(AnomalyCrossLink).where(
                    or_(
                        AnomalyCrossLink.anomaly_id_1 == anomaly_id,
                        AnomalyCrossLink.anomaly_id_2 == anomaly_id
                    )
                ).limit(max_links)
            )
            links = result.scalars().all()
            
            related = []
            for link in links:
                other_id = link.anomaly_id_2 if link.anomaly_id_1 == anomaly_id else link.anomaly_id_1
                
                result = await db.execute(
                    select(Anomaly).where(Anomaly.id == other_id)
                )
                other = result.scalar_one_or_none()
                
                if other:
                    related.append({
                        'anomaly_id': str(other.id),
                        'link_type': link.link_type,
                        'correlation': link.correlation_strength,
                        'lag_minutes': link.lag_minutes,
                        'spatial_separation_arcsec': link.spatial_separation_arcsec,
                        'confidence': link.confidence,
                        'status': link.status,
                    })
        
        return related
</action>
<acceptance_criteria>
- `cosmos/anomaly/cross_match.py` has CrossDatasetMatcher class
- Spatial matching via KD-tree (configurable arcsec threshold)
- Temporal matching (configurable minute threshold)
- Spatiotemporal intersection matching
- Explicit link creation with provenance
- Query related anomalies via cross-links
</acceptance_criteria>

### Task 4: Create Correlation Pipeline and CLI
<read_first>
  - cosmos/anomaly/pipeline.py (pattern from literature pipeline)
  - cosmos/anomaly/correlation_engine.py
  - cosmos/anomaly/cross_match.py
</read_first>
<action>
Create `cosmos/anomaly/correlation_pipeline.py`:

```python
"""Cross-dataset correlation pipeline."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
import time
import structlog

from cosmos.anomaly.correlation_engine import CorrelationEngine
from cosmos.anomaly.cross_match import CrossDatasetMatcher
from cosmos.anomaly.solar_wind import SolarWindPipeline
from cosmos.anomaly.gaia import GaiaAnomalyPipeline
from cosmos.anomaly.light_curve import LightCurvePipeline
from cosmos.anomaly.schemas import CorrelationCreate, CorrelationResponse
from cosmos.db.session import get_db
from cosmos.db.models import Anomaly, AnomalyCrossLink, CorrelationBaseline
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class CorrelationPipelineResult:
    cross_links_created: int
    baselines_updated: int
    coupling_changes: int
    processing_time: float

class CorrelationPipeline:
    """Cross-dataset correlation and linking pipeline."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.correlation_engine = CorrelationEngine()
        self.matcher = CrossDatasetMatcher()
        self.solar_pipeline = SolarWindPipeline()
        self.gaia_pipeline = GaiaAnomalyPipeline()
        self.lightcurve_pipeline = LightCurvePipeline()
    
    async def initialize(self):
        pass
    
    async def build_correlations(self, 
                                hours_back: int = 24,
                                datasets: List[str] = None,
                                save_to_db: bool = True) -> Dict:
        """Build cross-dataset correlations for recent anomalies."""
        start_time = time.time()
        
        datasets = datasets or ['solar_wind', 'gaia', 'lightcurve', 'literature']
        
        # 1. Collect anomalies from all datasets
        anomalies_by_dataset = {}
        for dataset in datasets:
            anomalies = await self._fetch_recent_anomalies(dataset, hours_back)
            anomalies_by_dataset[dataset] = anomalies
        
        # 2. Cross-match anomalies
        cross_links = []
        datasets_list = list(anomalies_by_dataset.keys())
        
        for i, ds1 in enumerate(datasets_list):
            for ds2 in datasets_list[i+1:]:
                matches = self.matcher.match_spatiotemporal(
                    anomalies_by_dataset[ds1],
                    anomalies_by_dataset[ds2],
                    max_separation_arcsec=10.0,
                    max_dt_minutes=60
                )
                cross_links.extend(matches)
        
        # 3. Compute correlations for linked pairs
        correlations = []
        for match in cross_links:
            corr = await self._compute_pair_correlation(
                match['anomaly_id_1'],
                match['anomaly_id_2']
            )
            if corr and corr.significant:
                correlations.append(corr)
        
        # 3. Save cross-links and correlations
        saved_links = 0
        if save_to_db:
            saved_links = await self._save_cross_links(cross_links)
        
        # 4. Update correlation baselines
        baselines_updated = await self._update_baselines(correlations)
        
        # 5. Check for coupling changes vs baseline
        coupling_changes = await self._check_coupling_changes()
        
        processing_time = time.time() - start_time
        
        return {
            'cross_links_created': saved_links,
            'correlations_computed': len(correlations),
            'baselines_updated': baselines_updated,
            'coupling_changes': len(coupling_changes),
            'processing_time': time.time() - start_time,
        }
    
    async def _fetch_recent_anomalies(self, dataset: str, hours: int) -> List[Dict]:
        """Fetch recent anomalies from a dataset."""
        async for db in get_db():
            from sqlalchemy import select, and_
            from cosmos.db.models import Anomaly
            from datetime import datetime, timedelta
            
            cutoff = datetime.utcnow() - timedelta(hours=hours)
            result = await db.execute(
                select(Anomaly).where(
                    and_(
                        Anomaly.created_at >= cutoff,
                        # Would need dataset discrimination
                    )
                ).limit(1000)
            )
            return result.scalars().all()
    
    async def _compute_pair_correlation(self, anomaly_id_1: str, anomaly_id_2: str) -> Optional[CorrelationResult]:
        """Compute correlation between two anomalies' time series."""
        # This would fetch time series data for each anomaly and compute correlation
        # Placeholder for now
        return None
    
    async def _save_cross_links(self, cross_links: List[Dict]) -> int:
        saved = 0
        async for db in get_db():
            from sqlalchemy.dialects.postgresql import insert
            from cosmos.db.models import AnomalyCrossLink
            
            for link in cross_links:
                stmt = insert(AnomalyCrossLink).values(
                    anomaly_id_1=link['anomaly_id_1'],
                    anomaly_id_2=link['anomaly_id_2'],
                    link_type=link['match_type'],
                    correlation_strength=link.get('correlation'),
                    lag_minutes=link.get('lag_minutes'),
                    spatial_separation_arcsec=link.get('spatial_separation_arcsec'),
                    confidence=link['confidence'],
                    evidence=link.get('evidence', {}),
                    status='candidate',
                ).on_conflict_do_nothing(
                    index_elements=['anomaly_id_1', 'anomaly_id_2']
                )
                result = await db.execute(stmt)
                if result.rowcount > 0:
                    saved += 1
            await db.commit()
        return saved
    
    async def _update_baselines(self, correlations: List[CorrelationResult]) -> int:
        updated = 0
        async for db in get_db():
            from sqlalchemy.dialects.postgresql import insert
            from cosmos.db.models import CorrelationBaseline
            
            for corr in correlations:
                stmt = insert(CorrelationBaseline).values(
                    dataset_1=corr.dataset_1,
                    parameter_1=corr.param_1,
                    dataset_2=corr.dataset_2,
                    parameter_2=corr.param_2,
                    baseline_correlation=corr.correlation,
                    baseline_lag_minutes=corr.lag_minutes,
                    baseline_p_value=corr.p_value,
                    n_samples=corr.n_overlapping,
                    time_range_start=datetime.utcnow() - timedelta(days=1),
                    time_range_end=datetime.utcnow(),
                ).on_conflict_do_update(
                    index_elements=['dataset_1', 'parameter_1', 'dataset_2', 'parameter_2'],
                    set_={
                        'baseline_correlation': corr.correlation,
                        'baseline_lag_minutes': corr.lag_minutes,
                        'baseline_p_value': corr.p_value,
                        'n_samples': corr.n_overlapping,
                        'time_range_end': datetime.utcnow(),
                        'updated_at': datetime.utcnow(),
                    }
                )
                await db.execute(stmt)
                updated += 1
            await db.commit()
        return updated
    
    async def _check_coupling_changes(self) -> List[Dict]:
        """Check for significant changes in coupling vs baseline."""
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import CorrelationBaseline
            
            result = await db.execute(select(CorrelationBaseline))
            baselines = result.scalars().all()
            
            # Would compare current correlations with baselines
            # Placeholder
            return []
    
    async def get_correlation_network(self, anomaly_id: str, hops: int = 2) -> Dict:
        """Get correlation network around an anomaly."""
        async for db in get_db():
            from sqlalchemy import select, or_
            from cosmos.db.models import AnomalyCrossLink, Anomaly
            
            # BFS to find connected anomalies
            visited = set()
            queue = [(anomaly_id, 0)]
            edges = []
            nodes = {}
            
            while queue and len(visited) < 100:
                current_id, depth = queue.pop(0)
                if current_id in visited or depth > 2:
                    continue
                visited.add(current_id)
                
                result = await db.execute(
                    select(AnomalyCrossLink).where(
                        or_(
                            AnomalyCrossLink.anomaly_id_1 == current_id,
                            AnomalyCrossLink.anomaly_id_2 == current_id
                        )
                    )
                )
                
                for link in result.scalars():
                    other_id = link.anomaly_id_2 if link.anomaly_id_1 == current_id else link.anomaly_id_1
                    edges.append({
                        'source': current_id,
                        'target': str(other_id),
                        'link_type': link.link_type,
                        'correlation': link.correlation_strength,
                        'lag_minutes': link.lag_minutes,
                    })
                    
                    if other_id not in visited:
                        queue.append((str(other_id), depth + 1))
                
                # Fetch node details
                for node_id in visited:
                    result = await db.execute(select(Anomaly).where(Anomaly.id == node_id))
                    anomaly = result.scalar_one_or_none()
                    if anomaly:
                        nodes[node_id] = {
                            'id': node_id,
                            'method': anomaly.detection_method,
                            'dataset': anomaly.dataset_id,
                            'object': anomaly.object_name,
                        }
            
            return {'nodes': nodes, 'edges': edges}

async def run_correlation_pipeline(hours_back: int = 24) -> Dict:
    """CLI entry point for correlation pipeline."""
    pipeline = CorrelationPipeline()
    return await pipeline.build_correlations(hours_back=hours_back)
</action>
<acceptance_criteria>
- `cosmos/anomaly/correlation_pipeline.py` has CorrelationPipeline class
- Fetches recent anomalies from all datasets
- Cross-matches anomalies spatially and temporally
- Computes correlations for linked pairs
- Updates correlation baselines
- Checks for coupling changes vs baseline
- `python -m cosmos.anomaly correlate --hours 24` works
</acceptance_criteria>

### Task 5: Create Correlation CLI Commands
<read_first>
  - cosmos/cli.py (anomaly command group)
</read_first>
<action>
Add to `cosmos/cli.py` - anomaly command group:

```python
@anomaly.group()
def correlate():
    """Cross-dataset correlation commands."""
    pass

@correlate.command()
@click.option("--hours", default=24, help="Hours of data to correlate")
@click.option("--dataset", multiple=True, help="Specific datasets (default: all)")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def run(hours: int, dataset: list, dry_run: bool):
    """Run cross-dataset correlation pipeline."""
    async def _correlate():
        from cosmos.anomaly.correlation_pipeline import CorrelationPipeline
        pipeline = CorrelationPipeline()
        result = await pipeline.build_correlations(hours_back=hours, datasets=datasets or None, dry_run=dry_run)
        
        console.print(f"[green]Correlation pipeline complete[/green]")
        console.print(f"Cross-links created: {result['cross_links_created']}")
        console.print(f"Correlations computed: {result['correlations_computed']}")
        console.print(f"Baselines updated: {result['baselines_updated']}")
        console.print(f"Coupling changes: {result['coupling_changes']}")
        console.print(f"Time: {result['processing_time']:.1f}s")
    
    asyncio.run(_correlate())

@correlate.command()
@click.option("--anomaly-id", required=True, help="Anomaly ID")
@click.option("--hops", default=2, help="Network hops")
def network(anomaly_id: str, hops: int):
    """Show correlation network around an anomaly."""
    async def _network():
        from cosmos.anomaly.correlation_pipeline import CorrelationPipeline
        pipeline = CorrelationPipeline()
        network = await pipeline.get_correlation_network(anomaly_id, hops=hops)
        
        console.print(f"[cyan]Correlation network for {anomaly_id}[/cyan]")
        console.print(f"Nodes: {len(network['nodes'])}")
        console.print(f"Edges: {len(network['edges'])}")
        
        table = Table(title="Connected Anomalies")
        table.add_column("Anomaly ID", style="cyan")
        table.add_column("Method", style="white")
        table.add_column("Dataset", style="white")
        table.add_column("Object", style="white")
        
        for node_id, info in network['nodes'].items():
            table.add_row(node_id[:8], info['method'], info['dataset'], info['object'] or 'N/A')
        
        console.print(table)
        
        if network['edges']:
            table = Table(title="Links")
            table.add_column("Source", style="cyan")
            table.add_column("Target", style="white")
            table.add_column("Type", style="white")
            table.add_column("Correlation", style="green")
            table.add_column("Lag (min)", style="yellow")
            
            for edge in network['edges']:
                table.add_row(
                    edge['source'][:8],
                    edge['target'][:8],
                    edge['link_type'],
                    f"{edge['correlation']:.3f}" if edge['correlation'] else 'N/A',
                    str(edge['lag_minutes']) if edge['lag_minutes'] else 'N/A',
                )
            console.print(table)
    
    asyncio.run(_network())

@correlate.command()
@click.option("--dataset-1", required=True, help="First dataset")
@click.option("--param-1", required=True, help="Parameter in dataset 1")
@click.option("--dataset-2", required=True, help="Second dataset")
@click.option("--param-2", required=True, help="Parameter in dataset 2")
@click.option("--hours", default=168, help="Hours of data (default 1 week)")
def pair(dataset_1: str, param_1: str, dataset_2: str, param_2: str, hours: int):
    """Compute correlation between two dataset parameters."""
    async def _pair():
        from cosmos.anomaly.correlation_engine import CorrelationEngine
        from cosmos.anomaly.solar_wind import SolarWindPipeline
        from cosmos.anomaly.gaia import GaiaAnomalyPipeline
        from cosmos.anomaly.light_curve import LightCurvePipeline
        
        # Would fetch data and compute correlation
        console.print(f"[yellow]Pair correlation not fully implemented yet[/yellow]")
        console.print(f"  {dataset_1}.{param_1} vs {dataset_2}.{param_2}")
        console.print(f"  Hours: {hours}")
    
    asyncio.run(_pair())

@correlate.command()
@click.option("--dataset-1", required=True)
@click.option("--param-1", required=True)
@click.option("--dataset-2", required=True)
@click.option("--param-2", required=True)
@click.option("--hours", default=168, help="Hours of baseline data")
def baseline(dataset_1: str, param_1: str, dataset_2: str, param_2: str, hours: int):
    """Update correlation baseline for a parameter pair."""
    async def _baseline():
        console.print(f"[yellow]Baseline update not fully implemented[/yellow]")
    
    asyncio.run(_baseline())
```
</action>
<acceptance_criteria>
- `cosmos.cli` has `anomaly correlate` command group with `run`, `network`, `pair`, `baseline` subcommands
- `python -m cosmos.cli anomaly correlate run --hours 24` runs full pipeline
- `python -m cosmos.cli anomaly correlate network --anomaly-id <id>` shows network
- `python -m cosmos.cli anomaly correlate pair --dataset-1 solar_wind --param-1 speed --dataset-2 gaia --param-2 pmra` computes correlation
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.anomaly correlate run --hours 24` runs full cross-dataset correlation
- `python -m cosmos.anomaly correlate network --anomaly-id <id>` shows correlation network
- Cross-dataset matching works (spatial 10", temporal 60 min)
- Correlation baselines stored and updated
- Coupling change detection works
- All results saved to database with provenance

## Must Haves (Goal-Backward Verification)
- [ ] CorrelationEngine: time series alignment, cross-correlation with permutation test
- [ ] CrossDatasetMatcher: spatial (KD-tree), temporal, spatiotemporal matching
- [ ] CorrelationPipeline: fetches anomalies, cross-matches, computes correlations, updates baselines
- [ ] Coupling change detection vs baseline
- [ ] Correlation baselines stored and updated
- [ ] CLI: `anomaly correlate run/network/pair/baseline`
- [ ] Database: anomaly_cross_links, correlation_baselines tables