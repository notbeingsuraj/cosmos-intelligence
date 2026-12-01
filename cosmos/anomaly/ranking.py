"""Anomaly ranking and prioritization."""

from typing import List, Dict, Any, Optional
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
            if 'sigma' in str(sig).lower() or 'σ' in str(sig):
                sigma = float(str(sig).replace('σ', '').replace('sigma', '').strip())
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