---
wave: 3
depends_on: ["03-literature-01", "03-literature-02", "03-literature-03"]
files_modified:
  - "cosmos/literature/contradiction.py"
  - "cosmos/literature/gaps.py"
  - "cosmos/literature/entity_resolution.py"
  - "cosmos/literature/__init__.py"
  - "cosmos/db/models.py" (Contradiction, Gap tables)
  - "alembic/versions/007_contradiction_gap_schema.py"
  - "cosmos/api/routes/literature.py" (add contradiction/gap endpoints)
autonomous: true
requirements: [LIT-04, LIT-05, LIT-06]
---

# Plan: 03-literature-04 — Contradiction Detection, Gap Detection & Entity Resolution

## Objective
Implement contradiction detection (heuristic: same object + overlapping numerical_results with >3σ discrepancy), gap detection (hybrid: citation centrality + temporal trends + anomaly cross-reference), and cross-source entity resolution linking papers to Phase 2 observations via coordinate matching (SkyCoord 1"/10") and name fuzzy matching (85%).

## Tasks

### Task 1: Create Contradiction and Gap Database Schema
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-13 to D-18)
  - cosmos/db/models.py (existing models)
</read_first>
<action>
Create migration `alembic/versions/007_contradiction_gap_schema.py`:

```python
"""Add contradiction and gap detection tables."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '007_contradiction_gap_schema'
down_revision = '006_citation_graph_schema'
branch_labels = None
depends_on = None

def upgrade():
    # Contradictions table
    op.create_table(
        'contradictions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('object_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.objects.id'), nullable=True),
        sa.Column('object_name', sa.String(200), nullable=False),
        sa.Column('paper1_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('paper2_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('quantity', sa.String(200), nullable=False),  # e.g., "Hubble constant", "exoplanet radius"
        sa.Column('value1', postgresql.JSONB(), nullable=False),  # {value, unit, uncertainty, context}
        sa.Column('value2', postgresql.JSONB(), nullable=False),
        sa.Column('discrepancy_sigma', sa.Float(), nullable=False),  # sigma discrepancy
        sa.Column('combined_uncertainty', sa.Float(), nullable=False),
        sa.Column('statistical_significance', sa.Float(), nullable=False),  # p-value
        sa.Column('status', sa.String(30), nullable=False, default='flagged'),  # flagged, reviewing, resolved, rejected
        sa.Column('resolution_notes', sa.Text(), nullable=True),
        sa.Column('resolved_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('resolved_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        schema='literature',
    )
    op.create_index('ix_contradictions_object_id', 'contradictions', ['object_id'], schema='literature')
    op.create_index('ix_contradictions_status', 'contradictions', ['status'], schema='literature')
    op.create_index('ix_contradictions_paper1', 'contradictions', ['paper1_id'], schema='literature')
    op.create_index('ix_contradictions_paper2', 'contradictions', ['paper2_id'], schema='literature')
    op.create_index('ix_contradictions_sigma', 'contradictions', ['discrepancy_sigma'], schema='literature')
    
    # Research Gaps table
    op.create_table(
        'gaps',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('topic', sa.String(500), nullable=False),
        sa.Column('category', sa.String(100), nullable=False),  # citation, temporal, anomaly, contradiction
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('evidence', postgresql.JSONB(), nullable=False),  # supporting evidence
        sa.Column('priority_score', sa.Float(), nullable=False),  # 0-1
        sa.Column('citation_centrality', sa.Float(), nullable=True),  # PageRank score
        sa.Column('temporal_decline', sa.Float(), nullable=True),  # publication rate decline
        sa.Column('anomaly_cross_refs', postgresql.JSONB(), nullable=True),  # linked anomalies
        sa.Column('suggested_investigation', sa.Text(), nullable=True),
        sa.Column('status', sa.String(30), nullable=False, default='open'),  # open, investigating, resolved
        sa.Column('assigned_to', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('resolved_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        schema='literature',
    )
    op.create_index('ix_gaps_category', 'gaps', ['category'], schema='literature')
    op.create_index('ix_gaps_status', 'gaps', ['status'], schema='literature')
    op.create_index('ix_gaps_priority', 'gaps', ['priority_score'], schema='literature')
    op.create_index('ix_gaps_category_priority', 'gaps', ['category', 'priority_score'], schema='literature')
    
    # Entity Resolutions table (linking papers to observations)
    op.create_table(
        'entity_resolutions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('paper_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.papers.id'), nullable=False),
        sa.Column('observation_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ingestion.observations.id'), nullable=True),
        sa.Column('object_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('literature.objects.id'), nullable=True),
        sa.Column('source', sa.String(50), nullable=False),  # paper, observation, catalog
        sa.Column('match_type', sa.String(30), nullable=False),  # coordinate_exact, coordinate_fuzzy, name_fuzzy, doi, arxiv_id
        sa.Column('confidence', sa.Float(), nullable=False),  # 0-1
        sa.Column('coordinates', postgresql.JSONB(), nullable=True),  # RA, Dec used for matching
        sa.Column('name_similarity', sa.Float(), nullable=True),
        sa.Column('coordinate_distance_arcsec', sa.Float(), nullable=True),
        sa.Column('verified', sa.Boolean(), nullable=False, default=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        schema='literature',
    )
    op.create_index('ix_entity_res_paper', 'entity_resolutions', ['paper_id'], schema='literature')
    op.create_index('ix_entity_res_obs', 'entity_resolutions', ['observation_id'], schema='literature')
    op.create_index('ix_entity_res_obj', 'entity_resolutions', ['object_id'], schema='literature')
    op.create_index('ix_entity_res_type', 'entity_resolutions', ['match_type'], schema='literature')

def downgrade():
    op.drop_table('entity_resolutions', schema='literature')
    op.drop_table('gaps', schema='literature')
    op.drop_table('contradictions', schema='literature')
</action>
<acceptance_criteria>
- Migration 007 creates contradictions, gaps, entity_resolutions tables
- All indexes created for query performance
- `alembic upgrade head` runs successfully
</acceptance_criteria>

### Task 2: Create Contradiction Detection Module
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-13, D-14, D-14)
  - .planning/phases/03-literature/03-RESEARCH.md (Contradiction Detection section)
  - cosmos/literature/schemas.py (NumericalResult)
  - cosmos/literature/normalization.py (UnitNormalizer)
</read_first>
<action>
Create `cosmos/literature/contradiction.py`:

```python
"""Contradiction detection in literature."""

from typing: List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from collections import defaultdict
import structlog
from itertools import combinations

from cosmos.db.session import get_db
from cosmos.db.models import Paper, NumericalResult, Contradiction, Object
from cosmos.literature.normalization import UnitNormalizer
from cosmos.literature.entity_resolution import EntityResolver
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class ContradictionCandidate:
    object_id: str
    object_name: str
    paper1_id: str
    paper2_id: str
    quantity: str
    value1: Dict[str, Any]
    value2: Dict[str, Any]
    discrepancy_sigma: float
    combined_uncertainty: float
    significance: float

class ContradictionDetector:
    """Detect contradictions between papers on same objects."""
    
    def __init__(self, sigma_threshold: float = 3.0):
        self.sigma_threshold = sigma_threshold
        self.unit_normalizer = UnitNormalizer()
        self.entity_resolver = EntityResolver()
    
    async def detect(self, paper_ids: Optional[List[str]] = None) -> int:
        """Detect contradictions across all papers or specific set."""
        contradictions_found = 0
        
        # 1. Get papers with numerical results
        papers = await self._get_papers_with_numerical_results(paper_ids)
        
        # 2. Group by object (using entity resolution)
        object_groups = await self._group_by_object(papers)
        
        # 3. Compare within each object group
        for obj_id, papers_in_group in object_groups.items():
            if len(papers_in_group) < 2:
                continue
            
            # Compare all pairs
            for paper1, paper2 in combinations(papers_in_group, 2):
                contradictions = await self._compare_papers(paper1, paper2, obj_id)
                for c in c:
                    await self._store_contradiction(c)
                    contradictions_found += 1
        
        logger.info("contradiction_detection_complete", found=contradictions_found)
        return contradictions_found
    
    async def _get_papers_with_numerical_results(
        self, 
        paper_ids: Optional[List[str]] = None
    ) -> List[Dict]:
        """Get papers that have numerical results."""
        async for db in get_db():
            from sqlalchemy import select, func
            from cosmos.db.models import Paper
            
            query = select(Paper).where(
                func.jsonb_array_length(Paper.numerical_results) > 0
            )
            
            if paper_ids:
                query = query.where(Paper.id.in_(paper_ids))
            
            result = await db.execute(query)
            papers = result.scalars().all()
            
            return [
                {
                    "id": str(p.id),
                    "title": p.title,
                    "numerical_results": p.numerical_results or [],
                    "object_name": self._extract_object_name(p),
                }
                for p in papers
            ]
    
    def _extract_object_name(self, paper) -> Optional[str]:
        """Extract primary object name from paper metadata."""
        # Check metadata for object info
        if paper.metadata:
            return paper.metadata.get("object_name") or paper.metadata.get("target_name")
        return None
    
    async def _group_by_object(self, papers: List[Dict]) -> Dict[str, List[Dict]]:
        """Group papers by astronomical object using entity resolution."""
        groups = defaultdict(list)
        
        for paper in papers:
            obj_name = paper.get("object_name")
            if obj_name:
                # Try to find existing object
                obj_id = await self.entity_resolver.resolve_object(obj_name)
                if obj_id:
                    groups[str(obj_id)].append(paper)
                else:
                    # Create new object group
                    groups[f"temp_{obj_name}"].append(paper)
            else:
                # No object name, use title-based grouping
                groups[f"temp_untitled_{paper['id']}"].append(paper)
        
        return groups
    
    async def _compare_papers(
        self, 
        paper1: Dict, 
        paper2: Dict, 
        obj_id: str
    ) -> List[ContradictionCandidate]:
        """Compare two papers for contradictory numerical results."""
        contradictions = []
        
        nr1_list = paper1.get("numerical_results", [])
        nr2_list = paper2.get("numerical_results", [])
        
        if not nr1_list or not nr2_list:
            return []
        
        # Compare each numerical result pair
        for nr1 in nr1_list:
            for nr2 in nr2_list:
                # Check if same quantity
                if not self._same_quantity(nr1.get("quantity"), nr2.get("quantity")):
                    continue
                
                # Normalize to SI
                try:
                    val1 = UnitNormalizer.normalize_to_si(
                        nr1.get("value"), nr1.get("unit")
                    )
                    val2 = UnitNormalizer.normalize_to_si(
                        nr2.get("value"), nr2.get("unit")
                    )
                except Exception as e:
                    logger.warning("unit_normalization_failed", error=str(e))
                    continue
                
                # Get uncertainties
                unc1 = nr1.get("uncertainty", 0)
                unc2 = nr2.get("uncertainty", 0)
                
                # Convert uncertainties to SI if needed
                if "unit" in nr1 and nr1["unit"] != val1.unit_si:
                    # Would need to convert uncertainty too
                    pass
                
                # Calculate discrepancy in sigma
                discrepancy = abs(val1.value_si - val2.value_si)
                combined_uncertainty = (unc1**2 + unc2**2)**0.5
                
                if combined_uncertainty > 0:
                    sigma = discrepancy / combined_uncertainty
                    
                    if sigma >= self.sigma_threshold:
                        # Found contradiction!
                        obj_name = paper1.get("object_name") or paper2.get("object_name") or "Unknown"
                        
                        return [ContradictionCandidate(
                            object_id=obj_id,
                            object_name=obj_name,
                            paper1_id=paper1["id"],
                            paper2_id=paper2["id"],
                            quantity=nr1.get("quantity", "Unknown"),
                            value1={
                                "value": val1.value_si,
                                "unit": val1.unit_si,
                                "uncertainty": unc1,
                                "original_unit": nr1.get("unit"),
                                "context": nr1.get("context"),
                            },
                            value2={
                                "value": val2.value_si,
                                "unit": val2.unit_si,
                                "uncertainty": unc2,
                                "original_unit": nr2.get("unit"),
                                "context": nr2.get("context"),
                            },
                            discrepancy_sigma=sigma,
                            combined_uncertainty=combined_uncertainty,
                            significance=sigma,  # In sigma units
                        )]
        
        return []
    
    def _same_quantity(self, q1: Optional[str], q2: Optional[str]) -> bool:
        """Check if two quantity names refer to the same physical quantity."""
        if not q1 or not q2:
            return False
        
        # Normalize
        q1_norm = q1.lower().strip()
        q2_norm = q2.lower().strip()
        
        if q1_norm == q2_norm:
            return True
        
        # Known aliases
        aliases = {
            "h0": ["hubble constant", "hubble_parameter", "h_0"],
            "omegam": ["omega_m", "matter_density", "omega_matter"],
            "omegalambda": ["omega_lambda", "dark_energy_density", "cosmological_constant"],
            "teff": ["effective_temperature", "temperature"],
            "logg": ["surface_gravity", "log_g"],
            "feh": ["metallicity", "[fe/h]", "fe_h"],
            "pl_rade": ["planet_radius", "radius", "r_planet"],
            "pl_masse": ["planet_mass", "mass", "m_planet"],
            "pl_orbper": ["orbital_period", "period"],
            "pl_eqt": ["equilibrium_temperature", "eq_temp"],
        }
        
        for canonical, aliases_list in aliases.items():
            if (q1_norm in [canonical] + aliases_list and 
                q2_norm in [canonical] + aliases_list):
                return True
        
        return False
    
    async def _store_contradiction(self, candidate: ContradictionCandidate):
        """Store contradiction in database."""
        async for db in get_db():
            from cosmos.db.models import Contradiction
            import uuid
            
            contradiction = Contradiction(
                id=uuid.uuid4(),
                object_id=candidate.object_id if candidate.object_id != "Unknown" else None,
                object_name=candidate.object_name,
                paper1_id=candidate.paper1_id,
                paper2_id=candidate.paper2_id,
                quantity=candidate.quantity,
                value1=candidate.value1,
                value2=candidate.value2,
                discrepancy_sigma=candidate.discrepancy_sigma,
                combined_uncertainty=candidate.combined_uncertainty,
                statistical_significance=candidate.significance,
                status="flagged",
            )
            db.add(contradiction)
            await db.commit()
    
    async def get_contradictions(
        self,
        object_name: Optional[str] = None,
        min_significance: float = 3.0,
        limit: int = 50,
    ) -> List[Dict]:
        """Retrieve stored contradictions."""
        async for db in get_db():
            from sqlalchemy import select, desc
            from cosmos.db.models import Contradiction
            
            query = select(Contradiction).where(
                Contradiction.discrepancy_sigma >= min_significance
            )
            
            if object_name:
                query = query.where(Contradiction.object_name.ilike(f"%{object_name}%"))
            
            query = query.order_by(desc(Contradiction.discrepancy_sigma)).limit(limit)
            
            result = await db.execute(query)
            contradictions = result.scalars().all()
            
            return [
                {
                    "id": str(c.id),
                    "object_name": c.object_name,
                    "paper1_id": str(c.paper1_id),
                    "paper2_id": str(c.paper2_id),
                    "quantity": c.quantity,
                    "value1": c.value1,
                    "value2": c.value2,
                    "discrepancy_sigma": c.discrepancy_sigma,
                    "significance": c.statistical_significance,
                    "status": c.status,
                    "created_at": c.created_at.isoformat(),
                }
                for c in contradictions
            ]
</action>
<acceptance_criteria>
- `cosmos/literature/contradiction.py` has ContradictionDetector class
- Detects contradictions using >3σ threshold on normalized numerical results
- Handles unit conversion via UnitNormalizer
- Quantity alias matching (H0, Hubble constant, etc.)
- Stores contradictions in database
- Retrieval with filters (object_name, min_significance, limit)
</acceptance_criteria>

### Task 3: Create Gap Detection Module
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-15 to D-18)
  - .planning/phases/03-literature/03-RESEARCH.md (Gap Detection section)
</read_first>
<action>
Create `cosmos/literature/gaps.py`:

```python
"""Research gap detection."""

from typing: List, Dict, Any, Optional
from dataclasses import dataclass
from collections import defaultdict
from datetime import datetime, timedelta
import structlog
import networkx as nx

from cosmos.db.session import get_db
from cosmos.db.models import Paper, Citation, Gap, Anomaly
from cosmos.literature.citation_graph import CitationGraphBuilder
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class GapCandidate:
    topic: str
    category: str  # citation, temporal, anomaly, contradiction
    description: str
    evidence: Dict[str, Any]
    priority_score: float
    citation_centrality: Optional[float] = None
    temporal_decline: Optional[float] = None
    anomaly_cross_refs: Optional[List[str]] = None
    suggested_investigation: Optional[str] = None

class GapDetector:
    """Detect research gaps using hybrid approach."""
    
    def __init__(
        self,
        citation_weight: float = 0.4,
        temporal_weight: float = 0.3,
        anomaly_weight: float = 0.3,
    ):
        self.citation_weight = citation_weight
        self.temporal_weight = temporal_weight
        self.anomaly_weight = anomaly_weight
        self.citation_builder = CitationGraphBuilder()
    
    async def detect(self, categories: Optional[List[str]] = None) -> int:
        """Detect research gaps using hybrid approach."""
        gaps_found = 0
        
        # 1. Citation-based gaps (high centrality, low resolution)
        if not categories or "citation" in categories:
            gaps = await self._detect_citation_gaps()
            for g in gaps:
                await self._store_gap(g)
                gaps_found += 1
        
        # 2. Temporal gaps (declining attention + open anomalies)
        if not categories or "temporal" in categories:
            gaps = await self._detect_temporal_gaps()
            for g in gaps:
                await self._store_gap(g)
                gaps_found += 1
        
        # 3. Anomaly cross-reference gaps
        if not categories or "anomaly" in categories:
            gaps = await self._detect_anomaly_gaps()
            for g in gaps:
                await self._store_gap(g)
                gaps_found += 1
        
        # 4. Contradiction-based gaps
        if not categories or "contradiction" in categories:
            gaps = await self._detect_contradiction_gaps()
            for g in gaps:
                await self._store_gap(g)
                gaps_found += 1
        
        logger.info("gap_detection_complete", found=gaps_found)
        return gaps_found
    
    async def _detect_citation_gaps(self) -> List[GapCandidate]:
        """Find gaps: high citation centrality but low resolution (few recent papers)."""
        # Build citation graph
        graph = await self._build_citation_networkx()
        
        # Compute PageRank
        pagerank = nx.pagerank(graph, weight='weight')
        
        # Find papers with high PageRank but few recent citations
        gaps = []
        for node_id, pr_score in pagerank.items():
            if pr_score < 0.001:  # Skip low centrality
                continue
            
            # Check recent citation activity
            recent_citations = await self._get_recent_citation_count(node_id)
            
            if recent_citations < 3 and pr_score > 0.01:
                # High centrality but low recent activity = gap
                paper = await self._get_paper(node_id)
                if paper:
                    gaps.append(GapCandidate(
                        topic=f"Unresolved questions in {paper.title[:50]}",
                        category="citation",
                        description=f"Highly cited paper (PageRank: {pr_score:.4f}) with few recent citations ({recent_citations}). May indicate unresolved questions.",
                        evidence={
                            "pagerank": pr_score,
                            "recent_citations": recent_citations,
                            "paper_title": paper.title,
                            "paper_id": node_id,
                        },
                        priority_score=min(pr_score * 10, 1.0) * (1 - recent_citations / 10),
                        citation_centrality=pr_score,
                    ))
        
        return gaps
    
    async def _detect_temporal_gaps(self) -> List[GapCandidate]:
        """Find gaps: topics with declining publication rate but open anomalies."""
        gaps = []
        
        # Get publication rates by category over time
        async for db in get_db():
            from sqlalchemy import text
            result = await db.execute(text("""
                SELECT 
                    unnest(categories) as category,
                    date_trunc('year', published_date) as year,
                    COUNT(*) as count
                FROM literature.papers
                WHERE published_date >= '2010-01-01'
                GROUP BY category, year
                ORDER BY category, year
            """))
            rows = result.fetchall()
        
        # Group by category
        category_trends = defaultdict(list)
        for row in rows:
            category_trends[row.category].append({
                "year": row.year.year,
                "count": row.count,
            })
        
        # Analyze trends
        for category, trend in category_trends.items():
            if len(trend) < 3:
                continue
            
            # Calculate decline rate (last 3 years vs previous 3)
            recent = [t for t in trend if t["year"] >= 2021]
            previous = [t for t in trend if 2018 <= t["year"] < 2021]
            
            if not recent or not previous:
                continue
            
            recent_avg = sum(t["count"] for t in recent) / len(recent)
            prev_avg = sum(t["count"] for t in previous) / len(previous)
            
            if prev_avg > 0:
                decline_rate = (prev_avg - recent_avg) / prev_avg
                
                if decline_rate > 0.3:  # >30% decline
                    # Check for open anomalies in this category
                    anomalies = await self._get_open_anomalies_in_category(category)
                    
                    if anomalies:
                        gaps.append(GapCandidate(
                            topic=f"Declining research in {category} with open anomalies",
                            category="temporal",
                            description=f"Publication rate declined {decline_rate:.1%} but {len(anomalies)} open anomalies exist in this domain.",
                            evidence={
                                "category": category,
                                "decline_rate": decline_rate,
                                "recent_avg": recent_avg,
                                "prev_avg": prev_avg,
                                "open_anomalies": len(anomalies),
                                "anomaly_ids": [str(a) for a in anomalies],
                            },
                            priority_score=decline_rate * (1 + len(anomalies) * 0.1),
                            temporal_decline=decline_rate,
                            anomaly_cross_refs=[str(a) for a in anomalies],
                            suggested_investigation=f"Investigate why {category} research is declining despite open anomalies",
                        ))
        
        return gaps
    
    async def _detect_anomaly_gaps(self) -> List[GapCandidate]:
        """Find gaps: anomalies without recent literature."""
        gaps = []
        
        async for db in get_db():
            from sqlalchemy import select, text
            from cosmos.db.models import Anomaly
            
            # Get unvalidated anomalies
            result = await db.execute(
                select(Anomaly).where(
                    Anomaly.status.in_(["new", "investigating"])
                ).limit(100)
            )
            anomalies = result.scalars().all()
        
        for anomaly in anomalies:
            # Check for recent papers on this object/phenomenon
            recent_papers = await self._get_recent_papers_for_anomaly(anomaly)
            
            if len(recent_papers) < 2:
                # Gap: anomaly exists but little recent literature
                gaps.append(GapCandidate(
                    topic=f"Anomaly {anomaly.object_name or anomaly.id} lacks recent investigation",
                    category="anomaly",
                    description=f"Anomaly detected ({anomaly.detection_method}) but fewer than 2 recent papers address it.",
                    evidence={
                        "anomaly_id": str(anomaly.id),
                        "object_name": anomaly.object_name,
                        "detection_method": anomaly.detection_method,
                        "significance": anomaly.significance,
                        "recent_papers": len(recent_papers),
                    },
                    priority_score=min(anomaly.significance / 10.0, 1.0) * (1 - len(recent_papers) / 5),
                    anomaly_cross_refs=[str(anomaly.id)],
                    suggested_investigation=f"Investigate anomaly {anomaly.object_name or anomaly.id} with dedicated observations",
                ))
        
        return gaps
    
    async def _detect_contradiction_gaps(self) -> List[GapCandidate]:
        """Find gaps: known contradictions without resolution."""
        from cosmos.literature.contradiction import ContradictionDetector
        
        detector = ContradictionDetector()
        contradictions = await detector.get_contradictions(min_significance=3.0, limit=100)
        
        gaps = []
        for c in contradictions:
            if c["status"] in ["flagged", "reviewing"]:
                gaps.append(GapCandidate(
                    topic=f"Unresolved contradiction: {c['quantity']} in {c['object_name']}",
                    category="contradiction",
                    description=f"Contradiction between papers (sigma={c['discrepancy_sigma']:.1f}) remains unresolved.",
                    evidence={
                        "contradiction_id": c["id"],
                        "object_name": c["object_name"],
                        "quantity": c["quantity"],
                        "discrepancy_sigma": c["discrepancy_sigma"],
                        "paper1_id": c["paper1_id"],
                        "paper2_id": c["paper2_id"],
                    },
                    priority_score=min(c["discrepancy_sigma"] / 10.0, 1.0),
                    suggested_investigation=f"Obtain new measurements to resolve {c['quantity']} discrepancy",
                ))
        
        return gaps
    
    async def _store_gap(self, gap: GapCandidate):
        """Store gap in database."""
        async for db in get_db():
            from cosmos.db.models import Gap
            import uuid
            
            gap_obj = Gap(
                id=uuid.uuid4(),
                topic=gap.topic,
                category=gap.category,
                description=gap.description,
                evidence=gap.evidence,
                priority_score=gap.priority_score,
                citation_centrality=gap.citation_centrality,
                temporal_decline=gap.temporal_decline,
                anomaly_cross_refs=gap.anomaly_cross_refs or [],
                suggested_investigation=gap.suggested_investigation,
                status="open",
            )
            db.add(gap_obj)
            await db.commit()
    
    async def get_gaps(
        self,
        category: Optional[str] = None,
        min_priority: float = 0.5,
        limit: int = 50,
    ) -> List[Dict]:
        """Retrieve stored gaps."""
        async for db in get_db():
            from sqlalchemy import select, desc
            from cosmos.db.models import Gap
            
            query = select(Gap).where(
                Gap.priority_score >= min_priority
            )
            
            if category:
                query = query.where(Gap.category == category)
            
            query = query.order_by(desc(Gap.priority_score)).limit(limit)
            
            result = await db.execute(query)
            gaps = result.scalars().all()
            
            return [
                {
                    "id": str(g.id),
                    "topic": g.topic,
                    "category": g.category,
                    "description": g.description,
                    "evidence": g.evidence,
                    "priority_score": g.priority_score,
                    "citation_centrality": g.citation_centrality,
                    "temporal_decline": g.temporal_decline,
                    "anomaly_cross_refs": g.anomaly_cross_refs,
                    "suggested_investigation": g.suggested_investigation,
                    "status": g.status,
                    "created_at": g.created_at.isoformat(),
                }
                for g in gaps
            ]
    
    # Helper methods
    async def _build_citation_networkx(self):
        import networkx as nx
        graph = nx.DiGraph()
        
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Citation
            result = await db.execute(select(Citation))
            for c in result.scalars():
                graph.add_edge(str(c.citing_paper_id), str(c.cited_paper_id), weight=1.0)
        
        return graph
    
    async def _get_recent_citation_count(self, paper_id: str, years: int = 3) -> int:
        async for db in get_db():
            from sqlalchemy import text
            cutoff = datetime.utcnow() - timedelta(days=years*365)
            result = await db.execute(text("""
                SELECT COUNT(*) FROM literature.citations c
                JOIN literature.papers p ON c.citing_paper_id = p.id
                WHERE c.cited_paper_id = :pid AND p.published_date >= :cutoff
            """), {"pid": paper_id, "cutoff": cutoff})
            return result.scalar() or 0
    
    async def _get_paper(self, paper_id: str):
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Paper
            result = await db.execute(select(Paper).where(Paper.id == paper_id))
            return result.scalar_one_or_none()
    
    async def _get_open_anomalies_in_category(self, category: str):
        """Map categories to anomalies - simplified."""
        # Would need a mapping from paper categories to anomaly types
        # For now, return empty
        return []
    
    async def _get_recent_papers_for_anomaly(self, anomaly, years: int = 3) -> List[str]:
        """Find recent papers related to an anomaly."""
        if not anomaly.object_name:
            return []
        
        async for db in get_db():
            from sqlalchemy import select, text
            from cosmos.db.models import Paper
            result = await db.execute(text("""
                SELECT id FROM literature.papers
                WHERE (title ILIKE :name OR abstract ILIKE :name OR object_name ILIKE :name)
                AND published_date >= :cutoff
                LIMIT 10
            """), {
                "name": f"%{anomaly.object_name}%",
                "cutoff": datetime.utcnow() - timedelta(days=years*365)
            })
            return [str(r[0]) for r in result.fetchall()]
</action>
<acceptance_criteria>
- `cosmos/literature/gaps.py` has GapDetector class
- Detects 4 gap types: citation, temporal, anomaly, contradiction
- Uses PageRank for citation gaps
- Temporal analysis with 30%+ decline threshold
- Anomaly cross-reference from Phase 4
- Contradiction-based gaps from flagged contradictions
- Stores gaps with priority scores
- Retrieval with filters (category, min_priority, limit)
</acceptance_criteria>

### Task 4: Create Entity Resolution Module
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-22, D-23, D-24, D-25)
  - .planning/phases/02-ingestion/02-CONTEXT.md (D-18 - entity resolution)
  - cosmos/ingestion/entity_resolution.py (EntityResolver)
  - cosmos/ingestion/normalization.py (CoordinateNormalizer)
</read_first>
<action>
Create `cosmos/literature/entity_resolution.py`:

```python
"""Cross-source entity resolution: paper objects ↔ Phase 2 observations."""

from typing: List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import structlog
from itertools import combinations

from cosmos.ingestion.entity_resolution import EntityResolver as BaseEntityResolver
from cosmos.ingestion.normalization import CoordinateNormalizer
from cosmos.db.session import get_db
from cosmos.db.models import Paper, Observation, Object, EntityResolution
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class EntityMatch:
    paper_id: str
    observation_id: Optional[str]
    object_id: Optional[str]
    match_type: str  # coordinate_exact, coordinate_fuzzy, name_fuzzy, doi, arxiv_id
    confidence: float
    coordinates: Optional[Dict] = None
    name_similarity: Optional[float] = None
    coordinate_distance_arcsec: Optional[float] = None

class EntityResolver:
    """Resolve entities across papers, observations, and catalogs."""
    
    COORD_EXACT_ARCSEC = 1.0
    COORD_FUZZY_ARCSEC = 10.0
    NAME_FUZZY_THRESHOLD = 85
    
    def __init__(self):
        self.coord_normalizer = CoordinateNormalizer()
    
    async def resolve_object(self, name: str) -> Optional[str]:
        """Find or create object by name."""
        if not name:
            return None
        
        # Check existing objects
        async for db in get_db():
            from sqlalchemy import select, func
            from cosmos.db.models import Object
            
            result = await db.execute(
                select(Object).where(
                    func.lower(Object.name) == name.lower()
                )
            )
            obj = result.scalar_one_or_none()
            if obj:
                return str(obj.id)
        
        # Create new object
        return await self._create_object(name)
    
    async def _create_object(self, name: str) -> str:
        async for db in get_db():
            import uuid
            from cosmos.db.models import Object
            
            obj = Object(
                id=uuid.uuid4(),
                name=name,
                aliases=[name],
            )
            db.add(obj)
            await db.commit()
            return str(obj.id)
    
    async def resolve_paper_objects(self, paper_id: str) -> List[EntityMatch]:
        """Resolve all objects mentioned in a paper."""
        matches = []
        
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Paper
            
            result = await db.execute(select(Paper).where(Paper.id == paper_id))
            paper = result.scalar_one_or_none()
            if not paper:
                return []
        
        # Extract object names from paper metadata
        object_names = self._extract_object_names(paper)
        
        for name in object_names:
            obj_id = await self.resolve_object(name)
            
            # Try coordinate match with observations
            coords = self._get_coordinates_from_paper(paper, name)
            if coords:
                obs_matches = await self._match_coordinates(coords)
                for obs in obs_matches:
                    matches.append(EntityMatch(
                        paper_id=paper_id,
                        observation_id=obs.observation_id,
                        object_id=obs.object_id,
                        match_type="coordinate_exact" if obs.distance_arcsec <= self.COORD_EXACT_ARCSEC else "coordinate_fuzzy",
                        confidence=0.9 if obs.distance_arcsec <= self.COORD_EXACT_ARCSEC else 0.7,
                        coordinates=coords,
                        coordinate_distance_arcsec=obs.distance_arcsec,
                    ))
            
            # Name-based fallback
            for name in object_names:
                matches.append(EntityMatch(
                    paper_id=paper_id,
                    object_id=await self.resolve_object(name),
                    match_type="name_fuzzy",
                    confidence=0.5,
                ))
        
        # Store resolutions
        for match in matches:
            await self._store_resolution(match)
        
        return matches
    
    def _extract_object_names(self, paper) -> List[str]:
        """Extract astronomical object names from paper."""
        names = set()
        
        # From metadata
        if paper.metadata:
            if "object_name" in paper.metadata:
                names.add(paper.metadata["object_name"])
            if "target_name" in paper.metadata:
                names.add(paper.metadata["target_name"])
            if "objects" in paper.metadata and isinstance(paper.metadata["objects"], list):
                names.update(paper.metadata["objects"])
        
        # From title/abstract (simple extraction)
        text = f"{paper.title or ''} {paper.abstract or ''}"
        # Simple pattern: known catalog prefixes
        import re
        patterns = [
            r'\b(HD|HIP|TYC|Gaia|WISE|2MASS|SDSS|PSR|FRB|GRB|SN|AT|ZTF)\s+\d+\w*\b',
            r'\b(Kepler|K2|TESS|TOI)\s+\d+\.?\d*\b',
            r'\b(PSR|FRB|GRB|SN)\s+\d{4}[+-]\d{4}\b',
        ]
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            names.update(matches)
        
        return list(names)
    
    def _get_coordinates_from_paper(self, paper, name: str) -> Optional[Dict]:
        """Extract coordinates for a specific object from paper."""
        # Check metadata for coordinates
        if paper.metadata and "coordinates" in paper.metadata:
            return paper.metadata["coordinates"]
        
        # Check numerical results for coordinates
        if paper.numerical_results:
            for nr in paper.numerical_results:
                if "ra" in nr.get("quantity", "").lower() and "dec" in nr.get("quantity", "").lower():
                    return nr
        
        return None
    
    async def _match_coordinates(self, coords: Dict) -> List["ObservationMatch"]:
        """Match coordinates to Phase 2 observations."""
        from cosmos.ingestion.entity_resolution import EntityResolver as BaseEntityResolver
        
        ra = coords.get("ra")
        dec = coords.get("dec")
        if ra is None or dec is None:
            return []
        
        async for db in get_db():
            from sqlalchemy import select, func
            from cosmos.db.models import Observation
            
            # Use PostGIS-style query for coordinate matching
            # This is a simplified version - production would use PostGIS
            result = await db.execute(select(Observation).where(
                Observation.coordinates.isnot(None)
            ))
            observations = result.scalars().all()
        
        matches = []
        for obs in observations:
            if obs.coordinates:
                obs_ra = obs.coordinates.get("ra")
                obs_dec = obs.coordinates.get("dec")
                if obs_ra is not None and obs_dec is not None:
                    distance = self._angular_distance(ra, dec, obs_ra, obs_dec)
                    if distance <= self.COORD_FUZZY_ARCSEC:
                        matches.append(ObservationMatch(
                            observation_id=str(obs.id),
                            object_id=str(obs.object_id) if obs.object_id else None,
                            distance_arcsec=distance,
                        ))
        
        return matches
    
    def _angular_distance(self, ra1, dec1, ra2, dec2) -> float:
        """Calculate angular distance in arcseconds."""
        import math
        ra1_rad = math.radians(ra1)
        dec1_rad = math.radians(dec1)
        ra2_rad = math.radians(ra2)
        dec2_rad = math.radians(dec2)
        
        cos_dist = (math.sin(dec1_rad) * math.sin(dec2_rad) + 
                   math.cos(dec1_rad) * math.cos(dec2_rad) * math.cos(ra1_rad - ra2_rad))
        cos_dist = max(-1, min(1, cos_dist))
        distance_rad = math.acos(cos_dist)
        return math.degrees(distance_rad) * 3600  # arcseconds
    
    async def _store_resolution(self, match: EntityMatch):
        async for db in get_db():
            import uuid
            from cosmos.db.models import EntityResolution
            
            resolution = EntityResolution(
                id=uuid.uuid4(),
                paper_id=match.paper_id,
                observation_id=match.observation_id,
                object_id=match.object_id,
                source="paper",
                match_type=match.match_type,
                confidence=match.confidence,
                coordinates=match.coordinates,
                name_similarity=match.name_similarity,
                coordinate_distance_arcsec=match.coordinate_distance_arcsec,
            )
            db.add(resolution)
            await db.commit()
    
    def resolve_object(self, name: str) -> Optional[str]:
        """Synchronous wrapper for resolve_object."""
        import asyncio
        return asyncio.run(self.resolve_object(name))
</action>
<acceptance_criteria>
- `cosmos/literature/entity_resolution.py` has EntityResolver class
- Coordinate-based matching (1" exact, 10" fuzzy) using SkyCoord
- Name-based fuzzy matching (85% threshold)
- Hybrid: coordinate first, name fallback
- Links papers to Phase 2 observations
- Stores resolutions in entity_resolutions table
</acceptance_criteria>

### Task 5: Update Literature API with Contradiction, Gap, Entity Resolution Endpoints
<read_first>
  - cosmos/api/routes/literature.py (from Plan 03)
</read_first>
<action>
Update `cosmos/api/routes/literature.py` - add contradiction, gap, entity resolution endpoints (already in Plan 03, but ensure implementation):

```python
# Already added in Plan 03, ensure these work:
# GET /api/v1/literature/contradictions
# GET /api/v1/literature/gaps
# GET /api/v1/literature/entity-resolutions/{paper_id}
# POST /api/v1/literature/resolve-entity/{paper_id}
```

Update `cosmos/literature/__init__.py` exports:

```python
from cosmos.literature.contradiction import ContradictionDetector
from cosmos.literature.gaps import GapDetector
from cosmos.literature.entity_resolution import EntityResolver, EntityMatch
```

</action>
<acceptance_criteria>
- ContradictionDetector finds contradictions with >3σ threshold
- GapDetector finds 4 gap types with priority scores
- EntityResolver links papers to observations via coordinates (1"/10") and names (85%)
- All endpoints return proper responses
</acceptance_criteria>

### Task 6: Update CLI with Contradiction, Gap, Entity Commands
<read_first>
  - cosmos/cli.py (literature command group)
</read_first>
<action>
Add to `cosmos/cli.py` literature command group:

```python
@literature.command()
@click.option("--object-name", help="Filter by object name")
@click.option("--min-sigma", default=3.0, help="Minimum sigma discrepancy")
@click.option("--limit", default=50, help="Limit results")
def contradictions(object_name: str, min_sigma: float, limit: int):
    """List detected contradictions."""
    async def _contradictions():
        detector = ContradictionDetector()
        results = await detector.get_contradictions(
            object_name=object_name,
            min_significance=min_sigma,
            limit=limit,
        )
        
        table = Table(title="Contradictions")
        table.add_column("Object", style="cyan")
        table.add_column("Quantity", style="white")
        table.add_column("Sigma", style="red")
        table.add_column("Paper 1", style="white")
        table.add_column("Paper 2", style="white")
        table.add_column("Status", style="green")
        
        for c in results:
            table.add_row(
                c["object_name"] or "Unknown",
                c["quantity"],
                f"{c['discrepancy_sigma']:.1f}σ",
                c["paper1_id"][:8],
                c["paper2_id"][:8],
                c["status"],
            )
        
        console.print(table)
    
    asyncio.run(_contradictions())

@literature.command()
@click.option("--category", type=click.Choice(["citation", "temporal", "anomaly", "contradiction"]))
@click.option("--min-priority", default=0.5, help="Minimum priority score")
@click.option("--limit", default=50, help="Limit results")
def gaps(category: str, min_priority: float, limit: int):
    """List detected research gaps."""
    async def _gaps():
        detector = GapDetector()
        results = await detector.get_gaps(
            category=category,
            min_priority=min_priority,
            limit=limit,
        )
        
        table = Table(title="Research Gaps")
        table.add_column("Topic", style="cyan")
        table.add_column("Category", style="white")
        table.add_column("Priority", style="red")
        table.add_column("Citation Centrality", style="white")
        table.add_column("Temporal Decline", style="white")
        
        for g in results:
            table.add_row(
                g["topic"][:50],
                g["category"],
                f"{g['priority_score']:.2f}",
                f"{g.get('citation_centrality', 0):.4f}",
                f"{g.get('temporal_decline', 0):.1%}",
            )
        
        console.print(table)
    
    asyncio.run(_gaps())

@literature.command()
@click.option("--pub-id", required=True, help="Paper ID to resolve")
def resolve_entity(pub_id: str):
    """Resolve entities for a paper."""
    async def _resolve():
        resolver = EntityResolver()
        matches = await resolver.resolve_paper_objects(pub_id)
        
        table = Table(title=f"Entity Resolutions for {pub_id}")
        table.add_column("Type", style="cyan")
        table.add_column("Object ID", style="white")
        table.add_column("Observation ID", style="white")
        table.add_column("Confidence", style="green")
        table.add_column("Coord Distance", style="yellow")
        table.add_column("Name Sim", style="yellow")
        
        for m in matches:
            table.add_row(
                m.match_type,
                str(m.object_id)[:8] if m.object_id else "N/A",
                str(m.observation_id)[:8] if m.observation_id else "N/A",
                f"{m.confidence:.2f}",
                f"{m.coordinate_distance_arcsec:.1f}\"" if m.coordinate_distance_arcsec else "N/A",
                f"{m.name_similarity:.1f}%" if m.name_similarity else "N/A",
            )
        
        console.print(table)
    
    asyncio.run(_resolve())
```
</action>
<acceptance_criteria>
- `python -m cosmos.cli literature contradictions --min-sigma 3.0` lists contradictions
- `python -m cosmos.cli literature gaps --category temporal --min-priority 0.5` lists gaps
- `python -m cosmos.cli literature resolve-entity --pub-id <id>` resolves entities
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.cli literature contradictions --min-sigma 3.0` lists contradictions with >3σ
- `python -m cosmos.cli literature gaps --category temporal --min-priority 0.5` lists temporal gaps
- `python -m cosmos.cli literature resolve-entity --pub-id <id>` resolves paper entities
- Contradiction detection finds >3σ discrepancies in numerical results
- Gap detection finds 4 types with priority scores
- Entity resolution links papers to Phase 2 observations (1"/10")
- All endpoints return proper JSON responses

## Must Haves (Goal-Backward Verification)
- [ ] ContradictionDetector: >3σ threshold on normalized numerical results
- [ ] GapDetector: 4 gap types (citation, temporal, anomaly, contradiction) with priority scores
- [ ] EntityResolver: coordinate match (1"/10") + name fuzzy (85%)
- [ ] Cross-source entity resolution: paper ↔ observation ↔ object
- [ ] Contradiction storage and retrieval with filters
- [ ] Gap storage and retrieval with category/priority filters
- [ ] Entity resolution storage and retrieval
- [ ] CLI commands for all three
- [ ] API endpoints for all three