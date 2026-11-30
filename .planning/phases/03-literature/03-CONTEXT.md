# Phase 3: Literature Intelligence - Context

**Gathered:** 2026-11-30
**Status:** Ready for planning

<domain>
## Phase Boundary

Daily publication discovery from ADS and arXiv (astro-ph, gr-qc, hep-th, physics.space-ph), structured LLM extraction with full schema, citation graph with pgvector embeddings and hybrid search, contradiction detection via heuristic statistical comparison, gap detection via hybrid citation centrality + temporal trends + anomaly cross-reference, and cross-source entity resolution linking papers to Phase 2 observations via coordinate matching.
</domain>

<decisions>
## Implementation Decisions

### Publication Discovery
- **D-01:** Unified query across ADS + arXiv, merge on DOI/arXiv ID, deduplicate with content hash; respects each source's rate limits
- **D-02:** ADS query: database:astronomy + (astro-ph OR gr-qc OR hep-th OR physics.space-ph); arXiv query: 11 categories (astro-ph.*, gr-qc, hep-th, physics.space-ph)
- **D-03:** Crossref/Semantic Scholar DOI enrichment for metadata completeness
- **D-04:** Incremental sync: only fetch records newer than last_sync timestamp

### LLM Structured Extraction
- **D-05:** Full schema: research_question, methodology, findings[], numerical_results[], limitations[], assumptions[], disagreements[], source_spans (char offsets in source text)
- **D-06:** Instructor + Pydantic for structured output; Nemotron 3 Ultra for extraction; source_span tracking for anti-hallucination
- **D-07:** Post-extraction verification: fuzzy match claimed numbers against source text; confidence scoring per field
- **D-08:** Target F1 > 0.7 on 50-paper test set vs manual annotations

### Citation Graph
- **D-09:** Full graph: nodes = Paper, Author, Object, Instrument, Claim; edges = cites, uses, observes, measures, disputes
- **D-10:** pgvector embeddings (text-embedding-3-large, 3072-dim) on paper abstracts + structured extraction text
- **D-11:** HNSW indexes (m=16, ef_construction=64) + metadata filters (date, category, object, instrument)
- **D-12:** Hybrid search: vector similarity + metadata filters; target < 500ms for "exoplanet atmosphere water vapor"

### Contradiction Detection
- **D-13:** Heuristic: same object (via entity resolution) + overlapping numerical_results with >3σ discrepancy; flag for review
- **D-14:** Statistical comparison: extract numerical_results with units; convert to SI; compute discrepancy in combined uncertainty
- **D-15:** Output: flagged pairs with object, conflicting values, significance, affected papers; human review queue

### Gap Detection
- **D-15:** Hybrid: citation centrality (PageRank on citation graph) + temporal trends (declining publication rate by keyword/category) + anomaly cross-reference (Phase 4 anomalies linked to papers)
- **D-16:** Frequently cited unresolved: high in-degree, low out-degree papers; open questions in limitations/disagreements fields
- **D-17:** Declining attention: topics with >50% publication rate decline over 2 years but open anomalies in Phase 4
- **D-18:** Output: ranked gap list with evidence, suggested next investigations

### Semantic Search
- **D-19:** HNSW on paper embeddings (text-embedding-3-large, 3072-dim) + metadata filters (date, category, object, instrument)
- **D-20:** Hybrid search: vector similarity (HNSW) + PostgreSQL metadata filters; target < 500ms
- **D-21:** Query pipeline: embed query → HNSW candidate retrieval (k=100) → metadata filter → rerank → return top-k

### Cross-Source Entity Resolution
- **D-22:** Coordinate-based: match paper-mentioned objects to Phase 2 observations via Astropy SkyCoord (1"/10" threshold)
- **D-23:** Name-based fallback: fuzzy match paper object names to Phase 2 object catalog (85% threshold)
- **D-24:** Hybrid: coordinate match first (high precision for observational papers), name match as fallback (theoretical papers)
- **D-25:** Output: unified entity ID linking paper ↔ observation ↔ object across all sources

### Agent Discretion
- **D-23:** Batch size for LLM extraction (balance token budget vs throughput) — agent decides
- **D-24:** HNSW ef_search parameter (recall vs latency tradeoff) — agent decides
- **D-25:** Contradiction threshold (3σ default, configurable per domain) — agent decides
- **D-25:** Gap detection weight parameters (citation weight vs temporal weight vs anomaly weight) — agent decides

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Context
- `.planning/PROJECT.md` — Full project context, requirements, constraints, key decisions
- `.planning/REQUIREMENTS.md` — 48 v1 requirements with REQ-IDs (LIT-01 through LIT-06 for this phase)
- `.planning/ROADMAP.md` — Phase 3 plans and success criteria
- `.planning/STATE.md` — Current phase status, session history, metrics

### Research
- `.planning/research/STACK.md` — Library versions: OpenRouter (Nemotron 3 Ultra, text-embedding-3-large), Instructor, pgvector, Astropy, fuzzywuzzy
- `.planning/research/ARCHITECTURE.md` — Component boundaries, Literature Analysis (literature/), data flow
- `.planning/research/PITFALLS.md` — Critical pitfalls: LLM hallucination, citation graph scale, contradiction false positives
- `.planning/research/FEATURES.md` — Table stakes vs differentiators for literature intelligence

### Phase 1 Decisions (Carried Forward)
- `.planning/phases/01-foundation/01-CONTEXT.md` — DB schemas, config, scheduler, OpenRouter, Docker, logging
- `.planning/phases/01-foundation/01-foundation-01-PLAN.md` — Database models (Publication, Paper, Author, Citation, Claim, Provenance tables)

### Phase 2 Decisions (Carried Forward)
- `.planning/phases/02-ingestion/02-CONTEXT.md` — Adapter framework, 7 adapters, normalization, provenance, entity resolution prep
- `.planning/phases/02-ingestion/02-ingestion-01-PLAN.md` — Adapter framework, pipeline, checkpoints
- `.planning/phases/02-ingestion/02-ingestion-02-PLAN.md` — NASA ADS, arXiv adapters
- `.planning/phases/02-ingestion/02-ingestion-03-PLAN.md` — Observatory adapters

### External Specifications
- NASA ADS API — https://api.adsabs.harvard.edu/
- arXiv API — https://arxiv.org/help/api/
- Crossref API — https://www.crossref.org/documentation/
- Semantic Scholar API — https://api.semanticscholar.org/
- OpenRouter API — https://openrouter.ai/docs
- pgvector — https://github.com/pgvector/pgvector
- Instructor — https://python.useinstructor.com/

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets (from Phase 1 & 2)
- **Database Models**: `Publication`, `Paper`, `Author`, `Citation`, `Claim`, `Provenance` tables in `cosmos/db/models.py`
- **Session Management**: Async engine, session factory, `get_db()` dependency in `cosmos/db/session.py`
- **Configuration**: `LLMSettings`, `IngestionSettings` in `cosmos/config.py`
- **LLM Client**: `OpenRouterClient` with Instructor in `cosmos/llm/client.py`
- **Token Budget**: `TokenBudgetManager` in `cosmos/llm/budget.py`
- **Scheduler**: APScheduler with `SQLAlchemyJobStore` in `cosmos/scheduler/`
- **Provenance**: `ProvenanceTracker` with 5 types in `cosmos/ingestion/provenance.py`
- **Coordinate Normalization**: `CoordinateNormalizer` (ICRS/J2000) in `cosmos/ingestion/normalization.py`
- **Entity Resolution**: `EntityResolver` (1"/10", 85% fuzzy) in `cosmos/ingestion/entity_resolution.py`
- **Validators**: `ScientificValidator` in `cosmos/ingestion/validators.py`
- **CLI**: Click + Rich commands in `cosmos/cli.py`

### Established Patterns
- **Adapter Pattern**: `@register_adapter` decorator for automatic discovery
- **Typed Interfaces**: Pydantic models for all external data; SQLAlchemy models for persistence
- **Structured LLM Output**: Instructor + Pydantic for validated structured extraction
- **Provenance Tracking**: 5 types (identified/discovered/verified/user_provided/inferred) per field
- **Checkpointing**: Per-source per-batch with resume capability
- **Graceful Degradation**: Source-level independence; failed source skipped, others continue

### Integration Points
- `Publication` table (Phase 2) → `Paper` table (Phase 3) for structured extraction
- `Observation` table (Phase 2) → Entity Resolution for paper ↔ observation linking
- `OpenRouterClient` (Phase 1) → Structured extraction with Instructor
- `TokenBudgetManager` (Phase 1) → Per-task budgets (extraction=200k, hypothesis=100k, etc.)
- `EntityResolver` (Phase 2) → Cross-source linking: paper ↔ observation ↔ object
- `CoordinateNormalizer` (Phase 2) → Paper object coordinate matching (1"/10")
- `APScheduler` (Phase 1) → Daily literature job at 07:00 IST

</code_context>

<specifics>
## Specific Ideas

- **CLI Command**: `python -m cosmos.cli literature --since yesterday` for testing; `python -m cosmos.cli literature --since 2024-01-01 --limit 100` for backfill
- **Extraction Pipeline**: Metadata discovery → full text fetch → structured extraction → validation → provenance → citation graph update
- **Citation Graph API**: `/api/v1/literature/search` (semantic), `/api/v1/literature/graph/{paper_id}` (neighbors), `/api/v1/literature/contradictions` (flagged pairs)
- **Gap Detection API**: `/api/v1/literature/gaps` with filters (category, time range, min citations)
- **Contradiction Review UI**: Queue of flagged pairs with evidence, numerical comparison, paper links
- **Gap Analysis Dashboard**: Trending topics, declining attention, anomaly-linked papers
- **Crossref/Semantic Scholar**: Enrich DOIs with citation counts, reference lists, influencer scores

</specifics>

<deferred>
## Deferred Ideas

### Reviewed Todos (not folded)
No todos reviewed in this phase.

### Out of Scope (from REQUIREMENTS.md)
- **LIT-07**: Author profiling and collaboration networks — Phase 2+
- **LIT-08**: Automated literature review generation — Phase 2+
- **LIT-09**: Citation impact prediction for new papers — Phase 2+

### Future Phase Dependencies
- Contradiction detection output → Phase 4 anomaly validation (cross-reference anomalies with paper claims)
- Gap detection output → Phase 4 anomaly prioritization (investigate anomalies in gap areas)
- Entity resolution → Phase 4 cross-dataset correlation (paper objects ↔ observations)
- Citation graph → Phase 5 hypothesis generation (literature context for hypotheses)

</deferred>

---

*Phase: 03-literature*
*Context gathered: 2026-11-30*