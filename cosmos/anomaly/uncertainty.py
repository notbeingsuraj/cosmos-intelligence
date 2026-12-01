"""Uncertainty propagation and management for anomaly detection."""

from typing import List, Dict, Any, Optional, Tuple, Union
from dataclasses import dataclass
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
            unit_si=q1.unit_si,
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
        uncertainty_si = abs(value_si) * rel_uncertainty if v1 != 0 else float('inf')
        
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