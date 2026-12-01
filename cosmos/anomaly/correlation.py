"""Cross-dataset correlation module."""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import structlog

from cosmos.anomaly.correlation_engine import CorrelationEngine
from cosmos.anomaly.cross_match import CrossDatasetMatcher
from cosmos.logging import get_logger

logger = get_logger(__name__)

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
    method: str

# Re-export for convenience
__all__ = [
    'CorrelationEngine',
    'CrossDatasetMatcher',
    'CorrelationResult',
    'AlignmentConfig',
    'CorrelationConfig',
    'CorrelationResult',
]