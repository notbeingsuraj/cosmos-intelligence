# COSMOS INTELLIGENCE

## What This Is

COSMOS INTELLIGENCE is an autonomous scientific research platform that continuously collects publicly accessible space-science information, investigates scientific datasets, analyzes research publications, identifies unusual observations, discovers overlooked relationships, formulates testable hypotheses, and generates comprehensive daily research intelligence reports. It serves independent researchers, scientists, and space-science enthusiasts who need systematic, evidence-based intelligence across astronomy, astrophysics, cosmology, planetary science, and space exploration.

## Core Value

**Systematically extract reliable, reproducible scientific insight from humanity's publicly available astronomical and space-science data** — the platform's single measure of success is how much scientifically useful intelligence it produces, not how many papers it summarizes.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] **INGEST-01**: Collect new publications daily from NASA ADS, arXiv (astro-ph, gr-qc, hep-th), Crossref, Semantic Scholar
- [ ] **INGEST-02**: Ingest observational datasets from NASA Exoplanet Archive, MAST, JPL Horizons, ESA Gaia Archive, NOAA Space Weather
- [ ] **INGEST-03**: Preserve original source data with full provenance (source, dataset ID, URL, observation date, instrument, units, coordinates, metadata, license)
- [ ] **INGEST-04**: Support incremental updates with deduplication, checkpointing, retry/backoff, rate limiting
- [ ] **ANALYZE-01**: Detect statistical anomalies in TESS/Kepler light curves (transit outliers, stellar variability anomalies)
- [ ] **ANALYZE-02**: Detect anomalies in solar wind/geomagnetic data (NOAA + ACE) — space weather correlations
- [ ] **ANALYZE-03**: Detect outliers in Gaia stellar parameters (astrometric/photometric anomalies in 1.8B star catalog)
- [ ] **ANALYZE-04**: Cross-dataset correlation: solar activity ↔ exoplanet false positives (flare-induced transit artifacts)
- [ ] **ANALYZE-05**: Validate anomaly detection via (a) synthetic injection into TESS light curves, (b) reproduction of published anomalies (Boyajian's star), (c) cross-validation with NASA Exoplanet Archive disposition flags
- [ ] **LITERATURE-01**: Extract abstracts, methodology, findings, limitations, conclusions from new publications
- [ ] **LITERATURE-02**: Build citation graph connecting publications, researchers, observations, instruments, scientific claims
- [ ] **LITERATURE-03**: Semantic search across literature using embeddings (OpenRouter + pgvector)
- [ ] **REPORT-01**: Generate daily research intelligence report at 07:00 Asia/Kolkata with all 9 sections (Executive Summary, New Discoveries, Anomalies, Overlooked Opportunities, Cross-Disciplinary Findings, Papers Worth Reading, Hypotheses, What Changed, Tomorrow's Priorities)
- [ ] **REPORT-02**: Persist reports as Markdown + JSON locally; view via dashboard
- [ ] **REPORT-03**: Track research hypotheses with evidence, verification history, confidence levels (Established/Strongly Supported/Preliminary/Exploratory/Speculative/Rejected)
- [ ] **DASHBOARD-01**: Command Center — system health, sources monitored, datasets indexed, jobs running, anomalies detected, latest discoveries
- [ ] **DASHBOARD-02**: Research Explorer — search across papers, objects, missions, observatories, datasets, anomalies, hypotheses
- [ ] **DASHBOARD-03**: Discovery Intelligence — new findings, underexplored observations, unusual patterns, verification status
- [ ] **DASHBOARD-04**: Anomaly Observatory — time-series graphs, distribution plots, sky coordinates, statistical significance
- [ ] **DASHBOARD-05**: Scientific Knowledge Graph — visualize relationships between publications, objects, instruments, hypotheses
- [ ] **DASHBOARD-06**: Daily Research Reports — historical reports, search, compare, export PDF/Markdown
- [ ] **DASHBOARD-07**: Research Agent Monitor — agent status, queue, token consumption, API usage, errors
- [ ] **DASHBOARD-08**: Source Registry — monitored sources, enable/disable, API health, sync frequency, last sync
- [ ] **DASHBOARD-09**: Hypothesis Laboratory — inspect hypotheses, examine evidence, compare alternatives, track confidence
- [ ] **INFRA-01**: PostgreSQL + pgvector database with scientific data models, provenance tracking, versioning
- [ ] **INFRA-02**: FastAPI backend with modular agent architecture (typed inputs/outputs, validation, shared scientific records)
- [ ] **INFRA-03**: OpenRouter LLM abstraction with configurable providers, fallback chain, local model readiness
- [ ] **INFRA-04**: APScheduler in-process for daily 07:00 Asia/Kolkata research runs
- [ ] **INFRA-05**: React + Vite + Tailwind frontend with scientific dashboard aesthetic (deep charcoal, off-white, restrained accents)

### Out of Scope

- [ ] **Real-time streaming ingestion** — batch daily is sufficient for v1; streaming adds operational complexity
- [ ] **Multi-machine distributed processing** — single-machine v1; Celery/Redis for Phase 2+
- [ ] **Local LLM inference (Ollama/LM Studio)** — OpenRouter primary; local models as future option
- [ ] **Email/Telegram/Discord notifications** — local files + dashboard for v1; notifications in Phase 2
- [ ] **Full observatory coverage (ALMA, VLT, VLA, MeerKAT, FAST, etc.)** — prioritized sources first; others incremental
- [ ] **Fine-tuned domain models** — prompt engineering + RAG for v1; fine-tuning evaluation in Phase 3+
- [ ] **PDF full-text extraction from paywalled journals** — only open-access/permitted metadata; respect licenses
- [ ] **Mobile app / PWA** — web dashboard only for v1
- [ ] **User authentication / multi-tenancy** — single-user personal deployment for v1
- [ ] **General relativity / quantum gravity computational modules** — framework ready but no domain modules in v1

## Context

- **Technical Environment**: Personal machine (Mac/PC), PostgreSQL 16+ via Docker, Node.js 20+, Python 3.11+
- **Scientific Rigor Requirement**: Every claim traceable to source; deterministic Python for numerical analysis; LLM only for interpretation/synthesis; anti-hallucination framework mandatory
- **Data Philosophy**: Metadata-first discovery, relevance scoring, selective retrieval — never download massive datasets without analytical purpose
- **Prior Art**: NASA ADS API, arXiv API, astroquery, Astropy, pandas/polars, scikit-learn, pgvector, FastAPI, React/Tailwind patterns
- **Known Constraints**: NASA API rate limits (1000/hr default), arXiv rate limits (1 req/3sec), OpenRouter rate limits, local storage ~50GB budget

## Constraints

- **Tech Stack**: Python 3.11+ (backend), Node.js 20+ (frontend), PostgreSQL 16+ (primary), pgvector (embeddings), FastAPI, React 18, Vite, Tailwind CSS
- **Timeline**: Phase-based delivery; v1 target = working daily report with validated anomaly detection
- **Budget**: $0 infrastructure (local), OpenRouter API costs ~$50-100/mo estimated, no cloud spend
- **Dependencies**: NASA API key (free), ADS API token (free), OpenRouter API key (paid), Docker for PostgreSQL
- **Compatibility**: Must run on macOS (Apple Silicon) and Linux; Windows via WSL2
- **Performance**: Daily run < 30 min; dashboard < 2s load; ingestion incremental < 5 min per source
- **Security**: No secrets in code; .env for all credentials; SSRF protection for PDF/web fetching; input validation on all external data

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| v1 Scope = Ingestion + Anomaly Detection + Daily Report | Proves core value with minimum viable surface area; defer dashboard breadth | — Pending |
| PostgreSQL + pgvector (not SQLite/DuckDB) | Production parity, full SQL + vector search, scientific data types support | — Pending |
| OpenRouter as primary LLM provider | Single API, model routing, fallback chain, access to all frontier models | — Pending |
| APScheduler in-process (not cron/Celery) | Simple, reliable for single-machine, no extra infrastructure | — Pending |
| Full React dashboard (not Streamlit/CLI) | Scientific UI quality matters; observatory control room aesthetic is core to product | — Pending |
| Anti-hallucination framework = mandatory v1 | Scientific credibility depends on evidence traceability; not a "nice to have" | — Pending |
| YOLO mode, parallel execution, git-tracked planning | Fast iteration, autonomous progress, planning history in version control | — Pending |
| All three anomaly validation approaches | Comprehensive validation from day one; builds trust in detection pipeline | — Pending |

---

*Last updated: 2026-11-30 after initialization*

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state