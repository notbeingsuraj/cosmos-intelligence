# Phase 2: Data Ingestion - Context

**Gathered:** 2026-11-30
**Status:** Ready for planning

<domain>
## Phase Boundary

Implement 7-source ingestion framework with incremental sync, adaptive rate limiting, raw preservation (Parquet + xxh3 manifest), metadata-first discovery with local scoring, coordinate/unit normalization (Astropy SkyCoord + Quantity), content-hash deduplication with composite keys, per-source per-batch checkpointing, and field-level provenance tracking. Sources: NASA ADS, arXiv, Exoplanet Archive, MAST, JPL Horizons, ESA Gaia Archive, NOAA SWPC.
</domain>

<decisions>
## Implementation Decisions

### Adapter Framework
- **D-01:** `SourceAdapter` protocol + `AbstractBaseAdapter` with mixins for retry/backoff (tenacity), adaptive rate limiting, checkpointing, raw preservation; each concrete adapter implements `fetch_metadata()`, `fetch_data()`, `parse()`, `validate()`, `health_check()`
- **D-02:** 7 concrete adapters: `NasaAdsAdapter`, `ArxivAdapter`, `ExoplanetArchiveAdapter`, `MastAdapter`, `JplHorizonsAdapter`, `GaiaArchiveAdapter`, `NoaaSwpcAdapter`
- **D-03:** Shared mixins: `RetryMixin` (tenacity, exponential backoff, max 3 retries), `RateLimitMixin` (adaptive token bucket), `CheckpointMixin` (per-batch offset), `RawPreservationMixin` (Parquet + xxh3 manifest)

### Rate Limiting
- **D-04:** Adaptive token bucket per source: start at 50% of documented limit; increase exponentially on 2xx responses; drop to 10% on 429; per-source state persisted in database
- **D-05:** Per-source config in `IngestionSettings`: `rate_limit_default_rpm=1000`, `request_timeout_seconds=30`, `max_retries=3`, `backoff_factor=1.5`
- **D-06:** Monitor `X-RateLimit-Remaining` headers; graceful degradation: skip source, log, continue on quota exhaustion

### Metadata-First Discovery
- **D-07:** Fetch all available metadata (within rate limits); local relevance scoring with TF-IDF on titles/abstracts + recency decay (half-life 30 days) + instrument weights
- **D-08:** Configurable thresholds per source in YAML: `min_score`, `max_age_days`, `instrument_priority`, `category_whitelist`
- **D-09:** Selective retrieval: only fetch full records for metadata scoring above threshold

### Raw Data Preservation
- **D-10:** Parquet per source/date: `data/raw/{source}/{date}/{batch}.parquet` (columnar, snappy compressed)
- **D-11:** xxh3 content hash manifest: `data/raw/{source}/{date}/manifest.parquet` with columns: `source`, `record_id`, `content_hash`, `byte_size`, `url`, `fetched_at`
- **D-12:** Retention policy: 90 days default (configurable via `REPORT_RETENTION_DAYS`); older files compressed to cold storage

### Coordinate/Unit Normalization
- **D-13:** Enforce at ingestion: `astropy.coordinates.SkyCoord` + `astropy.units.Quantity` everywhere
- **D-14:** Normalize to ICRS/J2000 at parse time; units stored as SI + original unit string in metadata
- **D-15:** Validation: coordinate bounds (RA 0-360, Dec -90 to 90), proper motion sanity (|μ| < 10"/yr), epoch conversion via Astropy

### Deduplication & Entity Resolution
- **D-16:** Content hash (xxh3) of normalized record for primary deduplication
- **D-17:** Composite unique constraint on `(source_id, source_record_id)` in database
- **D-18:** Cross-source entity resolution deferred to Phase 3 (literature intelligence + citation graph); coordinate matching with adaptive radius (`max(2", 5 * sqrt(pm_ra^2 + pm_dec^2) * epoch_diff)`)

### Checkpointing & Resume
- **D-19:** Per-source, per-batch checkpoints with resume offset: `{source, last_record_id, last_timestamp, batch_offset, records_in_batch}`
- **D-20:** Separate `ingestion_checkpoints` table (not job checkpoints); checkpoint every 100 records or 30 seconds
- **D-21:** Resume continues from exact position; interrupted batch re-fetched entirely for idempotency

### Provenance Tracking
- **D-22:** Separate `provenance` table: `(entity_type, entity_id, field_name, provenance_type, source_job_id, source_record_id, created_at)`
- **D-23:** Provenance types: `identified` (from source), `discovered` (by our analysis), `verified` (cross-checked), `user_provided`, `inferred`
- **D-24:** Each record has provenance JSONB mapping `field_name → {type, source_job_id, source_record_id, timestamp}` updated at each pipeline stage

### Parser/Validator Design
- **D-25:** Source-specific parsers: XML (arXiv, ADS), JSON (Exoplanet, MAST), VOTable (Gaia), CSV (NOAA); FITS/HDF5 via Astropy for observational data
- **D-26:** Validators: Pydantic schema validation + scientific plausibility (coordinate ranges, unit consistency, timestamp ordering) + duplicate detection (content hash + source ID)
- **D-27:** Output: normalized Pydantic models (`UnifiedPublication`, `UnifiedObservation`)

### Error Handling & Graceful Degradation
- **D-28:** Retry/backoff: tenacity with exponential backoff (factor 1.5), max 3 retries, jitter
- **D-29:** Circuit breaker per source: 5 consecutive failures → open for 5 minutes → half-open test
- **D-30:** Partial failure: source-level independence; failed source logged, alerted, skipped; other sources continue

### Agent Discretion
- **D-31:** Adapter registration mechanism (decorator vs. explicit registry) — agent decides
- **D-32:** Batch size for checkpointing (default 100) — agent decides
- **D-33:** Relevance scoring weights (TF-IDF vs recency vs instrument) — agent decides, YAML configurable
- **D-34:** Manifest compression (snappy vs zstd) — agent decides

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Context
- `.planning/PROJECT.md` — Full project context, requirements, constraints, key decisions
- `.planning/REQUIREMENTS.md` — 48 v1 requirements with REQ-IDs (INGEST-01 through INGEST-07 for this phase)
- `.planning/ROADMAP.md` — Phase 2 plans and success criteria
- `.planning/STATE.md` — Current phase status, session history, metrics

### Research
- `.planning/research/STACK.md` — Library versions: astroquery 0.4.7+, Astropy 7.0+, Polars 1.15+, httpx 0.27+, tenacity 8.3+, xxhash
- `.planning/research/ARCHITECTURE.md` — Component boundaries, Ingestion Layer (adapters, parsers, validators, pipelines), data flow
- `.planning/research/PITFALLS.md` — Critical pitfalls: rate limits (Phase 2), massive downloads, API changes, coordinate systems, raw storage
- `.planning/research/FEATURES.md` — Table stakes vs differentiators for ingestion

### Phase 1 Decisions (Carried Forward)
- `.planning/phases/01-foundation/01-CONTEXT.md` — DB schemas, config, scheduler, OpenRouter, Docker, logging
- `.planning/phases/01-foundation/01-foundation-01-PLAN.md` — Database models (Source, Publication, Observation, Provenance tables)
- `.planning/phases/01-foundation/01-foundation-03-PLAN.md` — Scheduler, checkpoints, graceful degradation

### External Specifications
- NASA ADS API Documentation — https://api.adsabs.harvard.edu/
- arXiv API Documentation — https://arxiv.org/help/api/
- NASA Exoplanet Archive API — https://exoplanetarchive.ipac.caltech.edu/docs/api.html
- MAST API — https://mast.stsci.edu/api/v0/
- JPL Horizons API — https://ssd.jpl.nasa.gov/horizons/
- ESA Gaia Archive (TAP/ADQL) — https://gea.esac.esa.int/tap-server/
- NOAA SWPC API — https://www.swpc.noaa.gov/products/
- Astropy Coordinates/Units — https://docs.astropy.org/en/stable/coordinates/
- xxhash — https://github.com/xxhash/xxhash
- Apache Parquet — https://parquet.apache.org/

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets (from Phase 1)
- **Database Models**: `Source`, `Publication`, `Observation`, `Provenance`, `Checkpoint` tables in `cosmos/db/models.py`
- **Session Management**: Async engine, session factory, `get_db()` dependency in `cosmos/db/session.py`
- **Configuration**: `IngestionSettings` in `cosmos/config.py` with rate limits, timeouts, retries
- **Scheduler**: APScheduler with `SQLAlchemyJobStore`, advisory locking, `Checkpoint` model in `cosmos/scheduler/`
- **CLI**: Click + Rich commands in `cosmos/cli.py` (pattern for `ingest` subcommand)
- **Logging**: structlog with correlation IDs in `cosmos/logging.py`
- **Graceful Degradation**: `GracefulDegradation` class in `cosmos/core/graceful_degradation.py`

### Established Patterns
- **Adapter Pattern**: Phase 1 sets up `Source` model with `adapter_class` field — each source maps to adapter class
- **Typed Interfaces**: Pydantic models for all external data; SQLAlchemy models for persistence
- **Idempotent Operations**: Content-hash deduplication, timestamp-based incremental sync
- **Checkpointing**: Phase 1 job checkpoints pattern extends to per-source per-batch
- **Provenance**: Phase 1 `Provenance` model + JSONB field tracking extends to field-level

### Integration Points
- `Source` table → `adapter_class` determines which adapter to instantiate
- `IngestionSettings` → per-source rate limits, timeouts, API keys
- `get_db()` → database sessions for checkpointing, provenance, raw file indexing
- `GracefulDegradation` → source failures don't stop other sources
- `APScheduler` → daily ingestion job triggers at 07:00 IST

</code_context>

<specifics>
## Specific Ideas

- **CLI Command**: `python -m cosmos.cli ingest --source nasa_ads --dry-run` for testing; `python -m cosmos.cli ingest --all` for full run
- **Health Checks**: Each adapter implements `health_check()` returning `{status, last_success, error_rate, rate_limit_remaining}`
- **Metrics**: Per-source Prometheus metrics: `ingest_records_total`, `ingest_duration_seconds`, `ingest_errors_total`, `rate_limit_remaining`
- **Adapter Registration**: `@register_adapter("nasa_ads")` decorator pattern for automatic discovery
- **Batch Processing**: Process records in batches of 100; checkpoint after each batch; flush Parquet manifest periodically
- **Relevance Scoring Config**: YAML file at `config/ingestion_relevance.yaml` with per-source weights
- **FITS/HDF5 Handling**: For MAST/Gaia large files — stream download, parse with Astropy, extract tabular data to Parquet, preserve original in raw storage

</specifics>

<deferred>
## Deferred Ideas

### Reviewed Todos (not folded)
No todos reviewed in this phase.

### Out of Scope (from REQUIREMENTS.md)
- **INGEST-08**: Real-time streaming ingestion (Kafka/Redis Streams) — Phase 2+
- **INGEST-09**: Additional observatory integrations (ALMA, VLT, VLA, MeerKAT, FAST, EHT, LOFAR, Green Bank) — Phase 2+
- **INGEST-10**: Full-text PDF extraction from open-access journals — Phase 2+

### Future Phase Dependencies
- Cross-source entity resolution → Phase 3 (literature intelligence + citation graph)
- Structured LLM extraction from fetched papers → Phase 3
- Citation graph building → Phase 3

</deferred>

---

*Phase: 02-ingestion*
*Context gathered: 2026-11-30*