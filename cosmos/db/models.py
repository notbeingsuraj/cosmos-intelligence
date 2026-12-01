"""SQLAlchemy models for COSMOS INTELLIGENCE.

Domain-separated schemas:
- public: sources, agent_jobs, reports, provenance
- ingestion: publications, observations
- literature: papers, authors, citations, claims
- anomaly: anomalies, correlations, validations
- hypothesis: hypotheses, evidence, predictions
"""

from datetime import datetime
from typing import Optional
from uuid import uuid4

from pgvector.sqlalchemy import Vector
import sqlalchemy as sa
from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


# =============================================================================
# PUBLIC SCHEMA
# =============================================================================

class Source(Base):
    """External data sources (NASA ADS, arXiv, Exoplanet Archive, etc.)"""
    __tablename__ = "sources"
    __table_args__ = {"schema": "public"}

    id = Column(String(50), primary_key=True)  # e.g., "nasa_ads", "arxiv"
    name = Column(String(200), nullable=False)
    adapter_class = Column(String(200), nullable=False)
    rate_limit_rpm = Column(Integer, default=1000)
    config = Column(JSON, nullable=False, default={})
    enabled = Column(String(10), default="true")  # "true"/"false" for SQLite compat
    last_sync = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class AgentJob(Base):
    """Scheduled and ad-hoc job executions"""
    __tablename__ = "agent_jobs"
    __table_args__ = (
        Index("ix_agent_jobs_status", "status"),
        Index("ix_agent_jobs_started_at", "started_at"),
        {"schema": "public"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    job_type = Column(String(50), nullable=False)  # ingestion, literature, anomaly, hypothesis, report
    source_id = Column(String(50), ForeignKey("public.sources.id"), nullable=True)
    status = Column(String(20), nullable=False)  # pending, running, completed, failed, retrying
    progress = Column(Integer, default=0)  # 0-100
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    error = Column(Text, nullable=True)
    tokens_used = Column(Integer, default=0)
    api_calls = Column(Integer, default=0)
    duration_seconds = Column(Integer, default=0)
    job_metadata = Column(JSON, nullable=False, default={})
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class Report(Base):
    """Daily research intelligence reports"""
    __tablename__ = "reports"
    __table_args__ = (
        Index("ix_reports_date", "date"),
        {"schema": "public"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    date = Column(DateTime, nullable=False, unique=True)  # Report date (Asia/Kolkata)
    sections = Column(JSON, nullable=False)  # All 9 sections as structured data
    markdown_path = Column(String(500), nullable=False)
    json_path = Column(String(500), nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class Provenance(Base):
    """Field-level provenance tracking"""
    __tablename__ = "provenance"
    __table_args__ = (
        Index("ix_provenance_entity", "entity_type", "entity_id"),
        Index("ix_provenance_job", "source_job_id"),
        {"schema": "public"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    entity_type = Column(String(50), nullable=False)  # publication, observation, anomaly, hypothesis
    entity_id = Column(String(100), nullable=False)
    field_name = Column(String(100), nullable=False)
    provenance_type = Column(String(20), nullable=False)  # identified, discovered, verified, user_provided, inferred
    source_job_id = Column(PG_UUID(as_uuid=True), ForeignKey("public.agent_jobs.id"), nullable=True)
    source_record_id = Column(String(100), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


# =============================================================================
# INGESTION SCHEMA
# =============================================================================

class Publication(Base):
    """Scientific publications from ADS, arXiv, etc."""
    __tablename__ = "publications"
    __table_args__ = (
        Index("ix_publications_source_id", "source_id"),
        Index("ix_publications_published_date", "published_date"),
        Index("ix_publications_doi", "doi"),
        {"schema": "ingestion"},
    )

    id = Column(String(100), primary_key=True)  # DOI, arXiv ID, or ADS bibcode
    source_id = Column(String(50), ForeignKey("public.sources.id"), nullable=False)
    title = Column(Text, nullable=False)
    authors = Column(JSON, nullable=False, default=[])
    abstract = Column(Text, nullable=True)
    categories = Column(JSON, nullable=False, default=[])
    published_date = Column(DateTime, nullable=False)
    doi = Column(String(100), nullable=True)
    url = Column(String(500), nullable=True)
    raw_metadata = Column(JSON, nullable=False, default={})
    embedding = Column(Vector(3072), nullable=True)  # text-embedding-3-large
    structured_extraction = Column(JSON, nullable=True)  # LLM output
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class Observation(Base):
    """Astronomical observations from observatories"""
    __tablename__ = "observations"
    __table_args__ = (
        Index("ix_observations_source_id", "source_id"),
        Index("ix_observations_object_name", "object_name"),
        Index("ix_observations_observation_date", "observation_date"),
        Index("ix_observations_coordinates", "coordinates", postgresql_using="gin"),
        {"schema": "ingestion"},
    )

    id = Column(String(100), primary_key=True)  # Source-specific ID
    source_id = Column(String(50), ForeignKey("public.sources.id"), nullable=False)
    object_name = Column(String(200), nullable=True)
    coordinates = Column(JSON, nullable=True)  # RA, Dec, frame, epoch
    observation_date = Column(DateTime, nullable=False)
    instrument = Column(String(100), nullable=True)
    wavelength = Column(String(50), nullable=True)  # optical, X-ray, radio, etc.
    data_url = Column(String(500), nullable=True)
    raw_data_path = Column(String(500), nullable=True)  # Path to preserved raw file
    obs_metadata = Column(JSON, nullable=False, default={})
    processed = Column(String(10), default="false")  # "true"/"false"
    created_at = Column(DateTime, nullable=False, server_default=func.now())


# =============================================================================
# LITERATURE SCHEMA
# =============================================================================

class Paper(Base):
    """Structured paper analysis from LLM extraction"""
    __tablename__ = "papers"
    __table_args__ = (
        Index("ix_papers_publication_id", "publication_id"),
        Index("ix_papers_embedding", "embedding", postgresql_using="hnsw", postgresql_with={"m": 16, "ef_construction": 64}),
        {"schema": "literature"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    publication_id = Column(String(100), ForeignKey("ingestion.publications.id"), nullable=False)
    research_question = Column(Text, nullable=True)
    methodology = Column(Text, nullable=True)
    findings = Column(JSON, nullable=False, default=[])
    numerical_results = Column(JSON, nullable=False, default=[])
    limitations = Column(Text, nullable=True)
    assumptions = Column(JSON, nullable=False, default=[])
    disagreements = Column(JSON, nullable=False, default=[])
    source_spans = Column(JSON, nullable=False, default={})  # char offsets in source
    extraction_confidence = Column(JSON, nullable=False, default={})
    embedding = Column(Vector(3072), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class Author(Base):
    """Paper authors"""
    __tablename__ = "authors"
    __table_args__ = {"schema": "literature"}

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False)
    affiliation = Column(String(500), nullable=True)
    orcid = Column(String(50), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class Citation(Base):
    """Citation graph edges"""
    __tablename__ = "citations"
    __table_args__ = (
        Index("ix_citations_citing", "citing_paper_id"),
        Index("ix_citations_cited", "cited_paper_id"),
        {"schema": "literature"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    citing_paper_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    cited_paper_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    citation_type = Column(String(50), nullable=True)  # cites, uses, observes, measures, disputes
    context = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class Object(Base):
    """Astronomical objects"""
    __tablename__ = "objects"
    __table_args__ = (
        Index("ix_objects_name", "name"),
        Index("ix_objects_coordinates", "coordinates", postgresql_using="gin"),
        {"schema": "literature"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False)
    coordinates = Column(JSON, nullable=True)  # RA, Dec, frame, epoch
    aliases = Column(JSON, nullable=False, default=[])
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class Instrument(Base):
    """Scientific instruments"""
    __tablename__ = "instruments"
    __table_args__ = (
        Index("ix_instruments_name", "name"),
        {"schema": "literature"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False)
    wavelength = Column(String(100), nullable=True)
    facility = Column(String(200), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class Claim(Base):
    """Scientific claims extracted from papers"""
    __tablename__ = "claims"
    __table_args__ = (
        Index("ix_claims_paper_id", "paper_id"),
        Index("ix_claims_object_id", "object_id"),
        Index("ix_claims_confidence", "confidence_level"),
        {"schema": "literature"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    paper_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    object_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.objects.id"), nullable=True)
    claim_text = Column(Text, nullable=False)
    confidence_level = Column(String(30), nullable=False)  # established, strongly_supported, preliminary, exploratory, speculative, rejected
    evidence = Column(JSON, nullable=False, default=[])
    created_at = Column(DateTime, nullable=False, server_default=func.now())


# Junction tables for many-to-many relationships

class PaperAuthor(Base):
    """Many-to-many: Paper <-> Author"""
    __tablename__ = "paper_authors"
    __table_args__ = (
        sa.PrimaryKeyConstraint("paper_id", "author_id"),
        {"schema": "literature"},
    )

    paper_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    author_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.authors.id"), nullable=False)
    author_order = Column(Integer, nullable=True)


class PaperObject(Base):
    """Many-to-many: Paper <-> Object"""
    __tablename__ = "paper_objects"
    __table_args__ = (
        sa.PrimaryKeyConstraint("paper_id", "object_id"),
        {"schema": "literature"},
    )

    paper_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    object_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.objects.id"), nullable=False)
    relationship = Column(String(50), nullable=True)  # observes, measures, discovers, etc.


class PaperInstrument(Base):
    """Many-to-many: Paper <-> Instrument"""
    __tablename__ = "paper_instruments"
    __table_args__ = (
        sa.PrimaryKeyConstraint("paper_id", "instrument_id"),
        {"schema": "literature"},
    )

    paper_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    instrument_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.instruments.id"), nullable=False)


class PaperClaim(Base):
    """Many-to-many: Paper <-> Claim"""
    __tablename__ = "paper_claims"
    __table_args__ = (
        sa.PrimaryKeyConstraint("paper_id", "claim_id"),
        {"schema": "literature"},
    )

    paper_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    claim_id = Column(PG_UUID(as_uuid=True), ForeignKey("literature.claims.id"), nullable=False)


# =============================================================================
# ANOMALY SCHEMA
# =============================================================================

class Anomaly(Base):
    """Detected anomalies"""
    __tablename__ = "anomalies"
    __table_args__ = (
        Index("ix_anomalies_detection_method", "detection_method"),
        Index("ix_anomalies_dataset_id", "dataset_id"),
        Index("ix_anomalies_object_name", "object_name"),
        Index("ix_anomalies_status", "status"),
        Index("ix_anomalies_confidence", "confidence"),
        Index("ix_anomalies_created_at", "created_at"),
        {"schema": "anomaly"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    detection_method = Column(String(50), nullable=False)  # isolation_forest, change_point, dbscan, etc.
    dataset_id = Column(String(100), nullable=False)  # FK to Observation or Dataset
    object_name = Column(String(200), nullable=True)
    coordinates = Column(JSON, nullable=True)
    expected_value = Column(JSON, nullable=False)  # Statistical baseline
    observed_value = Column(JSON, nullable=False)  # Actual measurement
    deviation_score = Column(String(50), nullable=False)  # Z-score, p-value, anomaly score
    significance = Column(String(50), nullable=False)  # Statistical significance
    anomaly_metadata = Column(JSON, nullable=False, default={})  # Method-specific params
    status = Column(String(20), nullable=False, default="new")  # new, investigating, verified, rejected, known
    confidence = Column(String(30), nullable=False, default="exploratory")  # established, strongly_supported, preliminary, exploratory, speculative, rejected
    evidence = Column(JSON, nullable=False, default=[])  # Links to supporting publications, datasets
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class Correlation(Base):
    """Cross-dataset correlations"""
    __tablename__ = "correlations"
    __table_args__ = (
        Index("ix_correlations_anomaly_1", "anomaly_id_1"),
        Index("ix_correlations_anomaly_2", "anomaly_id_2"),
        {"schema": "anomaly"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    anomaly_id_1 = Column(PG_UUID(as_uuid=True), ForeignKey("anomaly.anomalies.id"), nullable=False)
    anomaly_id_2 = Column(PG_UUID(as_uuid=True), ForeignKey("anomaly.anomalies.id"), nullable=False)
    correlation_type = Column(String(50), nullable=False)  # temporal, spatial, physical
    correlation_value = Column(String(50), nullable=False)
    p_value = Column(String(50), nullable=True)
    correlation_metadata = Column(JSON, nullable=False, default={})
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class Validation(Base):
    """Anomaly validation results"""
    __tablename__ = "validations"
    __table_args__ = (
        Index("ix_validations_anomaly_id", "anomaly_id"),
        Index("ix_validations_type", "validation_type"),
        {"schema": "anomaly"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    anomaly_id = Column(PG_UUID(as_uuid=True), ForeignKey("anomaly.anomalies.id"), nullable=False)
    validation_type = Column(String(50), nullable=False)  # synthetic_injection, historical_reproduction, cross_validation
    test_data_path = Column(String(500), nullable=True)
    result = Column(JSON, nullable=False)
    passed = Column(String(10), nullable=False)  # "true"/"false"
    created_at = Column(DateTime, nullable=False, server_default=func.now())


# =============================================================================
# HYPOTHESIS SCHEMA
# =============================================================================

class Hypothesis(Base):
    """Generated research hypotheses"""
    __tablename__ = "hypotheses"
    __table_args__ = (
        Index("ix_hypotheses_anomaly_id", "anomaly_id"),
        Index("ix_hypotheses_status", "status"),
        Index("ix_hypotheses_confidence", "confidence"),
        {"schema": "hypothesis"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    anomaly_id = Column(PG_UUID(as_uuid=True), ForeignKey("anomaly.anomalies.id"), nullable=True)
    research_question = Column(Text, nullable=False)
    background = Column(Text, nullable=False)
    proposed_explanation = Column(Text, nullable=False)
    supporting_evidence = Column(JSON, nullable=False, default=[])
    contradicting_evidence = Column(JSON, nullable=False, default=[])
    alternative_hypotheses = Column(JSON, nullable=False, default=[])
    assumptions = Column(JSON, nullable=False, default=[])
    falsifiable_predictions = Column(JSON, nullable=False, default=[])
    required_datasets = Column(JSON, nullable=False, default=[])
    recommended_methods = Column(JSON, nullable=False, default=[])
    confidence = Column(String(30), nullable=False, default="exploratory")
    status = Column(String(20), nullable=False, default="proposed")  # proposed, testing, supported, refuted, archived
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class Evidence(Base):
    """Evidence linked to hypotheses"""
    __tablename__ = "evidence"
    __table_args__ = (
        Index("ix_evidence_hypothesis_id", "hypothesis_id"),
        {"schema": "hypothesis"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    hypothesis_id = Column(PG_UUID(as_uuid=True), ForeignKey("hypothesis.hypotheses.id"), nullable=False)
    evidence_type = Column(String(50), nullable=False)  # observation, publication, theoretical, statistical
    description = Column(Text, nullable=False)
    source_ref = Column(String(500), nullable=True)  # Link to source
    strength = Column(String(20), nullable=False)  # strong, moderate, weak
    created_at = Column(DateTime, nullable=False, server_default=func.now())


# =============================================================================
# CHECKPOINT SCHEMA (for scheduler)
# =============================================================================

class Checkpoint(Base):
    """Job checkpoints for resume capability"""
    __tablename__ = "job_checkpoints"
    __table_args__ = (
        Index("ix_job_checkpoints_job_id", "job_id"),
        Index("ix_job_checkpoints_phase", "phase"),
        {"schema": "public"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    job_id = Column(String(100), nullable=False, index=True)
    phase = Column(String(50), nullable=False, index=True)
    progress = Column(String(10), nullable=False)  # "0-100" or "-1" for failed
    data = Column(JSON, nullable=False, default={})
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


# =============================================================================
# TOKEN USAGE SCHEMA (for budget tracking)
# =============================================================================

class TokenUsage(Base):
    """Daily token usage per task"""
    __tablename__ = "token_usage"
    __table_args__ = (
        Index("ix_token_usage_task_date", "task", "usage_date"),
        {"schema": "public"},
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    task = Column(String(50), nullable=False, index=True)  # extraction, hypothesis, report, embeddings
    usage_date = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    tokens_used = Column(Integer, nullable=False, default=0)
    calls_made = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())