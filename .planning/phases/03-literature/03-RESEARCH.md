# Phase 3: Literature Intelligence - Research

**Generated:** 2026-12-01
**Phase:** 3 - Literature Intelligence
**Status:** Research Complete

---

## Research Objective

Research how to implement Phase 3: Literature Intelligence - Daily publication discovery from ADS/arXiv, structured LLM extraction, citation graph with semantic search, contradiction detection, and gap detection.

---

## Key Technical Approaches

### 1. Publication Discovery (ADS + arXiv)

**ADS API:**
- Endpoint: `https://api.adsabs.harvard.edu/v1/search/query`
- Query: `database:astronomy (astro-ph OR gr-qc OR hep-th OR physics.space-ph)`
- Fields: `bibcode,title,author,abstract,keyword,pubdate,doi,affiliation,citation_count,read_count`
- Rate limit: 1000 req/hour (configurable)
- XML response format with Solr-style docs

**arXiv API:**
- Endpoint: `http://export.arxiv.org/api/query`
- Categories: `astro-ph, astro-ph.CO, astro-ph.EP, astro-ph.GA, astro-ph.HE, astro-ph.IM, astro-ph.SR, gr-qc, hep-th, physics.space-ph`
- Rate limit: 1 request/3 seconds (strict)
- Atom/XML format with namespaces
- Use RSS feed for metadata discovery as fallback

**Crossref/Semantic Scholar:**
- DOI enrichment for citation counts, reference lists
- Semantic Scholar for influencer scores, citation context
- Use as metadata enrichment, not primary discovery

### 2. Structured LLM Extraction

**Model:** Nemotron 3 Ultra (via OpenRouter) with Instructor for structured output

**Schema (Pydantic):**
```python
class PaperExtraction(BaseModel):
    research_question: str
    methodology: str
    findings: List[str]
    numerical_results: List[Dict[str, Any]]  # value, unit, uncertainty, context
    limitations: List[str]
    assumptions: List[str]
    disagreements: List[str]
    source_spans: Dict[str, Tuple[int, int]]  # field -> (start, end) in source text
```

**Anti-hallucination:**
- Instructor with Pydantic validation
- source_span tracking for every extracted field
- Post-extraction verification: fuzzy match claimed numbers against source text
- Confidence scoring per field

**Token Budget:** 200k tokens/day for extraction (configured in LLM settings)

### 3. Citation Graph with pgvector

**Schema:**
```sql
-- Nodes
CREATE TABLE papers (...);
CREATE TABLE authors (...);
CREATE TABLE objects (...);
CREATE TABLE instruments (...);
CREATE TABLE claims (...);

-- Edges
CREATE TABLE citations (citing_paper_id, cited_paper_id, citation_type, context);
CREATE TABLE paper_authors (paper_id, author_id);
CREATE TABLE paper_objects (paper_id, object_id);
CREATE TABLE paper_instruments (paper_id, instrument_id);
CREATE TABLE paper_claims (paper_id, claim_id);

-- Embeddings
ALTER TABLE papers ADD COLUMN embedding vector(3072);
CREATE INDEX ON papers USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64);
```

**Embedding Model:** text-embedding-3-large (3072-dim) via OpenRouter

**Hybrid Search:**
1. Embed query → HNSW candidate retrieval (k=100)
2. Metadata filter (date, category, object, instrument)
3. Rerank → return top-k
Target: <500ms for "exoplanet atmosphere water vapor"

### 4. Contradiction Detection

**Heuristic Approach:**
1. Entity resolution: Group papers by object (coordinate match 1"/10" + name fuzzy 85%)
2. For each object, compare numerical_results across papers
3. Convert to SI units, compute discrepancy in combined uncertainty
4. Flag if |value1 - value2| > 3 * sqrt(unc1² + unc2²)
5. Output: flagged pairs with object, conflicting values, significance, papers

**Statistical Details:**
- Extract numerical_results with units
- UnitNormalizer converts to SI (astropy.units)
- Combined uncertainty: sqrt(σ1² + σ2²)
- Threshold: 3σ (configurable per domain)

### 5. Gap Detection

**Hybrid Strategy:**
1. Citation Centrality: PageRank on citation graph → high in-degree, low out-degree = unresolved
2. Temporal Trends: Publication rate by keyword/category → declining rate + open anomalies
3. Anomaly Cross-reference: Link Phase 4 anomalies to papers mentioning related objects/phenomena

**Output:** Ranked gaps with evidence, suggested next investigations

### 6. Entity Resolution (Paper ↔ Phase 2 Observations)

**Coordinate-based (Primary):**
- Extract object coordinates from papers (RA/Dec in structured extraction)
- Normalize to ICRS/J2000 via CoordinateNormalizer
- Match to Phase 2 observations via SkyCoord separation
- Threshold: 1" exact, 10" fuzzy

**Name-based (Fallback):**
- Fuzzy match paper object names to Phase 2 object catalog
- Threshold: 85% (fuzz.token_set_ratio)

**Output:** Unified entity ID linking paper ↔ observation ↔ object

---

## Integration with Existing Codebase

### Reusable Components
- `OpenRouterClient` with Instructor (`cosmos/llm/client.py`)
- `TokenBudgetManager` (`cosmos/llm/budget.py`)
- `CoordinateNormalizer` (`cosmos/ingestion/normalization.py`)
- `EntityResolver` (`cosmos/ingestion/entity_resolution.py`)
- `ProvenanceTracker` (`cosmos/ingestion/provenance.py`)
- `TokenBudgetManager` for LLM token tracking
- `ScientificValidator` for validation
- `ProvenanceTracker` for field-level provenance

### New Modules Needed
- `cosmos/literature/discovery.py` - Publication discovery (ADS, arXiv, Crossref)
- `cosmos/literature/extraction.py` - Structured LLM extraction with Instructor
- `cosmos/literature/citation_graph.py` - Citation graph with pgvector
- `cosmos/literature/contradiction.py` - Contradiction detection
- `cosmos/literature/gaps.py` - Gap detection
- `cosmos/literature/pipeline.py` - Orchestration pipeline
- `cosmos/literature/__init__.py` - Exports

### Database Schema Additions
- `papers` table (structured extraction + embedding)
- `authors` table
- `citations` table (edges)
- `objects` table (astronomical objects)
- `instruments` table
- `claims` table
- `paper_authors`, `paper_objects`, `paper_instruments`, `paper_claims` (junction tables)

---

## Validation Strategy (Nyquist)

### Dimension 1: Functional Correctness
- Publication discovery returns new papers from ADS + arXiv
- Structured extraction F1 > 0.7 on 50-paper test set
- Citation graph: >1000 nodes, >5000 edges after 1 week

### Dimension 2: Scientific Validity
- Contradiction detection: >3σ threshold, false positive rate < 20%
- Gap detection: Known disputes flagged (e.g., Hubble tension)
- Entity resolution: >90% precision on coordinate matches

### Dimension 3: Performance
- Semantic search < 500ms
- Daily literature job < 10 minutes
- LLM token budget respected

### Dimension 8: Anti-Hallucination
- Source span tracking on all extractions
- Post-extraction verification against source text
- Confidence scoring per field
- No "discovered" claims without verification

---

## Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| LLM hallucination in extraction | High | Critical | Instructor + Pydantic + source_span + post-verification |
| Citation graph scale | Medium | High | HNSW indexes, pagination, incremental builds |
| ADS/arXiv rate limits | High | Medium | Adaptive token bucket, caching, graceful degradation |
| Crossref/Semantic Scholar API changes | Low | Medium | Fallback to ADS/arXiv only |
| Contradiction false positives | Medium | High | 3σ threshold, human review queue |
| Citation graph size | Medium | Medium | Partitioning, incremental updates |

---

## Conclusion

The research identifies clear technical approaches for all Phase 3 requirements. The key challenges are:
1. LLM extraction quality → mitigated by Instructor + source spans + verification
2. Citation graph scale → mitigated by pgvector HNSW + incremental updates
3. Contradiction detection accuracy → mitigated by 3σ statistical threshold + human review
4. Rate limits → mitigated by adaptive token bucket + caching

All approaches are grounded in existing codebase patterns (Phase 1-2) and external API specifications.

---

## RESEARCH COMPLETE