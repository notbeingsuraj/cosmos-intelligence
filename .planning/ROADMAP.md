# COSMOS INTELLIGENCE - Product Roadmap

## Vision
Autonomous scientific intelligence platform that continuously extracts reliable, reproducible scientific insight from humanity's publicly available astronomical and space-science data.

---

## Phase 1: Foundation & Infrastructure (Week 1-2)

**Goal**: Establish working infrastructure: PostgreSQL + pgvector, FastAPI skeleton, APScheduler, Docker environment, configuration system.

**Requirements**: [INFRA-01, INFRA-02, INFRA-03, INFRA-04, INFRA-06, INFRA-07, INFRA-08, INFRA-09]

**Plans**: 3 plans

### Plans
- [ ] **01-foundation-01** — Database schema & migrations: sources, publications, observations, anomalies, hypotheses, reports, agent_jobs, provenance tables with pgvector indexes
- [ ] **01-foundation-02** — FastAPI app skeleton: config (Pydantic Settings), logging (structlog), health endpoints, OpenAPI docs, Docker Compose (PostgreSQL)
- [ ] **01-foundation-03** — Scheduler & core services: APScheduler with SQLAlchemyJobStore, daily 07:00 IST job skeleton, OpenRouter abstraction, resource budget framework

**Success Criteria**:
- `python -m cosmos.db init` creates all tables with pgvector extensions
- `python -m cosmos.scheduler test` fires test job at correct timezone (UTC 01:30 = 07:00 IST)
- FastAPI `/health` returns 200 with DB connectivity check
- Docker Compose starts PostgreSQL + pgvector in < 10s
- OpenRouter client completes test embedding + completion
- Resource budget middleware enforces token limits
- Graceful degradation: LLM disabled → deterministic paths still work

---

## Phase 2: Data Ingestion (Week 2-3)

**Goal**: Implement 7-source ingestion framework with incremental sync, rate limiting, raw preservation, deduplication, metadata-first discovery.

**Requirements**: [INGEST-01, INGEST-02, INGEST-03, INGEST-04, INGEST-05, INGEST-06, INGEST-07]

**Plans**: 4 plans

### Plans
- [ ] **02-ingestion-01** — Adapter framework: BaseSourceAdapter protocol, retry/backoff (tenacity), rate limiter (token bucket), checkpointing (per-source last_sync), raw file preservation (data/raw/{source}/{date}/)
- [ ] **02-ingestion-02** — NASA ADS + arXiv adapters: metadata discovery, incremental paper fetching, XML/JSON parsing, unified Publication model
- [ ] **02-ingestion-03** — Observatory adapters (Exoplanet Archive, MAST, JPL Horizons, Gaia Archive, NOAA SWPC): metadata-first query, selective download, FITS/VOTable/CSV parsing, unified Observation model
- [ ] **02-ingestion-04** — Normalization & deduplication: coordinate normalization (ICRS/J2000 via Astropy), unit standardization (SI + original), content-hash deduplication, provenance tagging per field

**Success Criteria**:
- `python -m cosmos.ingest --source nasa_ads --dry-run` shows metadata discovery working
- `python -m cosmos.ingest --all` completes all 7 sources in < 15 min
- Rate limits respected: no 429 errors in 24h test run
- Raw files preserved with manifest (source/date/hash.parquet)
- Incremental sync: second run fetches only new records
- Checkpoint recovery: interrupt mid-run, resume from last checkpoint
- Unified data model: Publication + Observation queryable via SQL

---

## Phase 3: Literature Intelligence (Week 3-4)

**Goal**: Daily publication discovery, structured LLM extraction, citation graph with semantic search.

**Requirements**: [LIT-01, LIT-02, LIT-03, LIT-04, LIT-05, LIT-06]

**Plans**: 4 plans

### Plans
- [ ] **03-literature-01** — Publication discovery: Daily ADS/arXiv query for new papers (astro-ph, gr-qc, hep-th, physics.space-ph), Crossref/Semantic Scholar DOI enrichment
- [ ] **03-literature-02** — Structured extraction: Instructor + Pydantic schemas for research_question, methodology, findings[], numerical_results[], limitations[], assumptions[], disagreements[]; source_span tracking
- [ ] **03-literature-03** — Citation graph: Nodes (Paper, Author, Object, Instrument, Claim), Edges (cites, uses, observes, measures, disputes); pgvector embeddings (text-embedding-3-large); hybrid search API
- [ ] **03-literature-04** — Contradiction & gap detection: Papers disagreeing on same object/phenomenon; frequently cited unresolved questions; declining attention topics with open anomalies

**Success Criteria**:
- `python -m cosmos.literature --since yesterday` discovers new papers from ADS + arXiv
- Structured extraction F1 > 0.7 on 50-paper test set (vs. manual annotations)
- Citation graph: > 1000 nodes, > 5000 edges after 1 week
- Semantic search: "exoplanet atmosphere water vapor" returns relevant papers in < 500ms
- Contradiction detection flags known disputes (e.g., Hubble tension papers)
- Gap detection identifies "fast radio burst progenitor" as declining attention + open

---

## Phase 4: Anomaly Detection & Validation (Week 4-7)

**Goal**: Detect and validate anomalies in TESS/Kepler light curves, solar wind, Gaia stellar parameters; cross-dataset correlation; 3-pronged validation.

**Requirements**: [ANOM-01, ANOM-02, ANOM-03, ANOM-04, ANOM-05, ANOM-06, ANOM-07]

**Plans**: 6 plans

### Plans
- [ ] **04-anomaly-01** — LightCurveAnalyzer: TESS/Kepler via MAST/lightkurve; IsolationForest, LOF, DBSCAN on phased light curves; transit outlier detection; stellar variability anomalies; instrumental artifact templates (TESS systematics)
- [ ] **04-anomaly-02** — SolarWindAnalyzer: NOAA SWPC + ACE data; change-point detection (ruptures), seasonal decomposition, correlation with Kp/Ap indices; geomagnetic storm precursors
- [ ] **04-anomaly-03** — GaiaOutlierAnalyzer: Gaia Archive query; 5D astrometry+photometry IsolationForest, EllipticEnvelope; astrometric binary flagging; contaminated source detection
- [ ] **04-anomaly-04** — CorrelationEngine: Temporal alignment (resample/common grid), spatial alignment (Astropy coordinate matching with adaptive radius), unit harmonization, uncertainty propagation, statistical significance (permutation test)
- [ ] **04-anomaly-05** — Validator (3 approaches): (a) Synthetic injection: known transits + outliers into TESS light curves; (b) Historical reproduction: Boyajian's star, Tabby's star, GW170817; (c) Cross-validation: Exoplanet Archive disposition flags vs. our detections
- [ ] **04-anomaly-06** — Filtering & uncertainty: Deviation > 3× combined uncertainty; effect size thresholds; robust estimators (median/MAD); multi-stage filter (statistical → domain rules → ML → human review)

**Success Criteria**:
- `python -m cosmos.anomaly --validate` passes all 3 validation approaches
- False positive rate < 50% after multi-stage filtering (target: < 20%)
- TESS/Kepler: Detects known Boyajian's star anomalies (reproduction)
- Solar wind: Correlates Kp ≥ 7 with ACE solar wind parameters (p < 0.01)
- Gaia: Flags known astrometric binaries in validation sample
- Cross-dataset: Solar flare → TESS false positive correlation detected
- All anomalies have: deviation_score, significance, uncertainty, evidence trail

---

## Phase 5: Verification & Hypothesis Generation (Week 7-8)

**Goal**: Evidence tracking, confidence classification, hypothesis generation with falsifiable predictions.

**Requirements**: [VER-01, VER-02, VER-03, VER-04, VER-05]

**Plans**: 3 plans

### Plans
- [ ] **05-verification-01** — EvidenceTracker: Claim → Source → Excerpt/Dataset Ref → Confidence; ConfidenceScorer (6 levels: Established/Strongly Supported/Preliminary/Exploratory/Speculative/Rejected); replication counting, independent source weighting
- [ ] **05-verification-02** — HypothesisGenerator: LLM-assisted from anomaly + literature context; output: research_question, background, proposed_explanation, supporting_evidence, contradicting_evidence, alternatives[], assumptions[], falsifiable_predictions[], required_datasets[], recommended_methods[]
- [ ] **05-verification-03** — Falsifiability & tracking: Every hypothesis has testable prediction; confidence history over time; verification status (proposed/testing/supported/refuted/archived); reproducibility checker (re-run analysis, compare)

**Success Criteria**:
- `python -m cosmos.hypothesis --from-anomalies` generates hypotheses with all required fields
- Evidence trail: click hypothesis → see anomaly → see raw observation → see source dataset
- Confidence classification: 100% of claims have badge in report/dashboard
- Falsifiability: 100% of hypotheses have at least 1 testable prediction
- Reproducibility: Re-running analysis on same data produces identical results (hash match)

---

## Phase 6: Daily Report Generation (Week 8-9)

**Goal**: Automated 9-section daily research intelligence report with historical comparison, confidence badges, enforced vocabulary.

**Requirements**: [REPORT-01, REPORT-02, REPORT-03, REPORT-04, REPORT-05]

**Plans**: 3 plans

### Plans
- [ ] **06-report-01** — Section generators: 9 generators (ExecutiveSummary, NewDiscoveries, Anomalies, OverlookedOpportunities, CrossDisciplinary, PapersWorthReading, Hypotheses, WhatChanged, TomorrowsPriorities); Jinja2 templates → Markdown + JSON
- [ ] **06-report-02** — Report persistence & comparison: data/reports/{date}/report.md + report.json; historical diff (new anomalies, resolved hypotheses, confidence changes); index in PostgreSQL
- [ ] **06-report-03** — Anti-hallucination enforcement: Vocabulary lint (reject "discover/prove/confirm" without "independently verified"); confidence badge on every claim; "Show me the data" links to provenance

**Success Criteria**:
- `python -m cosmos.report --date today` generates complete 9-section report in < 60s
- Report sections populated from real data (not placeholders)
- Historical comparison: `python -m cosmos.report --compare yesterday today` shows diff
- Confidence badges on 100% of claims in Markdown output
- Zero instances of forbidden vocabulary in generated report
- Report includes: "What Changed" section comparing to previous runs

---

## Phase 7: Dashboard & API (Week 9-12)

**Goal**: Full React dashboard with 9 pages, scientific visualizations, observatory aesthetic, keyboard-first UX.

**Requirements**: [DASH-01, DASH-02, DASH-03, DASH-04, DASH-05, DASH-06, DASH-07, DASH-08, DASH-09, DASH-10, DASH-11, INFRA-05]

**Plans**: 6 plans

### Plans
- [ ] **07-dashboard-01** — API layer: FastAPI REST endpoints for all dashboard queries (publications, anomalies, hypotheses, reports, sources, jobs); TanStack Query hooks; Zod schemas synced from Pydantic
- [ ] **07-dashboard-02** — React + Vite + Tailwind setup: Observatory theme (charcoal #0A0A0F, off-white #F5F5F0, teal #00B4A6, amber #E8A838), Radix primitives, TypeScript strict
- [ ] **07-dashboard-03** — Core pages: Command Center (metrics, health), Research Explorer (unified search + filters), Discovery Intelligence (findings feed + badges)
- [ ] **07-dashboard-04** — Visualization pages: Anomaly Observatory (Recharts time-series, Plotly distributions, Aladin Lite sky maps), Knowledge Graph (Cytoscape canvas, server-clustered, max 500 nodes), Daily Reports (calendar, compare, export)
- [ ] **07-dashboard-05** — Operations pages: Agent Monitor (queue, tokens, costs, errors), Source Registry (enable/disable, health, config), Hypothesis Lab (evidence cards, confidence history)
- [ ] **07-dashboard-06** — Polish: Cmd+K command palette, vim keys, keyboard shortcuts, reduced-motion support, WCAG AA contrast, virtualized lists for large datasets

**Success Criteria**:
- `npm run dev` serves dashboard at localhost:5173 with all 9 pages
- All pages load real data from API (no mock data)
- Anomaly Observatory: time-series renders 10k points in < 500ms
- Knowledge Graph: 1000 nodes clustered, interaction < 100ms
- Command palette (Cmd+K) navigates to any page/entity
- Dark mode only, WCAG AA compliant, keyboard accessible
- TanStack Query: no flicker on refetch (staleTime 5min)

---

## Phase 8: Hardening & v1 Release (Week 12-14)

**Goal**: End-to-end integration, performance, documentation, deployment readiness.

**Requirements**: All v1 requirements integration testing

**Plans**: 4 plans

### Plans
- [ ] **08-hardening-01** — Integration test: Full daily cycle (ingestion → literature → anomaly → hypothesis → report) runs unattended at 07:00 IST
- [ ] **08-hardening-02** — Performance: Daily cycle < 30 min; dashboard load < 2s; API p95 < 500ms; token cost < $10/day
- [ ] **08-hardening-03** — Reliability: Job overlap prevention (advisory lock); checkpoint recovery; graceful degradation tested (LLM down, source down); backup/restore script
- [ ] **08-hardening-04** — Documentation: README with architecture, setup, API reference, dashboard guide, scientific methodology, contributing; ADR log for key decisions

**Success Criteria**:
- 7 consecutive daily runs complete without manual intervention
- Daily cycle: ingestion 10 min + literature 5 min + anomaly 10 min + hypothesis 2 min + report 1 min = < 30 min
- Dashboard: Command Center < 1s, Research Explorer search < 500ms, Anomaly Observatory < 2s
- OpenRouter daily cost < $10 (500k token budget)
- `./scripts/backup.sh` and `./scripts/restore.sh` work
- Documentation: new developer can `docker compose up` → running system in < 15 min

---

## Milestone Targets

| Milestone | Target | Key Metric |
|-----------|--------|------------|
| Infrastructure Ready | Week 2 | DB + API + Scheduler operational |
| Ingestion Operational | Week 3 | 7 sources syncing daily |
| Literature Intelligence | Week 4 | Papers discovered + extracted + searchable |
| Anomaly Detection Validated | Week 7 | 3 validation approaches passing |
| Hypotheses Generated | Week 8 | Evidence-backed hypotheses from anomalies |
| Daily Reports Automated | Week 9 | 9-section report at 07:00 IST |
| Dashboard Complete | Week 12 | 9 pages with real data |
| v1 Release | Week 14 | 7-day unattended run, docs complete |

---

## Risk Register

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| NASA API rate limits | High | High | Token bucket, caching, priority queue, graceful degradation |
| OpenRouter cost overrun | Medium | Medium | Hard daily budget (500k), model routing, usage alerts |
| Gaia/TESS data volume | High | High | Metadata-first, streaming Polars, disk quotas (50GB) |
| LLM hallucination | High | Critical | Instructor + Pydantic ONLY, source_span, post-extraction verification |
| pgvector performance | Low | Medium | HNSW indexes, GIN on JSONB, monthly partitioning, exact fallback |
| Dashboard performance | Medium | Medium | Server-side clustering, pagination, virtualization, staleTime |
| Single-machine failure | Medium | High | Daily backup, Docker volumes, git-tracked config |
| Scientific validation gaps | Medium | Critical | 3-pronged validation from Day 1, automated weekly regression |
| Scope creep | High | Medium | Hard rule: no new sources until 3 validation approaches pass |

---

## Phase Dependencies

```
Phase 1 (Foundation)
    │
    ├─▶ Phase 2 (Ingestion) ──┐
    │                           │
    ├─▶ Phase 3 (Literature) ───┤
    │                           │
    └─▶ Phase 4 (Anomaly) ──────┼──▶ Phase 5 (Hypothesis)
                                │
                                ▼
                          Phase 6 (Report)
                                │
                                ▼
                          Phase 7 (Dashboard)
                                │
                                ▼
                          Phase 8 (Hardening)
```

**Parallelization**: Phase 2 and Phase 3 can run in parallel after Phase 1. Phase 4 depends on Phase 2 data. Phase 5 depends on Phase 3 + 4. Phase 6 depends on 3+4+5. Phase 7 can start API work (07-dashboard-01) in parallel with Phase 6.