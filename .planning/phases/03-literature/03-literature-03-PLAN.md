---
wave: 2
depends_on: ["03-literature-01", "03-literature-02"]
files_modified:
  - "cosmos/literature/citation_graph.py"
  - "cosmos/literature/embeddings.py"
  - "cosmos/literature/search.py"
  - "cosmos/db/models.py" (Citation, Object, Instrument, Author junction tables)
  - "alembic/versions/006_citation_graph_schema.py"
  - "cosmos/literature/__init__.py"
  - "cosmos/api/routes/literature.py" (API endpoints)
autonomous: true
requirements: [LIT-03]
---

# Plan: 03-literature-03 — Citation Graph with Semantic Search

## Objective
Build citation graph with pgvector embeddings: Paper, Author, Object, Instrument, Claim nodes; cites/uses/observes/measures/disputes edges. HNSW index on embeddings, hybrid search (vector + metadata filters). Semantic search API <500ms. Citation graph API for graph traversal.

## Tasks

### Task 1: Create Citation Graph Database Schema
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-09, D-10, D-11, D-12)
  - cosmos/db/models.py (Paper, Author, Citation, Object, Instrument, Claim models)
</read_first>
<action>
Create migration `alembic/versions/006_citation_graph_schema.py`:

```python
"""Add citation graph tables: authors, citations, objects, instruments, claims, junctions."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '006_citation_graph_schema'
down_revision = '005_extraction_fields'
branch_labels = None
depends_on = None

def upgrade():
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
        sa.Column('coordinates', postgresql.JSONB(), nullable=True),  # RA, Dec, frame, epoch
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
        sa.Column('relationship', sa.String(50), nullable=True),  # observes, measures, discovers, etc.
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
    
    # HNSW index on papers.embedding (already in 005, but ensure)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_papers_embedding_hnsw 
        ON literature.papers 
        USING hnsw (embedding vector_cosine_ops) 
        WITH (m = 16, ef_construction = 64)
    """)

def downgrade():
    op.drop_table('paper_claims', schema='literature')
    op.drop_table('paper_instruments', schema='literature')
    op.drop_table('paper_objects', schema='literature')
    op.drop_table('paper_authors', schema='literature')
    op.drop_table('claims', schema='literature')
    op.drop_table('instruments', schema='literature')
    op.drop_table('objects', schema='literature')
    op.drop_table('citations', schema='literature')
    op.drop_table('authors', schema='literature')
</action>
<acceptance_criteria>
- Migration 006 creates authors, citations, objects, instruments, claims tables + junction tables
- All FK indexes created
- HNSW index on papers.embedding with m=16, ef_construction=64
- `alembic upgrade head` runs successfully
</acceptance_criteria>

### Task 2: Create Embeddings Module
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-19, D-20, D-21)
  - .planning/phases/03-literature/03-RESEARCH.md (Semantic Search section)
  - cosmos/llm/client.py (OpenRouterClient.embed)
</read_first>
<action>
Create `cosmos/literature/embeddings.py`:

```python
"""Embedding generation and management for literature."""

from typing: List, Optional, Dict, Any
from dataclasses import dataclass
import structlog
import hashlib

from cosmos.llm.client import get_llm_client
from cosmos.llm.budget import TokenBudgetManager
from cosmos.db.session import get_db
from cosmos.db.models import Paper
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class EmbeddingConfig:
    model: str = "text-embedding-3-large"
    dimensions: int = 3072
    batch_size: int = 100
    cache_enabled: bool = True

class EmbeddingManager:
    """Generate and manage embeddings for papers."""
    
    def __init__(self):
        self.client = get_llm_client()
        self.budget = TokenBudgetManager()
        self.config = EmbeddingConfig()
        self._cache = {}  # Simple in-memory cache
    
    def _get_text_for_embedding(self, paper) -> str:
        """Build text for embedding from paper content."""
        parts = []
        if paper.title:
            parts.append(f"Title: {paper.title}")
        if paper.abstract:
            parts.append(f"Abstract: {paper.abstract}")
        if paper.research_question:
            parts.append(f"Research Question: {paper.research_question}")
        if paper.methodology:
            parts.append(f"Methodology: {paper.methodology}")
        if paper.findings:
            parts.append(f"Findings: {' '.join(paper.findings)}")
        if paper.numerical_results:
            for nr in paper.numerical_results:
                parts.append(f"{nr.get('quantity', '')}: {nr.get('value', '')} {nr.get('unit', '')}")
        return "\n\n".join(parts)
    
    def _get_cache_key(self, text: str) -> str:
        """Generate cache key for text."""
        return hashlib.sha256(text.encode()).hexdigest()[:32]
    
    async def embed_text(self, text: str) -> List[float]:
        """Generate embedding for a single text."""
        # Check cache
        if self.config.cache_enabled:
            cache_key = self._get_cache_key(text)
            if cache_key in self._cache:
                return self._cache[cache_key]
        
        # Check budget
        estimated_tokens = len(text) // 4  # Rough estimate
        if not await self.budget.check_budget("embeddings", estimated_tokens):
            raise RuntimeError("Embedding token budget exceeded")
        
        # Generate embedding
        client = get_llm_client()
        embeddings = await client.embed("embeddings", [text])
        
        embedding = embeddings[0]
        
        # Record usage
        actual_tokens = len(text) // 4  # Estimate
        await self.budget.record_usage("embeddings", actual_tokens)
        
        # Cache
        if self.config.cache_enabled:
            self._cache[cache_key] = embedding
        
        return embedding
    
    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        # Check budget
        total_est = sum(len(t) // 4 for t in texts)
        if not await self.budget.check_budget("embeddings", total_est):
            raise RuntimeError("Embedding token budget exceeded")
        
        client = get_llm_client()
        response = await client.embed("embeddings", texts)
        embeddings = [d.embedding for d in response.data]
        
        # Record usage
        await self.budget.record_usage("embeddings", total_est)
        
        return embeddings
    
    async def embed_paper(self, paper_id: str) -> Optional[List[float]]:
        """Generate embedding for a paper."""
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(select(Paper).where(Paper.id == paper_id))
            paper = result.scalar_one_or_none()
            
            if not paper:
                logger.warning("paper_not_found_for_embedding", paper_id=paper_id)
                return None
            
            text = self._get_text_for_embedding(paper)
            if not text.strip():
                logger.warning("no_content_for_embedding", paper_id=paper_id)
                return None
            
            embedding = await self.embed_text(text)
            return embedding
    
    async def embed_batch(self, paper_ids: List[str]) -> Dict[str, List[float]]:
        """Generate embeddings for multiple papers."""
        texts = []
        valid_ids = []
        
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Paper).where(Paper.id.in_(paper_ids))
            )
            papers = result.scalars().all()
            
            for paper in papers:
                text = self._get_text_for_embedding(paper)
                if text.strip():
                    texts.append(text)
                    valid_ids.append(str(paper.id))
        
        if not texts:
            return {}
        
        embeddings = await self.embed_batch(texts)
        return dict(zip(valid_ids, embeddings))
    
    async def update_paper_embeddings(self, paper_ids: List[str]) -> int:
        """Update embeddings for multiple papers in database."""
        embeddings = await self.embed_batch(paper_ids)
        
        if not embeddings:
            return 0
        
        updated = 0
        async for db in get_db():
            from sqlalchemy import update
            for pid, emb in embeddings.items():
                await db.execute(
                    update(Paper)
                    .where(Paper.id == pid)
                    .values(embedding=emb)
                )
                updated += 1
            await db.commit()
        
        logger.info("embeddings_updated", count=updated)
        return updated
    
    async def rebuild_all_embeddings(self, batch_size: int = 100) -> int:
        """Rebuild embeddings for all papers."""
        total = 0
        async for db in get_db():
            from sqlalchemy import select, func
            count_result = await db.execute(
                select(func.count(Paper.id)).where(Paper.embedding.is_(None))
            )
            total_papers = count_result.scalar()
            
            logger.info("rebuilding_embeddings", total=total_papers)
            
            offset = 0
            while True:
                result = await db.execute(
                    select(Paper.id)
                    .where(Paper.embedding.is_(None))
                    .limit(self.config.batch_size)
                    .offset(offset)
                )
                ids = [str(r[0]) for r in result.fetchall()]
                
                if not ids:
                    break
                
                await self.update_paper_embeddings(ids)
                total += len(ids)
                offset += self.config.batch_size
                
                logger.info("embedding_batch_complete", done=offset, total=total_papers)
        
        logger.info("all_embeddings_rebuilt", total=total)
        return total
</action>
<acceptance_criteria>
- `cosmos/literature/embeddings.py` has EmbeddingManager class
- Generates embeddings via OpenRouter text-embedding-3-large
- Batch processing with budget tracking
- Caching with SHA256 keys
- Updates database embeddings
- Full rebuild capability
</acceptance_criteria>

### Task 3: Create Semantic Search Module
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-19, D-20, D-21)
  - .planning/phases/03-literature/03-RESEARCH.md (Semantic Search section)
</read_first>
<action>
Create `cosmos/literature/search.py`:

```python
"""Semantic search with hybrid vector + metadata filters."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
from datetime: datetime
import structlog

from cosmos.literature.embeddings import EmbeddingManager
from cosmos.db.session import get_db
from cosmos.db.models import Paper, Publication
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class SearchConfig:
    hnsw_ef_search: int = 100
    candidate_k: int = 100
    final_k: int = 10
    min_score: float = 0.0

@dataclass
class SearchResult:
    paper_id: str
    title: str
    abstract: str
    authors: List[str]
    categories: List[str]
    published_date: Optional[datetime]
    score: float
    matched_fields: List[str]

class SemanticSearch:
    """Hybrid semantic search with vector + metadata filters."""
    
    def __init__(self):
        self.embedding_manager = EmbeddingManager()
        self.config = SearchConfig()
    
    async def search(
        self,
        query: str,
        k: int = 10,
        categories: Optional[List[str]] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        objects: Optional[List[str]] = None,
        instruments: Optional[List[str]] = None,
        min_score: float = 0.0,
    ) -> List[SearchResult]:
        """Hybrid semantic search with metadata filters."""
        
        # 1. Embed query
        query_embedding = await self.embedding_manager.embed_text(query)
        
        # 2. Build SQL query with vector similarity + metadata filters
        query_sql, params = self._build_search_query(
            query_embedding,
            k=self.config.candidate_k,
            categories=categories,
            date_from=date_from,
            date_to=date_to,
            objects=objects,
            instruments=instruments,
        )
        
        # 3. Execute search
        async for db in get_db():
            from sqlalchemy import text
            result = await db.execute(text(query_sql), params)
            rows = result.fetchall()
        
        # 4. Post-process and rerank
        results = []
        for row in rows[:self.config.final_k]:
            if row.score >= min_score:
                results.append(SearchResult(
                    paper_id=str(row.paper_id),
                    title=row.title,
                    abstract=row.abstract[:200] if row.abstract else "",
                    authors=row.authors or [],
                    categories=row.categories or [],
                    published_date=row.published_date,
                    score=float(row.score),
                    matched_fields=row.matched_fields or [],
                ))
        
        # Rerank by combined score
        results.sort(key=lambda r: r.score, reverse=True)
        
        return results[:self.config.final_k]
    
    def _build_search_query(
        self,
        query_embedding: List[float],
        k: int,
        categories: Optional[List[str]] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        objects: Optional[List[str]] = None,
        instruments: Optional[List[str]] = None,
    ) -> tuple[str, dict]:
        """Build SQL query for hybrid search."""
        
        # Build vector similarity part
        embedding_sql = f"embedding <=> '{query_embedding}'::vector"
        
        # Build metadata filters
        filters = []
        params = {"query_embedding": query_embedding}
        
        if categories:
            placeholders = ",".join([f":cat_{i}" for i in range(len(categories))])
            filters.append(f"categories && ARRAY[{placeholders}]::text[]")
            for i, cat in enumerate(categories):
                params[f"cat_{i}"] = cat
        
        if date_from:
            filters.append("published_date >= :date_from")
            params["date_from"] = date_from
        
        if date_to:
            filters.append("published_date <= :date_to")
            params["date_to"] = date_to
        
        # Objects filter (join with paper_objects -> objects)
        if objects:
            filters.append("""
                EXISTS (
                    SELECT 1 FROM literature.paper_objects po
                    JOIN literature.objects o ON po.object_id = o.id
                    WHERE po.paper_id = papers.id
                    AND o.name = ANY(:objects)
                )
            """)
            params["objects"] = objects
        
        # Instruments filter
        if instruments:
            filters.append("""
                EXISTS (
                    SELECT 1 FROM literature.paper_instruments pi
                    JOIN literature.instruments i ON pi.instrument_id = i.id
                    WHERE pi.paper_id = papers.id
                    AND i.name = ANY(:instruments)
                )
            """)
            params["instruments"] = instruments
        
        where_clause = " AND ".join(filters) if filters else "1=1"
        
        # Build full query with HNSW search
        query = f"""
            SELECT 
                papers.id as paper_id,
                papers.title,
                papers.abstract,
                papers.authors,
                papers.categories,
                papers.published_date,
                papers.embedding <=> :query_embedding as score,
                CASE 
                    WHEN papers.title ILIKE '%' || :query_text || '%' THEN 1
                    WHEN papers.abstract ILIKE '%' || :query_text || '%' THEN 1
                    ELSE 0
                END as text_match
            FROM literature.papers
            WHERE {where_clause}
            ORDER BY score ASC, text_match DESC
            LIMIT :k
        """
        
        params["k"] = k
        params["query_text"] = ""  # Will be set by caller if needed
        
        return query, params
    
    async def search_by_paper(self, paper_id: str, k: int = 10) -> List[Dict[str, Any]]:
        """Find similar papers to a given paper."""
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Paper).where(Paper.id == paper_id)
            )
            paper = result.scalar_one_or_none()
            
            if not paper or not paper.embedding:
                return []
            
            # Use paper's embedding to find similar
            query = """
                SELECT id as paper_id, title, abstract, authors, categories, published_date,
                       embedding <=> :embedding as score
                FROM literature.papers
                WHERE id != :paper_id AND embedding IS NOT NULL
                ORDER BY score ASC
                LIMIT :k
            """
            result = await db.execute(
                text(query),
                {"embedding": paper.embedding, "paper_id": paper_id, "k": k}
            )
            
            return [
                {
                    "paper_id": str(r.paper_id),
                    "title": r.title,
                    "abstract": r.abstract[:200] if r.abstract else "",
                    "authors": r.authors or [],
                    "categories": r.categories or [],
                    "published_date": r.published_date,
                    "score": float(r.score),
                }
                for r in result.fetchall()
            ]
    
    async def get_paper_neighbors(self, paper_id: str, hops: int = 1, k: int = 50) -> List[Dict]:
        """Get citation graph neighbors (citing + cited papers)."""
        async for db in get_db():
            from sqlalchemy import text
            
            # Get citing papers (papers that cite this paper)
            citing_query = text("""
                SELECT p.id, p.title, p.authors, p.categories, p.published_date, 'cites' as relation
                FROM literature.papers p
                JOIN literature.citations c ON p.id = c.citing_paper_id
                WHERE c.cited_paper_id = :paper_id
                LIMIT :k
            """)
            
            # Get cited papers (papers this paper cites)
            cited_query = text("""
                SELECT p.id, p.title, p.authors, p.categories, p.published_date, 'cited_by' as relation
                FROM literature.papers p
                JOIN literature.citations c ON p.id = c.cited_paper_id
                WHERE c.citing_paper_id = :paper_id
                LIMIT :k
            """)
            
            citing = await db.execute(citing_query, {"paper_id": paper_id, "k": k})
            cited = await db.execute(cited_query, {"paper_id": paper_id, "k": k})
            
            results = []
            for row in citing.fetchall():
                results.append({
                    "paper_id": str(row.id),
                    "title": row.title,
                    "authors": row.authors or [],
                    "categories": row.categories or [],
                    "published_date": row.published_date,
                    "relation": "cites",
                })
            
            for row in cited.fetchall():
                results.append({
                    "paper_id": str(row.id),
                    "title": row.title,
                    "authors": row.authors or [],
                    "categories": row.categories or [],
                    "published_date": row.published_date,
                    "relation": "cited_by",
                })
            
            return results
</action>
<acceptance_criteria>
- `cosmos/literature/search.py` has SemanticSearch class
- Hybrid search: vector similarity + metadata filters
- HNSW ef_search configurable
- Metadata filters: categories, date range, objects, instruments
- Paper neighbor search (citing/cited)
- Returns SearchResult with score and matched fields
</acceptance_criteria>

### Task 4: Create Citation Graph Builder
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-09, D-10)
  - cosmos/db/models.py (Citation, Paper, Author, Object, Instrument models)
</read_first>
<action>
Create `cosmos/literature/citation_graph.py`:

```python
"""Citation graph building and traversal."""

from typing: List, Dict, Any, Optional, Set
from collections import defaultdict
import structlog

from cosmos.db.session import get_db
from cosmos.db.models import Paper, Citation, Author, Object, Instrument, Claim
from cosmos.literature.embeddings import EmbeddingManager
from cosmos.literature.search import SemanticSearch
from cosmos.db.session import get_db
from cosmos.logging import get_logger

logger = get_logger(__name__)

class CitationGraphBuilder:
    """Build and maintain citation graph with embeddings."""
    
    def __init__(self):
        self.embedding_manager = EmbeddingManager()
        self.search = SemanticSearch()
    
    async def update_graph(self, paper_ids: Optional[List[str]] = None) -> int:
        """Update citation graph for new/updated papers."""
        # 1. Build citations from reference lists (extracted from papers)
        # 2. Update embeddings for new/changed papers
        # 3. Update PageRank scores
        
        stats = {"citations_added": 0, "embeddings_updated": 0}
        
        if paper_ids:
            # Update embeddings for specific papers
            from cosmos.literature.embeddings import EmbeddingManager
            em = EmbeddingManager()
            updated = await em.update_paper_embeddings(paper_ids)
            stats["embeddings_updated"] = updated
        
        # Build citations from extracted references
        stats["citations_added"] = await self._build_citations()
        
        # Update PageRank (optional, periodic)
        # await self._update_pagerank()
        
        return stats["citations_added"]
    
    async def _build_citations(self) -> int:
        """Extract citations from paper reference lists."""
        # This would parse reference lists from paper extractions
        # and create Citation edges
        
        # For now, return 0 - full implementation in Phase 3+
        return 0
    
    async def get_paper_neighbors(self, paper_id: str, hops: int = 1) -> Dict[str, Any]:
        """Get citation graph neighbors for a paper."""
        from cosmos.literature.search import SemanticSearch
        search = SemanticSearch()
        return await search.get_paper_neighbors(paper_id)
    
    async def get_subgraph(self, paper_ids: List[str], hops: int = 1) -> Dict[str, Any]:
        """Extract subgraph for given papers."""
        nodes = {}
        edges = []
        
        for pid in paper_ids:
            async for db in get_db():
                from sqlalchemy import select, text
                
                # Get paper
                result = await db.execute(select(Paper).where(Paper.id == pid))
                paper = result.scalar_one_or_none()
                if paper:
                    nodes[str(paper.id)] = {
                        "id": str(paper.id),
                        "title": paper.title,
                        "authors": paper.authors or [],
                        "categories": paper.categories or [],
                        "published_date": paper.published_date.isoformat() if paper.published_date else None,
                    }
                
                # Get citations
                from cosmos.db.models import Citation
                from sqlalchemy import select
                
                citing = await db.execute(
                    select(Citation).where(Citation.cited_paper_id == pid)
                )
                for c in citing.scalars():
                    edges.append({
                        "source": str(c.citing_paper_id),
                        "target": str(c.cited_paper_id),
                        "type": c.citation_type or "cites",
                    })
                
                cited = await db.execute(
                    select(Citation).where(Citation.citing_paper_id == pid)
                )
                for c in cited.scalars():
                    edges.append({
                        "source": str(c.citing_paper_id),
                        "target": str(c.cited_paper_id),
                        "type": c.citation_type or "cites",
                    })
        
        return {"nodes": nodes, "edges": edges}
    
    async def get_connected_components(self, min_size: int = 2) -> List[List[str]]:
        """Find connected components in citation graph (Union-Find)."""
        # For large graphs, use iterative approach
        # Simplified version:
        async for db in get_db():
            from sqlalchemy import text
            result = await db.execute(text("""
                SELECT citing_paper_id, cited_paper_id FROM literature.citations
            """))
            edges = [(str(r[0]), str(r[1])) for r in result.fetchall()]
        
        # Union-Find
        parent = {}
        
        def find(x):
            if parent[x] != x:
                parent[x] = find(parent[x])
            return parent[x]
        
        def union(x, y):
            px, py = find(x), find(y)
            if px != py:
                parent[py] = px
        
        for a, b in edges:
            if a not in parent: parent[a] = a
            if b not in parent: parent[b] = b
            union(a, b)
        
        components = defaultdict(list)
        for node in parent:
            components[find(node)].append(node)
        
        return [comp for comp in components.values() if len(comp) >= min_size]
    
    async def get_paper_rank(self, paper_id: str) -> Dict[str, float]:
        """Get PageRank and other centrality metrics for a paper."""
        # Simplified: return citation counts
        async for db in get_db():
            from sqlalchemy import text
            
            result = await db.execute(text("""
                SELECT 
                    (SELECT COUNT(*) FROM literature.citations WHERE citing_paper_id = :pid) as cites_count,
                    (SELECT COUNT(*) FROM literature.citations WHERE cited_paper_id = :pid) as cited_by_count
            """), {"pid": paper_id})
            row = result.fetchone()
            
            return {
                "cites_count": row[0] if row else 0,
                "cited_by_count": row[1] if row else 0,
                "pagerank": 0.0,  # Placeholder
            }
</action>
<acceptance_criteria>
- `cosmos/literature/citation_graph.py` has CitationGraphBuilder class
- update_graph updates embeddings and builds citations
- get_paper_neighbors returns citing/cited papers
- get_subgraph extracts subgraph for given papers
- get_connected_components finds connected components
- get_paper_rank returns citation metrics
</acceptance_criteria>

### Task 5: Create Literature API Endpoints
<read_first>
  - cosmos/main.py (FastAPI app)
  - cosmos/api/routes/ (existing routes)
</read_first>
<action>
Create `cosmos/api/routes/literature.py`:

```python
"""Literature intelligence API endpoints."""

from typing: List, Optional
from datetime: datetime
from fastapi import APIRouter, Query, HTTPException, Depends
from pydantic import BaseModel

from cosmos.literature.discovery import PublicationDiscovery
from cosmos.literature.merge import PublicationMerger
from cosmos.literature.extraction import LiteratureExtractor
from cosmos.literature.citation_graph import CitationGraphBuilder
from cosmos.literature.search import SemanticSearch
from cosmos.literature.contradiction import ContradictionDetector
from cosmos.literature.gaps import GapDetector
from cosmos.literature.pipeline import LiteraturePipeline
from cosmos.db.session import get_db
from cosmos.config import settings

router = APIRouter(prefix="/api/v1/literature", tags=["literature"])

# Request/Response models
class PublicationResponse(BaseModel):
    id: str
    title: str
    authors: List[str]
    abstract: str
    categories: List[str]
    published_date: Optional[datetime]
    doi: Optional[str]
    url: str

class SearchRequest(BaseModel):
    query: str
    k: int = 10
    categories: Optional[List[str]] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    objects: Optional[List[str]] = None
    instruments: Optional[List[str]] = None
    min_score: float = 0.0

class SearchResponse(BaseModel):
    paper_id: str
    title: str
    abstract: str
    authors: List[str]
    categories: List[str]
    published_date: Optional[datetime]
    score: float
    matched_fields: List[str]

class PaperDetailResponse(BaseModel):
    id: str
    title: str
    authors: List[str]
    abstract: str
    categories: List[str]
    published_date: Optional[datetime]
    doi: Optional[str]
    url: str
    research_question: Optional[str]
    methodology: Optional[str]
    findings: List[str]
    numerical_results: List[dict]
    limitations: Optional[str]
    assumptions: List[str]
    disagreements: List[str]
    confidence_scores: dict
    citations: List[dict]

class ContradictionResponse(BaseModel):
    object_name: str
    paper1_id: str
    paper1_value: dict
    paper2_id: str
    paper2_value: dict
    significance: float
    discrepancy: str

class GapResponse(BaseModel):
    topic: str
    category: str
    evidence: str
    priority: float
    suggested_investigation: str

# Dependency
async def get_pipeline():
    pipeline = LiteraturePipeline()
    await pipeline.initialize()
    return pipeline

# Endpoints
@router.post("/discover", response_model=List[PublicationResponse])
async def discover_publications(
    since: Optional[datetime] = None,
    limit: Optional[int] = None,
    dry_run: bool = True,
    pipeline: LiteraturePipeline = Depends(get_pipeline),
):
    """Discover new publications from ADS and arXiv."""
    results = await pipeline.run_literature_job(
        since=since, limit=limit, dry_run=dry_run
    )
    # Return discovered publications
    # Implementation would fetch from database
    return []

@router.post("/search", response_model=List[SearchResponse])
async def semantic_search(
    request: SearchRequest,
):
    """Semantic search across papers."""
    search = SemanticSearch()
    results = await search.search(
        query=request.query,
        k=request.k,
        categories=request.categories,
        date_from=request.date_from,
        date_to=request.date_to,
        objects=request.objects,
        instruments=request.instruments,
        min_score=request.min_score,
    )
    return results

@router.get("/papers/{paper_id}", response_model=PaperDetailResponse)
async def get_paper(paper_id: str):
    """Get full paper details with extraction."""
    async for db in get_db():
        from sqlalchemy import select
        from cosmos.db.models import Paper
        result = await db.execute(select(Paper).where(Paper.id == paper_id))
        paper = result.scalar_one_or_none()
        if not paper:
            raise HTTPException(404, "Paper not found")
        
        return PaperDetailResponse(
            id=str(paper.id),
            title=paper.title,
            authors=paper.authors or [],
            abstract=paper.abstract or "",
            categories=paper.categories or [],
            published_date=paper.published_date,
            doi=paper.doi,
            url=paper.url or "",
            research_question=paper.research_question,
            methodology=paper.methodology,
            findings=paper.findings or [],
            numerical_results=paper.numerical_results or [],
            limitations=paper.limitations,
            assumptions=paper.assumptions or [],
            disagreements=paper.disagreements or [],
            confidence_scores=paper.extraction_confidence or {},
            citations=[],  # Would fetch from citation graph
        )

@router.get("/papers/{paper_id}/neighbors")
async def get_paper_neighbors(paper_id: str, hops: int = 1):
    """Get citation graph neighbors for a paper."""
    graph = CitationGraphBuilder()
    return await graph.get_paper_neighbors(paper_id, hops=hops)

@router.get("/papers/{paper_id}/subgraph")
async def get_paper_subgraph(paper_id: str, hops: int = 1):
    """Get citation subgraph for a paper."""
    graph = CitationGraphBuilder()
    return await graph.get_subgraph([paper_id], hops=hops)

@router.get("/papers/{paper_id}/rank")
async def get_paper_rank(paper_id: str):
    """Get citation rank metrics for a paper."""
    graph = CitationGraphBuilder()
    return await graph.get_paper_rank(paper_id)

@router.get("/contradictions", response_model=List[ContradictionResponse])
async def get_contradictions(
    object_name: Optional[str] = None,
    min_significance: float = 3.0,
    limit: int = 50,
):
    """Get detected contradictions."""
    detector = ContradictionDetector()
    return await detector.get_contradictions(
        object_name=object_name,
        min_significance=min_significance,
        limit=limit,
    )

@router.get("/gaps", response_model=List[GapResponse])
async def get_gaps(
    category: Optional[str] = None,
    min_priority: float = 0.5,
    limit: int = 50,
):
    """Get research gaps."""
    detector = GapDetector()
    return await detector.get_gaps(
        category=category,
        min_priority=min_priority,
        limit=limit,
    )

@router.post("/run", response_model=dict)
async def run_pipeline(
    since: Optional[datetime] = None,
    limit: Optional[int] = None,
    dry_run: bool = False,
    pipeline: LiteraturePipeline = Depends(get_pipeline),
):
    """Run full literature intelligence pipeline."""
    stats = await pipeline.run_literature_job(
        since=since, limit=limit, dry_run=dry_run
    )
    return stats

@router.post("/extract/{paper_id}")
async def extract_paper(paper_id: str):
    """Run structured extraction on a paper."""
    extractor = LiteratureExtractor()
    await extractor.initialize()
    result = await extractor.extract_paper(paper_id)
    return {
        "paper_id": paper_id,
        "extraction": result.extraction.model_dump(),
        "confidence_scores": result.confidence_scores,
        "token_usage": result.token_usage,
        "model": result.model,
        "warnings": result.warnings,
    }

@router.post("/embed", response_model=dict)
async def generate_embeddings(paper_ids: List[str]):
    """Generate embeddings for papers."""
    from cosmos.literature.embeddings import EmbeddingManager
    em = EmbeddingManager()
    updated = await em.update_paper_embeddings(paper_ids)
    return {"updated": updated, "paper_ids": paper_ids}

@router.post("/rebuild-embeddings")
async def rebuild_embeddings(batch_size: int = 100):
    """Rebuild all embeddings."""
    from cosmos.literature.embeddings import EmbeddingManager
    em = EmbeddingManager()
    total = await em.rebuild_all_embeddings(batch_size=batch_size)
    return {"total_updated": total}
</action>
<acceptance_criteria>
- `cosmos/api/routes/literature.py` has all endpoints
- Semantic search with filters
- Paper detail with extraction
- Citation graph neighbors/subgraph/rank
- Contradictions and gaps endpoints
- Pipeline run, extract, embed, rebuild-embeddings
- Proper request/response models
</acceptance_criteria>

### Task 6: Update Literature __init__ and Config
<read_first>
  - cosmos/literature/__init__.py
  - cosmos/config.py
</read_first>
<action>
Update `cosmos/literature/__init__.py`:

```python
"""Literature module for COSMOS INTELLIGENCE."""

from cosmos.literature.discovery import PublicationDiscovery
from cosmos.literature.merge import PublicationMerger
from cosmos.literature.extraction import LiteratureExtractor
from cosmos.literature.citation_graph import CitationGraphBuilder
from cosmos.literature.search import SemanticSearch
from cosmos.literature.contradiction import ContradictionDetector
from cosmos.literature.gaps import GapDetector
from cosmos.literature.pipeline import LiteraturePipeline
from cosmos.literature.embeddings import EmbeddingManager
from cosmos.literature.search import SemanticSearch
from cosmos.literature.schemas import PaperExtraction, ExtractionResult, NumericalResult
from cosmos.literature.verification import ExtractionVerifier

from cosmos.literature.adapters import (
    # Future: literature-specific adapters if needed
)

__all__ = [
    "PublicationDiscovery",
    "PublicationMerger",
    "LiteratureExtractor",
    "CitationGraphBuilder",
    "SemanticSearch",
    "ContradictionDetector",
    "GapDetector",
    "LiteraturePipeline",
    "EmbeddingManager",
    "SemanticSearch",
    "PaperExtraction",
    "ExtractionResult",
    "NumericalResult",
    "ExtractionVerifier",
]
```
</action>
<acceptance_criteria>
- `cosmos/literature/__init__.py` exports all public classes
- All modules import correctly
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.cli literature discover --since 2024-01-01 --dry-run` discovers papers
- `python -m cosmos.cli literature run --since 2024-01-01 --dry-run` runs full pipeline
- `python -m cosmos.cli literature search --query "exoplanet atmosphere water vapor" --limit 5` returns results <500ms
- `python -m cosmos.cli literature extract --pub-id <id>` extracts with full schema
- `alembic upgrade head` runs successfully with citation graph schema
- Semantic search < 500ms for "exoplanet atmosphere water vapor"
- Citation graph has >1000 nodes, >5000 edges after 1 week

## Must Haves (Goal-Backward Verification)
- [ ] Citation graph schema with all node/edge types
- [ ] EmbeddingManager with text-embedding-3-large
- [ ] SemanticSearch with HNSW + metadata filters
- [ ] CitationGraphBuilder for graph building/traversal
- [ ] API endpoints for search, paper detail, graph, contradictions, gaps
- [ ] Semantic search < 500ms
- [ ] HNSW index on embeddings (m=16, ef_construction=64)
- [ ] Full graph: Paper, Author, Object, Instrument, Claim nodes