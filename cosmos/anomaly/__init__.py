"""Anomaly detection module for COSMOS INTELLIGENCE."""

from cosmos.anomaly.preprocessing import LightCurvePreprocessor, LightCurveData
from cosmos.anomaly.detectors import LightCurveAnomalyDetector, AnomalyResult
from cosmos.anomaly.artifacts import ArtifactTemplateLibrary, ArtifactTemplate
from cosmos.anomaly.validation import AnomalyValidator, ValidationResult
from cosmos.anomaly.schemas import AnomalyCreate, AnomalyResponse
from cosmos.anomaly.light_curve import LightCurvePipeline, LightCurveAnomalyResult
from cosmos.anomaly.solar_wind import SolarWindPipeline, SolarWindAnomalyResult
from cosmos.anomaly.gaia import GaiaAnomalyPipeline, GaiaAnomalyResult
from cosmos.anomaly.correlation_pipeline import CorrelationPipeline
from cosmos.anomaly.filtering import MultiStageFilter, FilterConfig, ReviewQueue, FilterResult
from cosmos.anomaly.ranking import AnomalyRanker, RankingConfig, RankedAnomaly
from cosmos.anomaly.validator import AnomalyValidator, ValidationResult
from cosmos.anomaly.confidence_scorer import ConfidenceScorer, ConfidenceLevel
from cosmos.anomaly.reproducibility import ReproducibilityChecker
from cosmos.anomaly.schemas import AnomalyCreate, AnomalyResponse
from cosmos.anomaly.pipeline import AnomalyPipeline, AnomalyPipelineResult

# Import adapters to register them
from cosmos.anomaly.adapters import (
    NasaAdsAdapter,
    ArxivAdapter,
    ExoplanetArchiveAdapter,
    MastAdapter,
    JplHorizonsAdapter,
    GaiaArchiveAdapter,
    NoaaSwpcAdapter,
)

__all__ = [
    # Preprocessing
    "LightCurvePreprocessor", "LightCurveData",
    # Detectors
    "LightCurveAnomalyDetector", "AnomalyResult",
    # Artifacts
    "ArtifactTemplateLibrary", "ArtifactTemplate",
    # Validation
    "AnomalyValidator", "ValidationResult",
    # Pipelines
    "LightCurvePipeline", "LightCurveAnomalyResult",
    "SolarWindPipeline", "SolarWindAnomalyResult",
    "GaiaAnomalyPipeline", "GaiaAnomalyResult",
    "CorrelationPipeline",
    # Filtering & Ranking
    "MultiStageFilter", "FilterConfig", "ReviewQueue", "FilterResult",
    "AnomalyRanker", "RankingConfig", "RankedAnomaly",
    # Validation
    "AnomalyValidator", "ValidationResult",
    "ConfidenceScorer", "ConfidenceLevel",
    "ReproducibilityChecker",
    # Schemas
    "AnomalyCreate", "AnomalyResponse",
    # Main Pipeline
    "AnomalyPipeline", "AnomalyPipelineResult",
    # Adapters
    "NasaAdsAdapter", "ArxivAdapter", "ExoplanetArchiveAdapter",
    "MastAdapter", "JplHorizonsAdapter", "GaiaArchiveAdapter", "NoaaSwpcAdapter",
]