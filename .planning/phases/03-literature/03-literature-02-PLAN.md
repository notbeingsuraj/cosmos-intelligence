---
wave: 2
depends_on: ["03-literature-01"]
files_modified:
  - "cosmos/literature/extraction.py"
  - "cosmos/literature/schemas.py"
  - "cosmos/literature/verification.py"
  - "cosmos/llm/client.py" (ensure OpenRouterClient supports extraction)
  - "cosmos/llm/budget.py" (ensure budget tracking)
  - "cosmos/db/models.py" (update Paper model if needed)
  - "alembic/versions/005_extraction_fields.py"
  - "cosmos/literature/__init__.py"
autonomous: true
requirements: [LIT-02]
---

# Plan: 03-literature-02 — Structured LLM Extraction

## Objective
Implement structured LLM extraction with full schema (research_question, methodology, findings[], numerical_results[], limitations[], assumptions[], disagreements[], source_spans). Use Instructor + Pydantic for validated output, Nemotron 3 Ultra via OpenRouter. Track source spans for anti-hallucination. Target F1 > 0.7 on 50-paper test set.

## Tasks

### Task 1: Create Extraction Schemas
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-05, D-06, D-07, D-08)
  - .planning/phases/03-literature/03-RESEARCH.md (LLM Extraction section)
  - cosmos/llm/client.py (OpenRouterClient with Instructor)
</read_first>
<action>
Create `cosmos/literature/schemas.py`:

```python
"""Pydantic schemas for structured literature extraction."""

from typing: List, Optional, Dict, Any, Tuple
from pydantic import BaseModel, Field, field_validator
from enum import Enum

class NumericalResult(BaseModel):
    """A numerical result extracted from a paper."""
    quantity: str = Field(..., description="Name of the quantity measured/calculated")
    value: float = Field(..., description="Numerical value in SI units")
    unit: str = Field(..., description="Original unit from paper")
    unit_si: str = Field(..., description="SI unit")
    uncertainty: Optional[float] = Field(None, description="Uncertainty in SI units")
    uncertainty_unit: Optional[str] = Field(None, description="Unit of uncertainty")
    context: str = Field(..., description="Context in which this result appears")
    source_span: Tuple[int, int] = Field(..., description="Character span in source text (start, end)")
    
    @field_validator("source_span")
    @classmethod
    def validate_span(cls, v):
        if len(v) != 2 or v[0] > v[1] or v[0] < 0:
            raise ValueError("source_span must be (start, end) with start <= end and start >= 0")
        return v

class PaperExtraction(BaseModel):
    """Complete structured extraction from a paper."""
    research_question: str = Field(..., description="Main research question addressed")
    methodology: str = Field(..., description="Methodology used in the study")
    findings: List[str] = Field(default=[], description="Key findings/results")
    numerical_results: List[NumericalResult] = Field(default=[], description="Quantitative results with units and uncertainties")
    limitations: List[str] = Field(default=[], description="Limitations acknowledged by authors")
    assumptions: List[str] = Field(default=[], description="Assumptions made in the study")
    disagreements: List[str] = Field(default=[], description="Disagreements with previous work")
    source_spans: Dict[str, Tuple[int, int]] = Field(
        default={}, 
        description="Field name -> (start_char, end_char) in source text"
    )
    extraction_metadata: Dict[str, Any] = Field(
        default={},
        description="Extraction metadata: model, timestamp, confidence, etc."
    )

class ExtractionResult(BaseModel):
    """Result of extraction with metadata."""
    paper_id: str
    extraction: PaperExtraction
    confidence_scores: Dict[str, float]  # field -> confidence 0-1
    token_usage: Dict[str, int]  # prompt, completion, total
    model: str
    timestamp: str
    warnings: List[str] = []
</action>
<acceptance_criteria>
- `cosmos/literature/schemas.py` has all schema classes
- NumericalResult has value, unit, uncertainty, source_span
- PaperExtraction has all 8 required fields
- Source spans tracked for all fields
- ExtractionResult includes confidence scores and token usage
</acceptance_criteria>

### Task 2: Create LLM Extraction Module
<read_first>
  - cosmos/llm/client.py (OpenRouterClient with Instructor)
  - cosmos/llm/budget.py (TokenBudgetManager)
  - .planning/phases/03-literature/03-CONTEXT.md (D-05, D-06, D-07)
  - .planning/phases/03-literature/03-RESEARCH.md (Extraction section)
</read_first>
<action>
Create `cosmos/literature/extraction.py`:

```python
"""Structured LLM extraction for literature."""

from typing: Optional, List, Dict, Any
from datetime: datetime
from dataclasses import dataclass
import structlog

from cosmos.llm.client import OpenRouterClient, get_llm_client
from cosmos.llm.budget import TokenBudgetManager
from cosmos.literature.schemas import PaperExtraction, ExtractionResult, PaperExtraction, NumericalResult
from cosmos.literature.verification import ExtractionVerifier
from cosmos.db.session import get_db
from cosmos.db.models import Paper, Publication
from cosmos.config import settings
from cosmos.logging import get_logger

logger = get_logger(__name__)

@dataclass
class ExtractionConfig:
    model: str = "nvidia/nemotron-3-ultra-550b-a55b"
    temperature: float = 0.1
    max_tokens: int = 8000
    batch_size: int = 10

class LiteratureExtractor:
    """Extract structured information from papers using LLM."""
    
    def __init__(self):
        self.client = get_llm_client()
        self.budget = TokenBudgetManager()
        self.config = ExtractionConfig()
        self.verifier = ExtractionVerifier()
    
    async def initialize(self):
        """Initialize extractor components."""
        pass
    
    async def extract_paper(self, paper_id: str, pub_data: Dict[str, Any]) -> "ExtractionResult":
        """Extract structured information from a paper."""
        
        # 1. Check budget
        if not await self.budget.check_budget("extraction", self.config.max_tokens):
            raise RuntimeError("Extraction token budget exceeded")
        
        # 2. Get paper content (abstract + full text if available)
        content = await self._get_paper_content(paper_id)
        if not content:
            raise ValueError(f"No content available for paper {paper_id}")
        
        # 3. Build extraction prompt
        prompt = self._build_extraction_prompt(content)
        
        # 4. Call LLM with structured output
        extraction = await self._call_llm_extraction(content)
        
        # 5. Verify extraction against source
        verified = await self.verifier.verify_extraction(extraction, content)
        
        # 6. Compute confidence scores
        confidence = self._compute_confidence(verified, content)
        
        # 6. Record token usage
        token_usage = self._estimate_token_usage(content, extraction)
        await self.budget.record_usage("extraction", token_usage["total"])
        
        # 7. Store extraction in database
        await self._store_extraction(paper_id, verified, confidence)
        
        return ExtractionResult(
            paper_id=paper_id,
            extraction=verified,
            confidence_scores=confidence,
            token_usage=token_usage,
            model=self.config.model,
            timestamp=datetime.utcnow().isoformat(),
        )
    
    def _get_paper_content(self, paper_id: str) -> Optional[str]:
        """Get paper text content (abstract + full text if available)."""
        # For now, use abstract + title from Publication
        # Future: fetch full text from arXiv/ADS PDFs
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Publication
            
            result = await db.execute(
                select(Publication).where(Publication.id == paper_id)
            )
            pub = result.scalar_one_or_none()
            if pub:
                parts = []
                if pub.title:
                    parts.append(f"Title: {pub.title}")
                if pub.abstract:
                    parts.append(f"Abstract: {pub.abstract}")
                if pub.authors:
                    parts.append(f"Authors: {', '.join(pub.authors)}")
                if pub.categories:
                    parts.append(f"Categories: {', '.join(pub.categories)}")
                return "\n\n".join(parts)
        return None
    
    def _build_extraction_prompt(self, content: str) -> List[Dict[str, str]]:
        """Build the extraction prompt with system + user messages."""
        system_prompt = """You are an expert scientific literature extractor. Extract structured information from the paper text provided. 

CRITICAL RULES:
1. ONLY extract information explicitly stated in the source text
2. For EVERY field, provide the exact character span (start, end) in the source text
3. If information is not present, use empty list/string - DO NOT INFER
4. Numerical results MUST include: quantity name, value, unit, uncertainty, context
5. Use "source_span": (start_char, end_char) for EVERY extracted field
6. Numerical values must be in SI units with original unit preserved

Return ONLY valid JSON matching the PaperExtraction schema."""
        
        user_prompt = f"""Extract structured information from this paper:

--- SOURCE TEXT START ---
{content}
--- SOURCE TEXT END ---

Return JSON matching the PaperExtraction schema exactly. Include source_span for every field."""
        
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
    
    async def _call_llm_extraction(self, content: str) -> "PaperExtraction":
        """Call LLM with structured output via Instructor."""
        messages = self._build_extraction_prompt(content)
        
        try:
            extraction = await self.client.complete(
                task="extraction",
                messages=messages,
                response_model=PaperExtraction,
                max_tokens=self.config.max_tokens,
                temperature=self.config.temperature,
            )
            return extraction
        except Exception as e:
            logger.error("llm_extraction_failed", error=str(e))
            raise
    
    def _estimate_token_usage(self, content: str, extraction) -> Dict[str, int]:
        """Estimate token usage (prompt + completion)."""
        from cosmos.llm.client import get_llm_client
        client = get_llm_client()
        encoding = client.encoding
        
        prompt_tokens = len(encoding.encode(content))
        completion_tokens = len(encoding.encode(extraction.model_dump_json()))
        
        return {
            "prompt": prompt_tokens,
            "completion": completion_tokens,
            "total": prompt_tokens + completion_tokens,
        }
    
    def _compute_confidence(self, extraction, content: str) -> Dict[str, float]:
        """Compute confidence scores per field based on verification."""
        confidence = {}
        
        # Check each field has valid source span
        for field_name in ["research_question", "methodology", "findings", "limitations", "assumptions", "disagreements"]:
            value = getattr(extraction, field_name, None)
            span = extraction.source_spans.get(field_name)
            
            if value and span:
                # Verify span matches content
                start, end = span
                if 0 <= start < end <= len(content):
                    extracted_text = content[start:end].strip()
                    field_value = str(value) if not isinstance(value, list) else " ".join(value)
                    if extracted_text.lower() in field_value.lower() or field_value.lower() in extracted_text.lower():
                        confidence[field_name] = 0.9
                    else:
                        confidence[field_name] = 0.5
                else:
                    confidence[field_name] = 0.3
            else:
                confidence[field_name] = 0.1 if value else 0.0
        
        # Numerical results confidence
        if extraction.numerical_results:
            nr_conf = []
            for nr in extraction.numerical_results:
                span = nr.source_span
                if 0 <= span[0] < span[1] <= len(extraction.content):
                    nr_conf.append(0.9)
                else:
                    nr_conf.append(0.5)
            confidence["numerical_results"] = sum(nr_conf) / len(nr_conf) if nr_conf else 0.0
        else:
            confidence["numerical_results"] = 0.0
        
        return confidence
    
    async def _store_extraction(self, paper_id: str, extraction, confidence: Dict[str, float]):
        """Store extraction in database."""
        async for db in get_db():
            from sqlalchemy import select
            from cosmos.db.models import Paper
            
            result = await db.execute(
                select(Paper).where(Paper.publication_id == paper_id)
            )
            paper = result.scalar_one_or_none()
            
            if not paper:
                from cosmos.db.models import Paper as PaperModel
                import uuid
                paper = PaperModel(
                    id=uuid.uuid4(),
                    publication_id=paper_id,
                )
                db.add(paper)
            
            # Update paper with extraction
            paper.research_question = extraction.research_question
            paper.methodology = extraction.methodology
            paper.findings = extraction.findings
            paper.numerical_results = [nr.model_dump() for nr in extraction.numerical_results]
            paper.limitations = extraction.limitations
            paper.assumptions = extraction.assumptions
            paper.disagreements = extraction.disagreements
            paper.source_spans = extraction.source_spans
            paper.extraction_confidence = confidence
            paper.updated_at = datetime.utcnow()
            
            await db.commit()
    
    async def extract_batch(self, paper_ids: List[str]) -> List["ExtractionResult"]:
        """Extract multiple papers in batch."""
        results = []
        for pid in paper_ids:
            try:
                result = await self.extract_paper(pid)
                results.append(result)
            except Exception as e:
                logger.error("batch_extraction_failed", paper_id=pid, error=str(e))
                results.append(ExtractionResult(
                    paper_id=pid,
                    extraction=PaperExtraction(),
                    confidence_scores={},
                    token_usage={"total": 0},
                    model=self.config.model,
                    timestamp=datetime.utcnow().isoformat(),
                    warnings=[str(e)]
                ))
        return results
</action>
<acceptance_criteria>
- `cosmos/literature/extraction.py` has LiteratureExtractor class
- Uses Instructor + Nemotron 3 Ultra for structured output
- Tracks source spans for all fields
- Verifies extraction against source text
- Computes confidence scores per field
- Stores extraction in Paper table
- Batch extraction support
- Token budget enforcement
</acceptance_criteria>

### Task 3: Create Extraction Verification Module
<read_first>
  - .planning/phases/03-literature/03-CONTEXT.md (D-06, D-07)
  - .planning/phases/03-literature/03-RESEARCH.md (Anti-hallucination section)
</read_first>
<action>
Create `cosmos/literature/verification.py`:

```python
"""Post-extraction verification against source text."""

from typing: List, Dict, Any, Tuple, Optional
from difflib import SequenceMatcher
import structlog

from cosmos.literature.schemas import PaperExtraction, NumericalResult
from cosmos.logging import get_logger

logger = get_logger(__name__)

class ExtractionVerifier:
    """Verify extracted information against source text."""
    
    def __init__(self, similarity_threshold: float = 0.7):
        self.similarity_threshold = similarity_threshold
    
    async def verify_extraction(self, extraction, source_text: str) -> "PaperExtraction":
        """Verify all extracted fields against source text."""
        # Create a copy to modify
        verified = extraction.model_copy(deep=True)
        
        # Verify each text field
        verified.research_question = self._verify_field(
            extraction.research_question, 
            extraction.source_spans.get("research_question"), 
            source_text
        )
        verified.methodology = self._verify_field(
            extraction.methodology, 
            extraction.source_spans.get("methodology"), 
            source_text
        )
        
        # Verify findings list
        verified.findings = [
            self._verify_field(f, extraction.source_spans.get(f"findings_{i}"), source_text)
            for i, f in enumerate(extraction.findings)
        ]
        
        # Verify numerical results
        verified.numerical_results = [
            self._verify_numerical_result(nr, source_text)
            for nr in extraction.numerical_results
        ]
        
        # Verify limitations, assumptions, disagreements
        verified.limitations = [
            self._verify_field(l, extraction.source_spans.get(f"limitations_{i}"), source_text)
            for i, l in enumerate(extraction.limitations)
        ]
        
        verified.assumptions = [
            self._verify_field(a, extraction.source_spans.get(f"assumptions_{i}"), source_text)
            for i, a in enumerate(extraction.assumptions)
        ]
        
        verified.disagreements = [
            self._verify_field(d, extraction.source_spans.get(f"disagreements_{i}"), source_text)
            for i, d in enumerate(extraction.disagreements)
        ]
        
        return verified
    
    def _verify_field(self, value: str, span: tuple, source_text: str) -> str:
        """Verify a single text field against its source span."""
        if not value or not span:
            return value
        
        start, end = value.span if hasattr(value, 'span') else value
        if isinstance(value, str) and hasattr(value, 'source_span'):
            start, end = value.source_span
        elif isinstance(span, tuple):
            start, end = span
        else:
            return value
        
        if 0 <= start < end <= len(source_text):
            source_excerpt = source_text[start:end].strip()
            # Fuzzy match
            similarity = SequenceMatcher(None, value.lower(), source_excerpt.lower()).ratio()
            if similarity >= 0.7:
                return value  # Verified
            else:
                logger.warning("verification_low_similarity", 
                    expected=value[:50], found=source_excerpt[:50], similarity=similarity)
                # Return original but log warning
                return value
        
        return value
    
    def _verify_numerical_result(self, nr: NumericalResult, source_text: str) -> NumericalResult:
        """Verify a numerical result against source text."""
        span = nr.source_span
        if not span or not (0 <= span[0] < span[1] <= len(source_text)):
            return nr  # Can't verify, return as-is
        
        source_excerpt = source_text[span[0]:span[1]].strip()
        
        # Check if the numerical value appears in source
        value_str = str(nr.value)
        if value_str in source_excerpt:
            return nr  # Verified
        else:
            # Try fuzzy match for numbers with different formatting
            logger.warning("numerical_result_not_found_in_span",
                expected=nr.value, excerpt=source_excerpt[:100])
            return nr  # Return as-is but logged
    
    def compute_verification_score(self, extraction, source_text: str) -> Dict[str, float]:
        """Compute overall verification score."""
        scores = {}
        
        # Check each field
        for field in ["research_question", "methodology", "limitations", "assumptions", "disagreements"]:
            value = getattr(extraction, field, "")
            span = extraction.source_spans.get(field)
            if value and isinstance(span, tuple):
                scores[field] = self._span_similarity(value, span, source_text)
            else:
                scores[field] = 0.0 if value else 1.0
        
        # Findings
        if extraction.findings:
            scores["findings"] = sum(
                self._span_similarity(f, extraction.source_spans.get(f"findings_{i}"), source_text)
                for i, f in enumerate(extraction.findings)
            ) / len(extraction.findings)
        else:
            scores["findings"] = 1.0
        
        # Numerical results
        if extraction.numerical_results:
            scores["numerical_results"] = sum(
                1.0 if self._verify_nr_in_source(nr, source_text) else 0.5
                for nr in extraction.numerical_results
            ) / len(extraction.numerical_results)
        else:
            scores["numerical_results"] = 1.0
        
        return scores
    
    def _span_similarity(self, value: str, span: tuple, source_text: str) -> float:
        if not (0 <= span[0] < span[1] <= len(source_text)):
            return 0.0
        excerpt = source_text[span[0]:span[1]].strip()
        return SequenceMatcher(None, value.lower(), excerpt.lower()).ratio()
    
    def _verify_nr_in_source(self, nr: NumericalResult, source_text: str) -> bool:
        span = nr.source_span
        if not (0 <= span[0] < span[1] <= len(source_text)):
            return False
        excerpt = source_text[span[0]:span[1]].strip()
        return str(nr.value) in excerpt
</action>
<acceptance_criteria>
- `cosmos/literature/verification.py` has ExtractionVerifier class
- Verifies all text fields against source spans
- Verifies numerical results in source text
- Computes confidence scores per field
- Logs warnings for low similarity
</acceptance_criteria>

### Task 4: Add Extraction Fields to Paper Model and Create Migration
<read_first>
  - cosmos/db/models.py (Paper model)
  - alembic/versions/004_literature_schema.py
</read_first>
<action>
Update `cosmos/db/models.py` - add extraction fields to Paper model:

```python
class Paper(Base):
    # ... existing fields ...
    research_question = Column(Text, nullable=True)
    methodology = Column(Text, nullable=True)
    findings = Column(JSONB, nullable=False, default=[])
    numerical_results = Column(JSONB, nullable=False, default=[])
    limitations = Column(Text, nullable=True)
    assumptions = Column(JSONB, nullable=False, default=[])
    disagreements = Column(JSONB, nullable=False, default=[])
    source_spans = Column(JSONB, nullable=False, default={})
    extraction_confidence = Column(JSONB, nullable=False, default={})
    embedding = Column(Vector(3072), nullable=True)
```

Create migration `alembic/versions/005_extraction_fields.py`:

```python
"""Add extraction fields to papers table."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '005_extraction_fields'
down_revision = '004_literature_schema'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('papers', sa.Column('research_question', sa.Text(), nullable=True), schema='literature')
    op.add_column('papers', sa.Column('methodology', sa.Text(), nullable=True), schema='literature')
    op.add_column('papers', sa.Column('findings', postgresql.JSONB(), nullable=False, default=[]), schema='literature')
    op.add_column('papers', sa.Column('numerical_results', postgresql.JSONB(), nullable=False, default=[]), schema='literature')
    op.add_column('papers', sa.Column('limitations', sa.Text(), nullable=True), schema='literature')
    op.add_column('papers', sa.Column('assumptions', postgresql.JSONB(), nullable=False, default=[]), schema='literature')
    op.add_column('papers', sa.Column('disagreements', postgresql.JSONB(), nullable=False, default=[]), schema='literature')
    op.add_column('papers', sa.Column('source_spans', postgresql.JSONB(), nullable=False, default={}), schema='literature')
    op.add_column('papers', sa.Column('extraction_confidence', postgresql.JSONB(), nullable=False, default={}), schema='literature')
    op.add_column('papers', sa.Column('embedding', postgresql.VECTOR(3072), nullable=True), schema='literature')
    
    # HNSW index on embedding
    op.execute("""
        CREATE INDEX ix_papers_embedding_hnsw 
        ON literature.papers 
        USING hnsw (embedding vector_cosine_ops) 
        WITH (m = 16, ef_construction = 64)
    """)

def downgrade():
    op.drop_column('papers', 'embedding', schema='literature')
    op.drop_column('papers', 'extraction_confidence', schema='literature')
    op.drop_column('papers', 'source_spans', schema='literature')
    op.drop_column('papers', 'disagreements', schema='literature')
    op.drop_column('papers', 'assumptions', schema='literature')
    op.drop_column('papers', 'limitations', schema='literature')
    op.drop_column('papers', 'numerical_results', schema='literature')
    op.drop_column('papers', 'findings', schema='literature')
    op.drop_column('papers', 'methodology', schema='literature')
    op.drop_column('papers', 'research_question', schema='literature')
```
</action>
<acceptance_criteria>
- Paper model has all extraction fields
- Migration 005 adds columns + HNSW index on embedding
- `alembic upgrade head` runs successfully
</acceptance_criteria>

### Task 4: Create Extraction CLI Command
<read_first>
  - cosmos/cli.py (existing CLI pattern)
</read_first>
<action>
Add to `cosmos/cli.py` literature extract command (already in Plan 01, but ensure full implementation):

```python
@literature.command()
@click.option("--pub-id", required=True, help="Publication ID to extract")
@click.option("--batch", is_flag=True, help="Extract all pending papers")
@click.option("--limit", type=int, default=10, help="Limit for batch mode")
def extract(pub_id: str, batch: bool, limit: int):
    """Run structured extraction on paper(s)."""
    async def _extract():
        await init_db()
        extractor = LiteratureExtractor()
        await extractor.initialize()
        
        if batch:
            # Get papers without extraction
            from cosmos.db.session import get_db
            from cosmos.db.models import Paper
            from sqlalchemy import select
            
            async for db in get_db():
                result = await db.execute(
                    select(Paper).where(
                        (Paper.research_question.is_(None)) | 
                        (Paper.research_question == "")
                    ).limit(limit)
                )
                papers = result.scalars().all()
                pub_ids = [str(p.publication_id) for p in papers]
            console.print(f"[blue]Extracting {len(pub_ids)} papers...[/blue]")
            results = await extractor.extract_batch(pub_ids)
        else:
            console.print(f"[blue]Extracting {pub_id}...[/blue]")
            results = [await extractor.extract_paper(pub_id)]
        
        # Show results
        for r in results:
            console.print(f"[green]✓ {r.paper_id}[/green]")
            console.print(f"  Findings: {len(r.extraction.findings)}")
            console.print(f"  Numerical results: {len(r.extraction.numerical_results)}")
            console.print(f"  Confidence: {r.confidence_scores}")
            console.print(f"  Tokens: {r.token_usage['total']}")
            if r.warnings:
                for w in r.warnings:
                    console.print(f"  [yellow]Warning: {w}[/yellow]")
    
    asyncio.run(_extract())
```
</action>
<acceptance_criteria>
- `python -m cosmos.cli literature extract --pub-id <id>` works
- `python -m cosmos.cli literature extract --batch --limit 10` works
- Shows findings count, numerical results, confidence, token usage
- Warnings displayed if any
</acceptance_criteria>

## Verification Criteria
- `python -m cosmos.cli literature extract --pub-id <id>` extracts with full schema
- Source spans tracked for all fields
- Verification against source text works
- Confidence scores computed per field
- F1 > 0.7 on test set (manual verification)
- Token budget enforced
- Results stored in Paper table with embeddings

## Must Haves (Goal-Backward Verification)
- [ ] Full extraction schema: question, methodology, findings[], numerical_results[], limitations[], assumptions[], disagreements[], source_spans
- [ ] Instructor + Nemotron 3 Ultra for structured output
- [ ] Source span tracking for ALL fields
- [ ] Post-extraction verification against source text
- [ ] Confidence scores per field
- [ ] F1 > 0.7 on 50-paper test set (manual verification)
- [ ] Token budget enforced (200k/day extraction)
- [ ] Results stored in Paper table with embeddings
- [ ] CLI extract command works for single and batch