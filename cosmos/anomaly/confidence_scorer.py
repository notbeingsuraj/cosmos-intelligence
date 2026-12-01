"""Confidence scoring for anomaly detections."""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class ConfidenceLevel(str, Enum):
    ESTABLISHED = "established"
    STRONGLY_SUPPORTED = "strongly_supported"
    PRELIMINARY = "preliminary"
    EXPLORATORY = "exploratory"
    SPECULATIVE = "speculative"
    REJECTED = "rejected"

@dataclass
class ConfidenceFactors:
    """Individual factors contributing to confidence."""
    statistical_significance: float = 0.0  # 0-1 based on p-value/sigma
    reproducibility: float = 0.0  # 0-1 based on reproduction tests
    cross_validation: float = 0.0  # 0-1 based on external catalog agreement
    instrumental_artifact_risk: float = 1.0  # 1 = low risk, 0 = high risk
    theoretical_plausibility: float = 0.5  # 0-1 based on physics
    independent_confirmation: float = 0.0  # 0-1 based on independent detections
    data_quality: float = 1.0  # 0-1 based on data quality metrics

@dataclass
class ConfidenceScore:
    level: ConfidenceLevel
    score: float  # 0-1
    factors: ConfidenceFactors
    evidence_summary: Dict[str, Any]
    reasoning: str

class ConfidenceScorer:
    """Compute confidence scores for anomaly detections."""
    
    # Weights for each factor (must sum to 1.0)
    WEIGHTS = {
        'statistical_significance': 0.30,
        'reproducibility': 0.20,
        'cross_validation': 0.20,
        'instrumental_artifact_risk': 0.10,
        'theoretical_plausibility': 0.10,
        'independent_confirmation': 0.05,
        'data_quality': 0.05,
    }
    
    # Thresholds for confidence levels
    THRESHOLDS = {
        ConfidenceLevel.ESTABLISHED: 0.85,
        ConfidenceLevel.STRONGLY_SUPPORTED: 0.70,
        ConfidenceLevel.PRELIMINARY: 0.50,
        ConfidenceLevel.EXPLORATORY: 0.30,
        ConfidenceLevel.SPECULATIVE: 0.15,
        ConfidenceLevel.REJECTED: 0.0,
    }
    
    def __init__(self, custom_weights: Dict[str, float] = None):
        self.weights = custom_weights or self.WEIGHTS.copy()
        # Normalize weights
        total = sum(self.weights.values())
        self.weights = {k: v/total for k, v in self.weights.items()}
    
    def score_anomaly(self, anomaly: Dict, evidence: Dict) -> ConfidenceScore:
        """Compute confidence score for an anomaly."""
        factors = ConfidenceFactors()
        
        # 1. Statistical significance
        factors.statistical_significance = self._score_statistical_significance(anomaly)
        
        # 2. Reproducibility
        factors.reproducibility = self._score_reproducibility(anomaly)
        
        # 3. Cross-validation
        factors.cross_validation = self._score_cross_validation(anomaly)
        
        # 4. Instrumental artifact risk
        factors.instrumental_artifact_risk = self._score_artifact_risk(anomaly)
        
        # 5. Theoretical plausibility
        factors.theoretical_plausibility = self._score_theoretical_plausibility(anomaly)
        
        # 6. Independent confirmation
        factors.independent_confirmation = self._score_independent_confirmation(anomaly)
        
        # 7. Data quality
        factors.data_quality = self._score_data_quality(anomaly)
        
        # Compute weighted score
        score = sum(
            getattr(factors, k) * v 
            for k, v in self.weights.items()
        )
        
        # Determine confidence level
        level = ConfidenceLevel.SPECULATIVE
        for level_enum, threshold in sorted(self.THRESHOLDS.items(), key=lambda x: x[1], reverse=True):
            if score >= threshold:
                level = level_enum
                break
        
        # Build evidence summary
        evidence_summary = {
            'statistical_significance': factors.statistical_significance,
            'reproducibility': factors.reproducibility,
            'cross_validation': factors.cross_validation,
            'instrumental_artifact_risk': factors.instrumental_artifact_risk,
            'theoretical_plausibility': factors.theoretical_plausibility,
            'independent_confirmation': factors.independent_confirmation,
            'data_quality': factors.data_quality,
        }
        
        # Generate reasoning
        reasoning = self._generate_reasoning(factors, level)
        
        return ConfidenceScore(
            level=level,
            score=score,
            factors=factors,
            evidence_summary=evidence_summary,
            reasoning=reasoning,
        )
    
    def _score_statistical_significance(self, anomaly: Dict) -> float:
        """Score based on statistical significance (p-value, sigma)."""
        significance = anomaly.get('significance', '')
        deviation = anomaly.get('deviation_score', '')
        
        # Try to parse sigma
        try:
            if 'sigma' in str(significance).lower() or 'σ' in str(significance):
                sigma = float(str(significance).replace('σ', '').replace('sigma', '').strip())
                # 5σ = 1.0, 3σ = 0.6, 2σ = 0.3
                return min(1.0, max(0.0, sigma / 5.0))
        except (ValueError, TypeError):
            pass
        
        # Try deviation score
        try:
            dev = float(deviation)
            if dev > 5:
                return 1.0
            elif dev > 3:
                return 0.7
            elif dev > 2:
                return 0.4
        except (ValueError, TypeError):
            pass
        
        return 0.2  # Default low significance
    
    def _score_reproducibility(self, anomaly: Dict) -> float:
        """Score based on reproducibility evidence."""
        evidence = anomaly.get('evidence', [])
        repro_count = len([e for e in evidence if e.get('type') == 'reproduction'])
        
        if repro_count >= 3:
            return 1.0
        elif repro_count >= 2:
            return 0.7
        elif repro_count >= 1:
            return 0.4
        else:
            return 0.1
    
    def _score_cross_validation(self, anomaly: Dict) -> float:
        """Score based on external catalog agreement."""
        cross_val = anomaly.get('cross_validation', {})
        
        nss = cross_val.get('nss_confirmed', False)
        sb9 = cross_val.get('sb9_confirmed', False)
        hip = cross_val.get('hipparcos_confirmed', False)
        exoplanet = cross_val.get('exoplanet_archive_agreement', False)
        gaia_binary = cross_val.get('gaia_binary_confirmed', False)
        
        confirmed = sum([nss, sb9, hip, exoplanet, gaia_binary])
        total = 5
        
        return confirmed / total if total > 0 else 0.0
    
    def _score_artifact_risk(self, anomaly: Dict) -> float:
        """Score based on risk of being instrumental artifact (1 = low risk)."""
        method = anomaly.get('detection_method', '').lower()
        metadata = anomaly.get('anomaly_metadata', {})
        
        # Known artifact methods
        artifact_methods = ['artifact_template', 'cosmic_ray', 'momentum_dump', 
                           'scattered_light', 'thruster_firing', 'thermal_breathing']
        
        if any(am in method for am in artifact_methods):
            return 0.1  # High artifact risk
        
        # Check for known artifact signatures in metadata
        if metadata.get('artifact_match'):
            return 0.1  # High artifact risk
        
        # Check for known artifact types in metadata
        if metadata.get('artifact_type'):
            return 0.2
        
        return 1.0  # Low artifact risk by default
    
    def _score_theoretical_plausibility(self, anomaly: Dict) -> float:
        """Score based on physical plausibility."""
        anomaly_type = anomaly.get('anomaly_type', '').lower()
        metadata = anomaly.get('details', {})
        
        # Known plausible phenomena
        plausible_types = [
            'transit', 'eclipse', 'flare', 'supernova', 'kilonova',
            'astrometric_binary', 'exoplanet', 'variable_star',
            'geomagnetic_storm', 'solar_flare', 'cme', 'shock'
        ]
        
        # Known implausible/artifact types
        implausible_types = [
            'instrumental_artifact', 'cosmic_ray', 'data_glitch',
            'processing_artifact', 'calibration_error'
        ]
        
        if any(pt in anomaly_type for pt in plausible_types):
            return 0.8
        elif any(it in anomaly_type for it in implausible_types):
            return 0.2
        
        # Check physical consistency
        details = anomaly.get('details', {})
        if 'deviation_score' in details:
            try:
                sigma = float(details['deviation_score'].replace('σ', ''))
                if sigma > 10:  # >10σ is likely artifact or extreme
                    return 0.3
            except:
                pass
        
        return 0.5  # Neutral
    
    def _score_independent_confirmation(self, anomaly: Dict) -> float:
        """Score based on independent confirmations."""
        evidence = anomaly.get('evidence', [])
        independent_sources = set()
        
        for e in evidence:
            if e.get('source') and e.get('type') == 'independent_detection':
                independent_sources.add(e.get('source'))
        
        n_sources = len(independent_sources)
        if n_sources >= 3:
            return 1.0
        elif n_sources >= 2:
            return 0.7
        elif n_sources >= 1:
            return 0.4
        return 0.1
    
    def _score_data_quality(self, anomaly: Dict) -> float:
        """Score based on data quality metrics."""
        metadata = anomaly.get('anomaly_metadata', {})
        
        quality_score = 1.0
        
        # Check for data gaps
        if metadata.get('data_gaps'):
            quality_score *= 0.7
        
        # Check SNR
        snr = metadata.get('snr')
        if snr is not None:
            try:
                snr_val = float(snr)
                if snr_val > 20:
                    pass  # Good
                elif snr_val > 10:
                    quality_score *= 0.9
                elif snr_val > 5:
                    quality_score *= 0.7
                else:
                    quality_score *= 0.5
            except:
                pass
        
        # Check for flags
        if metadata.get('quality_flags'):
            quality_score *= 0.8
        
        return max(0.1, min(1.0, quality_score))
    
    def _generate_reasoning(self, factors, level: ConfidenceLevel) -> str:
        """Generate human-readable reasoning for confidence level."""
        reasons = []
        
        if factors.statistical_significance > 0.7:
            reasons.append("High statistical significance")
        elif factors.statistical_significance > 0.4:
            reasons.append("Moderate statistical significance")
        else:
            reasons.append("Low statistical significance")
        
        if factors.reproducibility > 0.7:
            reasons.append("Well reproduced")
        elif factors.reproducibility > 0.3:
            reasons.append("Partially reproduced")
        else:
            reasons.append("Not independently reproduced")
        
        if factors.cross_validation > 0.6:
            reasons.append("Cross-validated with external catalogs")
        elif factors.cross_validation > 0.2:
            reasons.append("Partial cross-validation")
        else:
            reasons.append("No external validation")
        
        if factors.instrumental_artifact_risk < 0.5:
            reasons.append("High instrumental artifact risk")
        
        if factors.independent_confirmation > 0.5:
            reasons.append("Independently confirmed")
        
        if factors.data_quality < 0.5:
            reasons.append("Data quality concerns")
        
        return f"Confidence: {level.value}. " + "; ".join(reasons)
    
    def get_confidence_badge(self, level: ConfidenceLevel) -> str:
        """Return markdown badge for confidence level."""
        colors = {
            ConfidenceLevel.ESTABLISHED: "brightgreen",
            ConfidenceLevel.STRONGLY_SUPPORTED: "green",
            ConfidenceLevel.PRELIMINARY: "yellow",
            ConfidenceLevel.EXPLORATORY: "orange",
            ConfidenceLevel.SPECULATIVE: "red",
            ConfidenceLevel.REJECTED: "lightgrey",
        }
        return f"![{level.value}](https://img.shields.io/badge/confidence-{level.value}-{colors[level]})"