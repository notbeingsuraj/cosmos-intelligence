"""Cross-dataset correlation pipeline."""

from typing import List, Dict, Any, Optional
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
        if dataset == 'solar_wind':
            from cosmos.anomaly.solar_wind import SolarWindPipeline
            pipeline = SolarWindPipeline()
            result = await pipeline.run_solar_wind_job(hours_back=hours_back)
            return result.anomalies
        elif dataset == 'gaia':
            from cosmos.anomaly.gaia import GaiaAnomalyPipeline
            pipeline = GaiaAnomalyPipeline()
            result = await pipeline.analyze_cone(0, 0, 180, limit=1000)
            return result.get('outliers', [])
        elif dataset == 'lightcurve':
            from cosmos.anomaly.light_curve import LightCurvePipeline
            pipeline = LightCurvePipeline()
            # Would need to implement bulk fetch
            return []
        elif dataset == 'literature':
            # Would query literature anomalies
            return []
        return []
    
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
                
                for link in result.scalars().all():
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