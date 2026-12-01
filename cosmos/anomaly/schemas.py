"""Pydantic schemas for anomaly detection."""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from uuid import UUID


class AnomalyBase(BaseModel):
    detection_method: str
    dataset_id: str
    anomaly_type: str
    object_name: Optional[str] = None
    coordinates: Optional[Dict] = None
    expected_value: Dict = {}
    observed_value: Dict = {}
    deviation_score: str
    significance: str
    anomaly_metadata: Dict = {}
    status: str = "new"
    confidence: str = "exploratory"
    evidence: List[Dict] = []


class AnomalyCreate(AnomalyBase):
    pass


class AnomalyResponse(AnomalyBase):
    id: UUID
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AnomalyListResponse(BaseModel):
    anomalies: List[AnomalyResponse]
    total: int
    page: int
    page_size: int


class AnomalyUpdate(BaseModel):
    status: Optional[str] = None
    confidence: Optional[str] = None
    anomaly_metadata: Optional[Dict] = None
    notes: Optional[str] = None


class AnomalyFilter(BaseModel):
    detection_method: Optional[str] = None
    anomaly_type: Optional[str] = None
    status: Optional[str] = None
    confidence: Optional[str] = None
    object_name: Optional[str] = None
    dataset_id: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    min_significance: Optional[float] = None
    max_significance: Optional[float] = None
    page: int = 1
    page_size: int = 50


class ValidationResult(BaseModel):
    validation_type: str
    passed: bool
    metrics: Dict
    details: str


class AnomalyValidationRequest(BaseModel):
    anomaly_ids: Optional[List[str]] = None
    run_synthetic: bool = True
    run_historical: bool = True
    run_crossval: bool = True
    run_reproducibility: bool = True


class AnomalyValidationResponse(BaseModel):
    validation_run_id: str
    timestamp: datetime
    synthetic_results: List[dict]
    historical_results: List[dict]
    crossval_results: List[dict]
    reproducibility_results: List[dict]
    overall_passed: bool
    summary: Dict
    confidence_scores: Dict[str, float]


class SyntheticInjectionRequest(BaseModel):
    n_injections: int = 100
    injection_types: List[str] = ["transit", "outlier", "flare", "artifact"]


class HistoricalReproductionRequest(BaseModel):
    targets: List[str] = ["KIC 8462852", "GW170817", "SN 1987A"]


class CrossValidationRequest(BaseModel):
    anomaly_ids: List[str]
    catalogs: List[str] = ["exoplanet_archive", "gaia_nss", "simbad"]


class ReproducibilityRequest(BaseModel):
    anomaly_ids: List[str]


class ConfidenceScoreRequest(BaseModel):
    anomaly_id: str


class ConfidenceScoreResponse(BaseModel):
    level: str
    score: float
    factors: Dict[str, float]
    reasoning: str
    badge: str


class AnomalyRankRequest(BaseModel):
    anomaly_ids: Optional[List[str]] = None
    strategy: str = "composite"
    top_k: int = 10


class AnomalyRankResponse(BaseModel):
    ranked_anomalies: List[dict]


class AnomalySearchRequest(BaseModel):
    query: str
    filters: Optional[AnomalyFilter] = None
    limit: int = 10
    offset: int = 0


class AnomalySearchResponse(BaseModel):
    anomalies: List[AnomalyResponse]
    total: int