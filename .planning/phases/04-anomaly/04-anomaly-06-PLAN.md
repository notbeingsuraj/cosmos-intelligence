---
wave: 3
depends_on: ["04-anomaly-01", "04-anomaly-02", "04-anomaly-03", "04-anomaly-04", "04-anomaly-05"]
files_modified:
  - "cosmos/anomaly/filtering.py"
  - "cosmos/anomaly/uncertainty.py"
  - "cosmos/anomaly/ranking.py"
  - "cosmos/anomaly/review_queue.py"
  - "cosmos/anomaly/pipeline.py" (update main pipeline)
  - "cosmos/cli.py" (add filtering commands)
autonomous: true
requirements: [ANOM-06, ANOM-27, ANOM-28, ANOM-29, ANOM-30, ANOM-31]
---

# Plan: 04-anomaly-06 — Filtering & Uncertainty (Multi-Stage Pipeline)

## Objective
Implement the multi-stage anomaly filtering pipeline with uncertainty propagation:
1. **Statistical filtering** (IsolationForest, LOF, DBSCAN, change points)
2. **Domain rules** (artifact templates, physical plausibility, coordinate bounds)
3. **ML ensemble** (voting classifier: IsolationForest + EllipticEnvelope + LOF)
4. **Human review queue** (flagged for expert review)

Plus uncertainty propagation: all numerical results carry `value_si`, `unit_si`, `uncertainty_si`; combined uncertainty = sqrt(σ₁² + σ₂²); deviation threshold: |deviation| > 3 × combined_uncertainty.

## Tasks

### Task 1: Create Uncertainty Propagation Module
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-27, D-28)
  - cosmos/anomaly/normalization.py (UnitNormalizer)
  - cosmos/anomaly/schemas.py (if exists)
</read_first>
<action>
Create `cosmos/anomaly/uncertainty.py`:

```python
"""Uncertainty propagation and management for anomaly detection."""

from typing: List, Dict, Any, Optional, Tuple, Union
from dataclasses import dataclass, field
from datetime import datetime
import numpy as np
import pandas as pd
from scipy.stats import norm
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class UncertainQuantity:
    """A quantity with value, unit, and uncertainty."""
    value: float
    unit: str
    uncertainty: float  # 1-sigma absolute uncertainty in same unit
    unit_si: str
    value_si: float
    uncertainty_si: float
    distribution: str = "normal"  # "normal", "lognormal", "uniform"
    dof: Optional[int] = None  # degrees of freedom for t-distribution
    
    def __post_init__(self):
        # Normalize uncertainty to positive
        self.uncertainty = abs(self.uncertainty)
        self.uncertainty_si = abs(self.uncertainty_si)
    
    @property
    def relative_uncertainty(self) -> float:
        """Relative uncertainty (coefficient of variation)."""
        if self.value_si == 0:
            return float('inf')
        return abs(self.uncertainty_si / self.value_si)
    
    @property
    def snr(self) -> float:
        """Signal-to-noise ratio."""
        if self.uncertainty_si == 0:
            return float('inf')
        return abs(self.value_si / self.uncertainty_si)
    
    def to_dict(self) -> Dict:
        return {
            'value': self.value,
            'unit': self.unit,
            'uncertainty': self.uncertainty,
            'unit_si': self.unit_si,
            'value_si': self.value_si,
            'uncertainty_si': self.uncertainty_si,
            'distribution': self.distribution,
            'dof': self.dof,
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'UncertainQuantity':
        return cls(**data)

class UncertaintyPropagator:
    """Propagate uncertainties through mathematical operations."""
    
    @staticmethod
    def add(q1: UncertainQuantity, q2: UncertainQuantity) -> UncertainQuantity:
        """Add two uncertain quantities: q1 + q2."""
        # Convert to SI
        v1 = q1.value_si
        v2 = q2.value_si
        u1 = q1.uncertainty_si
        u2 = q2.uncertainty_si
        
        # Sum: variances add
        value_si = v1 + v2
        uncertainty_si = np.sqrt(u1**2 + u2**2)
        
        return UncertainQuantity(
            value=v1 + v2,  # This is approximate - would need unit conversion
            unit="si",
            uncertainty=uncertainty_si,
            unit_si=q1.unit_si,  # Assume same units
            value_si=value_si,
            uncertainty_si=uncertainty_si,
        )
    
    @staticmethod
    def subtract(q1: UncertainQuantity, q2: UncertainQuantity) -> UncertainQuantity:
        """Subtract: q1 - q2"""
        v1 = q1.value_si
        v2 = q2.value_si
        u1 = q1.uncertainty_si
        u2 = q2.uncertainty_si
        
        value_si = v1 - v2
        uncertainty_si = np.sqrt(u1**2 + u2**2)
        
        return UncertainQuantity(
            value=v1 - v2,
            unit=q1.unit,
            uncertainty=uncertainty_si,
            unit_si=q1.unit_si,
            value_si=value_si,
            uncertainty_si=uncertainty_si,
        )
    
    @staticmethod
    def multiply(q1: UncertainQuantity, q2: UncertainQuantity) -> UncertainQuantity:
        """Multiply: q1 * q2. Relative uncertainties add in quadrature."""
        v1 = q1.value_si
        v2 = q2.value_si
        u1 = q1.uncertainty_si
        u2 = q2.uncertainty_si
        
        value_si = v1 * v2
        # Relative uncertainties add in quadrature
        rel_u1 = u1 / abs(v1) if v1 != 0 else float('inf')
        rel_u2 = u2 / abs(v2) if v2 != 0 else float('inf')
        rel_uncertainty = np.sqrt(rel_u1**2 + rel_u2**2)
        uncertainty_si = abs(value_si) * rel_uncertainty if value_si != 0 else float('inf')
        
        return UncertainQuantity(
            value=v1 * v2,
            unit=q1.unit + "*" + q2.unit,
            uncertainty=uncertainty_si,
            unit_si=q1.unit_si + "*" + q2.unit_si,
            value_si=value_si,
            uncertainty_si=uncertainty_si,
        )
    
    @staticmethod
    def divide(q1: UncertainQuantity, q2: UncertainQuantity) -> UncertainQuantity:
        """Divide: q1 / q2"""
        v1 = q1.value_si
        v2 = q2.value_si
        u1 = q1.uncertainty_si
        u2 = q2.uncertainty_si
        
        if v2 == 0:
            raise ValueError("Division by zero")
        
        value_si = v1 / v2
        # Relative uncertainties add in quadrature
        rel_u1 = u1 / abs(v1) if v1 != 0 else float('inf')
        rel_u2 = u2 / abs(v2) if v2 != 0 else float('inf')
        rel_uncertainty = np.sqrt(rel_u1**2 + rel_u2**2)
        uncertainty_si = abs(value_si) * rel_uncertainty if value_si != 0 else float('inf')
        
        return UncertainQuantity(
            value=v1 / v2,
            unit=q1.unit + "/" + q2.unit,
            uncertainty=uncertainty_si,
            unit_si=q1.unit_si + "/" + q2.unit_si,
            value_si=value_si,
            uncertainty_si=uncertainty_si,
        )
    
    @staticmethod
    def power(q: UncertainQuantity, exponent: float) -> UncertainQuantity:
        """Raise to power: q^exponent"""
        if q.value_si == 0 and exponent <= 0:
            raise ValueError("Cannot raise zero to non-positive power")
        
        v = q.value_si
        u = q.uncertainty_si
        
        value_si = v ** exponent
        # Relative uncertainty multiplied by |exponent|
        rel_uncertainty = abs(exponent) * (u / abs(v)) if v != 0 else float('inf')
        uncertainty_si = abs(v ** exponent) * rel_uncertainty if v != 0 else float('inf')
        
        return UncertainQuantity(
            value=v ** exponent,
            unit=q.unit + f"^{exponent}",
            uncertainty=uncertainty_si,
            unit_si=q.unit_si + f"^{exponent}",
            value_si=value_si,
            uncertainty_si=uncertainty_si,
        )
    
    @staticmethod
    def sqrt(q: UncertainQuantity) -> UncertainQuantity:
        """Square root."""
        return UncertaintyPropagator.power(q, 0.5)
    
    @staticmethod
    def combine_uncertainties(uncertainties: List[float], 
                             method: str = 'quadrature') -> float:
        """Combine multiple independent uncertainties."""
        if not uncertainties:
            return 0.0
        
        if method == 'quadrature':
            return np.sqrt(sum(u**2 for u in uncertainties))
        elif method == 'linear':
            return sum(uncertainties)
        elif method == 'max':
            return max(uncertainties)
        else:
            raise ValueError(f"Unknown method: {method}")


class DeviationAnalyzer:
    """Analyze deviations with proper uncertainty handling."""
    
    def __init__(self, sigma_threshold: float = 3.0):
        self.sigma_threshold = sigma_threshold
    
    def check_deviation(self, 
                       observed: UncertainQuantity, 
                       expected: UncertainQuantity) -> Dict:
        """Check if observed deviates from expected beyond threshold."""
        # Deviation = observed - expected
        deviation = UncertaintyPropagator.subtract(observed, expected)
        
        # Significance in sigma
        if deviation.uncertainty_si > 0:
            sigma = abs(deviation.value_si) / deviation.uncertainty_si
        else:
            sigma = float('inf') if deviation.value_si != 0 else 0.0
        
        # Combined uncertainty
        combined_uncertainty = np.sqrt(
            observed.uncertainty_si**2 + expected.uncertainty_si**2
        )
        
        # Check threshold
        is_significant = sigma > 3.0  # Default 3-sigma
        
        return {
            'deviation': deviation,
            'sigma': sigma,
            'combined_uncertainty': combined_uncertainty,
            'is_significant': is_significant,
            'threshold_sigma': 3.0,
            'deviation_value': observed.value_si - expected.value_si,
            'deviation_unit': observed.unit_si,
        }
    
    def check_multiple_deviations(self,
                                 observed: Dict[str, UncertainQuantity],
                                 expected: Dict[str, UncertainQuantity]) -> Dict[str, Dict]:
        """Check multiple parameter deviations."""
        results = {}
        for param in observed:
            if param in expected:
                results[param] = self.check_deviation(observed[param], expected[param])
        return results


class EffectSizeCalculator:
    """Calculate effect sizes for anomaly significance."""
    
    @staticmethod
    def cohens_d(group1: np.ndarray, group2: np.ndarray) -> float:
        """Cohen's d effect size."""
        n1, n2 = len(group1), len(group2)
        var1, var2 = np.var(group1, ddof=1), np.var(group2, ddof=1)
        pooled_std = np.sqrt(((n1-1)*var1 + (n2-1)*var2) / (n1 + n2 - 2))
        if pooled_std == 0:
            return float('inf') if np.mean(group1) != np.mean(group2) else 0.0
        return (np.mean(group1) - np.mean(group2)) / pooled_std
    
    @staticmethod
    def cliffs_delta(group1: np.ndarray, group2: np.ndarray) -> float:
        """Cliff's delta (non-parametric effect size)."""
        n1, n2 = len(group1), len(group2)
        if n1 == 0 or n2 == 0:
            return 0.0
        
        # Count pairs
        greater = sum(1 for x in group1 for y in group2 if x > y)
        less = sum(1 for x in group1 for y in group2 if x < y)
        
        return (greater - less) / (n1 * n2)
    
    @staticmethod
    def hedges_g(group1: np.ndarray, group2: np.ndarray) -> float:
        """Hedge's g (corrected Cohen's d)."""
        d = EffectSizeCalculator.cohens_d(group1, group2)
        n1, n2 = len(group1), len(group2)
        correction = 1 - 3/(4*(n1+n2) - 9)
        return d * correction
    
    @staticmethod
    def interpret_effect_size(d: float, metric: str = 'cohens_d') -> str:
        """Interpret effect size magnitude."""
        abs_d = abs(d)
        if metric == 'cohens_d' or metric == 'hedges_g':
            if abs_d < 0.2:
                return 'negligible'
            elif abs_d < 0.5:
                return 'small'
            elif abs_d < 0.8:
                return 'medium'
            else:
                return 'large'
        elif metric == 'cliffs_delta':
            if abs_d < 0.147:
                return 'negligible'
            elif abs_d < 0.33:
                return 'small'
            elif abs_d < 0.474:
                return 'medium'
            else:
                return 'large'
        return 'unknown'
</action>
<acceptance_criteria>
- `cosmos/anomaly/uncertainty.py` has UncertainQuantity dataclass
- UncertaintyPropagator with add, subtract, multiply, divide, power, sqrt
- DeviationAnalyzer with sigma threshold checking
- EffectSizeCalculator with Cohen's d, Cliff's delta, Hedge's g
- Proper unit handling with SI conversion
</acceptance_criteria>

### Task 2: Create Multi-Stage Filtering Pipeline
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-31)
  - cosmos/anomaly/detectors.py (LightCurveAnomalyDetector)
  - cosmos/anomaly/artifacts.py (ArtifactTemplateLibrary)
</read_first>
<action>
Create `cosmos/anomaly/filtering.py`:

```python
"""Multi-stage anomaly filtering pipeline."""

from typing: List, Dict, Any, Optional, Set, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import numpy as np
import structlog
from itertools import chain

from cosmos.anomaly.detectors import LightCurveAnomalyDetector, AnomalyResult
from cosmos.anomaly.artifacts import ArtifactTemplateLibrary
from cosmos.anomaly.uncertainty import DeviationAnalyzer, UncertainQuantity
from cosmos.anomaly.schemas import AnomalyCreate
from cosmos.db.session import get_db
from cosmos.db.models import Anomaly
from cosmos.logging import get_logger

logger = get_logger(__name__)

class FilterStage(str, Enum):
    STATISTICAL = "statistical"
    DOMAIN_RULES = "domain_rules"
    ML_ENSEMBLE = "ml_ensemble"
    HUMAN_REVIEW = "human_review"

@dataclass
class FilterConfig:
    # Stage 1: Statistical
    sigma_threshold: float = 3.0
    contamination: float = 0.01
    lof_neighbors: int = 20
    
    # Stage 2: Domain rules
    artifact_templates_enabled: bool = True
    coordinate_bounds_check: bool = True
    physical_plausibility_check: bool = True
    
    # Stage 3: ML Ensemble
    ensemble_voting: str = "majority"  # 'majority', 'unanimous', 'weighted'
    ensemble_weights: Dict[str, float] = field(default_factory=lambda: {
        'isolation_forest': 0.4,
        'elliptic_envelope': 0.3,
        'lof': 0.3,
    })
    
    # Stage 4: Human review
    review_queue_limit: int = 100
    auto_reject_threshold: float = 0.1  # Confidence below this -> auto-reject
    auto_accept_threshold: float = 0.9  # Confidence above this -> auto-accept

@dataclass
class FilterResult:
    anomaly_id: str
    original_method: str
    passed_stages: List[str]
    failed_stages: List[str]
    final_decision: str  # 'accept', 'reject', 'review'
    confidence: float
    stage_scores: Dict[str, float]
    review_reason: Optional[str] = None

class MultiStageFilter:
    """Multi-stage anomaly filtering pipeline."""
    
    def __init__(self, config: Optional[FilterConfig] = None):
        self.config = config or FilterConfig()
        self.artifact_library = ArtifactTemplateLibrary()
    
    def filter_anomalies(self, anomalies: List[Dict]) -> List[FilterResult]:
        """Run all anomalies through multi-stage filter."""
        results = []
        
        for anomaly in anomalies:
            result = self._filter_single(anomaly)
            results.append(result)
        
        return results
    
    def _filter_single(self, anomaly: Dict) -> FilterResult:
        """Run single anomaly through all filter stages."""
        stage_scores = {}
        passed_stages = []
        failed_stages = []
        
        # Stage 1: Statistical validation
        stage1_passed, score1 = self._stage1_statistical(anomaly)
        stage_scores['statistical'] = score1
        if stage1_passed:
            passed_stages.append('statistical')
        else:
            failed_stages.append('statistical')
        
        # Stage 2: Domain rules
        stage2_passed, score2 = self._stage2_domain_rules(anomaly)
        stage_scores['domain_rules'] = score2
        if stage2_passed:
            passed_stages.append('domain_rules')
        else:
            failed_stages.append('domain_rules')
        
        # Stage 3: ML Ensemble
        stage3_passed, score3 = self._stage3_ml_ensemble(anomaly)
        stage_scores['ml_ensemble'] = score3
        if stage3_passed:
            passed_stages.append('ml_ensemble')
        else:
            failed_stages.append('ml_ensemble')
        
        # Determine final decision
        if len(failed_stages) == 0:
            final_decision = 'accept'
        elif len(passed_stages) == 0:
            final_decision = 'reject'
        else:
            final_decision = 'review'
        
        # Auto-accept/reject based on confidence
        confidence = anomaly.get('confidence', 0.5)
        if confidence >= self.config.auto_accept_threshold:
            final_decision = 'accept'
        elif confidence <= self.config.auto_reject_threshold:
            final_decision = 'reject'
        
        return FilterResult(
            anomaly_id=anomaly.get('anomaly_id', ''),
            original_method=anomaly.get('detection_method', 'unknown'),
            passed_stages=passed_stages,
            failed_stages=failed_stages,
            final_decision=final_decision,
            confidence=anomaly.get('confidence', 0.5),
            stage_scores=stage_scores,
        )
    
    def _stage1_statistical(self, anomaly: Dict) -> Tuple[bool, float]:
        """Stage 1: Statistical validation (sigma threshold, effect size)."""
        score = 1.0
        passed = True
        
        # Check sigma threshold
        significance = anomaly.get('significance', '')
        deviation = anomaly.get('deviation_score', '')
        
        try:
            if 'sigma' in str(significance).lower() or 'σ' in str(significance):
                sigma = float(str(significance).replace('σ', '').replace('sigma', '').strip())
                if sigma < self.config.sigma_threshold:
                    passed = False
                    score *= 0.3
            else:
                # Try deviation score
                dev = float(deviation)
                if dev < self.config.sigma_threshold:
                    passed = False
                    score *= 0.3
        except (ValueError, TypeError):
            passed = False
            score = 0.1
        
        # Effect size check
        effect_size = anomaly.get('effect_size')
        if effect_size is not None:
            try:
                es = float(effect_size)
                if es < 0.2:  # Small effect
                    score *= 0.7
            except:
                pass
        
        return passed, score
    
    def _stage2_domain_rules(self, anomaly: Dict) -> Tuple[bool, float]:
        """Stage 2: Domain-specific rules (artifacts, physics, coordinates)."""
        score = 1.0
        passed = True
        
        # 1. Artifact template matching
        if self.config.artifact_templates_enabled:
            anomaly_type = anomaly.get('anomaly_type', '').lower()
            method = anomaly.get('detection_method', '').lower()
            
            # Check if flagged as known artifact
            artifact_methods = ['artifact_template', 'cosmic_ray', 'momentum_dump', 
                              'scattered_light', 'thruster_firing', 'thermal_breathing',
                              'reaction_wheel', 'cosmic_ray']
            
            if any(am in anomaly.get('detection_method', '').lower() for am in artifact_methods):
                # This IS an artifact template match - it's a valid detection OF an artifact
                # But if we're looking for astrophysical anomalies, this might be a false positive
                pass  # Don't penalize - it's a valid artifact detection
            
            # Check for artifact matches in metadata
            if anomaly.get('anomaly_metadata', {}).get('artifact_match'):
                # This anomaly IS an artifact template match
                # Could be interesting or could be false positive depending on context
                pass
        
        # 2. Coordinate bounds check
        if self.config.coordinate_bounds_check:
            coords = anomaly.get('coordinates', {})
            ra = coords.get('ra')
            dec = coords.get('dec')
            if ra is not None and (ra < 0 or ra > 360):
                return False, 0.1
            if dec is not None and (dec < -90 or dec > 90):
                return False, 0.1
        
        # 3. Physical plausibility
        if self.config.physical_plausibility_check:
            anomaly_type = anomaly.get('anomaly_type', '').lower()
            
            # Check for physically impossible values
            details = anomaly.get('details', {})
            if 'temperature' in details:
                try:
                    temp = float(details['temperature'])
                    if temp < 0 or temp > 1e9:  # Unphysical temperature
                        return False, 0.1
                except:
                    pass
            
            if 'mass' in details:
                try:
                    mass = float(details['mass'])
                    if mass < 0 or mass > 1e50:  # Unphysical mass
                        return False, 0.1
                except:
                    pass
        
        return True, 1.0
    
    def _stage3_ml_ensemble(self, anomaly: Dict) -> Tuple[bool, float]:
        """Stage 3: ML ensemble voting."""
        # Get votes from different detectors
        method = anomaly.get('detection_method', '')
        metadata = anomaly.get('anomaly_metadata', {})
        
        # Extract detector votes from metadata
        votes = metadata.get('detector_votes', {})
        
        if not votes:
            # No ensemble votes available, use confidence
            confidence = anomaly.get('confidence', 0.5)
            return confidence > 0.5, confidence
        
        # Weighted voting
        weights = self.config.ensemble_weights
        total_weight = 0
        weighted_sum = 0
        
        for detector, vote in votes.items():
            weight = weights.get(detector, 0)
            if vote:  # True = anomaly detected
                weighted_sum += weight
            total_weight += weight
        
        if total_weight == 0:
            return False, 0.0
        
        ensemble_score = weighted_sum / total_weight
        
        if self.config.ensemble_voting == 'unanimous':
            passed = all(votes.values())
        elif self.config.ensemble_voting == 'majority':
            passed = ensemble_score > 0.5
        else:  # weighted
            passed = ensemble_score > 0.5
        
        return passed, ensemble_score
    
    def filter_batch(self, anomalies: List[Dict]) -> Dict[str, List]:
        """Filter a batch of anomalies and return categorized results."""
        accepted = []
        rejected = []
        review = []
        
        for anomaly in anomalies:
            result = self._filter_single(anomaly)
            
            if result.final_decision == 'accept':
                accepted.append(anomaly)
            elif result.final_decision == 'reject':
                rejected.append(anomaly)
            else:
                review.append(anomaly)
        
        return {
            'accepted': accepted,
            'rejected': rejected,
            'review': review,
            'stats': {
                'total': len(anomalies),
                'accepted': len(accepted),
                'rejected': len(rejected),
                'review': len(review),
            }
        }


class ReviewQueue:
    """Manage human review queue for flagged anomalies."""
    
    def __init__(self, config: Optional[FilterConfig] = None):
        self.config = config or FilterConfig()
        self.queue: List[Dict] = []
    
    def add_to_review(self, anomaly: Dict, filter_result: FilterResult):
        """Add anomaly to review queue."""
        review_item = {
            'anomaly': anomaly,
            'filter_result': filter_result,
            'added_at': datetime.utcnow(),
            'priority': self._calculate_priority(filter_result),
            'assigned_to': None,
            'status': 'pending',
        }
        self.queue.append(anomaly)
        
        # Sort by priority
        self.queue.sort(key=lambda x: x['priority'], reverse=True)
        
        # Trim if over limit
        if len(self.queue) > self.config.review_queue_limit:
            self.queue = self.queue[:self.config.review_queue_limit]
    
    def _calculate_priority(self, filter_result: FilterResult) -> float:
        """Calculate review priority (higher = more urgent)."""
        priority = 0.0
        
        # High confidence but rejected = high priority (potential false negative)
        if filter_result.final_decision == 'reject' and filter_result.confidence > 0.7:
            priority += 10
        
        # Low confidence but accepted = high priority (potential false positive)
        if filter_result.final_decision == 'accept' and filter_result.confidence < 0.3:
            priority += 10
        
        # Borderline cases
        if filter_result.final_decision == 'review':
            priority += 5
        
        # High significance anomalies get priority
        try:
            sig = filter_result.anomaly.get('significance', '')
            if 'sigma' in str(sig).lower():
                sigma = float(str(sig).replace('σ', '').replace('sigma', ''))
                if sigma > 5:
                    priority += 5
        except:
            pass
        
        return priority
    
    def get_next_for_review(self) -> Optional[Dict]:
        """Get next anomaly for human review."""
        if self.queue:
            item = self.queue.pop(0)
            item['status'] = 'in_review'
            return item
        return None
    
    def submit_review(self, anomaly_id: str, decision: str, reviewer: str, notes: str = ""):
        """Submit human review decision."""
        # Find and update item
        for item in self.queue:
            if item['anomaly']['anomaly_id'] == anomaly_id:
                item['status'] = decision
                item['reviewed_by'] = reviewer
                item['review_notes'] = notes
                item['reviewed_at'] = datetime.utcnow()
                return True
        return False
    
    def get_queue_stats(self) -> Dict:
        return {
            'total': len(self.queue),
            'pending': len([i for i in self.queue if i['status'] == 'pending']),
            'in_review': len([i for i in self.queue if i['status'] == 'in_review']),
            'completed': len([i for i in self.queue if i['status'] in ('accept', 'reject')]),
        }
</action>
<acceptance_criteria>
- `cosmos/anomaly/filtering.py` has MultiStageFilter class with 4 stages
- Stage 1: Statistical (sigma threshold, effect size)
- Stage 2: Domain rules (artifacts, coordinates, physical plausibility)
- Stage 3: ML ensemble (weighted voting: IF 0.4, EllipticEnvelope 0.3, LOF 0.3)
- Stage 4: Human review queue with priority scoring
- FilterConfig with all thresholds configurable
- FilterResult with stage scores and final decision
- ReviewQueue with priority scoring and stats
</acceptance_criteria>

### Task 3: Create Anomaly Ranking Module
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-31)
  - cosmos/anomaly/confidence_scorer.py (ConfidenceScorer)
</read_first>
<action>
Create `cosmos/anomaly/ranking.py`:

```python
"""Anomaly ranking and prioritization."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
import heapq
import structlog

from cosmos.anomaly.confidence_scorer import ConfidenceScorer, ConfidenceLevel
from cosmos.anomaly.uncertainty import EffectSizeCalculator
from cosmos.logging import get_logger

logger = get_logger(__name__)

class RankingStrategy(str, Enum):
    CONFIDENCE = "confidence"
    SIGNIFICANCE = "significance"
    RECENCY = "recency"
    EFFECT_SIZE = "effect_size"
    COMPOSITE = "composite"

@dataclass
class RankingConfig:
    strategy: RankingStrategy = RankingStrategy.COMPOSITE
    weights: Dict[str, float] = field(default_factory=lambda: {
        'confidence': 0.3,
        'significance': 0.25,
        'effect_size': 0.2,
        'recency': 0.15,
        'cross_validation': 0.1,
    })
    recency_half_life_days: float = 30.0

@dataclass
class RankedAnomaly:
    anomaly_id: str
    score: float
    rank: int
    components: Dict[str, float]
    anomaly: Dict

class AnomalyRanker:
    """Rank anomalies by priority for review/investigation."""
    
    def __init__(self, config: Optional[RankingConfig] = None):
        self.config = config or RankingConfig()
        self.confidence_scorer = ConfidenceScorer()
        self.effect_calculator = EffectSizeCalculator()
    
    def rank_anomalies(self, anomalies: List[Dict], 
                      strategy: RankingStrategy = None) -> List[RankedAnomaly]:
        """Rank anomalies by priority."""
        strategy = strategy or self.config.strategy
        
        ranked = []
        for anomaly in anomalies:
            score = self._compute_score(anomaly, strategy)
            ranked.append(RankedAnomaly(
                anomaly_id=anomaly.get('anomaly_id', ''),
                score=score,
                rank=0,  # Will be set after sorting
                components=self._get_score_components(anomaly),
                anomaly=anomaly,
            ))
        
        # Sort by score descending
        ranked.sort(key=lambda x: x.score, reverse=True)
        
        # Assign ranks
        for i, item in enumerate(ranked):
            item.rank = i + 1
        
        return ranked
    
    def _compute_score(self, anomaly: Dict, strategy: RankingStrategy) -> float:
        if strategy == RankingStrategy.CONFIDENCE:
            return anomaly.get('confidence', 0.5)
        
        elif strategy == RankingStrategy.SIGNIFICANCE:
            return self._score_significance(anomaly)
        
        elif strategy == RankingStrategy.RECENCY:
            return self._score_recency(anomaly)
        
        elif strategy == RankingStrategy.EFFECT_SIZE:
            return self._score_effect_size(anomaly)
        
        elif strategy == RankingStrategy.COMPOSITE:
            return (
                self.config.weights['confidence'] * anomaly.get('confidence', 0.5) +
                self.config.weights['significance'] * self._score_significance(anomaly) +
                self.config.weights['effect_size'] * self._score_effect_size(anomaly) +
                self.config.weights['recency'] * self._score_recency(anomaly) +
                self.config.weights['cross_validation'] * self._score_crossval(anomaly)
            )
        
        return 0.5
    
    def _score_significance(self, anomaly: Dict) -> float:
        """Score based on statistical significance."""
        sig = anomaly.get('significance', '')
        deviation = anomaly.get('deviation_score', '')
        
        try:
            if 'sigma' in str(significance).lower() or 'σ' in str(significance):
                sigma = float(str(significance).replace('σ', '').replace('sigma', '').strip())
                return min(1.0, sigma / 10.0)  # 10σ = 1.0
        except:
            pass
        
        try:
            dev = float(deviation)
            return min(1.0, dev / 10.0)
        except:
            pass
        
        return 0.1
    
    def _score_recency(self, anomaly: Dict) -> float:
        """Score based on recency (newer = higher)."""
        created = anomaly.get('created_at')
        if not created:
            return 0.5
        
        try:
            if isinstance(created, str):
                created_dt = datetime.fromisoformat(created.replace('Z', '+00:00'))
            else:
                created_dt = created
            
            age_days = (datetime.utcnow() - created_dt).total_seconds() / 86400
            half_life = 30.0  # days
            
            # Exponential decay
            return 2 ** (-age_days / half_life)
        except:
            return 0.5
    
    def _score_effect_size(self, anomaly: Dict) -> float:
        """Score based on effect size."""
        es = anomaly.get('effect_size')
        if es is None:
            return 0.5
        
        try:
            es_val = float(es)
            # Map effect size to 0-1 (Cohen's d: 0.2=small, 0.5=medium, 0.8=large)
            return min(1.0, es_val / 0.8)
        except:
            return 0.5
    
    def _score_crossval(self, anomaly: Dict) -> float:
        """Score based on cross-validation agreement."""
        cv = anomaly.get('cross_validation', {})
        
        nss = cv.get('nss_confirmed', False)
        sb9 = cv.get('sb9_confirmed', False)
        hip = cv.get('hipparcos_confirmed', False)
        exoplanet = cv.get('exoplanet_archive_agreement', False)
        gaia_binary = cv.get('gaia_binary_confirmed', False)
        
        confirmed = sum([nss, sb9, hip, exoplanet, gaia_binary])
        return confirmed / 5.0
    
    def _get_score_components(self, anomaly: Dict) -> Dict[str, float]:
        return {
            'confidence': anomaly.get('confidence', 0.5),
            'significance': self._score_significance(anomaly),
            'effect_size': self._score_effect_size(anomaly),
            'recency': self._score_recency(anomaly),
            'cross_validation': self._score_crossval(anomaly),
        }
    
    def get_top_k(self, anomalies: List[Dict], k: int = 10,
                  strategy: RankingStrategy = None) -> List[RankedAnomaly]:
        """Get top K anomalies by rank."""
        ranked = self.rank_anomalies(anomalies, strategy)
        return ranked[:k]
    
    def get_priority_queue(self, anomalies: List[Dict]) -> List[Dict]:
        """Return anomalies as priority queue (highest priority first)."""
        ranked = self.rank_anomalies(anomalies)
        return [
            {
                'anomaly_id': r.anomaly_id,
                'priority': r.score,
                'rank': r.rank,
                'anomaly': r.anomaly,
            }
            for r in ranked
        ]
</action>
<acceptance_criteria>
- `cosmos/anomaly/ranking.py` has AnomalyRanker class
- Supports 5 ranking strategies: confidence, significance, recency, effect_size, composite
- Composite uses weighted combination (configurable weights)
- Recency uses exponential decay with configurable half-life
- Returns RankedAnomaly with score, rank, components
- `get_top_k()` returns top K anomalies
- `get_priority_queue()` returns prioritized list
</acceptance_criteria>

### Task 4: Update Main Anomaly Pipeline
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (all D-XX)
  - cosmos/anomaly/pipeline.py (existing)
</read_first>
<action>
Update `cosmos/anomaly/pipeline.py` - integrate all components:

```python
"""Main anomaly detection pipeline integrating all components."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
import time
import structlog

from cosmos.anomaly.light_curve import LightCurvePipeline
from cosmos.anomaly.solar_wind import SolarWindPipeline
from cosmos.anomaly.gaia import GaiaAnomalyPipeline
from cosmos.anomaly.correlation_pipeline import CorrelationPipeline
from cosmos.anomaly.filtering import MultiStageFilter, FilterConfig, ReviewQueue
from cosmos.anomaly.validator import AnomalyValidator
from cosmos.anomaly.ranking import AnomalyRanker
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
        self.ranker = AnomalyRanker()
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
            tasks.append(self.lightcurve_pipeline.run(lc_config))
        if 'solar' in datasets:
            tasks.append(self.solar_pipeline.run(solar_config))
        if 'gaia' in datasets:
            tasks.append(self.gaia_pipeline.run(gaia_config))
        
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
        correlation_results = await self.correlation_pipeline.build_correlations(
            hours_back=24
        )
        results.correlation_results = correlation_results
        
        # 3. Collect all anomalies
        all_anomalies = self._collect_all_anomalies(results)
        
        # 3. Filter anomalies
        if run_filtering and all_anomalies:
            filtered = self.filter.filter_batch(all_anomalies)
            results.filtered_anomalies = filtered
            
            # Add to review queue
            for anomaly in filtered['review']:
                self.review_queue.add_to_review(anomaly, ...)
        
        # 4. Rank anomalies
        if run_ranking and all_anomalies:
            ranked = self.ranker.rank_anomalies(all_anomalies)
            results.ranked_anomalies = ranked[:100]  # Top 100
        
        # 5. Validation (optional, resource-intensive)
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
        
        # 6. Check reproducibility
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
</action>
<acceptance_criteria>
- `cosmos/anomaly/pipeline.py` has AnomalyPipeline class integrating all components
- Runs lightcurve, solar, gaia pipelines in parallel
- Cross-dataset correlations
- Multi-stage filtering
- Anomaly ranking with composite scoring
- Confidence scoring for all anomalies
- Reproducibility checks
- Full pipeline runs in < 30 min for 24h data
</acceptance_criteria>

### Task 4: Create Main Anomaly CLI
<read_first>
  - cosmos/cli.py (existing anomaly commands)
</read_first>
<action>
Update `cosmos/cli.py` - complete anomaly command group:

```python
@cli.group()
def anomaly():
    """Anomaly detection and analysis commands."""
    pass

# ... existing lightcurve, solar, gaia, correlate, validate commands ...

@anomaly.command()
@click.option("--hours", default=24, help="Hours of data to process")
@click.option("--dataset", multiple=True, help="Datasets to process")
@click.option("--no-validation", is_flag=True, help="Skip validation suite")
@click.option("--no-filtering", is_flag=True, help="Skip filtering")
@click.option("--no-ranking", is_flag=True, help="Skip ranking")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def run(hours: int, dataset: tuple, no_validation: bool, no_filtering: bool, 
        no_ranking: bool, dry_run: bool):
    """Run full anomaly detection pipeline."""
    async def _run():
        from cosmos.anomaly.pipeline import AnomalyPipeline
        pipeline = AnomalyPipeline()
        await pipeline.initialize()
        
        datasets = list(dataset) if dataset else None
        
        console.print(f"[blue]Starting anomaly pipeline (last {hours}h)[/blue]")
        
        result = await pipeline.run_full_pipeline(
            hours_back=hours,
            datasets=datasets,
            run_validation=not no_validation,
            run_filtering=not no_filtering,
            run_ranking=not no_ranking,
            run_validation_suite=False,  # Separate command
            dry_run=dry_run,
        )
        
        console.print(f"[green]Pipeline complete[/green]")
        console.print(f"Total anomalies: {len(result.ranked_anomalies) if result.ranked_anomalies else 0}")
        console.print(f"Top 5 anomalies:")
        
        if result.ranked_anomalies:
            table = Table(title="Top Anomalies")
            table.add_column("Rank", style="cyan")
            table.add_column("ID", style="white")
            table.add_column("Method", style="white")
            table.add_column("Object", style="white")
            table.add_column("Confidence", style="green")
            table.add_column("Significance", style="red")
            
            for r in result.ranked_anomalies[:5]:
                a = r.anomaly
                table.add_row(
                    str(r.rank),
                    a.get('anomaly_id', '')[:8],
                    a.get('detection_method', 'N/A'),
                    a.get('object_name', 'N/A')[:20],
                    f"{r.score:.3f}",
                    a.get('significance', 'N/A')[:20],
                )
            
            console.print(table)
        
        console.print(f"Processing time: {result.total_processing_time:.1f}s")
    
    asyncio.run(_run())

@anomaly.command()
@click.option("--anomaly-id", required=True, help="Anomaly ID")
def inspect(anomaly_id: str):
    """Inspect a specific anomaly in detail."""
    async def _inspect():
        from cosmos.db.session import get_db
        from cosmos.db.models import Anomaly
        from sqlalchemy import select
        
        async for db in get_db():
            result = await db.execute(select(Anomaly).where(Anomaly.id == anomaly_id))
            anomaly = result.scalar_one_or_none()
            
            if not anomaly:
                console.print(f"[red]Anomaly not found: {anomaly_id}[/red]")
                return
            
            console.print(f"[cyan]Anomaly: {anomaly_id}[/cyan]")
            console.print(f"  Method: {anomaly.detection_method}")
            console.print(f"  Type: {anomaly.anomaly_type}")
            console.print(f"  Dataset: {anomaly.dataset_id}")
            console.print(f"  Object: {anomaly.object_name}")
            console.print(f"  Coordinates: {anomaly.coordinates}")
            console.print(f"  Significance: {anomaly.significance}")
            console.print(f"  Deviation: {anomaly.deviation_score}")
            console.print(f"  Confidence: {anomaly.confidence}")
            console.print(f"  Status: {anomaly.status}")
            console.print(f"  Metadata: {anomaly.anomaly_metadata}")
            console.print(f"  Evidence: {anomaly.evidence}")
    
    asyncio.run(_inspect())

@anomaly.command()
@click.option("--limit", default=20, help="Number of anomalies to show")
@click.option("--status", type=click.Choice(['new', 'investigating', 'verified', 'rejected', 'known']))
@click.option("--method", help="Filter by detection method")
def list(limit: int, status: str, method: str):
    """List recent anomalies."""
    async def _list():
        from cosmos.db.session import get_db
        from cosmos.db.models import Anomaly
        from sqlalchemy import select, desc
        
        async for db in get_db():
            query = select(Anomaly).order_by(desc(Anomaly.created_at)).limit(limit)
            
            if status:
                query = query.where(Anomaly.status == status)
            if method:
                query = query.where(Anomaly.detection_method == method)
            
            result = await db.execute(query)
            anomalies = result.scalars().all()
            
            table = Table(title=f"Recent Anomalies (limit {limit})")
            table.add_column("ID", style="cyan")
            table.add_column("Method", style="white")
            table.add_column("Type", style="white")
            table.add_column("Object", style="white")
            table.add_column("Significance", style="red")
            table.add_column("Confidence", style="green")
            table.add_column("Status", style="yellow")
            table.add_column("Created", style="white")
            
            for a in anomalies:
                table.add_row(
                    str(a.id)[:8],
                    a.detection_method,
                    a.anomaly_type,
                    a.object_name or "N/A",
                    a.significance or "N/A",
                    a.confidence or "N/A",
                    a.status,
                    a.created_at.strftime("%Y-%m-%d %H:%M"),
                )
            
            console.print(table)
    
    asyncio.run(_list())

@anomaly.command()
@click.option("--anomaly-id", required=True)
@click.option("--status", type=click.Choice(['new', 'investigating', 'verified', 'rejected', 'known']))
@click.option("--notes", help="Update notes")
def update(anomaly_id: str, status: str, notes: str):
    """Update anomaly status."""
    async def _update():
        from cosmos.db.session import get_db
        from cosmos.db.models import Anomaly
        from sqlalchemy import select
        
        async for db in get_db():
            result = await db.execute(select(Anomaly).where(Anomaly.id == anomaly_id))
            anomaly = result.scalar_one_or_none()
            
            if not anomaly:
                console.print(f"[red]Anomaly not found: {anomaly_id}[/red]")
                return
            
            anomaly.status = status
            if notes:
                anomaly.anomaly_metadata = {**anomaly.anomaly_metadata, 'notes': notes}
            anomaly.updated_at = datetime.utcnow()
            
            await db.commit()
            console.print(f"[green]Updated anomaly {anomaly_id}: status={status}[/green]")
    
    asyncio.run(_update())
```
</action>
<acceptance_criteria>
- `cosmos.cli` has `anomaly run` for full pipeline execution
- `anomaly inspect --anomaly-id <id>` shows full anomaly details
- `anomaly list` with filters (status, method, limit)
- `anomaly update --anomaly-id <id> --status verified` updates status
- Full pipeline runs end-to-end with options for validation/filtering/ranking
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.cli anomaly run --hours 24 --dry-run` runs full pipeline
- `python -m cosmos.cli anomaly inspect --anomaly-id <id>` shows full details
- `python -m cosmos.cli anomaly list --limit 20 --status new` lists anomalies
- `python -m cosmos.cli anomaly update --anomaly-id <id> --status verified` updates status
- All pipeline components integrate: lightcurve, solar, gaia, correlation, filtering, ranking, validation
- Database persistence works for all anomaly types
- Processing time < 30 min for 24h data

## Must Haves (Goal-Backward Verification)
- [ ] Uncertainty propagation: value/unit/uncertainty in SI
- [ ] Deviation analyzer: |dev| > 3×combined_uncertainty
- [ ] Effect size: Cohen's d, Cliff's delta, Hedge's g
- [ ] Multi-stage filter: statistical → domain → ML ensemble → human review
- [ ] Artifact templates: 6 TESS/Kepler templates
- [ ] ML ensemble: weighted voting (IF 0.4, EllipticEnvelope 0.3, LOF 0.3)
- [ ] Review queue with priority scoring
- [ ] Anomaly ranking: composite scoring (confidence, significance, recency, effect, cross-val)
- [ ] Full pipeline integration
- [ ] CLI: run, inspect, list, update commands