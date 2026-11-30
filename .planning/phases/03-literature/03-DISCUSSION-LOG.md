# Phase 3: Literature Intelligence - Discussion Log

**Gathered:** 2026-11-30
**Mode:** default (interactive)

---

## Area 1: Publication Discovery

**Question:** How should daily publication discovery work across ADS and arXiv? What deduplication strategy?

**Options Presented:**
1. **Unified query → merge by DOI/arXiv ID → deduplicate** ← **SELECTED**
2. ADS primary + arXiv supplement
3. Parallel independent with cross-dedup

**Decision:** Unified query across ADS + arXiv, merge on DOI/arXiv ID, deduplicate with content hash; respects each source's rate limits.

---

## Area 2: LLM Extraction

**Question:** What LLM extraction schema and validation for structured paper extraction?

**Options Presented:**
1. **Full schema: question, methodology, findings[], numerical_results[], limitations[], assumptions[], disagreements[], source_spans** ← **SELECTED**
2. Core schema: question, methodology, key_findings[], key_numbers[], limitations
3. Progressive: core first, full on-demand

**Decision:** Full schema with all fields including source_span tracking for anti-hallucination.

---

## Area 3: Citation Graph

**Question:** How to build and query the citation graph with pgvector?

**Options Presented:**
1. **Full graph: papers, authors, objects, instruments, claims as nodes; cites/uses/observes/measures/disputes as edges** ← **SELECTED**
2. Paper-centric: papers as nodes, citations as edges; metadata as properties
3. Hybrid: paper nodes + separate author/object tables; graph edges only for citations

**Decision:** Full graph with all node types and edge types for maximum query flexibility.

---

## Area 4: Contradiction Detection

**Question:** How to detect contradictions between papers on the same object/phenomenon?

**Options Presented:**
1. LLM-based: compare extracted claims/numerical_results for same object; flag disagreements
2. **Heuristic: same object + overlapping numerical_results with >3σ discrepancy; flag for review** ← **SELECTED**
3. Hybrid: heuristic filter → LLM verification on candidates

**Decision:** Heuristic statistical comparison of numerical_results with >3σ discrepancy threshold; LLM not needed for initial detection.

---

## Area 5: Gap Detection

**Question:** How to identify research gaps (frequently cited unresolved questions, declining attention topics)?

**Options Presented:**
1. Citation network analysis: PageRank on citation graph
2. Temporal analysis: declining publication rate + open anomalies
3. **Hybrid: citation centrality + temporal trends + anomaly cross-reference** ← **SELECTED**

**Decision:** Hybrid approach combining citation centrality (PageRank), temporal trends (declining publication rates), and anomaly cross-reference from Phase 4.

---

## Area 6: Semantic Search

**Question:** Semantic search implementation with pgvector - indexing strategy and query pipeline?

**Options Presented:**
1. **HNSW on paper embeddings (text-embedding-3-large) + metadata filters (date, category, object); hybrid search** ← **SELECTED**
2. Two-stage: pgvector ANN for candidates → rerank with cross-encoder
3. ColBERT-style: late interaction with token-level embeddings

**Decision:** HNSW on 3072-dim embeddings + PostgreSQL metadata filters; hybrid search pipeline targeting <500ms.

---

## Area 7: Entity Resolution

**Question:** Cross-source entity resolution - linking papers to observations/objects from Phase 2?

**Options Presented:**
1. **Coordinate-based: match paper-mentioned objects to Phase 2 observations via SkyCoord (1"/10")** ← **SELECTED**
2. Name-based: fuzzy match paper object names to Phase 2 object catalog (85% threshold)
3. Hybrid: coordinate match first, name match as fallback

**Decision:** Coordinate-based matching using Astropy SkyCoord (1" exact / 10" fuzzy) leveraging Phase 2 coordinate normalization; name-based as fallback.

---

## Deferred Ideas

None — all discussion stayed within Phase 3 scope.

---

## Summary

**Total Decisions Captured:** 25 (D-01 through D-25)
- 4 Publication Discovery
- 4 LLM Extraction
- 3 Citation Graph
- 3 Contradiction Detection
- 4 Gap Detection
- 3 Semantic Search
- 3 Entity Resolution
- 4 Agent Discretion

**Ready for planning:** ✓