"""Cross-dataset anomaly matching and linking."""

from typing import List, Dict, Any, Optional, Tuple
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
                coords_1.append([ra, dec])
        
        coords_2 = []
        ids_2 = []
        for a in anomalies_2:
            coords = a.get('coordinates', {})
            ra = coords.get('ra')
            dec = coords.get('dec')
            if ra is not None and dec is not None:
                ids_2.append(a['anomaly_id'])
                coords_2.append([ra, dec])
        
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
                    'anomaly_id_1': ids_1[i],
                    'anomaly_id_2': ids_2[idx],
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
            t1 = a1.get(time_key)
            if not t1:
                continue
            
            for a2 in anomalies_2:
                t2 = a2.get(time_key)
                if not t2:
                    continue
                
                dt_minutes = abs((t1 - t2).total_seconds()) / 60
                if dt_minutes <= max_dt_minutes:
                    confidence = max(0, 1 - dt_minutes / max_dt_minutes)
                    matches.append({
                        'anomaly_id_1': a1['anomaly_id'],
                        'anomaly_id_2': a2['anomaly_id'],
                        'match_type': 'temporal',
                        'temporal_separation_minutes': dt_minutes,
                        'confidence': confidence,
                        'match_type': 'temporal',
                    })
        
        return matches
    
    def match_spatiotemporal(self,
                            anomalies_1: List[Dict],
                            anomalies_2: List[Dict],
                            max_separation_arcsec: float = 10.0,
                            max_dt_minutes: int = 60) -> List[Dict]:
        """Match by both space and time."""
        spatial_matches = self.match_by_coordinates(anomalies_1, anomalies_2)
        temporal_matches = self.match_by_time(anomalies_1, anomalies_2)
        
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
    
    async def link_anomalies(self, anomaly_id_1: str, anomaly_id_2: str,
                      link_type: str, correlation: float = None,
                      lag_minutes: int = None,
                      spatial_sep_arcsec: float = None,
                      confidence: float = 0.5,
                      evidence: Dict = None) -> bool:
        """Create explicit link between two anomalies."""
        async for db in get_db():
            from sqlalchemy.dialects.postgresql import insert
            from cosmos.db.models import AnomalyCrossLink
            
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
            
            result = await db.execute(
                select(AnomalyCrossLink).where(
                    or_(
                        AnomalyCrossLink.anomaly_id_1 == anomaly_id,
                        AnomalyCrossLink.anomaly_id_2 == anomaly_id
                    )
                ).limit(max_links)
            )
            
            related = []
            for link in result.scalars().all():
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