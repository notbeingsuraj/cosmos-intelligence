"""Light curve anomaly detection pipeline."""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import time
import structlog

from cosmos.anomaly.preprocessing import LightCurvePreprocessor, LightCurveData
from cosmos.anomaly.detectors import LightCurveAnomalyDetector, AnomalyResult
from cosmos.anomaly.artifacts import ArtifactTemplateLibrary
from cosmos.anomaly.schemas import AnomalyCreate, AnomalyResponse
from cosmos.db.session import get_db
from cosmos.db.models import Anomaly, Observation
from cosmos.ingestion.registry import create_adapter
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class LightCurveAnomalyResult:
    target_id: str
    sector: int
    anomalies: List[Dict]
    features: Dict
    processing_time: float

class LightCurvePipeline:
    """End-to-end light curve anomaly detection pipeline."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.preprocessor = LightCurvePreprocessor()
        self.detector = LightCurveAnomalyDetector()
        self.artifact_library = ArtifactTemplateLibrary()
    
    async def initialize(self):
        """Initialize the pipeline."""
        pass
    
    async def process_target(self, target_id: str, mission: str = 'TESS', 
                            sector: Optional[int] = None,
                            save_to_db: bool = True) -> LightCurveAnomalyResult:
        """Process a single target end-to-end."""
        start_time = time.time()
        
        # 1. Load light curves from MAST
        logger.info("loading_light_curves", target_id=target_id, mission=mission)
        light_curves = self.preprocessor.load_from_mast(target_id, mission=mission, sector=sector)
        
        all_anomalies = []
        all_features = {}
        
        for lc_data in light_curves:
            # 1. Preprocess
            lc_data = self.preprocessor.detrend(lc_data)
            lc_data = self.preprocessor.sigma_clip(lc_data)
            
            # 2. Extract features
            features = self.preprocessor.extract_features(lc_data)
            
            # 3. Run detectors
            anomalies = self.detector.detect_all(lc_data)
            
            # 4. Match artifacts
            artifact_matches = self.artifact_library.match(lc_data.flux, lc_data.time)
            
            # Convert anomalies to dict format
            for anomaly in anomalies:
                anomaly_dict = {
                    'method': anomaly.method,
                    'indices': anomaly.indices.tolist(),
                    'scores': anomaly.scores.tolist(),
                    'metadata': anomaly.metadata,
                    'target_id': lc_data.target_id,
                    'sector': lc_data.sector,
                }
                all_anomalies.append(anomaly_dict)
            
            # Add artifact matches
            for match in artifact_matches:
                all_anomalies.append({
                    'method': 'artifact_template',
                    'template': match['template'],
                    'correlation': match['correlation'],
                    'time_index': match['time_index'],
                    'amplitude_estimate': match['amplitude_estimate'],
                })
            
            all_features[lc_data.sector] = features
        
        processing_time = time.time() - start_time
        
        result = LightCurveAnomalyResult(
            target_id=target_id,
            sector=sector or 0,
            anomalies=all_anomalies,
            features=all_features,
            processing_time=processing_time,
        )
        
        # Save to database
        if save_to_db:
            await self._save_anomalies(all_anomalies, target_id)
        
        return result
    
    async def _save_anomalies(self, anomalies: List[Dict], target_id: str):
        """Save anomalies to database."""
        try:
            async for db in get_db():
                for anomaly in anomalies:
                    anomaly_obj = Anomaly(
                        id=uuid.uuid4(),
                        detection_method=anomaly['method'],
                        dataset_id=target_id,
                        object_name=anomaly.get('object_name', 'unknown'),
                        coordinates=anomaly.get('coordinates'),
                        expected_value=anomaly.get('expected_value', {}),
                        observed_value=anomaly.get('observed_value', {}),
                        deviation_score=str(anomaly.get('scores', [0])[0]) if anomaly.get('scores') else '0',
                        significance=str(anomaly.get('metadata', {}).get('p_value', 0)),
                        anomaly_metadata=anomaly.get('metadata', {}),
                        status='new',
                        confidence='exploratory',
                        evidence=[],
                    )
                    db.add(anomaly_obj)
                await db.commit()
        except Exception:
            # If database save fails, log but don't block pipeline
            logger.error("save_anomalies_failed", target_id=target_id, exc_info=True)
    
    async def run_ingestion(self, source_ids: Optional[List[str]] = None, dry_run: bool = False, limit: Optional[int] = None) -> dict:
        """Run the ingestion phase for specified sources or all enabled sources."""
        if source_ids is None:
            source_ids = await self._get_enabled_sources()
        
        results = {}
        for source_id in source_ids:
            logger.info("ingestion_started", source=source_id)
            try:
                result = await self._ingest_source(source_id, dry_run=dry_run, limit=limit)
                results[source_id] = result
                logger.info("ingestion_completed", source=source_id, **result)
            except Exception as e:
                logger.error("ingestion_failed", source=source_id, error=str(e))
                results[source_id] = {"status": "failed", "error": str(e)}
        
        return results
    
    async def _ingest_source(self, source_id: str, dry_run: bool, limit: Optional[int]) -> dict:
        """Ingest data from a single source."""
        # Get source config
        async for db in get_db():
            try:
                from sqlalchemy import select
                from cosmos.db.models import Source
                result = await db.execute(select(Source).where(Source.id == source_id))
                source = result.scalar_one_or_none()
                if not source:
                    raise AdapterNotFoundError(f"Source not found: {source_id}")
                config = source.config or {}
            except Exception:
                raise AdapterNotFoundError(f"Source not found: {source_id}")
            break
        
        # Create adapter
        adapter = await create_adapter(source_id, config)
        
        # Get checkpoint
        checkpoint_manager = IngestionCheckpointManager(source_id)
        checkpoint = await checkpoint_manager.get_checkpoint(source_id)
        since = checkpoint.last_timestamp if checkpoint else None
        
        stats = {
            "source": source_id,
            "fetched": 0,
            "parsed": 0,
            "validated": 0,
            "stored": 0,
            "duplicates": 0,
            "errors": 0,
            "started_at": datetime.utcnow().isoformat(),
        }
        
        try:
            async for metadata in adapter.fetch_metadata(since=since, limit=limit):
                # Fetch full record
                raw_record = await adapter.fetch_data(metadata.record_id)
                
                # Parse
                parsed = adapter.parse(raw_record)
                
                # Validate
                is_valid, errors = adapter.validate(parsed)
                if not is_valid:
                    stats["errors"] += 1
                    continue
                
                # Normalize
                normalized = adapter.normalize(parsed)
                
                # Deduplicate
                if await self._is_duplicate(normalized):
                    stats["duplicates"] += 1
                    continue
                
                # Store
                if not dry_run:
                    await self._store_record(source_id, normalized)
                
                stats["fetched"] += 1
                stats["parsed"] += 1
                stats["validated"] += 1
                stats["stored"] += 1
                
                # Checkpoint
                await checkpoint_manager.save_checkpoint(
                    source_id, metadata.record_id, metadata.timestamp, stats
                )
                
                stats["fetched"] += 1
            
            stats["completed_at"] = datetime.utcnow().isoformat()
            return stats
        
        except Exception as e:
            logger.error("source_ingestion_failed", source=source_id, error=str(e))
            stats["status"] = "failed"
            stats["error"] = str(e)
            return stats
        
        finally:
            await adapter.close()
    
    async def _is_duplicate(self, normalized: dict) -> bool:
        """Check for duplicates using content hash."""
        content_hash = xxhash.xxh3_64_hexdigest(json.dumps(normalized, sort_keys=True))
        try:
            async for db in get_db():
                from sqlalchemy import select
                from cosmos.db.models import Publication, Observation
                
                # Check publications
                if 'abstract' in normalized:
                    result = await db.execute(
                        select(Publication).where(Publication.raw_metadata.op('->>')('content_hash') == content_hash)
                    )
                    if result.scalar_one_or_none():
                        return True
                
                # Check observations
                if 'coordinates' in normalized:
                    result = await db.execute(
                        select(Observation).where(
                            Observation.raw_metadata.op('->>')('content_hash') == content_hash
                        )
                    )
                    if result.scalar_one_or_none():
                        return True
                
                return False
        
        except Exception:
            # If database query fails, assume not duplicate to avoid blocking
            return False
    
    async def _store_record(self, source_id: str, normalized: dict):
        """Store normalized record in database."""
        # Determine if publication or observation
        if 'abstract' in normalized:
            # Publication
            from cosmos.db.models import Publication
            pub = Publication(
                id=normalized['id'],
                source_id=source_id,
                title=normalized['title'],
                authors=normalized.get('authors', []),
                abstract=normalized.get('abstract'),
                categories=normalized.get('categories', []),
                published_date=normalized['published_date'],
                doi=normalized.get('doi'),
                url=normalized.get('url'),
                raw_metadata=normalized.get('raw_metadata', {}),
                structured_extraction=normalized.get('structured_extraction'),
            )
            try:
                async for db in get_db():
                    db.add(pub)
                    await db.commit()
            except Exception:
                logger.error("store_publication_failed", source_id=source_id, exc_info=True)
        else:
            # Observation
            from cosmos.db.models import Observation
            obs = Observation(
                id=normalized['id'],
                source_id=source_id,
                object_name=normalized.get('object_name'),
                coordinates=normalized.get('coordinates'),
                observation_date=normalized['observation_date'],
                instrument=normalized.get('instrument'),
                wavelength=normalized.get('wavelength'),
                data_url=normalized.get('data_url'),
                raw_data_path=normalized.get('raw_data_path'),
                metadata=normalized.get('metadata', {}),
                processed=True,
            )
            try:
                async for db in get_db():
                    db.add(obs)
                    await db.commit()
            except Exception:
                logger.error("store_observation_failed", source_id=source_id, exc_info=True)