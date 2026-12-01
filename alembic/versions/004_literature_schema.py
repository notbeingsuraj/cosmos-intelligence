"""Create literature schema with Paper, Author, Citation, Object, Instrument, Claim tables."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '004_literature_schema'
down_revision = '003_partitioning'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create literature schema
    op.execute("CREATE SCHEMA IF NOT EXISTS literature")
    
    # Papers table
    op.create_table(
        'papers',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('publication_id', sa.String(100), sa.ForeignKey('ingestion.publications.id'), nullable=False, unique=True),
        sa.Column('research_question', sa.Text(), nullable=True),
        sa.Column('methodology', sa.Text(), nullable=True),
        sa.Column('findings', postgresql.JSONB(), nullable=False, default=[]),
        sa.Column('numerical_results', postgresql.JSONB(), nullable=False, default=[]),
        sa.Column('limitations', sa.Text(), nullable=True),
        sa.Column('assumptions', postgresql.JSONB(), nullable=False, default=[]),
        sa.Column('disagreements', postgresql.JSONB(), nullable=False, default=[]),
        sa.Column('source_spans', postgresql.JSONB(), nullable=False, default={}),
        sa.Column('extraction_confidence', postgresql.JSONB(), nullable=False, default={}),
        sa.Column('embedding', postgresql.VECTOR(3072), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        schema='literature',
    )
    op.create_index('ix_papers_publication_id', 'papers', ['publication_id'], schema='literature')
    op.create_index('ix_papers_embedding', 'papers', ['embedding'], postgresql_using='hnsw', 
                    postgresql_with={'m': 16, 'ef_construction': 64}, schema='literature')
    op.create_index('ix_papers_embedding_hnsw', 'papers', ['embedding'], 
                    postgresql_using='hnsw', postgresql_with={'m': 16, 'ef_construction': 64}, schema='literature')
    
    # Authors table
    op.create_table(
        'authors',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('affiliation', sa.String(500), nullable=True),
        sa.Column('orcid', sa.String(50), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='literature',
    )
    op.create_index('ix_authors_name', 'authors', ['name'], schema='literature')
    op.create_index('ix_authors_orcid', 'authors', ['orcid'], schema='literature')
    
    # Citations table
    op.create_table(
        'citations',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('citing_paper_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('cited_paper_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('citation_type', sa.String(50), nullable=True),
        sa.Column('context', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='literature',
    )
    op.create_index('ix_citations_citing', 'citations', ['citing_paper_id'], schema='literature')
    op.create_index('ix_citations_cited', 'citations', ['cited_paper_id'], schema='literature')
    
    # Objects table
    op.create_table(
        'objects',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('coordinates', postgresql.JSONB(), nullable=True),
        sa.Column('aliases', postgresql.JSONB(), nullable=False, default=[]),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='literature',
    )
    op.create_index('ix_objects_name', 'objects', ['name'], schema='literature')
    op.create_index('ix_objects_coordinates', 'objects', ['coordinates'], postgresql_using='gin', schema='literature')
    
    # Instruments table
    op.create_table(
        'instruments',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('wavelength', sa.String(100), nullable=True),
        sa.Column('facility', sa.String(200), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='literature',
    )
    op.create_index('ix_instruments_name', 'instruments', ['name'], schema='literature')
    
    # Claims table
    op.create_table(
        'claims',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('paper_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('object_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.objects.id'), nullable=True),
        sa.Column('claim_text', sa.Text(), nullable=False),
        sa.Column('confidence_level', sa.String(30), nullable=False),
        sa.Column('evidence', postgresql.JSONB(), nullable=False, default=[]),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='literature',
    )
    op.create_index('ix_claims_paper_id', 'claims', ['paper_id'], schema='literature')
    op.create_index('ix_claims_object_id', 'claims', ['object_id'], schema='literature')
    
    # Junction tables
    op.create_table(
        'paper_authors',
        sa.Column('paper_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('author_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.authors.id'), nullable=False),
        sa.Column('author_order', sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint('paper_id', 'author_id'),
        schema='literature',
    )
    
    op.create_table(
        'paper_objects',
        sa.Column('paper_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('object_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.objects.id'), nullable=False),
        sa.Column('relationship', sa.String(50), nullable=True),
        sa.PrimaryKeyConstraint('paper_id', 'object_id'),
        schema='literature',
    )
    
    op.create_table(
        'paper_instruments',
        sa.Column('paper_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('instrument_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.instruments.id'), nullable=False),
        sa.PrimaryKeyConstraint('paper_id', 'instrument_id'),
        schema='literature',
    )
    
    op.create_table(
        'paper_claims',
        sa.Column('paper_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('claim_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.claims.id'), nullable=False),
        sa.PrimaryKeyConstraint('paper_id', 'claim_id'),
        schema='literature',
    )
    
    # HNSW index on papers.embedding
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_papers_embedding_hnsw 
        ON literature.papers 
        USING hnsw (embedding vector_cosine_ops) 
        WITH (m = 16, ef_construction = 64)
    """)


def downgrade() -> None:
    op.drop_table('paper_claims', schema='literature')
    op.drop_table('paper_instruments', schema='literature')
    op.drop_table('paper_objects', schema='literature')
    op.drop_table('paper_authors', schema='literature')
    op.drop_table('claims', schema='literature')
    op.drop_table('instruments', schema='literature')
    op.drop_table('objects', schema='literature')
    op.drop_table('citations', schema='literature')
    op.drop_table('authors', schema='literature')
    op.drop_table('papers', schema='literature')
    op.execute("DROP SCHEMA IF EXISTS literature CASCADE")