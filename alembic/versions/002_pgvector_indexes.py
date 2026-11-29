"""002_pgvector_indexes - Create HNSW indexes and GIN indexes for JSONB columns.

Revision ID: 002_pgvector_indexes
Revises: 001_initial_schema
Create Date: 2026-11-30
"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '002_pgvector_indexes'
down_revision = '001_initial_schema'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # HNSW index on publications.embedding (3072-dim, text-embedding-3-large)
    # m=16, ef_construction=64, ef_search=100 (set at query time)
    op.execute("""
        CREATE INDEX ix_publications_embedding_hnsw 
        ON ingestion.publications 
        USING hnsw (embedding vector_cosine_ops) 
        WITH (m = 16, ef_construction = 64)
    """)
    
    # HNSW index on papers.embedding (if added later)
    # op.execute("""
    #     CREATE INDEX ix_papers_embedding_hnsw 
    #     ON literature.papers 
    #     USING hnsw (embedding vector_cosine_ops) 
    #     WITH (m = 16, ef_construction = 64)
    # """)
    
    # GIN indexes on JSONB columns for metadata filtering
    # PUBLIC schema
    op.create_index(
        "ix_sources_config_gin",
        "sources",
        ["config"],
        postgresql_using="gin",
        postgresql_ops={"config": "jsonb_path_ops"},
        schema="public",
    )
    
    op.create_index(
        "ix_agent_jobs_metadata_gin",
        "agent_jobs",
        ["metadata"],
        postgresql_using="gin",
        postgresql_ops={"metadata": "jsonb_path_ops"},
        schema="public",
    )
    
    op.create_index(
        "ix_reports_sections_gin",
        "reports",
        ["sections"],
        postgresql_using="gin",
        postgresql_ops={"sections": "jsonb_path_ops"},
        schema="public",
    )
    
    op.create_index(
        "ix_provenance_data_gin",
        "provenance",
        ["source_job_id", "source_record_id"],
        schema="public",
    )
    
    # INGESTION schema
    op.create_index(
        "ix_publications_raw_metadata_gin",
        "publications",
        ["raw_metadata"],
        postgresql_using="gin",
        postgresql_ops={"raw_metadata": "jsonb_path_ops"},
        schema="ingestion",
    )
    
    op.create_index(
        "ix_publications_structured_extraction_gin",
        "publications",
        ["structured_extraction"],
        postgresql_using="gin",
        postgresql_ops={"structured_extraction": "jsonb_path_ops"},
        schema="ingestion",
    )
    
    op.create_index(
        "ix_observations_metadata_gin",
        "observations",
        ["metadata"],
        postgresql_using="gin",
        postgresql_ops={"metadata": "jsonb_path_ops"},
        schema="ingestion",
    )
    
    # LITERATURE schema
    op.create_index(
        "ix_papers_findings_gin",
        "papers",
        ["findings"],
        postgresql_using="gin",
        postgresql_ops={"findings": "jsonb_path_ops"},
        schema="literature",
    )
    
    op.create_index(
        "ix_papers_numerical_results_gin",
        "papers",
        ["numerical_results"],
        postgresql_using="gin",
        postgresql_ops={"numerical_results": "jsonb_path_ops"},
        schema="literature",
    )
    
    op.create_index(
        "ix_papers_assumptions_gin",
        "papers",
        ["assumptions"],
        postgresql_using="gin",
        postgresql_ops={"assumptions": "jsonb_path_ops"},
        schema="literature",
    )
    
    op.create_index(
        "ix_papers_disagreements_gin",
        "papers",
        ["disagreements"],
        postgresql_using="gin",
        postgresql_ops={"disagreements": "jsonb_path_ops"},
        schema="literature",
    )
    
    op.create_index(
        "ix_papers_source_spans_gin",
        "papers",
        ["source_spans"],
        postgresql_using="gin",
        postgresql_ops={"source_spans": "jsonb_path_ops"},
        schema="literature",
    )
    
    op.create_index(
        "ix_claims_evidence_gin",
        "claims",
        ["evidence"],
        postgresql_using="gin",
        postgresql_ops={"evidence": "jsonb_path_ops"},
        schema="literature",
    )
    
    # ANOMALY schema
    op.create_index(
        "ix_anomalies_metadata_gin",
        "anomalies",
        ["metadata"],
        postgresql_using="gin",
        postgresql_ops={"metadata": "jsonb_path_ops"},
        schema="anomaly",
    )
    
    op.create_index(
        "ix_anomalies_evidence_gin",
        "anomalies",
        ["evidence"],
        postgresql_using="gin",
        postgresql_ops={"evidence": "jsonb_path_ops"},
        schema="anomaly",
    )
    
    op.create_index(
        "ix_correlations_metadata_gin",
        "correlations",
        ["metadata"],
        postgresql_using="gin",
        postgresql_ops={"metadata": "jsonb_path_ops"},
        schema="anomaly",
    )
    
    op.create_index(
        "ix_validations_result_gin",
        "validations",
        ["result"],
        postgresql_using="gin",
        postgresql_ops={"result": "jsonb_path_ops"},
        schema="anomaly",
    )
    
    # HYPOTHESIS schema
    op.create_index(
        "ix_hypotheses_supporting_evidence_gin",
        "hypotheses",
        ["supporting_evidence"],
        postgresql_using="gin",
        postgresql_ops={"supporting_evidence": "jsonb_path_ops"},
        schema="hypothesis",
    )
    
    op.create_index(
        "ix_hypotheses_contradicting_evidence_gin",
        "hypotheses",
        ["contradicting_evidence"],
        postgresql_using="gin",
        postgresql_ops={"contradicting_evidence": "jsonb_path_ops"},
        schema="hypothesis",
    )
    
    op.create_index(
        "ix_hypotheses_alternative_hypotheses_gin",
        "hypotheses",
        ["alternative_hypotheses"],
        postgresql_using="gin",
        postgresql_ops={"alternative_hypotheses": "jsonb_path_ops"},
        schema="hypothesis",
    )
    
    op.create_index(
        "ix_hypotheses_assumptions_gin",
        "hypotheses",
        ["assumptions"],
        postgresql_using="gin",
        postgresql_ops={"assumptions": "jsonb_path_ops"},
        schema="hypothesis",
    )
    
    op.create_index(
        "ix_hypotheses_falsifiable_predictions_gin",
        "hypotheses",
        ["falsifiable_predictions"],
        postgresql_using="gin",
        postgresql_ops={"falsifiable_predictions": "jsonb_path_ops"},
        schema="hypothesis",
    )
    
    op.create_index(
        "ix_hypotheses_required_datasets_gin",
        "hypotheses",
        ["required_datasets"],
        postgresql_using="gin",
        postgresql_ops={"required_datasets": "jsonb_path_ops"},
        schema="hypothesis",
    )
    
    op.create_index(
        "ix_hypotheses_recommended_methods_gin",
        "hypotheses",
        ["recommended_methods"],
        postgresql_using="gin",
        postgresql_ops={"recommended_methods": "jsonb_path_ops"},
        schema="hypothesis",
    )
    
    op.create_index(
        "ix_evidence_source_ref_gin",
        "evidence",
        ["source_ref"],
        schema="hypothesis",
    )


def downgrade() -> None:
    # Drop HNSW index
    op.drop_index("ix_publications_embedding_hnsw", table_name="publications", schema="ingestion")
    
    # Drop all GIN indexes
    op.drop_index("ix_sources_config_gin", table_name="sources", schema="public")
    op.drop_index("ix_agent_jobs_metadata_gin", table_name="agent_jobs", schema="public")
    op.drop_index("ix_reports_sections_gin", table_name="reports", schema="public")
    op.drop_index("ix_provenance_data_gin", table_name="provenance", schema="public")
    
    op.drop_index("ix_publications_raw_metadata_gin", table_name="publications", schema="ingestion")
    op.drop_index("ix_publications_structured_extraction_gin", table_name="publications", schema="ingestion")
    op.drop_index("ix_observations_metadata_gin", table_name="observations", schema="ingestion")
    
    op.drop_index("ix_papers_findings_gin", table_name="papers", schema="literature")
    op.drop_index("ix_papers_numerical_results_gin", table_name="papers", schema="literature")
    op.drop_index("ix_papers_assumptions_gin", table_name="papers", schema="literature")
    op.drop_index("ix_papers_disagreements_gin", table_name="papers", schema="literature")
    op.drop_index("ix_papers_source_spans_gin", table_name="papers", schema="literature")
    op.drop_index("ix_claims_evidence_gin", table_name="claims", schema="literature")
    
    op.drop_index("ix_anomalies_metadata_gin", table_name="anomalies", schema="anomaly")
    op.drop_index("ix_anomalies_evidence_gin", table_name="anomalies", schema="anomaly")
    op.drop_index("ix_correlations_metadata_gin", table_name="correlations", schema="anomaly")
    op.drop_index("ix_validations_result_gin", table_name="validations", schema="anomaly")
    
    op.drop_index("ix_hypotheses_supporting_evidence_gin", table_name="hypotheses", schema="hypothesis")
    op.drop_index("ix_hypotheses_contradicting_evidence_gin", table_name="hypotheses", schema="hypothesis")
    op.drop_index("ix_hypotheses_alternative_hypotheses_gin", table_name="hypotheses", schema="hypothesis")
    op.drop_index("ix_hypotheses_assumptions_gin", table_name="hypotheses", schema="hypothesis")
    op.drop_index("ix_hypotheses_falsifiable_predictions_gin", table_name="hypotheses", schema="hypothesis")
    op.drop_index("ix_hypotheses_required_datasets_gin", table_name="hypotheses", schema="hypothesis")
    op.drop_index("ix_hypotheses_recommended_methods_gin", table_name="hypotheses", schema="hypothesis")
    op.drop_index("ix_evidence_source_ref_gin", table_name="evidence", schema="hypothesis")