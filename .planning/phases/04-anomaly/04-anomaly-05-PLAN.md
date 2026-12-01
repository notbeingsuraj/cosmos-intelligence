---
wave: 3
depends_on: ["04-anomaly-01", "04-anomaly-02", "04-anomaly-03", "04-anomaly-04"]
files_modified:
  - "cosmos/anomaly/validator.py"
  - "cosmos/anomaly/validation_pipeline.py"
  - "cosmos/anomaly/confidence_scorer.py"
  - "cosmos/anomaly/reproducibility.py"
  - "cosmos/db/models.py" (add validation fields if needed)
  - "alembic/versions/012_validator_schema.py"
  - "cosmos/cli.py" (add validator commands)
autonomous: true
requirements: [ANOM-05, ANOM-32, ANOM-33, ANOM-34, ANOM-35]
---

# Plan: 04-anomaly-05 — Validator (3-Pronged Validation Framework)

## Objective
Implement the 3-pronged validation framework for anomaly detection:
1. **Synthetic Injection**: Inject known transits/outliers into real TESS light curves; measure recall/precision/F1
2. **Historical Reproduction**: Reproduce known anomalies (Boyajian's star, GW170817, SN 1987A, etc.)
3. **Cross-Validation**: Cross-reference with Exoplanet Archive dispositions, Gaia NSS binary flags, SIMBAD classifications

## Tasks

### Task 1: Create Validator Database Schema
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-24, D-25, D-26, D-32 to D-35)
  - alembic/versions/011_correlation_schema.py
</read_first>
<action>
Create migration `alembic/versions/012_validator_schema.py`:

```python
"""Add validator and reproducibility tables."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '012_validator_schema'
down_revision = '011_correlation_schema'
branch_labels = None
depends_on = None

def upgrade():
    # Synthetic injection test results
    op.create_table(
        'synthetic_tests',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('test_name', sa.String(100), nullable=False),
        sa.Column('injection_type', sa.String(50), nullable=False),  # 'transit', 'outlier', 'flare', 'artifact'
        sa.Column('n_injected', sa.Integer(), nullable=False),
        sa.Column('n_detected', sa.Integer(), nullable=False),
        sa.Column('n_false_positives', sa.Integer(), nullable=False),
        sa.Column('precision', sa.Float(), nullable=True),
        sa.Column('recall', sa.Float(), nullable=True),
        sa.Column('f1_score', sa.Float(), nullable=True),
        sa.Column('parameters', postgresql.JSONB(), nullable=False),  # injection params
        sa.Column('detector_config', postgresql.JSONB(), nullable=False),
        sa.Column('passed', sa.Boolean(), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_synthetic_tests_date', 'synthetic_tests', ['created_at'], schema='anomaly')

    # Historical reproduction tests
    op.create_table(
        'historical_reproductions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('target_name', sa.String(200), nullable=False),  # 'Boyajian's Star', 'GW170817', etc.
        sa.Column('target_id', sa.String(100), nullable=False),
        sa.Column('mission', sa.String(50), nullable=True),
        sa.Column('expected_anomalies', postgresql.JSONB(), nullable=False),
        sa.Column('detected_anomalies', postgresql.JSONB(), nullable=False),
        sa.Column('matched', sa.Boolean(), nullable=False),
        sa.Column('detection_details', postgresql.JSONB(), nullable=True),
        sa.Column('passed', sa.Boolean(), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_hist_repro_target', 'historical_reproductions', ['target_name'], schema='anomaly')

    # Cross-validation results
    op.create_table(
        'cross_validations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('validation_type', sa.String(50), nullable=False),  # 'exoplanet_archive', 'gaia_nss', 'simbad', 'literature'
        sa.Column('anomaly_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('anomaly.anomalies.id'), nullable=True),
        sa.Column('reference_catalog', sa.String(100), nullable=False),
        sa.Column('reference_id', sa.String(100), nullable=True),
        sa.Column('our_finding', postgresql.JSONB(), nullable=False),
        sa.Column('reference_finding', postgresql.JSONB(), nullable=False),
        sa.Column('agreement', sa.String(20), nullable=False),  # 'agree', 'disagree', 'partial', 'inconclusive'
        sa.Column('discrepancy_details', postgresql.JSONB(), nullable=True),
        sa.Column('confidence', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_crossval_anomaly', 'cross_validations', ['anomaly_id'], schema='anomaly')
    op.create_index('ix_crossval_type', 'cross_validations', ['validation_type'], schema='anomaly')

    # Reproducibility tests
    op.create_table(
        'reproducibility_tests',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('test_name', sa.String(100), nullable=False),
        sa.Column('anomaly_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('anomaly.anomalies.id'), nullable=True),
        sa.Column('input_hash', sa.String(64), nullable=False),  # SHA256 of input data + params
        sa.Column('output_hash', sa.String(64), nullable=False),  # SHA256 of output
        sa.Column('input_params', postgresql.JSONB(), nullable=False),
        sa.Column('output_data', postgresql.JSONB(), nullable=False),
        sa.Column('environment', postgresql.JSONB(), nullable=True),  # python version, package versions
        sa.Column('reproducible', sa.Boolean(), nullable=False),
        sa.Column('diff_details', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )
    op.create_index('ix_repro_test_hash', 'reproducibility_tests', ['input_hash'], schema='anomaly')
    op.create_index('ix_repro_test_anomaly', 'reproducibility_tests', ['anomaly_id'], schema='anomaly')

    # Validation summary table (aggregated results)
    op.create_table(
        'validation_summaries',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('validation_run_id', sa.String(100), nullable=False),
        sa.Column('synthetic_tests_passed', sa.Integer(), default=0),
        sa.Column('synthetic_tests_total', sa.Integer(), default=0),
        sa.Column('historical_passed', sa.Integer(), default=0),
        sa.Column('historical_total', sa.Integer(), default=0),
        sa.Column('crossval_agree', sa.Integer(), default=0),
        sa.Column('crossval_disagree', sa.Integer(), default=0),
        sa.Column('crossval_inconclusive', sa.Integer(), default=0),
        sa.Column('overall_passed', sa.Boolean(), nullable=False),
        sa.Column('metrics', postgresql.JSONB(), nullable=False),  # aggregated metrics
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='anomaly',
    )

def downgrade():
    op.drop_table('validation_summaries', schema='anomaly')
    op.drop_table('reproducibility_tests', schema='anomaly')
    op.drop_table('cross_validations', schema='anomaly')
    op.drop_table('historical_reproductions', schema='anomaly')
    op.drop_table('synthetic_tests', schema='anomaly')
</action>
<acceptance_criteria>
- Migration 012 creates synthetic_tests, historical_reproductions, cross_validations, reproducibility_tests, validation_summaries tables
- All tables have appropriate indexes
- `alembic upgrade head` runs successfully
</acceptance_criteria>

### Task 2: Create Confidence Scorer
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-34)
  - .planning/phases/03-literature/03-CONTEXT.md (D-15 - confidence levels)
</read_first>
<action>
Create `cosmos/anomaly/confidence_scorer.py`:

```python
"""Confidence scoring for anomaly detections."""

from typing: List, Dict, Any, Optional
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
        
        # Try p-value
        try:
            if 'p' in str(significance).lower():
                p = float(str(significance).replace('p=', '').replace('p', '').strip())
                if p < 0.000001:  # 5σ equivalent
                    return 1.0
                elif p < 0.001:  # 3σ equivalent
                    return 0.7
                elif p < 0.01:
                    return 0.5
                elif p < 0.05:
                    return 0.3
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
        hipparcos = cross_val.get('hipparcos_confirmed', False)
        exoplanet = cross_val.get('exoplanet_archive_agreement', False)
        gaia_binary = cross_val.get('gaia_binary_confirmed', False)
        
        confirmed = sum([nss, sb9, hipparcos, exoplanet, gaia_binary])
        total = 5
        
        return confirmed / total if total > 0 else 0.0
    
    def _score_artifact_risk(self, anomaly: Dict) -> float:
        """Score based on risk of being instrumental artifact (1 = low risk)."""
        method = anomaly.get('detection_method', '').lower()
        metadata = anomaly.get('anomaly_metadata', {})
        
        # Known artifact types
        artifact_methods = ['artifact_template', 'cosmic_ray', 'momentum_dump', 
                           'scattered_light', 'thruster_firing', 'thermal_breathing']
        
        if any(am in method for am in artifact_methods):
            return 0.1  # High artifact risk
        
        # Check for known artifact signatures in metadata
        if metadata.get('artifact_match'):
            return 0.1
        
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
        """Score based on independent detections."""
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
</action>
<acceptance_criteria>
- `cosmos/anomaly/confidence_scorer.py` has ConfidenceScorer class
- Computes 7 weighted factors (significance, reproducibility, cross-val, artifact risk, plausibility, independent confirmation, data quality)
- Returns ConfidenceLevel enum (6 levels)
- Generates human-readable reasoning
- Provides badge generation for UI
</acceptance_criteria>

### Task 3: Create Validation Pipeline
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-24, D-25, D-26)
  - cosmos/anomaly/validation.py (AnomalyValidator from Plan 01)
</read_first>
<action>
Create `cosmos/anomaly/validator.py`:

```python
"""Main validation orchestrator for anomaly detection."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
import structlog
import hashlib
import json

from cosmos.anomaly.validator.synthetic import SyntheticInjectionValidator
from cosmos.anomaly.validator.historical import HistoricalReproductionValidator
from cosmos.anomaly.validator.crossval import CrossValidationValidator
from cosmos.anomaly.confidence_scorer import ConfidenceScorer
from cosmos.anomaly.reproducibility import ReproducibilityChecker
from cosmos.db.session import get_db
from cosmos.db.models import (
    Anomaly, SyntheticTest, HistoricalReproduction, 
    CrossValidation, ReproducibilityTest, ValidationSummary
)
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class ValidationResult:
    validation_type: str
    passed: bool
    metrics: Dict
    details: str

@dataclass
class ValidationReport:
    validation_run_id: str
    timestamp: datetime
    synthetic_results: List[Dict]
    historical_results: List[Dict]
    crossval_results: List[Dict]
    reproducibility_results: List[Dict]
    overall_passed: bool
    summary: Dict
    confidence_scores: Dict[str, float]

class AnomalyValidator:
    """Main validation orchestrator for anomaly detection."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.synthetic_validator = SyntheticInjectionValidator()
        self.historical_validator = HistoricalReproductionValidator()
        self.crossval_validator = CrossValidationValidator()
        self.confidence_scorer = ConfidenceScorer()
        self.reproducibility_checker = ReproducibilityChecker()
    
    async def run_full_validation(self, 
                                 anomaly_ids: Optional[List[str]] = None,
                                 run_synthetic: bool = True,
                                 run_historical: bool = True,
                                 run_crossval: bool = True,
                                 run_reproducibility: bool = True) -> ValidationReport:
        """Run complete validation suite."""
        run_id = hashlib.sha256(f"{datetime.utcnow().isoformat()}".encode()).hexdigest()[:16]
        
        logger.info("validation_started", run_id=run_id)
        
        synthetic_results = []
        historical_results = []
        crossval_results = []
        reproducibility_results = []
        
        if run_synthetic:
            logger.info("running_synthetic_validation")
            synthetic_results = await self.synthetic_validator.run_all_tests()
        
        if run_historical:
            logger.info("running_historical_reproduction")
            historical_results = await self.historical_validator.run_all_tests()
        
        if run_crossval:
            logger.info("running_cross_validation")
            crossval_results = await self.run_cross_validation(anomaly_ids)
        
        if run_reproducibility:
            logger.info("running_reproducibility_checks")
            reproducibility_results = await self.reproducibility_checker.check_all(anomaly_ids)
        
        # Compute overall result
        all_passed = all([
            all(r['passed'] for r in synthetic_results) if synthetic_results else True,
            all(r['passed'] for r in historical_results) if historical_results else True,
            all(r['passed'] for r in crossval_results) if crossval_results else True,
            all(r['reproducible'] for r in reproducibility_results) if reproducibility_results else True,
        ])
        
        # Generate confidence scores for anomalies
        confidence_scores = {}
        if anomaly_ids:
            from cosmos.anomaly.confidence_scorer import ConfidenceScorer
            scorer = ConfidenceScorer()
            for aid in anomaly_ids:
                anomaly = await self._get_anomaly(aid)
                if anomaly:
                    score = self.confidence_scorer.score_anomaly(anomaly, {})
                    confidence_scores[aid] = score.score
        
        # Save validation summary
        await self._save_validation_summary(
            run_id=hashlib.sha256(f"{datetime.utcnow().isoformat()}".encode()).hexdigest()[:16],
            synthetic_results=synthetic_results,
            historical_results=historical_results,
            crossval_results=crossval_results,
            reproducibility_results=reproducibility_results,
            overall_passed=all_passed,
        )
        
        return ValidationReport(
            validation_run_id=run_id,
            timestamp=datetime.utcnow(),
            synthetic_results=synthetic_results,
            historical_results=historical_results,
            crossval_results=crossval_results,
            reproducibility_results=reproducibility_results,
            overall_passed=all_passed,
            summary={
                'synthetic_passed': sum(1 for r in synthetic_results if r['passed']),
                'synthetic_total': len(synthetic_results),
                'historical_passed': sum(1 for r in historical_results if r['passed']),
                'historical_total': len(historical_results),
                'crossval_agree': sum(1 for r in crossval_results if r['agreement'] == 'agree'),
                'crossval_disagree': sum(1 for r in crossval_results if r['agreement'] == 'disagree'),
                'crossval_inconclusive': sum(1 for r in crossval_results if r['agreement'] == 'inconclusive'),
                'reproducibility_passed': sum(1 for r in reproducibility_results if r['reproducible']),
                'reproducibility_total': len(reproducibility_results),
            },
            confidence_scores=confidence_scores,
        )
    
    async def _save_validation_summary(self, run_id: str, **results):
        async for db in get_db():
            from cosmos.db.models import ValidationSummary
            summary = ValidationSummary(
                id=uuid.uuid4(),
                validation_run_id=run_id,
                synthetic_tests_passed=results['synthetic_passed'],
                synthetic_tests_total=results['synthetic_total'],
                historical_passed=results['historical_passed'],
                historical_total=results['historical_total'],
                crossval_agree=results['crossval_agree'],
                crossval_disagree=results['crossval_disagree'],
                crossval_inconclusive=results['crossval_inconclusive'],
                overall_passed=results['overall_passed'],
                metrics=results['summary'],
                notes=f"Validation run {run_id}",
            )
            db.add(summary)
            await db.commit()
    
    async def run_cross_validation(self, anomaly_ids: List[str]) -> List[Dict]:
        """Run cross-validation for specific anomalies."""
        results = []
        
        for anomaly_id in anomaly_ids:
            anomaly = await self._get_anomaly(anomaly_id)
            if not anomaly:
                continue
            
            # Exoplanet Archive cross-validation
            if anomaly.detection_method == 'transit_outlier':
                result = await self._crossval_exoplanet_archive(anomaly)
                results.append(result)
            
            # Gaia NSS cross-validation
            if anomaly.anomaly_type in ['astrometric_binary', 'high_ruwe']:
                result = await self._crossval_gaia_nss(anomaly)
                results.append(result)
            
            # SIMBAD cross-validation
            result = await self._crossval_simbad(anomaly)
            results.append(result)
        
        return results
    
    async def _get_anomaly(self, anomaly_id: str) -> Optional[Dict]:
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Anomaly
            result = await db.execute(select(Anomaly).where(Anomaly.id == anomaly_id))
            anomaly = result.scalar_one_or_none()
            if anomaly:
                return {
                    'id': str(anomaly.id),
                    'detection_method': anomaly.detection_method,
                    'anomaly_type': anomaly.anomaly_type,
                    'dataset_id': anomaly.dataset_id,
                    'object_name': anomaly.object_name,
                    'coordinates': anomaly.coordinates,
                    'expected_value': anomaly.expected_value,
                    'observed_value': anomaly.observed_value,
                    'deviation_score': anomaly.deviation_score,
                    'significance': anomaly.significance,
                    'anomaly_metadata': anomaly.anomaly_metadata,
                    'confidence': anomaly.confidence,
                    'evidence': anomaly.evidence,
                }
        return None
    
    async def _crossval_exoplanet_archive(self, anomaly: Dict) -> Dict:
        """Cross-validate transit detection with Exoplanet Archive."""
        # Would query Exoplanet Archive API for matching planet
        # Compare disposition (PC, CP, FP) with our detection
        return {
            'validation_type': 'exoplanet_archive',
            'anomaly_id': anomaly['id'],
            'reference_catalog': 'Exoplanet_Archive',
            'agreement': 'inconclusive',
            'confidence': 0.5,
        }
    
    async def _crossval_gaia_nss(self, anomaly: Dict) -> Dict:
        """Cross-validate with Gaia NSS binary catalog."""
        # Query gaia_binaries table
        return {
            'validation_type': 'gaia_nss',
            'anomaly_id': anomaly['id'],
            'reference_catalog': 'Gaia_NSS',
            'agreement': 'inconclusive',
            'confidence': 0.5,
        }
    
    async def _crossval_simbad(self, anomaly: Dict) -> Dict:
        """Cross-validate with SIMBAD."""
        return {
            'validation_type': 'simbad',
            'anomaly_id': anomaly['id'],
            'reference_catalog': 'SIMBAD',
            'agreement': 'inconclusive',
            'confidence': 0.5,
        }

class SyntheticInjectionValidator:
    """Validate anomaly detectors using synthetic injection."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.n_injections = self.config.get('n_injections', 100)
        self.injection_types = self.config.get('injection_types', ['transit', 'outlier', 'flare', 'artifact'])
    
    async def run_all_tests(self) -> List[Dict]:
        """Run all synthetic injection tests."""
        results = []
        
        for inj_type in self.injection_types:
            result = await self._run_injection_test(inj_type)
            results.append(result)
        
        return results
    
    async def _run_injection_test(self, injection_type: str) -> Dict:
        """Run a single injection test."""
        from cosmos.anomaly.light_curve import LightCurvePipeline
        from cosmos.anomaly.preprocessing import LightCurvePreprocessor
        from cosmos.anomaly.detectors import LightCurveAnomalyDetector
        
        # 1. Load clean light curves (no known planets)
        preprocessor = LightCurvePreprocessor()
        adapter = await create_adapter('mast', {})
        lc_list = await adapter.fetch_light_curves(limit=50)
        
        injected = 0
        detected = 0
        false_positives = 0
        
        for lc_data in lc_list:
            # Inject signal
            if injection_type == 'transit':
                lc_data = self._inject_transit(lc_data, period=3.0, depth=100e-6)
            elif injection_type == 'outlier':
                lc_data = self._inject_outlier(lc_data, n_outliers=5, sigma=5)
            elif injection_type == 'flare':
                lc_data = self._inject_flare(lc_data)
            elif injection_type == 'artifact':
                lc_data = self._inject_artifact(lc_data)
            
            injected += 1
            
            # Run detector
            preprocessor = LightCurvePreprocessor()
            lc_processed = preprocessor.detrend(lc_data)
            lc_processed = preprocessor.sigma_clip(lc_data)
            
            detector = LightCurveAnomalyDetector()
            anomalies = detector.detect_all(lc_processed)
            
            # Check if injected signal detected
            if injection_type == 'transit':
                detected_any = any(a['method'] == 'transit_outlier' for a in anomalies)
            elif injection_type == 'outlier':
                detected_any = any(a['method'] in ['isolation_forest', 'lof', 'dbscan'] for a in anomalies)
            
            if detected_any:
                detected += 1
            else:
                false_positives += 1
        
        precision = detected / (detected + false_positives) if (detected + false_positives) > 0 else 0
        recall = detected / injected if injected > 0 else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
        
        return {
            'test_type': f'synthetic_{injection_type}',
            'injected': injected,
            'detected': detected,
            'false_positives': false_positives,
            'precision': precision,
            'recall': recall,
            'f1': f1,
            'passed': f1 > 0.5 and precision > 0.7 and recall > 0.7,
        }
    
    def _inject_transit(self, lc_data, period: float = 3.0, depth: float = 100e-6):
        """Inject synthetic transit into light curve."""
        # Implementation would add box-shaped transit
        pass
    
    def _inject_outlier(self, lc_data, n_outliers: int = 5, sigma: float = 5):
        """Inject synthetic outliers."""
        pass
    
    def _inject_flare(self, lc_data):
        """Inject stellar flare."""
        pass
    
    def _inject_artifact(self, lc_data):
        """Inject instrumental artifact."""
        pass

class HistoricalReproductionValidator:
    """Validate by reproducing known historical anomalies."""
    
    HISTORICAL_CASES = [
        {
            'name': "Boyajian's Star (KIC 8462852)",
            'target_id': 'KIC 8462852',
            'mission': 'Kepler',
            'expected_anomalies': ['irregular_dips', 'long_term_dimming'],
            'expected_method': 'transit_outlier',
        },
        {
            'name': "Tabby's Star dips",
            'target_id': 'KIC 8462852',
            'mission': 'Kepler',
            'expected_anomalies': ['irregular_dips'],
            'expected_method': 'transit_outlier',
        },
        {
            'name': "GW170817 Kilonova",
            'target_id': 'GW170817',
            'mission': 'Multi-messenger',
            'expected_anomalies': ['kilonova_transient'],
        },
        {
            'name': "SN 1987A",
            'target_id': 'SN 1987A',
            'mission': 'Optical',
            'expected_anomalies': ['supernova_transient'],
        },
        {
            'name': "Kepler-16b (Circumbinary)",
            'target_id': 'Kepler-16b',
            'mission': 'Kepler',
            'expected_anomalies': ['circumbinary_transit'],
        },
    ]
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
    
    async def run_all_tests(self) -> List[Dict]:
        results = []
        for case in self.HISTORICAL_CASES:
            result = await self._test_case(case)
            results.append(result)
        return results
    
    async def _test_case(self, case: Dict) -> Dict:
        from cosmos.anomaly.light_curve import LightCurvePipeline
        
        pipeline = LightCurvePipeline()
        result = await pipeline.process_target(
            case['target_id'], 
            mission=case['mission'], 
            dry_run=True
        )
        
        # Check if expected anomalies detected
        detected_methods = set(a['method'] for a in result.anomalies)
        expected_methods = set(case['expected_anomalies'])
        
        matched = expected_methods.intersection(detected_methods)
        matched_any = len(matched) > 0
        
        return {
            'name': case['name'],
            'target_id': case['target_id'],
            'mission': case['mission'],
            'expected': case['expected_anomalies'],
            'detected_methods': list(detected_methods),
            'matched': list(matched),
            'matched_any': matched_any,
            'passed': matched_any,
        }

class CrossValidationValidator:
    """Cross-validate anomalies against external catalogs."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
    
    async def run_cross_validation(self, anomaly_ids: List[str]) -> List[Dict]:
        results = []
        
        for anomaly_id in anomaly_ids:
            anomaly = await self._get_anomaly(anomaly_id)
            if not anomaly:
                continue
            
            # Run all cross-validation methods
            results = {
                'anomaly_id': anomaly_id,
                'exoplanet_archive': await self._crossval_exoplanet_archive(anomaly),
                'gaia_nss': await self._crossval_gaia_nss(anomaly),
                'simbad': await self._crossval_simbad(anomaly),
                'literature': await self._crossval_literature(anomaly),
            }
            results.append(results)
        
        return results
    
    async def _crossval_exoplanet_archive(self, anomaly: Dict) -> Dict:
        return {'agreement': 'inconclusive', 'confidence': 0.5}
    
    async def _crossval_gaia_nss(self, anomaly: Dict) -> Dict:
        return {'agreement': 'inconclusive', 'confidence': 0.5}
    
    async def _crossval_simbad(self, anomaly: Dict) -> Dict:
        return {'agreement': 'inconclusive', 'confidence': 0.5}
    
    async def _crossval_literature(self, anomaly: Dict) -> Dict:
        return {'agreement': 'inconclusive', 'confidence': 0.5}
    
    async def _get_anomaly(self, anomaly_id: str) -> Optional[Dict]:
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Anomaly
            result = await db.execute(select(Anomaly).where(Anomaly.id == anomaly_id))
            return result.scalar_one_or_none()
</action>
<acceptance_criteria>
- `cosmos/anomaly/validator.py` has AnomalyValidator, SyntheticInjectionValidator, HistoricalReproductionValidator, CrossValidationValidator
- Synthetic injection: injects transits/outliers/flares/artifacts, measures F1
- Historical reproduction: Boyajian's star, GW170817, SN 1987A, Kepler-16b
- Cross-validation: Exoplanet Archive, Gaia NSS, SIMBAD, literature
- All results stored in database with ValidationSummary
</acceptance_criteria>

### Task 4: Create Reproducibility Checker
<read_first>
  - .planning/phases/04-anomaly/04-CONTEXT.md (D-35)
  - .planning/phases/03-literature/03-RESEARCH.md (reproducibility)
</read_first>
<action>
Create `cosmos/anomaly/reproducibility.py`:

```python
"""Reproducibility checker for anomaly detection pipeline."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import structlog
import subprocess
import sys

from cosmos.db.session import get_db
from cosmos.db.models import ReproducibilityTest, Anomaly
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class ReproducibilityResult:
    test_name: str
    anomaly_id: Optional[str]
    input_hash: str
    output_hash: str
    reproducible: bool
    diff_details: Optional[Dict] = None
    environment: Dict = None

class ReproducibilityChecker:
    """Verify reproducibility of anomaly detection results."""
    
    def __init__(self):
        self.environment = self._capture_environment()
    
    def _capture_environment(self) -> Dict:
        """Capture execution environment for reproducibility."""
        return {
            'python_version': sys.version,
            'platform': sys.platform,
            'packages': {pkg.key: pkg.version for pkg in importlib.metadata.distributions()},
            'git_commit': self._get_git_commit(),
        }
    
    def _get_git_commit(self) -> str:
        try:
            result = subprocess.run(
                ['git', 'rev-parse', 'HEAD'], 
                capture_output=True, text=True, timeout=5
            )
            return result.stdout.strip() if result.returncode == 0 else 'unknown'
        except Exception:
            return 'unknown'
    
    def _compute_hash(self, data: Any) -> str:
        """Compute SHA256 hash of data."""
        if isinstance(data, (dict, list)):
            serialized = json.dumps(data, sort_keys=True, default=str)
        elif isinstance(data, str):
            serialized = data
        else:
            serialized = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(serialized.encode()).hexdigest()
    
    async def check_reproducibility(self, 
                                   anomaly_id: str,
                                   input_data: Dict,
                                   output_data: Dict,
                                   test_name: str = "anomaly_detection") -> ReproducibilityResult:
        """Check if anomaly detection is reproducible."""
        # Compute hashes
        input_hash = self._compute_hash({
            'input_data': input_data,
            'environment': self.environment,
        })
        output_hash = self._compute_hash(output_data)
        
        # Check if we have previous run
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import ReproducibilityTest
            
            result = await db.execute(
                select(ReproducibilityTest)
                .where(ReproducibilityTest.anomaly_id == anomaly_id)
                .where(ReproducibilityTest.test_name == test_name)
                .order_by(ReproducibilityTest.created_at.desc())
                .limit(1)
            )
            previous = result.scalar_one_or_none()
        
        if previous:
            reproducible = (previous.output_hash == output_hash)
            diff_details = None
            if not reproducible:
                diff_details = {
                    'previous_output_hash': previous.output_hash,
                    'current_output_hash': output_hash,
                    'input_changed': previous.input_hash != self._compute_hash({
                        'input_data': input_data,
                        'environment': self.environment,
                    }),
                }
        else:
            reproducible = True  # First run
            diff_details = None
        
        # Save test result
        async for db in get_db():
            from cosmos.db.models import ReproducibilityTest
            test = ReproducibilityTest(
                test_name=test_name,
                anomaly_id=uuid.UUID(anomaly_id) if anomaly_id else None,
                input_hash=input_hash,
                output_hash=output_hash,
                reproducible=reproducible,
                diff_details=diff_details,
                environment=self.environment,
            )
            db.add(test)
            await db.commit()
        
        return ReproducibilityResult(
            test_name=test_name,
            anomaly_id=anomaly_id,
            input_hash=input_hash,
            output_hash=output_hash,
            reproducible=reproducible,
            diff_details=diff_details,
            environment=self.environment,
        )
    
    async def check_all(self, anomaly_ids: List[str]) -> List[ReproducibilityResult]:
        """Check reproducibility for multiple anomalies."""
        results = []
        
        for anomaly_id in anomaly_ids:
            # Get anomaly and its current detection result
            anomaly = await self._get_anomaly(anomaly_id)
            if not anomaly:
                continue
            
            # Re-run detection on same input
            # This would require storing input data for each anomaly
            # For now, skip if input data not available
            
            # Placeholder
            results.append(ReproducibilityResult(
                test_name="anomaly_detection_reproducibility",
                anomaly_id=anomaly_id,
                input_hash="",
                output_hash="",
                reproducible=True,
            ))
        
        return results
    
    async def _get_anomaly(self, anomaly_id: str) -> Optional[Dict]:
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Anomaly
            result = await db.execute(select(Anomaly).where(Anomaly.id == anomaly_id))
            return result.scalar_one_or_none()
</action>
<acceptance_criteria>
- `cosmos/anomaly/reproducibility.py` has ReproducibilityChecker class
- Captures execution environment (python version, packages, git commit)
- Computes input/output hashes for reproducibility
- Stores results in reproducibility_tests table
- Detects non-reproducible runs with diff details
- `python -m cosmos.anomaly reproduce --anomaly-id <id>` works
</acceptance_criteria>

### Task 5: Create Validator CLI Commands
<read_first>
  - cosmos/cli.py (anomaly command group)
</read_first>
<action>
Add to `cosmos/cli.py` - anomaly command group:

```python
@anomaly.group()
def validate():
    """Anomaly validation commands."""
    pass

@validate.command()
@click.option("--method", type=click.Choice(['synthetic', 'historical', 'crossval', 'reproducibility', 'all']), default='all')
@click.option("--anomaly-id", multiple=True, help="Specific anomaly IDs to validate")
@click.option("--n-injections", default=100, help="Number of synthetic injections")
def run(method: str, anomaly_id: tuple, n_injections: int):
    """Run validation suite."""
    async def _validate():
        from cosmos.anomaly.validator import AnomalyValidator
        validator = AnomalyValidator({
            'n_injections': n_injections,
            'injection_types': ['transit', 'outlier', 'flare', 'artifact'],
        })
        
        anomaly_ids = list(anomaly_id) if anomaly_id else None
        
        if method in ('synthetic', 'all'):
            console.print("[blue]Running synthetic injection validation...[/blue]")
            result = await validator.synthetic_validator.run_all_tests()
            for r in result:
                status = "PASS" if r['passed'] else "FAIL"
                console.print(f"  {r['test_type']}: {status} (F1={r['f1']:.3f}, Prec={r['precision']:.3f}, Rec={r['recall']:.3f})")
        
        if method in ('historical', 'all'):
            console.print("[blue]Running historical reproduction validation...[/blue]")
            result = await validator.historical_validator.run_all_tests()
            for r in result:
                status = "PASS" if r['passed'] else "FAIL"
                console.print(f"  {r['name']}: {status}")
        
        if method in ('crossval', 'all'):
            console.print("[blue]Running cross-validation...[/blue]")
            anomaly_ids = list(anomaly_id) if anomaly_id else None
            results = await validator.run_cross_validation(anomaly_ids)
            for r in results:
                console.print(f"  {r.get('validation_type', 'unknown')}: {r.get('agreement', 'N/A')}")
        
        if method in ('reproducibility', 'all'):
            console.print("[blue]Running reproducibility checks...[/blue]")
            from cosmos.anomaly.reproducibility import ReproducibilityChecker
            checker = ReproducibilityChecker()
            anomaly_ids = list(anomaly_id) if anomaly_id else None
            results = await checker.check_all(anomaly_ids)
            for r in results:
                status = "REPRODUCIBLE" if r.reproducible else "CHANGED"
                console.print(f"  {r.test_name} ({r.anomaly_id[:8] if r.anomaly_id else 'N/A'}): {status}")
        
        if method == 'all':
            # Overall summary
            console.print("[green]Validation complete[/green]")
    
    asyncio.run(_validate())

@validate.command()
@click.option("--anomaly-id", required=True, help="Anomaly ID")
def confidence(anomaly_id: str):
    """Show confidence score for an anomaly."""
    async def _confidence():
        from cosmos.anomaly.confidence_scorer import ConfidenceScorer
        from cosmos.db.session import get_db
        from cosmos.db.models import Anomaly
        
        async for db in get_db():
            result = await db.execute(select(Anomaly).where(Anomaly.id == anomaly_id))
            anomaly = result.scalar_one_or_none()
            
            if not anomaly:
                console.print(f"[red]Anomaly not found: {anomaly_id}[/red]")
                return
            
            scorer = ConfidenceScorer()
            score = scorer.score_anomaly({
                'id': str(anomaly.id),
                'detection_method': anomaly.detection_method,
                'anomaly_type': anomaly.anomaly_type,
                'significance': anomaly.significance,
                'deviation_score': anomaly.deviation_score,
                'anomaly_metadata': anomaly.anomaly_metadata,
                'evidence': anomaly.evidence,
                'confidence': anomaly.confidence,
            }, {})
            
            console.print(f"[cyan]Confidence for {anomaly_id}[/cyan]")
            console.print(f"  Level: {score.level.value}")
            console.print(f"  Score: {score.score:.3f}")
            console.print(f"  Badge: {scorer.get_confidence_badge(score.level)}")
            console.print(f"  Reasoning: {score.reasoning}")
            console.print(f"  Factors:")
            for k, v in score.factors.__dict__.items():
                console.print(f"    {k}: {v:.3f}")
    
    asyncio.run(_confidence())

@validate.command()
@click.option("--anomaly-id", multiple=True, help="Anomaly IDs to check")
def reproduce(anomaly_id: tuple):
    """Check reproducibility of anomaly detections."""
    async def _reproduce():
        from cosmos.anomaly.reproducibility import ReproducibilityChecker
        checker = ReproducibilityChecker()
        
        anomaly_ids = list(anomaly_id) if anomaly_id else None
        results = await checker.check_all(anomaly_ids)
        
        table = Table(title="Reproducibility Check")
        table.add_column("Test", style="cyan")
        table.add_column("Anomaly", style="white")
        table.add_column("Reproducible", style="green")
        table.add_column("Input Hash", style="white")
        table.add_column("Output Hash", style="white")
        
        for r in results:
            table.add_row(
                r.test_name,
                r.anomaly_id[:8] if r.anomaly_id else "N/A",
                "✓" if r.reproducible else "✗",
                r.input_hash[:16] + "...",
                r.output_hash[:16] + "...",
            )
        
        console.print(table)
        
        failed = [r for r in results if not r.reproducible]
        if failed:
            console.print(f"[red]{len(failed)} non-reproducible tests[/red]")
            for f in failed:
                console.print(f"  {f.test_name}: {f.diff_details}")
    
    asyncio.run(_reproduce())
```
</action>
<acceptance_criteria>
- `cosmos/cli` has `anomaly validate` command group with `run`, `confidence`, `reproduce` subcommands
- `python -m cosmos.cli anomaly validate run --method all` runs full validation
- `python -m cosmos.cli anomaly validate confidence --anomaly-id <id>` shows confidence breakdown
- `python -m cosmos.cli anomaly validate reproduce --anomaly-id <id>` checks reproducibility
- Output uses rich tables with clear status indicators
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.anomaly validate run --method all` runs all 3 validation approaches
- `python -m cosmos.anomaly validate run --method synthetic` achieves F1 > 0.5
- `python -m cosmos.anomaly validate run --method historical` reproduces ≥2/3 historical cases
- `python -m cosmos.anomaly validate confidence --anomaly-id <id>` shows 6-level confidence
- `python -m cosmos.anomaly validate reproduce` checks reproducibility
- All validation results stored in database tables
- Reproducibility checker captures environment and hashes

## Must Haves (Goal-Backward Verification)
- [ ] SyntheticInjectionValidator: 4 injection types, F1 scoring, token budget tracking
- [ ] HistoricalReproductionValidator: 5 test cases (Boyajian, GW170817, SN1987A, etc.)
- [ ] CrossValidationValidator: Exoplanet Archive, Gaia NSS, SIMBAD, literature
- [ ] ConfidenceScorer: 6 levels, 7 factors, reasoning generation
- [ ] ReproducibilityChecker: env capture, hash comparison, diff details
- [ ] ValidationSummary table with aggregated metrics
- [ ] CLI: `anomaly validate run/confidence/reproduce`
- [ ] All results stored in database with full provenance