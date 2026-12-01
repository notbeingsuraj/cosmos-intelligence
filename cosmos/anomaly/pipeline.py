"""Main anomaly detection pipeline integrating all components."""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import time
import structlog

from cosmos.anomaly.light_curve import LightCurvePipeline
from cosmos.anomaly.solar_wind import SolarWindPipeline
from cosmos.anomaly.gaia import GaiaAnomalyPipeline
from cosmos.anomaly.correlation_pipeline import CorrelationPipeline
from cosmos.anomaly.filtering import MultiStageFilter, FilterConfig, ReviewQueue
from cosmos.anomaly.ranking import AnomalyRanker, RankingConfig
from cosmos.anomaly.validator import AnomalyValidator
from cosmos.anomaly.confidence_scorer import ConfidenceScorer
from cosmos.anomaly.reproducibility import ReproducibilityChecker
from cosmos.db.session import get_db
from cosmos.db.models import Anomaly, AgentJob
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class AnomalyPipelineResult:
    lightcurve_results: Optional[Dict] = None
    solar_results: Optional[Dict] = None
    gaia_results: Optional[Dict] = None
    correlation_results: Optional[Dict] = None
    filtered_anomalies: Optional[Dict] = None
    validation_report: Optional[Dict] = None
    ranked_anomalies: Optional[List] = None
    total_processing_time: float = 0.0

class AnomalyPipeline:
    """Master anomaly detection pipeline integrating all components."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        
        # Sub-pipelines
        self.lightcurve_pipeline = LightCurvePipeline()
        self.solar_pipeline = SolarWindPipeline()
        self.gaia_pipeline = GaiaAnomalyPipeline()
        self.correlation_pipeline = CorrelationPipeline()
        
        # Post-processing
        self.filter = MultiStageFilter(FilterConfig())
        self.review_queue = ReviewQueue(FilterConfig())
        self.ranker = AnomalyRanker(RankingConfig())
        self.validator = AnomalyValidator()
        self.reproducibility_checker = ReproducibilityChecker()
        self.confidence_scorer = ConfidenceScorer()
    
    async def initialize(self):
        """Initialize all sub-pipelines."""
        await self.lightcurve_pipeline.initialize()
        await self.solar_pipeline.initialize()
        await self.gaia_pipeline.initialize()
        await self.correlation_pipeline.initialize()
    
    async def run_full_pipeline(self,
                               hours_back: int = 24,
                               datasets: List[str] = None,
                               run_validation: bool = True,
                               run_filtering: bool = True,
                               run_ranking: bool = True,
                               run_validation_suite: bool = False,
                               dry_run: bool = False) -> AnomalyPipelineResult:
        """Run complete anomaly detection pipeline."""
        start_time = time.time()
        datasets = datasets or ['lightcurve', 'solar', 'gaia']
        
        results = AnomalyPipelineResult()
        
        # 1. Run sub-pipelines in parallel
        tasks = []
        if 'lightcurve' in datasets:
            tasks.append(self.lightcurve_pipeline.run(hours_back=hours_back))
        if 'solar' in datasets:
            tasks.append(self.solar_pipeline.run(hours_back=hours_back))
        if 'gaia' in datasets:
            tasks.append(self.gaia_pipeline.run(hours_back=hours_back))
        
        # Execute in parallel
        import asyncio
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Collect results
        for i, dataset in enumerate(datasets):
            if isinstance(results[i], Exception):
                logger.error(f"{datasets[i]} pipeline failed", error=str(results[i]))
                continue
            
            if dataset == 'lightcurve':
                results.lightcurve_results = results[i]
            elif dataset == 'solar':
                results.solar_results = results[i]
            elif dataset == 'gaia':
                results.gaia_results = results[i]
        
        # 2. Cross-dataset correlations
        correlation_results = await self.correlation_pipeline.build_correlations(hours_back=hours_back)
        results.correlation_results = correlation_results
        
        # 3. Collect all anomalies
        all_anomalies = self._collect_all_anomalies(results)
        
        # 4. Filter anomalies
        if run_filtering and all_anomalies:
            filtered = self.filter.filter_batch(all_anomalies)
            results.filtered_anomalies = filtered
            
            # Add to review queue
            for anomaly in filtered['review']:
                self.review_queue.add_to_review(anomaly, ...)
        
        # 3. Rank anomalies
        if run_ranking and all_anomalies:
            ranked = self.ranker.rank_anomalies(all_anomalies)
            results.ranked_anomalies = ranked[:100]  # Top 100
        
        # 4. Validation (optional, resource-intensive)
        if run_validation_suite:
            validator = AnomalyValidator()
            validation_report = await validator.run_full_validation(
                anomaly_ids=[a['anomaly_id'] for a in all_anomalies[:50]]
            )
            results.validation_report = validation_report
        
        # 5. Score confidence for all anomalies
        for anomaly in all_anomalies:
            confidence = self.confidence_scorer.score_anomaly(anomaly, {})
            anomaly['confidence'] = confidence.score
            anomaly['confidence_level'] = confidence.level.value
            anomaly['confidence_reasoning'] = confidence.reasoning
        
        # 4. Check reproducibility
        if all_anomalies:
            reproducibility_results = await self.reproducibility_checker.check_all(
                [a['anomaly_id'] for a in all_anomalies[:20]]
            )
            # Log any non-reproducible
            for r in reproducibility_results:
                if not r.reproducible:
                    logger.warning("non_reproducible", anomaly_id=r.anomaly_id, diff=r.diff_details)
        
        results.total_processing_time = time.time() - start_time
        return results
    
    def _collect_all_anomalies(self, results) -> List[Dict]:
        """Collect anomalies from all pipeline results."""
        all_anomalies = []
        
        for result in [results.lightcurve_results, results.solar_results, 
                      results.gaia_results, results.correlation_results]:
            if result and 'anomalies' in result:
                all_anomalies.extend(result['anomalies'])
        
        # Add correlation anomalies
        if results.correlation_results:
            for anomaly in results.correlation_results.get('anomalies', []):
                all_anomalies.append(anomaly)
        
        return all_anomalies


async def run_anomaly_pipeline(hours_back: int = 24, datasets: List[str] = None) -> Dict:
    """CLI entry point for full anomaly pipeline."""
    pipeline = AnomalyPipeline()
    await pipeline.initialize()
    result = await pipeline.run_full_pipeline(hours_back=hours_back, datasets=datasets)
    return {
        'total_anomalies': len(result.ranked_anomalies) if result.ranked_anomalies else 0,
        'top_anomalies': result.ranked_anomalies[:10] if result.ranked_anomalies else [],
        'processing_time': result.total_processing_time,
    }