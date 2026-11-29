# Requirements: COSMOS INTELLIGENCE

**Defined:** 2026-11-30
**Core Value:** Systematically extract reliable, reproducible scientific insight from humanity's publicly available astronomical and space-science data

---

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### Ingestion

- [ ] **INGEST-01**: System collects new publications daily from NASA ADS, arXiv (astro-ph, gr-qc, hep-th), Crossref, Semantic Scholar
- [ ] **INGEST-02**: System ingests observational datasets from NASA Exoplanet Archive, MAST, JPL Horizons, ESA Gaia Archive, NOAA Space Weather
- [ ] **INGEST-03**: System preserves original source data with full provenance (source, dataset ID, URL, observation date, instrument, units, coordinates, metadata, license)
- [ ] **INGEST-04**: System supports incremental updates with deduplication, checkpointing, retry/backoff, rate limiting
- [ ] **INGEST-05**: System implements metadata-first discovery with relevance scoring and selective retrieval
- [ ] **INGEST-06**: System normalizes all sources to unified scientific data model (Observation, Publication, Dataset, Instrument, Mission, Object, Coordinates, Units, Provenance)
- [ ] **INGEST-07**: System tracks provenance per field (identified/discovered/verified/user_provided/inferred)

### Literature Analysis

- [ ] **LIT-01**: System extracts abstracts, authors, affiliations, categories, references, publication dates from new papers
- [ ] **LIT-02**: System uses LLM to extract research question, methodology, key findings, numerical results, limitations, assumptions, disagreements
- [ ] **LIT-03**: System builds citation graph connecting publications, authors, objects, instruments, scientific claims in PostgreSQL + pgvector
- [ ] **LIT-04**: System enables semantic search across literature using embeddings with metadata filters (date, instrument, object, category)
- [ ] **LIT-05**: System detects contradictions between papers on same object/phenomenon
- [ ] **LIT-06**: System identifies research gaps (frequently cited unresolved questions, declining attention topics)

### Anomaly Detection

- [ ] **ANOM-01**: System detects statistical anomalies in TESS/Kepler light curves using Isolation Forest, LOF, DBSCAN
- [ ] **ANOM-02**: System detects anomalies in solar wind/geomagnetic data using change-point detection, seasonal decomposition
- [ ] **ANOM-03**: System detects outliers in Gaia stellar parameters (5D astrometry+photometry) using IsolationForest, EllipticEnvelope
- [ ] **ANOM-04**: System performs cross-dataset correlation with temporal/spatial alignment, coordinate transformation, uncertainty propagation
- [ ] **ANOM-05**: System validates anomaly detection via (a) synthetic injection into TESS light curves, (b) reproduction of published anomalies (Boyajian's star), (c) cross-validation with NASA Exoplanet Archive dispositions
- [ ] **ANOM-06**: System requires deviation > 3× combined measurement uncertainty for anomaly candidacy
- [ ] **ANOM-07**: System applies instrumental artifact templates (TESS systematics, Gaia scanning law) to filter known false positives

### Verification & Hypothesis

- [ ] **VER-01**: System tracks every claim with evidence trail: claim → source → excerpt/dataset reference → confidence level
- [ ] **VER-02**: System classifies confidence: Established / Strongly Supported / Preliminary / Exploratory / Speculative / Rejected
- [ ] **VER-03**: System generates hypotheses from validated anomalies with: research question, background, proposed explanation, supporting/contradicting evidence, alternatives, assumptions, falsifiable predictions, required datasets
- [ ] **VER-04**: System ensures all hypotheses have testable falsifiable predictions
- [ ] **VER-05**: System tracks hypothesis confidence history and verification status over time

### Reporting

- [ ] **REPORT-01**: System generates daily research intelligence report at 07:00 Asia/Kolkata with 9 sections: Executive Summary, New Discoveries, Anomalies, Overlooked Opportunities, Cross-Disciplinary Findings, Papers Worth Reading, Hypotheses, What Changed, Tomorrow's Priorities
- [ ] **REPORT-02**: System persists reports as Markdown + JSON locally at `data/reports/{date}/` with versioning
- [ ] **REPORT-03**: System provides historical comparison (diff today vs. yesterday vs. week ago: new anomalies, resolved hypotheses, confidence changes)
- [ ] **REPORT-04**: System displays confidence classification badge on every claim in reports and dashboard
- [ ] **REPORT-05**: System never presents AI-generated hypothesis as established discovery; enforced vocabulary (finding/anomaly/hypothesis/speculation)

### Dashboard

- [ ] **DASH-01**: Command Center displays system health, sources monitored, datasets indexed, publications analyzed, jobs running, anomalies detected, latest discoveries, last/next run
- [ ] **DASH-02**: Research Explorer enables unified search across papers, objects, missions, observatories, datasets, anomalies, hypotheses with advanced filters
- [ ] **DASH-03**: Discovery Intelligence shows new findings feed, underexplored observations, unusual patterns, verification status badges
- [ ] **DASH-04**: Anomaly Observatory renders time-series plots, distribution histograms, sky coordinate maps, statistical significance, metadata
- [ ] **DASH-05**: Knowledge Graph visualizes relationships between publications, objects, instruments, hypotheses (server-side clustered, max 500 nodes/view)
- [ ] **DASH-06**: Daily Reports Archive provides calendar view, search, compare two dates, export Markdown/JSON
- [ ] **DASH-07**: Agent Monitor shows agent status, current task, queue depth, completed/failed, token usage, API costs, errors
- [ ] **DASH-08**: Source Registry allows enable/disable sources, shows API health, last sync, error rate, configure frequency
- [ ] **DASH-09**: Hypothesis Laboratory displays hypothesis cards with evidence for/against, alternative explanations, confidence history, verification actions
- [ ] **DASH-10**: Dashboard implements observatory aesthetic (deep charcoal #0A0A0F, off-white #F5F5F0, scientific teal #00B4A6, warning amber #E8A838)
- [ ] **DASH-11**: Dashboard supports keyboard-first navigation (Cmd+K command palette, vim keys, shortcuts)

### Infrastructure

- [ ] **INFRA-01**: PostgreSQL 16+ with pgvector 0.7+ schema: sources, publications, observations, anomalies, hypotheses, reports, agent_jobs, provenance
- [ ] **INFRA-02**: FastAPI backend with modular agent architecture (typed inputs/outputs, validation, shared scientific records)
- [ ] **INFRA-03**: OpenRouter LLM abstraction with configurable providers, fallback chain, local model readiness
- [ ] **INFRA-04**: APScheduler in-process for daily 07:00 Asia/Kolkata research runs (UTC 01:30) with persistent SQLAlchemyJobStore
- [ ] **INFRA-05**: React 18 + Vite + Tailwind frontend with TypeScript, Radix UI, TanStack Query, Zustand, Recharts/Plotly
- [ ] **INFRA-06**: Structured JSON logging with correlation IDs; Prometheus metrics endpoint
- [ ] **INFRA-07**: Pydantic Settings configuration from .env; all secrets optional; input validation on external data
- [ ] **INFRA-08**: Resource budgets: daily API call limits, LLM token budgets (500k default), storage quotas (50GB), processing time limits
- [ ] **INFRA-09**: Graceful degradation: LLM unavailable → skip synthesis, keep deterministic analysis; source down → skip, alert, continue

---

## v2 Requirements

Deferred to future release. Tracked but not in current roadmap.

### Ingestion
- **INGEST-08**: Real-time streaming ingestion (Kafka/Redis Streams)
- **INGEST-09**: Additional observatory integrations (ALMA, VLT, VLA, MeerKAT, FAST, EHT, LOFAR, Green Bank)
- **INGEST-10**: Full-text PDF extraction from open-access journals (arXiv, PubMed Central)

### Literature
- **LIT-07**: Author profiling and collaboration networks
- **LIT-08**: Automated literature review generation for specific topics
- **LIT-09**: Citation impact prediction for new papers

### Anomaly Detection
- **ANOM-08**: Bayesian anomaly scoring with PyMC (posterior probability vs noise)
- **ANOM-09**: Multi-wavelength correlation (X-ray/optical/radio coincident variability)
- **ANOM-10**: Deep learning anomaly detection (autoencoders) as optional supplement
- **ANOM-11**: Real-time alerting for high-confidence anomalies

### Verification
- **VER-06**: Community verification workflow (external researcher validation)
- **VER-07**: Automated reproducibility testing (re-run analysis, compare results)

### Reporting
- **REPORT-06**: Email/Telegram/Discord notifications with formatted summaries
- **REPORT-07**: PDF report generation with scientific formatting
- **REPORT-08**: Interactive report exploration (drill-down from summary to raw data)

### Dashboard
- **DASH-12**: Multi-user authentication and team workspaces
- **DASH-13**: Mobile-responsive layout
- **DASH-14**: Real-time WebSocket updates for job progress
- **DASH-15**: Custom dashboard layouts per user

### Infrastructure
- **INFRA-10**: Celery + Redis for distributed task processing
- **INFRA-11**: Kubernetes deployment with Helm charts
- **INFRA-12**: OpenTelemetry distributed tracing
- **INFRA-13**: Fine-tuned domain models (Llama 3.1 70B / Nemotron 3 Ultra)
- **INFRA-14**: Automated model regression testing pipeline

---

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| Real-time streaming ingestion | Batch daily sufficient for v1; adds Kafka/Redis complexity |
| Full-text PDF extraction from paywalled journals | Legal/ethical; only open-access + permitted metadata |
| All 50+ observatory integrations | Start with 7 priority sources; others incremental |
| Deep learning anomaly detection (autoencoders, VAEs) | Black box; deterministic statistical methods preferred for scientific credibility |
| Real-time alerting | Daily batch sufficient; alerting adds notification infrastructure |
| Email/Telegram/Discord notifications (v1) | Local files + dashboard sufficient; notifications Phase 2 |
| PDF report generation (v1) | Markdown + HTML view sufficient; PDF via browser print |
| Multi-user / auth / teams (v1) | Single-user personal deployment; Phase 2+ |
| Mobile responsive (v1) | Desktop-first; scientific dashboards need screen real estate |
| Real-time WebSocket updates (v1) | Polling + refetchInterval sufficient for daily data |
| Kubernetes / Helm (v1) | Single machine; Docker Compose sufficient |
| Distributed tracing (v1) | Structured logs sufficient; OpenTelemetry Phase 2 |
| Fine-tuned domain models (v1) | Prompt engineering + RAG for v1; fine-tuning evaluation Phase 3+ |
| Community verification workflow | Single-user v1; social features Phase 2+ |

---

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| INGEST-01 | Phase 2 | Pending |
| INGEST-02 | Phase 2 | Pending |
| INGEST-03 | Phase 2 | Pending |
| INGEST-04 | Phase 2 | Pending |
| INGEST-05 | Phase 2 | Pending |
| INGEST-06 | Phase 2 | Pending |
| INGEST-07 | Phase 2 | Pending |
| LIT-01 | Phase 3 | Pending |
| LIT-02 | Phase 3 | Pending |
| LIT-03 | Phase 3 | Pending |
| LIT-04 | Phase 3 | Pending |
| LIT-05 | Phase 3 | Pending |
| LIT-06 | Phase 3 | Pending |
| ANOM-01 | Phase 4 | Pending |
| ANOM-02 | Phase 4 | Pending |
| ANOM-03 | Phase 4 | Pending |
| ANOM-04 | Phase 4 | Pending |
| ANOM-05 | Phase 4 | Pending |
| ANOM-06 | Phase 4 | Pending |
| ANOM-07 | Phase 4 | Pending |
| VER-01 | Phase 5 | Pending |
| VER-02 | Phase 5 | Pending |
| VER-03 | Phase 5 | Pending |
| VER-04 | Phase 5 | Pending |
| VER-05 | Phase 5 | Pending |
| REPORT-01 | Phase 6 | Pending |
| REPORT-02 | Phase 6 | Pending |
| REPORT-03 | Phase 6 | Pending |
| REPORT-04 | Phase 6 | Pending |
| REPORT-05 | Phase 6 | Pending |
| DASH-01 | Phase 7 | Pending |
| DASH-02 | Phase 7 | Pending |
| DASH-03 | Phase 7 | Pending |
| DASH-04 | Phase 7 | Pending |
| DASH-05 | Phase 7 | Pending |
| DASH-06 | Phase 7 | Pending |
| DASH-07 | Phase 7 | Pending |
| DASH-08 | Phase 7 | Pending |
| DASH-09 | Phase 7 | Pending |
| DASH-10 | Phase 7 | Pending |
| DASH-11 | Phase 7 | Pending |
| INFRA-01 | Phase 1 | Pending |
| INFRA-02 | Phase 1 | Pending |
| INFRA-03 | Phase 1 | Pending |
| INFRA-04 | Phase 1 | Pending |
| INFRA-05 | Phase 7 | Pending |
| INFRA-06 | Phase 1 | Pending |
| INFRA-07 | Phase 1 | Pending |
| INFRA-08 | Phase 1 | Pending |
| INFRA-09 | Phase 1 | Pending |

**Coverage:**
- v1 requirements: 48 total
- Mapped to phases: 48
- Unmapped: 0 ✓

---

*Requirements defined: 2026-11-30*
*Last updated: 2026-11-30 after initial definition*