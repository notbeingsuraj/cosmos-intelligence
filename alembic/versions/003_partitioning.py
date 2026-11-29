"""003_partitioning - Convert observations table to monthly partitioned table.

Revision ID: 003_partitioning
Revises: 002_pgvector_indexes
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '003_partitioning'
down_revision = '002_pgvector_indexes'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Convert observations to partitioned table
    # First, create the partitioned table structure
    op.execute("""
        -- Create new partitioned table
        CREATE TABLE ingestion.observations_partitioned (
            id VARCHAR(100) NOT NULL,
            source_id VARCHAR(50) NOT NULL,
            object_name VARCHAR(200),
            coordinates JSONB,
            observation_date TIMESTAMP NOT NULL,
            instrument VARCHAR(100),
            wavelength VARCHAR(50),
            data_url VARCHAR(500),
            raw_data_path VARCHAR(500),
            metadata JSONB NOT NULL DEFAULT '{}',
            processed VARCHAR(10) DEFAULT 'false',
            created_at TIMESTAMP NOT NULL DEFAULT NOW(),
            PRIMARY KEY (id, observation_date)
        ) PARTITION BY RANGE (observation_date)
    """)
    
    # Create monthly partitions for 2024-2026 (24 months)
    # Format: ingestion.observations_YYYY_MM
    partitions = [
        ("2024_01", "2024-01-01", "2024-02-01"),
        ("2024_02", "2024-02-01", "2024-03-01"),
        ("2024_03", "2024-03-01", "2024-04-01"),
        ("2024_04", "2024-04-01", "2024-05-01"),
        ("2024_05", "2024-05-01", "2024-06-01"),
        ("2024_06", "2024-06-01", "2024-07-01"),
        ("2024_07", "2024-07-01", "2024-08-01"),
        ("2024_08", "2024-08-01", "2024-09-01"),
        ("2024_09", "2024-09-01", "2024-10-01"),
        ("2024_10", "2024-10-01", "2024-11-01"),
        ("2024_11", "2024-11-01", "2024-12-01"),
        ("2024_12", "2024-12-01", "2025-01-01"),
        ("2025_01", "2025-01-01", "2025-02-01"),
        ("2025_02", "2025-02-01", "2025-03-01"),
        ("2025_03", "2025-03-01", "2025-04-01"),
        ("2025_04", "2025-04-01", "2025-05-01"),
        ("2025_05", "2025-05-01", "2025-06-01"),
        ("2025_06", "2025-06-01", "2025-07-01"),
        ("2025_07", "2025-07-01", "2025-08-01"),
        ("2025_08", "2025-08-01", "2025-09-01"),
        ("2025_09", "2025-09-01", "2025-10-01"),
        ("2025_10", "2025-10-01", "2025-11-01"),
        ("2025_11", "2025-11-01", "2025-12-01"),
        ("2025_12", "2025-12-01", "2026-01-01"),
        ("2026_01", "2026-01-01", "2026-02-01"),
        ("2026_02", "2026-02-01", "2026-03-01"),
        ("2026_03", "2026-03-01", "2026-04-01"),
        ("2026_04", "2026-04-01", "2026-05-01"),
        ("2026_05", "2026-05-01", "2026-06-01"),
        ("2026_06", "2026-06-01", "2026-07-01"),
        ("2026_07", "2026-07-01", "2026-08-01"),
        ("2026_08", "2026-08-01", "2026-09-01"),
        ("2026_09", "2026-09-01", "2026-10-01"),
        ("2026_10", "2026-10-01", "2026-11-01"),
        ("2026_11", "2026-11-01", "2026-12-01"),
        ("2026_12", "2026-12-01", "2027-01-01"),
    ]
    
    for partition_name, start_date, end_date in partitions:
        op.execute(f"""
            CREATE TABLE ingestion.observations_{partition_name} 
            PARTITION OF ingestion.observations_partitioned
            FOR VALUES FROM ('{start_date}') TO ('{end_date}')
        """)
        # Add local index on observation_date for each partition
        op.execute(f"""
            CREATE INDEX ix_observations_{partition_name}_date 
            ON ingestion.observations_{partition_name} (observation_date)
        """)
    
    # Create default partition for any dates outside the range
    op.execute("""
        CREATE TABLE ingestion.observations_default 
        PARTITION OF ingestion.observations_partitioned DEFAULT
    """)
    
    # Copy data from old table to new partitioned table
    op.execute("""
        INSERT INTO ingestion.observations_partitioned 
        SELECT * FROM ingestion.observations
    """)
    
    # Drop old table and rename partitioned table
    op.drop_table("observations", schema="ingestion")
    op.execute("ALTER TABLE ingestion.observations_partitioned RENAME TO observations")
    
    # Recreate indexes on the partitioned table (they're now local to each partition)
    # The local indexes on each partition were created above
    # We need a global index for cross-partition queries on source_id, object_name
    op.execute("""
        CREATE INDEX ix_observations_source_id 
        ON ingestion.observations (source_id)
    """)
    op.execute("""
        CREATE INDEX ix_observations_object_name 
        ON ingestion.observations (object_name)
    """)
    op.execute("""
        CREATE INDEX ix_observations_coordinates 
        ON ingestion.observations (coordinates) 
        USING gin
    """)
    op.execute("""
        CREATE INDEX ix_observations_metadata 
        ON ingestion.observations (metadata) 
        USING gin (metadata jsonb_path_ops)
    """)


def downgrade() -> None:
    # Drop partitioned table and recreate non-partitioned version
    op.drop_table("observations", schema="ingestion")
    
    # Drop all partitions
    for year in [2024, 2025, 2026]:
        for month in range(1, 13):
            partition_name = f"{year}_{month:02d}"
            op.execute(f"DROP TABLE IF EXISTS ingestion.observations_{partition_name}")
    op.execute("DROP TABLE IF EXISTS ingestion.observations_default")
    
    # Recreate non-partitioned observations table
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
    op.create_index("ix_observations_metadata", "observations", ["metadata"], postgresql_using="gin", postgresql_ops={"metadata": "jsonb_path_ops"}, schema="ingestion")