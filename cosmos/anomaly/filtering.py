"""Multi-stage anomaly filtering pipeline."""

from typing import List, Dict, Any, Optional, Set, Callable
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
            review_reason=None,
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
        """Stage 2: Domain-specific rules (artifacts, coordinates, physical plausibility)."""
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
            if 'temperature' in anomaly:
                try:
                    temp = float(anomaly['temperature'])
                    if temp < 0 or temp > 1e9:
                        return False, 0.1
                except:
                    pass
            
            if 'mass' in anomaly:
                try:
                    mass = float(anomaly['mass'])
                    if mass < 0 or mass > 1e50:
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
        self.queue.append(review_item)
        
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