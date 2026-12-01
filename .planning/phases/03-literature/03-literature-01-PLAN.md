---
wave: 1
depends_on: []
files_modified:
  - "cosmos/literature/__init__.py"
  - "cosmos/literature/discovery.py"
  - "cosmos/literature/parsers.py"
  - "cosmos/literature/pipeline.py"
  - "cosmos/db/models.py" (add Paper, Author, Citation, Claim tables)
  - "alembic/versions/004_literature_schema.py"
  - "cosmos/config.py" (add literature settings)
  - "cosmos/cli.py" (add literature commands)
autonomous: true
requirements: [LIT-01, LIT-02]
---

# Plan: 03-literature-01 — Publication Discovery

## Objective
Implement daily publication discovery from NASA ADS, arXiv, Crossref, and Semantic Scholar. Merge results by DOI/arXiv ID, deduplicate with content hash, and store in unified Publication model with provenance tracking.

## Tasks

### Task 1: Create Literature Database Models and Migrations
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-01, D-02, D-03, D-04)
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-01, D-02, D-03 - adapter framework)
  - cosmos/db/models.py (existing Publication, Source models)
</read_first>
<action>
Add to `cosmos/db/models.py` the literature models:

```python
class Paper(Base):
    __tablename__ = "papers"
    __table_args__ = {"schema": "literature"}
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    publication_id = Column(String(100), ForeignKey("ingestion.publications.id"), nullable=False, unique=True)
    research_question = Column(Text, nullable=True)
    methodology = Column(Text, nullable=True)
    findings = Column(JSONB, nullable=False, default=[])
    numerical_results = Column(JSONB, nullable=False, default=[])
    limitations = Column(Text, nullable=True)
    assumptions = Column(JSONB, nullable=False, default=[])
    disagreements = Column(JSONB, nullable=False, default=[])
    source_spans = Column(JSONB, nullable=False, default={})  # field -> {start, end}
    extraction_confidence = Column(JSONB, nullable=False, default={})  # field -> 0.0-1.0
    embedding = Column(Vector(3072), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

class Author(Base):
    __tablename__ = "authors"
    __table_args__ = {"schema": "literature"}
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False)
    affiliation = Column(String(500), nullable=True)
    orcid = Column(String(50), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())

class Citation(Base):
    __tablename__ = "citations"
    __table_args__ = (
        Index("ix_citations_citing", "citing_paper_id"),
        Index("ix_citations_cited", "cited_paper_id"),
        {"schema": "literature"},
    )
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    citing_paper_id = Column(UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    cited_paper_id = Column(UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    citation_type = Column(String(50), nullable=True)  # cites, uses, observes, measures, disputes
    context = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())

class Object(Base):
    __tablename__ = "objects"
    __table_args__ = {"schema": "literature"}
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False)
    coordinates = Column(JSONB, nullable=True)  # RA, Dec, frame, epoch
    aliases = Column(JSONB, nullable=False, default=[])
    created_at = Column(DateTime, nullable=False, server_default=func.now())

class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = {"schema": "literature"}
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False)
    wavelength = Column(String(100), nullable=True)
    facility = Column(String(200), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())

class Claim(Base):
    __tablename__ = "claims"
    __table_args__ = (
        Index("ix_claims_paper_id", "paper_id"),
        Index("ix_claims_object_id", "object_id"),
        {"schema": "literature"},
    )
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    paper_id = Column(UUID(as_uuid=True), ForeignKey("literature.papers.id"), nullable=False)
    object_id = Column(UUID(as_uuid=True), ForeignKey("literature.objects.id"), nullable=True)
    claim_text = Column(Text, nullable=False)
    confidence_level = Column(String(30), nullable=False)  # established, strongly_supported, preliminary, exploratory, speculative, rejected
    evidence = Column(JSONB, nullable=False, default=[])
    created_at = Column(DateTime, nullable=False, server_default=func.now())
```

Create migration `alembic/versions/004_literature_schema.py`:
- Create literature schema
- Create all tables above with proper indexes
- Add HNSW index on papers.embedding (m=16, ef_construction=64)
- GIN indexes on JSONB columns
</action>
<acceptance_criteria>
- `cosmos/db/models.py` has Paper, Author, Citation, Object, Instrument, Claim models
- `alembic/versions/004_literature_schema.py` creates literature schema with all tables
- `alembic upgrade head` runs successfully
- Tables have proper indexes: HNSW on embedding, GIN on JSONB, FK indexes
</acceptance_criteria>

### Task 2: Create Publication Discovery Module
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-01, D-02, D-03, D-04)
  - cosmos/ingestion/adapters/nasa_ads.py (ADS adapter pattern)
  - cosmos/ingestion/adapters/arxiv.py (arXiv adapter pattern)
  - cosmos/ingestion/base.py (AbstractBaseAdapter)
</read_first>
<action>
Create `cosmos/literature/discovery.py`:

```python
"""Publication discovery from ADS, arXiv, Crossref, Semantic Scholar."""

from datetime import datetime
from typing: AsyncIterator, Optional, List, Dict, Any
from dataclasses import dataclass
import httpx
import asyncio
import structlog

from cosmos.ingestion.adapters.nasa_ads import NasaAdsAdapter
from cosmos.ingestion.adapters.arxiv import ArxivAdapter
from cosmos.ingestion.registry import create_adapter
from cosmos.ingestion.protocol import SourceMetadata
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class DiscoveredPublication:
    source_id: str
    record_id: str
    title: str
    authors: List[str]
    abstract: str
    categories: List[str]
    published_date: Optional[datetime]
    doi: Optional[str]
    arxiv_id: Optional[str]
    url: str
    raw_metadata: Dict[str, Any]

class PublicationDiscovery:
    """Discovers new publications from multiple sources."""
    
    def __init__(self):
        self.ads_adapter = None
        self.arxiv_adapter = None
    
    async def initialize(self):
        """Initialize adapters."""
        self.ads_adapter = await create_adapter("nasa_ads", {"rate_limit_rpm": 500})
        self.arxiv_adapter = await create_adapter("arxiv", {})
    
    async def discover_new_publications(
        self,
        since: Optional[datetime] = None,
        limit: Optional[int] = None,
    ) -> AsyncIterator[DiscoveredPublication]:
        """Discover new publications from all sources."""
        
        # Collect from ADS
        async for meta in self._discover_ads(since, limit):
            yield meta
        
        # Collect from arXiv
        async for meta in self._discover_arxiv(since, limit):
            yield meta
        
        # Crossref/Semantic Scholar enrichment (optional, for DOI enrichment)
        # Could be separate enrichment step
    
    async def _discover_ads(
        self, 
        since: Optional[datetime], 
        limit: Optional[int]
    ) -> AsyncIterator[DiscoveredPublication]:
        """Discover from NASA ADS."""
        if not self.ads_adapter:
            return
        
        try:
            async for meta in self.ads_adapter.fetch_metadata(since=since, limit=limit):
                yield DiscoveredPublication(
                    source_id="nasa_ads",
                    record_id=meta.record_id,
                    title=meta.title or "",
                    authors=meta.raw_metadata.get("author", []),
                    abstract=meta.raw_metadata.get("abstract", ""),
                    categories=meta.categories or [],
                    published_date=meta.published_date,
                    doi=meta.raw_metadata.get("doi"),
                    arxiv_id=None,
                    url=meta.url,
                    raw_metadata=meta.raw_metadata,
                )
        except Exception as e:
            logger.error("ads_discovery_failed", error=str(e))
    
    async def _discover_arxiv(
        self, 
        since: Optional[datetime], 
        limit: Optional[int]
    ) -> AsyncIterator[DiscoveredPublication]:
        """Discover from arXiv."""
        try:
            async for meta in self.arxiv_adapter.fetch_metadata(since=since, limit=limit):
                yield DiscoveredPublication(
                    source_id="arxiv",
                    record_id=meta.record_id,
                    title=meta.title or "",
                    authors=meta.raw_metadata.get("author", []),
                    abstract=meta.raw_metadata.get("abstract", ""),
                    categories=meta.categories or [],
                    published_date=meta.published_date,
                    doi=meta.raw_metadata.get("doi"),
                    arxiv_id=meta.record_id,
                    url=meta.url,
                    raw_metadata=meta.raw_metadata,
                )
        except Exception as e:
            logger.error("arxiv_discovery_failed", error=str(e))
    
    async def enrich_with_crossref(self, publications: List[DiscoveredPublication]) -> List[DiscoveredPublication]:
        """Enrich with Crossref/Semantic Scholar data."""
        # Optional: enrich with citation counts, reference lists from Crossref/Semantic Scholar
        return publications
    
    async def close(self):
        if self.ads_adapter:
            await self.ads_adapter.close()
        if self.arxiv_adapter:
            await self.arxiv_adapter.close()
</action>
<acceptance_criteria>
- `cosmos/literature/discovery.py` has PublicationDiscovery class
- Fetches from ADS and arXiv with proper deduplication
- Handles incremental sync (since parameter)
- Proper error handling and logging
- `python -m cosmos.literature discover --since yesterday --dry-run` works
</acceptance_criteria>

### Task 3: Create Deduplication and Merge Logic
<read_first>
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-16, D-17 - deduplication)
  - cosmos/ingestion/deduplication.py (DeduplicationManager)
</read_first>
<action>
Create `cosmos/literature/merge.py`:

```python
"""Deduplication and merge logic for publications."""

from typing: List, Optional, Dict, Any
from dataclasses import dataclass
import xxhash
import json

from cosmos.ingestion.deduplication import DeduplicationManager
from cosmos.db.session import get_db
from cosmos.db.models import Publication, Source
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class MergeResult:
    merged: bool
    publication_id: str
    action: str  # "created", "merged", "skipped"

class PublicationMerger:
    """Merge discovered publications with existing database."""
    
    def __init__(self):
        self.dedup = DeduplicationManager()
    
    async def merge_publication(self, discovered) -> Dict[str, Any]:
        """Merge or create publication from discovered metadata."""
        
        # 1. Compute content hash for dedup
        content_hash = self._compute_content_hash(discovered)
        
        # 2. Check by DOI
        if discovered.doi:
            existing = await self._find_by_doi(discovered.doi)
            if existing:
                return await self._update_publication(existing, discovered, "doi")
        
        # 3. Check by arXiv ID
        if discovered.arxiv_id:
            existing = await self._find_by_arxiv(discovered.arxiv_id)
            if existing:
                return await self._update_publication(existing, discovered, "arxiv_id")
        
        # 4. Check by content hash
        existing = await self._find_by_content_hash(discovered.source_id, content_hash)
        if existing:
            return await self._update_publication(existing, discovered, "content_hash")
        
        # 5. Check by source-specific ID
        existing = await self._find_by_source_id(discovered.source_id, discovered.record_id)
        if existing:
            return await self._update_publication(existing, discovered, "source_id")
        
        # 6. Create new
        return await self._create_publication(discovered, content_hash)
    
    def _compute_content_hash(self, discovered) -> str:
        normalized = {
            "title": discovered.title.lower().strip(),
            "authors": sorted([a.lower().strip() for a in discovered.authors]),
            "abstract": discovered.abstract.lower().strip()[:500],  # First 500 chars
            "categories": sorted(discovered.categories),
        }
        content_str = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
        return xxhash.xxh3_64_hexdigest(content_str)
    
    async def _find_by_doi(self, doi: str):
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Publication).where(Publication.doi == doi)
            )
            return result.scalar_one_or_none()
    
    async def _find_by_arxiv(self, arxiv_id: str):
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Publication).where(Publication.id == arxiv_id)
            )
            return result.scalar_one_or_none()
    
    async def _find_by_content_hash(self, source_id: str, content_hash: str):
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Publication)
                .where(Publication.source_id == source_id)
                .where(Publication.raw_metadata.op("->>")("content_hash") == content_hash)
            )
            return result.scalar_one_or_none()
    
    async def _find_by_source_id(self, source_id: str, record_id: str):
        async for db in get_db():
            from sqlalchemy import select
            result = await db.execute(
                select(Publication)
                .where(Publication.source_id == source_id)
                .where(Publication.id == record_id)
            )
            return result.scalar_one_or_none()
    
    async def _create_publication(self, discovered, content_hash: str):
        from cosmos.db.session import get_db
        from cosmos.db.models import Publication
        from cosmos.ingestion.provenance import ProvenanceTracker, ProvenanceType
        
        async for db in get_db():
            # Determine source
            source_result = await db.execute(
                select(Source).where(Source.id == discovered.source_id)
            )
            source = source_result.scalar_one()
            
            # Create provenance for identified fields
            provenance = ProvenanceTracker(discovered.source_id).create_provenance_jsonb({
                "title": "identified",
                "authors": "identified",
                "abstract": "identified",
                "categories": "identified",
                "published_date": "identified",
                "doi": "identified",
            })
            
            pub = Publication(
                id=discovered.arxiv_id or discovered.doi or discovered.record_id,
                source_id=discovered.source_id,
                title=discovered.title,
                authors=discovered.authors,
                abstract=discovered.abstract,
                categories=discovered.categories,
                published_date=discovered.published_date,
                doi=discovered.doi,
                url=discovered.url,
                raw_metadata={**discovered.raw_metadata, "content_hash": content_hash},
            )
            db.add(pub)
            
            # Record provenance
            from cosmos.db.models import Provenance
            for field, prov in provenance.items():
                prov_obj = Provenance(
                    entity_type="publication",
                    entity_id=pub.id,
                    field_name=field,
                    provenance_type=prov["type"],
                    source_job_id=None,
                    source_record_id=discovered.record_id,
                )
                db.add(prov_obj)
            
            await db.commit()
            await db.refresh(pub)
            return {"status": "created", "publication_id": pub.id, "action": "created"}
    
    async def _update_publication(self, existing, discovered, match_type: str):
        # Update fields, preserve existing if new is empty
        updated = False
        for field in ["title", "authors", "abstract", "categories", "published_date", "doi", "url"]:
            new_val = getattr(discovered, field, None)
            if new_val and getattr(existing, field) != new_val:
                setattr(existing, field, new_val)
                updated = True
        
        # Update raw_metadata with new content_hash
        existing.raw_metadata = {**existing.raw_metadata, "content_hash": discovered.content_hash}
        
        if updated:
            from cosmos.db.session import get_db
            async for db in get_db():
                await db.commit()
        
        return {"status": "merged", "publication_id": existing.id, "action": f"merged_{match_type}"}
</action>
<acceptance_criteria>
- `cosmos/literature/merge.py` has PublicationMerger class
- Deduplicates by DOI, arXiv ID, content hash, source ID
- Creates new or updates existing publications
- Tracks provenance for all fields
</acceptance_criteria>

### Task 4: Create Literature Pipeline Integration
<read_first>
  - cosmos/ingestion/pipeline.py (IngestionPipeline pattern)
  - .planning/phases/03-literature/03-CONTEXT.md (D-01 to D-04)
</read_first>
<action>
Create `cosmos/literature/pipeline.py`:

```python
"""Literature intelligence pipeline orchestration."""

from datetime: datetime
from typing: Optional, List
import structlog

from cosmos.literature.discovery import PublicationDiscovery
from cosmos.literature.merge import PublicationMerger
from cosmos.literature.extraction import LiteratureExtractor
from cosmos.literature.citation_graph import CitationGraphBuilder
from cosmos.literature.contradiction import ContradictionDetector
from cosmos.literature.gaps import GapDetector
from cosmos.db.session import get_db
from cosmos.db.models import Source, AgentJob
from cosmos.scheduler.checkpoints import IngestionCheckpointManager
from cosmos.logging import get_logger

logger = get_logger(__name__)

class LiteraturePipeline:
    def __init__(self):
        self.discovery = PublicationDiscovery()
        self.merger = PublicationMerger()
        self.extractor = LiteratureExtractor()
        self.citation_builder = CitationGraphBuilder()
        self.contradiction_detector = ContradictionDetector()
        self.gap_detector = GapDetector()
    
    async def initialize(self):
        await self.discovery.initialize()
        await self.extractor.initialize()
    
    async def run_literature_job(
        self,
        since: Optional[datetime] = None,
        limit: Optional[int] = None,
        dry_run: bool = False,
    ) -> dict:
        """Run the full literature intelligence pipeline."""
        job_id = f"literature_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        start_time = datetime.utcnow()
        
        stats = {
            "job_id": job_id,
            "discovered": 0,
            "merged": 0,
            "extracted": 0,
            "citations_added": 0,
            "contradictions_found": 0,
            "gaps_found": 0,
            "errors": 0,
            "started_at": start_time.isoformat(),
        }
        
        try:
            logger.info("literature_job_started", job_id=job_id)
            
            # 1. Discover new publications
            discovered_pubs = []
            async for pub in self.discovery.discover_new_publications(since=since, limit=None):
                result = await self.merger.merge_publication(pub)
                if result["action"] in ("created", "merged"):
                    discovered_pubs.append((result["publication_id"], pub))
                stats["discovered"] += 1
                stats["merged"] += 1
            
            logger.info("discovery_complete", count=len(discovered_pubs))
            
            # 2. Structured LLM extraction for new/updated papers
            if not dry_run:
                for pub_id, pub_data in discovered_pubs:
                    try:
                        await self.extractor.extract_paper(pub_id, pub_data)
                        stats["extracted"] += 1
                    except Exception as e:
                        logger.error("extraction_failed", pub_id=pub_id, error=str(e))
                        stats["errors"] += 1
            
            # 3. Update citation graph
            if not dry_run:
                stats["citations_added"] = await self.citation_builder.update_graph()
            
            # 4. Detect contradictions
            if not dry_run:
                stats["contradictions_found"] = await self.contradiction_detector.detect()
            
            # 5. Detect gaps
            if not dry_run:
                stats["gaps_found"] = await self.gap_detector.detect()
            
            stats["completed_at"] = datetime.utcnow().isoformat()
            stats["status"] = "completed"
            stats["duration_seconds"] = (datetime.utcnow() - start_time).total_seconds()
            
            return stats
            
        except Exception as e:
            logger.error("literature_job_failed", error=str(e))
            stats["status"] = "failed"
            stats["error"] = str(e)
            stats["completed_at"] = datetime.utcnow().isoformat()
            raise
        finally:
            await self.close()
    
    async def close(self):
        pass
</action>
<acceptance_criteria>
- `cosmos/literature/pipeline.py` has LiteraturePipeline class
- Orchestrates discovery, merge, extraction, citation graph, contradiction, gaps
- Supports dry-run mode
- Returns detailed stats
- `python -m cosmos.literature run --since yesterday --dry-run` works
</acceptance_criteria>

### Task 5: Create Literature CLI Commands
<read_first>
  - cosmos/cli.py (existing CLI pattern)
</read_first>
<action>
Update `cosmos/cli.py` - add literature commands:

```python
@cli.group()
def literature():
    """Literature intelligence commands."""
    pass

@literature.command()
@click.option("--since", help="Discover papers since date (YYYY-MM-DD)")
@click.option("--limit", type=int, help="Limit papers per source")
@click.option("--dry-run", is_flag=True, help="Preview without storing")
def discover(since: str, limit: int, dry_run: bool):
    """Discover new publications from ADS and arXiv."""
    async def _discover():
        await init_db()
        discovery = PublicationDiscovery()
        await discovery.initialize()
        
        since_dt = datetime.fromisoformat(since) if since else None
        
        count = 0
        async for pub in discovery.discover_new_publications(since=since_dt, limit=limit):
            console.print(f"[cyan]{pub.source_id}[/cyan]: {pub.title[:80]}...")
            count += 1
            if limit and count >= limit:
                break
        
        await discovery.close()
        console.print(f"[green]Discovered {count} publications[/green]")
    
    asyncio.run(_discover())

@literature.command()
@click.option("--since", help="Process papers since date (YYYY-MM-DD)")
@click.option("--limit", type=int, help="Limit papers to process")
@click.option("--dry-run", is_flag=True, help="Preview without executing")
def run(since: str, limit: int, dry_run: bool):
    """Run full literature intelligence pipeline."""
    async def _run():
        await init_db()
        pipeline = LiteraturePipeline()
        await pipeline.initialize()
        
        since_dt = datetime.fromisoformat(since) if since else None
        
        console.print("[blue]Starting literature intelligence pipeline...[/blue]")
        stats = await pipeline.run_literature_job(since=since_dt, limit=limit, dry_run=dry_run)
        
        table = Table(title="Literature Pipeline Results")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", style="white")
        
        for key, value in stats.items():
            table.add_row(key, str(value))
        
        console.print(table)
    
    asyncio.run(_run())

@literature.command()
@click.option("--pub-id", required=True, help="Publication ID to extract")
def extract(pub_id: str):
    """Run structured extraction on a specific paper."""
    async def _extract():
        await init_db()
        extractor = LiteratureExtractor()
        await extractor.initialize()
        
        result = await extractor.extract_paper(pub_id)
        console.print(f"[green]Extraction complete for {pub_id}[/green]")
        console.print(f"Findings: {len(result.findings)}")
        console.print(f"Numerical results: {len(result.numerical_results)}")
    
    asyncio.run(_extract())

@literature.command()
@click.option("--query", required=True, help="Search query")
@click.option("--limit", default=10, help="Number of results")
def search(query: str, limit: int):
    """Semantic search across papers."""
    async def _search():
        from cosmos.literature.citation_graph import CitationGraphBuilder
        builder = CitationGraphBuilder()
        results = await builder.semantic_search(query, limit=limit)
        
        table = Table(title=f"Search Results for: {query}")
        table.add_column("Paper ID", style="cyan")
        table.add_column("Title", style="white")
        table.add_column("Score", style="green")
        
        for r in results:
            table.add_row(r["paper_id"], r["title"][:60], f"{r['score']:.3f}")
        
        console.print(table)
    
    asyncio.run(_search())
```
</action>
<acceptance_criteria>
- `cosmos/cli.py` has literature command group with discover, run, extract, search
- `python -m cosmos.cli literature discover --since 2024-01-01 --dry-run` works
- `python -m cosmos.cli literature run --since 2024-01-01 --dry-run` works
- `python -m cosmos.cli literature extract --pub-id <id>` works
- `python -m cosmos.cli literature search --query "exoplanet atmosphere" --limit 5` works
</acceptance_criteria>

### Task 6: Update Config and Dependencies
<read_first>
  - cosmos/config.py
  - pyproject.toml
</read_first>
<action>
Update `cosmos/config.py` - add LiteratureSettings:

```python
class LiteratureSettings(BaseSettings):
    """Literature intelligence configuration."""
    ads_batch_size: int = 100
    arxiv_batch_size: int = 100
    extraction_batch_size: int = 10
    extraction_model: str = "nvidia/nemotron-3-ultra-550b-a55b"
    embedding_model: str = "text-embedding-3-large"
    daily_extraction_budget: int = 200000
    daily_embedding_budget: int = 50000
    contradiction_threshold_sigma: float = 3.0
    gap_citation_weight: float = 0.4
    gap_temporal_weight: float = 0.3
    gap_anomaly_weight: float = 0.3
    entity_coord_threshold_arcsec: float = 1.0
    entity_name_threshold: int = 85
    
    model_config = SettingsConfigDict(env_prefix="LIT_")
```

Add to Settings class:
```python
literature: LiteratureSettings = LiteratureSettings()
```

Update `pyproject.toml` - no new deps needed (existing deps cover this)
</action>
<acceptance_criteria>
- `cosmos/config.py` has LiteratureSettings with all settings
- `Settings` class includes `literature: LiteratureSettings = LiteratureSettings()`
- All settings have LIT_ prefix via env_prefix
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.literature discover --since 2024-01-01 --dry-run` discovers papers from ADS + arXiv
- `python -m cosmos.literature run --since 2024-01-01 --dry-run` runs full pipeline dry-run
- `python -m cosmos.cli literature discover --since 2024-01-01 --dry-run` works via CLI
- `alembic upgrade head` runs successfully with new literature schema
- Publications merged correctly (DOI/arXiv/content hash dedup)
- CLI shows proper output with rich tables

## Must Haves (Goal-Backward Verification)
- [ ] PublicationDiscovery fetches from ADS + arXiv with deduplication
- [ ] Crossref/Semantic Scholar enrichment (optional)
- [ ] PublicationMerger dedup by DOI, arXiv ID, content hash, source ID
- [ ] LiteraturePipeline orchestrates discovery → merge → extraction → graph → contradiction → gaps
- [ ] CLI commands: discover, run, extract, search
- [ ] LiteratureSettings with all config options
- [ ] Database migration for literature schema (papers, authors, citations, objects, instruments, claims)