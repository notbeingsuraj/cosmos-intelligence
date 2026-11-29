"""001_initial_schema - Create all schemas, tables, and pgvector extension.

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision = '001_initial_schema'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create schemas
    for schema in ["ingestion", "literature", "anomaly", "hypothesis"]:
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    
    # Create pgvector extension
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    
    # =============================================================================
    # PUBLIC SCHEMA
    # =============================================================================
    
    op.create_table(
        "sources",
        sa.Column("id", sa.String(50), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("adapter_class", sa.String(200), nullable=False),
        sa.Column("rate_limit_rpm", sa.Integer(), default=1000),
        sa.Column("config", postgresql.JSONB(), nullable=False, default={}),
        sa.Column("enabled", sa.String(10), default="true"),
        sa.Column("last_sync", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="public",
    )
    
    op.create_table(
        "agent_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_type", sa.String(50), nullable=False),
        sa.Column("source_id", sa.String(50), sa.ForeignKey("public.sources.id"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("progress", sa.Integer(), default=0),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("tokens_used", sa.Integer(), default=0),
        sa.Column("api_calls", sa.Integer(), default=0),
        sa.Column("duration_seconds", sa.Integer(), default=0),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, default={}),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="public",
    )
    op.create_index("ix_agent_jobs_status", "agent_jobs", ["status"], schema="public")
    op.create_index("ix_agent_jobs_started_at", "agent_jobs", ["started_at"], schema="public")
    
    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("date", sa.DateTime(), nullable=False, unique=True),
        sa.Column("sections", postgresql.JSONB(), nullable=False),
        sa.Column("markdown_path", sa.String(500), nullable=False),
        sa.Column("json_path", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="public",
    )
    op.create_index("ix_reports_date", "reports", ["date"], schema="public")
    
    op.create_table(
        "provenance",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entity_type", sa.String(50), nullable=False),
        sa.Column("entity_id", sa.String(100), nullable=False),
        sa.Column("field_name", sa.String(100), nullable=False),
        sa.Column("provenance_type", sa.String(20), nullable=False),
        sa.Column("source_job_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.agent_jobs.id"), nullable=True),
        sa.Column("source_record_id", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="public",
    )
    op.create_index("ix_provenance_entity", "provenance", ["entity_type", "entity_id"], schema="public")
    op.create_index("ix_provenance_job", "provenance", ["source_job_id"], schema="public")
    
    op.create_table(
        "job_checkpoints",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_id", sa.String(100), nullable=False, index=True),
        sa.Column("phase", sa.String(50), nullable=False, index=True),
        sa.Column("progress", sa.String(10), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False, default={}),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        schema="public",
    )
    op.create_index("ix_job_checkpoints_job_id", "job_checkpoints", ["job_id"], schema="public")
    op.create_index("ix_job_checkpoints_phase", "job_checkpoints", ["phase"], schema="public")
    
    op.create_table(
        "token_usage",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("task", sa.String(50), nullable=False, index=True),
        sa.Column("usage_date", sa.DateTime(), nullable=False, default=sa.func.now(), index=True),
        sa.Column("tokens_used", sa.Integer(), nullable=False, default=0),
        sa.Column("calls_made", sa.Integer(), nullable=False, default=0),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        schema="public",
    )
    op.create_index("ix_token_usage_task_date", "token_usage", ["task", "usage_date"], schema="public")
    
    # =============================================================================
    # INGESTION SCHEMA
    # =============================================================================
    
    op.create_table(
        "publications",
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("source_id", sa.String(50), sa.ForeignKey("public.sources.id"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("authors", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("abstract", sa.Text(), nullable=True),
        sa.Column("categories", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("published_date", sa.DateTime(), nullable=False),
        sa.Column("doi", sa.String(100), nullable=True),
        sa.Column("url", sa.String(500), nullable=True),
        sa.Column("raw_metadata", postgresql.JSONB(), nullable=False, default={}),
        sa.Column("embedding", Vector(3072), nullable=True),
        sa.Column("structured_extraction", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="ingestion",
    )
    op.create_index("ix_publications_source_id", "publications", ["source_id"], schema="ingestion")
    op.create_index("ix_publications_published_date", "publications", ["published_date"], schema="ingestion")
    op.create_index("ix_publications_doi", "publications", ["doi"], schema="ingestion")
    
    # Observations table (will be partitioned in migration 003)
    op.create_table(
        "observations",
        sa.Column("id", sa.String(100), primary_key=True),
        sa.Column("source_id", sa.String(50), sa.ForeignKey("public.sources.id"), nullable=False),
        sa.Column("object_name", sa.String(200), nullable=True),
        sa.Column("coordinates", postgresql.JSONB(), nullable=True),
        sa.Column("observation_date", sa.DateTime(), nullable=False),
        sa.Column("instrument", sa.String(100), nullable=True),
        sa.Column("wavelength", sa.String(50), nullable=True),
        sa.Column("data_url", sa.String(500), nullable=True),
        sa.Column("raw_data_path", sa.String(500), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, default={}),
        sa.Column("processed", sa.String(10), default="false"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="ingestion",
    )
    op.create_index("ix_observations_source_id", "observations", ["source_id"], schema="ingestion")
    op.create_index("ix_observations_object_name", "observations", ["object_name"], schema="ingestion")
    op.create_index("ix_observations_observation_date", "observations", ["observation_date"], schema="ingestion")
    op.create_index("ix_observations_coordinates", "observations", ["coordinates"], postgresql_using="gin", schema="ingestion")
    
    # =============================================================================
    # LITERATURE SCHEMA
    # =============================================================================
    
    op.create_table(
        "papers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("publication_id", sa.String(100), sa.ForeignKey("ingestion.publications.id"), nullable=False),
        sa.Column("research_question", sa.Text(), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("findings", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("numerical_results", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("assumptions", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("disagreements", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("source_spans", postgresql.JSONB(), nullable=False, default={}),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="literature",
    )
    op.create_index("ix_papers_publication_id", "papers", ["publication_id"], schema="literature")
    
    op.create_table(
        "authors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("affiliation", sa.String(500), nullable=True),
        sa.Column("orcid", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="literature",
    )
    
    op.create_table(
        "citations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("citing_paper_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("literature.papers.id"), nullable=False),
        sa.Column("cited_paper_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("literature.papers.id"), nullable=False),
        sa.Column("citation_type", sa.String(50), nullable=True),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="literature",
    )
    op.create_index("ix_citations_citing", "citations", ["citing_paper_id"], schema="literature")
    op.create_index("ix_citations_cited", "citations", ["cited_paper_id"], schema="literature")
    
    op.create_table(
        "claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("paper_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("literature.papers.id"), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("confidence_level", sa.String(30), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="literature",
    )
    op.create_index("ix_claims_paper_id", "claims", ["paper_id"], schema="literature")
    op.create_index("ix_claims_confidence", "claims", ["confidence_level"], schema="literature")
    
    # =============================================================================
    # ANOMALY SCHEMA
    # =============================================================================
    
    op.create_table(
        "anomalies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("detection_method", sa.String(50), nullable=False),
        sa.Column("dataset_id", sa.String(100), nullable=False),
        sa.Column("object_name", sa.String(200), nullable=True),
        sa.Column("coordinates", postgresql.JSONB(), nullable=True),
        sa.Column("expected_value", postgresql.JSONB(), nullable=False),
        sa.Column("observed_value", postgresql.JSONB(), nullable=False),
        sa.Column("deviation_score", sa.String(50), nullable=False),
        sa.Column("significance", sa.String(50), nullable=False),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, default={}),
        sa.Column("status", sa.String(20), nullable=False, default="new"),
        sa.Column("confidence", sa.String(30), nullable=False, default="exploratory"),
        sa.Column("evidence", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        schema="anomaly",
    )
    op.create_index("ix_anomalies_detection_method", "anomalies", ["detection_method"], schema="anomaly")
    op.create_index("ix_anomalies_dataset_id", "anomalies", ["dataset_id"], schema="anomaly")
    op.create_index("ix_anomalies_object_name", "anomalies", ["object_name"], schema="anomaly")
    op.create_index("ix_anomalies_status", "anomalies", ["status"], schema="anomaly")
    op.create_index("ix_anomalies_confidence", "anomalies", ["confidence"], schema="anomaly")
    op.create_index("ix_anomalies_created_at", "anomalies", ["created_at"], schema="anomaly")
    
    op.create_table(
        "correlations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("anomaly_id_1", postgresql.UUID(as_uuid=True), sa.ForeignKey("anomaly.anomalies.id"), nullable=False),
        sa.Column("anomaly_id_2", postgresql.UUID(as_uuid=True), sa.ForeignKey("anomaly.anomalies.id"), nullable=False),
        sa.Column("correlation_type", sa.String(50), nullable=False),
        sa.Column("correlation_value", sa.String(50), nullable=False),
        sa.Column("p_value", sa.String(50), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, default={}),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="anomaly",
    )
    op.create_index("ix_correlations_anomaly_1", "correlations", ["anomaly_id_1"], schema="anomaly")
    op.create_index("ix_correlations_anomaly_2", "correlations", ["anomaly_id_2"], schema="anomaly")
    
    op.create_table(
        "validations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("anomaly_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("anomaly.anomalies.id"), nullable=False),
        sa.Column("validation_type", sa.String(50), nullable=False),
        sa.Column("test_data_path", sa.String(500), nullable=True),
        sa.Column("result", postgresql.JSONB(), nullable=False),
        sa.Column("passed", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="anomaly",
    )
    op.create_index("ix_validations_anomaly_id", "validations", ["anomaly_id"], schema="anomaly")
    op.create_index("ix_validations_type", "validations", ["validation_type"], schema="anomaly")
    
    # =============================================================================
    # HYPOTHESIS SCHEMA
    # =============================================================================
    
    op.create_table(
        "hypotheses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("anomaly_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("anomaly.anomalies.id"), nullable=True),
        sa.Column("research_question", sa.Text(), nullable=False),
        sa.Column("background", sa.Text(), nullable=False),
        sa.Column("proposed_explanation", sa.Text(), nullable=False),
        sa.Column("supporting_evidence", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("contradicting_evidence", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("alternative_hypotheses", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("assumptions", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("falsifiable_predictions", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("required_datasets", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("recommended_methods", postgresql.JSONB(), nullable=False, default=[]),
        sa.Column("confidence", sa.String(30), nullable=False, default="exploratory"),
        sa.Column("status", sa.String(20), nullable=False, default="proposed"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        schema="hypothesis",
    )
    op.create_index("ix_hypotheses_anomaly_id", "hypotheses", ["anomaly_id"], schema="hypothesis")
    op.create_index("ix_hypotheses_status", "hypotheses", ["status"], schema="hypothesis")
    op.create_index("ix_hypotheses_confidence", "hypotheses", ["confidence"], schema="hypothesis")
    
    op.create_table(
        "evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("hypothesis_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("hypothesis.hypotheses.id"), nullable=False),
        sa.Column("evidence_type", sa.String(50), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_ref", sa.String(500), nullable=True),
        sa.Column("strength", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema="hypothesis",
    )
    op.create_index("ix_evidence_hypothesis_id", "evidence", ["hypothesis_id"], schema="hypothesis")


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table("evidence", schema="hypothesis")
    op.drop_table("hypotheses", schema="hypothesis")
    
    op.drop_table("validations", schema="anomaly")
    op.drop_table("correlations", schema="anomaly")
    op.drop_table("anomalies", schema="anomaly")
    
    op.drop_table("claims", schema="literature")
    op.drop_table("citations", schema="literature")
    op.drop_table("authors", schema="literature")
    op.drop_table("papers", schema="literature")
    
    op.drop_table("observations", schema="ingestion")
    op.drop_table("publications", schema="ingestion")
    
    op.drop_table("token_usage", schema="public")
    op.drop_table("job_checkpoints", schema="public")
    op.drop_table("provenance", schema="public")
    op.drop_table("reports", schema="public")
    op.drop_table("agent_jobs", schema="public")
    op.drop_table("sources", schema="public")
    
    # Drop schemas
    for schema in ["hypothesis", "anomaly", "literature", "ingestion"]:
        op.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    
    # Drop pgvector extension
    op.execute("DROP EXTENSION IF EXISTS vector")