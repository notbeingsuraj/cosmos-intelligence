"""Gaia anomaly detection pipeline."""

from typing import List, Dict, Any, Optional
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