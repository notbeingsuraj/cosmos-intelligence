# Phase 2: Data Ingestion - Discussion Log

**Gathered:** 2026-11-30
**Mode:** default (interactive)

---

## Area 1: Adapter Design

**Question:** How should the BaseSourceAdapter protocol and 7 concrete adapters be structured?

**Options Presented:**
1. **Protocol + abstract base class with shared mixins** ← **SELECTED**
2. Composition over inheritance
3. Minimal protocol + adapter-specific implementation

**Decision:** Protocol + abstract base class with shared mixins for retry/backoff, rate limiting, checkpointing, raw preservation.

---

## Area 2: Rate Limiting

**Question:** What rate limiting strategy for the 7 sources with different limits?

**Options Presented:**
1. Token bucket per source (configurable rpm, burst)
2. Fixed window with per-source config
3. **Adaptive: start conservative, increase on success** ← **SELECTED**

**Decision:** Adaptive token bucket per source: start at 50% of documented limit; increase exponentially on 2xx; drop to 10% on 429; per-source state persisted.

---

## Area 3: Metadata-First Discovery

**Question:** How to implement metadata-first discovery with relevance scoring for selective retrieval?

**Options Presented:**
1. Two-phase: metadata query → score → selective fetch
2. Source-native filtering + local scoring
3. **Fetch all metadata, score locally, configurable thresholds** ← **SELECTED**

**Decision:** Fetch all available metadata (within rate limits); local relevance scoring with TF-IDF + recency decay + instrument weights; YAML config for thresholds per source.

---

## Area 4: Raw Data Preservation

**Question:** File format and structure for raw data preservation with manifests?

**Options Presented:**
1. **Parquet per source/date + xxh3 manifest** ← **SELECTED**
2. JSON Lines + SQLite manifest
3. Cloud-optimized: Zarr/Parquet + catalog

**Decision:** Parquet per source/date with xxh3 content hash manifest; retention 90 days default.

---

## Area 5: Coordinate/Unit Normalization

**Question:** Coordinate/unit normalization strategy using Astropy?

**Options Presented:**
1. **Enforce at ingestion: SkyCoord + Quantity everywhere** ← **SELECTED**
2. Normalize at storage, preserve original in metadata
3. Lazy normalization with validation

**Decision:** Normalize to ICRS/J2000 at parse time; units stored as SI + original unit string; validation at parse time.

---

## Area 6: Deduplication & Entity Resolution

**Question:** Deduplication and cross-source entity resolution approach?

**Options Presented:**
1. **Content hash (xxh3) + source-specific ID composite key** ← **SELECTED**
2. Content hash only, entity resolution later
3. Probabilistic entity resolution from Day 1

**Decision:** xxh3 content hash for primary dedup; composite unique key on (source_id, source_record_id); cross-source resolution deferred to Phase 3.

---

## Area 7: Checkpointing & Resume

**Question:** Checkpoint granularity and resume semantics for long-running ingestion jobs?

**Options Presented:**
1. **Per-source, per-batch checkpoints with resume offset** ← **SELECTED**
2. Per-source timestamp-based (last_sync)
3. Hybrid: timestamp for incremental, offset for resume

**Decision:** Checkpoint every 100 records or 30 seconds; store {source, last_record_id, last_timestamp, batch_offset}; resume from exact position.

---

## Area 8: Provenance Tracking

**Question:** Field-level provenance tracking implementation?

**Options Presented:**
1. **Separate provenance table + JSONB on each record** ← **SELECTED**
2. Embedded provenance in record metadata
3. Minimal: source tracking only at record level

**Decision:** Separate `provenance` table + provenance JSONB on each record mapping field→{type, source_job_id, source_record_id, timestamp}; types: identified/discovered/verified/user_provided/inferred.

---

## Deferred Ideas

None — all discussion stayed within Phase 2 scope.

---

## Summary

**Total Decisions Captured:** 34 (D-01 through D-34)
- 3 Adapter Framework
- 3 Rate Limiting
- 3 Metadata-First
- 3 Raw Storage
- 3 Coordinates
- 3 Deduplication
- 3 Checkpointing
- 3 Provenance
- 3 Parser/Validator
- 3 Error Handling
- 4 Agent Discretion

**Ready for planning:** ✓