# Architecture Research: COSMOS INTELLIGENCE

## Project Context
Autonomous scientific intelligence platform for space research. Ingests NASA/ESA/arXiv data, processes scientific datasets, runs anomaly detection, builds citation graphs, generates daily reports, serves React dashboard. Deployment: personal machine (PostgreSQL + pgvector, FastAPI, APScheduler, OpenRouter LLM).

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         COSMOS INTELLIGENCE ARCHITECTURE                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────┐  │
│  │  EXTERNAL    │    │   INGESTION  │    │  PROCESSING  │    │ STORAGE  │  │
│  │  SOURCES     │───▶│   LAYER      │───▶│   PIPELINE   │───▶│  LAYER   │  │
│  │              │    │              │    │              │    │          │  │
│  │ NASA ADS     │    │ Adapters     │    │ Normalize    │    │PostgreSQL│  │
│  │ arXiv        │    │ (7 sources)  │    │ Validate     │    │+ pgvector│  │
│  │ Exoplanet    │    │ Rate Limit   │    │ Deduplicate  │    │Raw Files │  │
│  │ MAST         │    │ Checkpoint   │    │ Enrich       │    │Manifests │  │
│  │ JPL Horizons │    │ Raw Preserve │    │              │    │          │  │
│  │ Gaia Archive │    │              │    │              │    │          │  │
│  │ NOAA SWPC    │    │              │    │              │    │          │  │
│  └──────────────┘    └──────┬───────┘    └──────┬───────┘    └──────────┘  │
│                             │                   │                            │
│                    ┌────────┴────────┐          │                            │
│                    │  SCHEDULER      │          │                            │
│                    │  (APScheduler)  │          │                            │
│                    │  Daily 07:00    │          │                            │
│                    │  IST/Asia-Kolkata│         │                            │
│                    └────────┬────────┘          │                            │
│                             │                   │                            │
│                    ┌────────┴────────┐          │                            │
│                    │  ANALYSIS       │◀─────────┘                            │
│                    │  ENGINE         │                                       │
│                    │                 │                                       │
│                    │ • Literature    │                                       │
│                    │ • Anomaly Det.  │                                       │
│                    │ • Correlation   │                                       │
│                    │ • Verification  │                                       │
│                    │ • Hypothesis    │                                       │
│                    └────────┬────────┘                                       │
│                             │                                                │
│                    ┌────────┴────────┐                                       │
│                    │  REPORT         │                                       │
│                    │  GENERATOR      │                                       │
│                    │  (9 sections)   │                                       │
│                    └────────┬────────┘                                       │
│                             │                                                │
│                    ┌────────┴────────┐                                       │
│                    │  API LAYER      │                                       │
│                    │  (FastAPI)      │                                       │
│                    │                 │                                       │
│                    │ REST + WS       │                                       │
│                    └────────┬────────┘                                       │
│                             │                                                │
│                    ┌────────┴────────┐                                       │
│                    │  FRONTEND       │                                       │
│                    │  (React/Vite)   │                                       │
│                    │  9 Dashboard    │                                       │
│                    │  Pages          │                                       │
│                    └─────────────────┘                                       │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Component Boundaries & Responsibilities

### 1. Ingestion Layer (`backend/app/ingestion/`)

**Adapters** (`adapters/`)
- One class per source implementing `SourceAdapter` protocol
- Methods: `fetch_metadata()`, `fetch_data()`, `get_rate_limit()`, `health_check()`
- NASA ADS, arXiv, Exoplanet Archive, MAST, JPL Horizons, Gaia, NOAA
- Base class handles: retry/backoff, rate limiting, checkpointing, raw preservation

**Parsers** (`parsers/`)
- Source-specific parsing: XML (arXiv, ADS), JSON (Exoplanet, MAST), VOTable (Gaia), CSV (NOAA)
- FITS/HDF5 via Astropy for observational datasets
- Output: normalized Pydantic models

**Validators** (`validators/`)
- Schema validation (Pydantic)
- Scientific plausibility checks (coordinate ranges, unit consistency, timestamp ordering)
- Duplicate detection (source-specific ID + content hash)

**Pipelines** (`pipelines/`)
- Orchestrate: metadata discovery → selective download → parse → validate → store
- Checkpointing: save progress every N records; resume on failure
- Incremental: only fetch records newer than `last_sync` timestamp

### 2. Processing Pipeline (`backend/app/research/`)

**Literature Analysis** (`literature/`)
- `PublicationDiscovery`: daily query ADS/arXiv for new papers
- `MetadataExtractor`: parse abstracts, authors, references, instruments
- `LLMExtractor`: structured extraction (question, methodology, findings, numbers, limitations)
- `CitationGraphBuilder`: nodes/edges in PostgreSQL + pgvector embeddings
- `SemanticSearch`: vector + metadata hybrid search

**Anomaly Detection** (`anomaly_detection/`)
- `LightCurveAnalyzer`: TESS/Kepler → IsolationForest, LOF, DBSCAN, periodicity
- `SolarWindAnalyzer`: NOAA/ACE → change-point, seasonal decomposition, correlation
- `GaiaOutlierAnalyzer`: 5D astrometry+photometry → IsolationForest, EllipticEnvelope
- `CorrelationEngine`: temporal/spatial alignment across datasets; significance testing
- `Validator`: synthetic injection, historical reproduction, cross-validation

**Verification** (`verification/`)
- `EvidenceTracker`: claim → source → excerpt/dataset ref → confidence
- `ConfidenceScorer`: Established/Strongly Supported/Preliminary/Exploratory/Speculative/Rejected
- `ReproducibilityChecker`: re-run analysis with same params; compare results

**Hypothesis Generation** (`hypothesis/`)
- `HypothesisGenerator`: LLM-assisted from anomaly + literature context
- `HypothesisStore`: research question, evidence, alternatives, predictions, confidence
- `FalsifiabilityChecker`: ensure predictions are testable

### 3. Report Generation (`backend/app/reporting/`)
- `ReportOrchestrator`: coordinates all sections
- `SectionGenerators`: one per report section (9 total)
- `TemplateEngine`: Jinja2 templates → Markdown + JSON
- `ReportStore`: persist to `data/reports/{date}/`; index in PostgreSQL

### 4. Scheduler (`backend/app/scheduling/`)
- `DailyResearchJob`: main 07:00 job; chains ingestion → analysis → report
- `AdHocJob`: manual triggers (re-run source, analyze specific object)
- `JobMonitor`: status, progress, errors, token usage, duration
- Persistent job store in PostgreSQL (APScheduler SQLAlchemyJobStore)

### 5. API Layer (`backend/app/api/`)
- REST endpoints for all dashboard pages
- WebSocket for real-time job progress (optional v1)
- OpenAPI spec auto-generated
- Authentication: API key header (simple, single-user)

### 6. Frontend (`frontend/src/`)

**Pages** (9 dashboard pages)
- `CommandCenter`: system health, metrics, status
- `ResearchExplorer`: unified search with filters
- `DiscoveryIntelligence`: findings feed, verification badges
- `AnomalyObservatory`: charts, sky maps, significance
- `KnowledgeGraph`: Cytoscape/React Flow visualization
- `DailyReports`: calendar, search, compare, export
- `AgentMonitor`: job queue, tokens, errors
- `SourceRegistry`: source cards, enable/disable, config
- `HypothesisLab`: hypothesis cards, evidence, confidence history

**Shared**
- `api/`: TanStack Query hooks, Zod schemas (synced with backend)
- `components/`: Radix-based primitives, scientific chart wrappers
- `hooks/`: useWebSocket, useKeyboardShortcuts, useTheme
- `theme/`: Tailwind config for observatory aesthetic

---

## Data Flow

### Daily Research Cycle (07:00 Asia/Kolkata)

```
1. SCHEDULER TRIGGERS
   └─▶ DailyResearchJob.start()

2. INGESTION PHASE (parallel per source)
   ├─▶ NASA ADS Adapter.fetch_metadata() → new paper IDs
   ├─▶ arXiv Adapter.fetch_metadata() → new paper IDs
   ├─▶ Exoplanet Archive Adapter.fetch_metadata() → new planets
   ├─▶ MAST Adapter.fetch_metadata() → new observations
   ├─▶ JPL Horizons Adapter.fetch_metadata() → new ephemerides
   ├─▶ Gaia Archive Adapter.fetch_metadata() → new sources
   └─▶ NOAA SWPC Adapter.fetch_metadata() → new space weather
   
   For each new record:
   ├─▶ Adapter.fetch_data(record_id)
   ├─▶ Parser.parse(raw_response)
   ├─▶ Validator.validate(parsed)
   ├─▶ Normalizer.normalize(validated) → UnifiedScientificRecord
   ├─▶ Deduplicator.check(unified_record)
   └─▶ Store: PostgreSQL (structured) + Raw Files (original)

3. LITERATURE ANALYSIS PHASE
   ├─▶ PublicationDiscovery.get_new_papers(since=last_run)
   ├─▶ MetadataExtractor.extract(paper)
   ├─▶ LLMExtractor.extract_structured(paper)  [parallel, batched]
   ├─▶ CitationGraphBuilder.update(nodes, edges)
   └─▶ SemanticSearch.index(new_embeddings)

4. ANOMALY DETECTION PHASE
   ├─▶ LightCurveAnalyzer.analyze(new_tess_kepler_data)
   ├─▶ SolarWindAnalyzer.analyze(new_noaa_ace_data)
   ├─▶ GaiaOutlierAnalyzer.analyze(new_gaia_data)
   ├─▶ CorrelationEngine.run_cross_dataset()
   └─▶ Validator.validate_anomalies(detected)

5. HYPOTHESIS GENERATION PHASE
   ├─▶ HypothesisGenerator.generate(validated_anomalies, literature_context)
   └─▶ HypothesisStore.save(new_hypotheses)

6. REPORT GENERATION PHASE
   ├─▶ ReportOrchestrator.gather_all_sections()
   ├─▶ SectionGenerators.generate() [parallel]
   └─▶ ReportStore.persist(markdown, json, index)

7. NOTIFICATION (v1: none; dashboard poll detects new report)
```

### Data Models (Core Entities)

```python
# Simplified SQLAlchemy models

class Source(Base):
    id: str                    # "nasa_ads", "arxiv", "exoplanet_archive"
    name: str
    adapter_class: str         # "ingestion.adapters.NasaAdsAdapter"
    rate_limit_rpm: int
    config: JSONB              # API keys, endpoints, parameters
    enabled: bool
    last_sync: DateTime
    last_error: str | None

class Publication(Base):
    id: str                    # DOI or arXiv ID or ADS bibcode
    source_id: str             # FK to Source
    title: str
    authors: list[str]
    abstract: str
    categories: list[str]      # arXiv categories
    published_date: Date
    doi: str | None
    url: str
    raw_metadata: JSONB        # Original API response
    embedding: Vector(3072)    # pgvector
    structured_extraction: JSONB  # LLM output: question, methodology, findings, etc.

class Observation(Base):
    id: str                    # Source-specific ID
    source_id: str
    object_name: str | None
    coordinates: JSONB         # RA, Dec, frame, epoch
    observation_date: DateTime
    instrument: str
    wavelength: str | None     # "optical", "X-ray", "radio"
    data_url: str | None
    raw_data_path: str | None  # Path to preserved raw file
    metadata: JSONB
    processed: bool

class Anomaly(Base):
    id: UUID
    detection_method: str      # "isolation_forest", "change_point", "dbscan"
    dataset_id: str            # FK to Observation or Dataset
    object_name: str | None
    coordinates: JSONB | None
    expected_value: JSONB      # Statistical baseline
    observed_value: JSONB      # Actual measurement
    deviation_score: float     # Z-score, p-value, or anomaly score
    significance: float        # Statistical significance
    metadata: JSONB            # Method-specific params
    status: Enum               # "new", "investigating", "verified", "rejected", "known"
    confidence: Enum           # "established", "strongly_supported", "preliminary", "exploratory", "speculative", "rejected"
    evidence: JSONB            # Links to supporting publications, datasets
    created_at: DateTime
    updated_at: DateTime

class Hypothesis(Base):
    id: UUID
    anomaly_id: UUID | None    # FK if generated from anomaly
    research_question: str
    background: str
    proposed_explanation: str
    supporting_evidence: JSONB
    contradicting_evidence: JSONB
    alternative_hypotheses: JSONB
    assumptions: JSONB
    falsifiable_predictions: JSONB
    required_datasets: JSONB
    recommended_methods: JSONB
    confidence: Enum
    status: Enum               # "proposed", "testing", "supported", "refuted", "archived"
    created_at: DateTime
    updated_at: DateTime

class Report(Base):
    id: UUID
    date: Date                 # Report date (Asia/Kolkata)
    sections: JSONB            # All 9 sections as structured data
    markdown_path: str         # data/reports/{date}/report.md
    json_path: str             # data/reports/{date}/report.json
    created_at: DateTime

class AgentJob(Base):
    id: UUID
    job_type: str              # "ingestion", "literature", "anomaly", "correlation", "hypothesis", "report"
    source_id: str | None
    status: Enum               # "pending", "running", "completed", "failed", "retrying"
    progress: int              # 0-100
    started_at: DateTime
    completed_at: DateTime | None
    error: str | None
    tokens_used: int
    api_calls: int
    duration_seconds: float
    metadata: JSONB
```

---

## Build Order (Dependency Graph)

```
PHASE 1: Foundation (Week 1-2)
├── PostgreSQL + pgvector schema (Alembic migrations)
├── FastAPI app skeleton + config + logging
├── Source adapter framework (base classes, interfaces)
├── APScheduler setup + DailyResearchJob skeleton
└── Docker Compose (PostgreSQL, optional Redis)

PHASE 2: Ingestion (Week 2-3)
├── 7 Source Adapters (NASA ADS, arXiv, Exoplanet, MAST, JPL, Gaia, NOAA)
├── Parsers + Validators + Normalizers
├── Raw data preservation + deduplication
├── Incremental sync + checkpointing
└── Rate limiting + circuit breakers

PHASE 3: Literature Intelligence (Week 3-4)
├── Publication discovery (ADS + arXiv daily)
├── Metadata extraction
├── LLM structured extraction (OpenRouter + Instructor)
├── Citation graph (PostgreSQL + pgvector)
└── Semantic search API

PHASE 4: Anomaly Detection (Week 4-6)
├── LightCurveAnalyzer (TESS/Kepler via MAST/lightkurve)
├── SolarWindAnalyzer (NOAA/ACE)
├── GaiaOutlierAnalyzer (Gaia Archive)
├── CorrelationEngine (cross-dataset alignment)
├── Validator (3 validation approaches)
└── Unit tests with synthetic data

PHASE 5: Hypothesis & Verification (Week 6-7)
├── EvidenceTracker + ConfidenceScorer
├── HypothesisGenerator (LLM-assisted)
├── FalsifiabilityChecker
└── ReproducibilityChecker

PHASE 6: Report Generation (Week 7-8)
├── 9 SectionGenerators
├── Jinja2 templates (Markdown + JSON)
├── ReportStore + historical comparison
└── Confidence classification in reports

PHASE 7: API + Dashboard (Week 8-10)
├── FastAPI REST endpoints (all dashboard queries)
├── React + Vite + Tailwind setup
├── 9 Dashboard pages (iterative)
├── TanStack Query integration
├── Recharts/Plotly scientific charts
└── Knowledge Graph visualization (Cytoscape/React Flow)

PHASE 8: Polish & Harden (Week 10-12)
├── Observatory aesthetic (Tailwind theme)
├── Keyboard shortcuts + command palette
├── Resource budgets + graceful degradation
├── Integration tests (full daily cycle)
├── Documentation + README
└── Deployment scripts
```

---

## Key Technical Decisions

| Decision | Rationale | Trade-off |
|----------|-----------|-----------|
| **Monolithic FastAPI + React** | Single machine deployment; simpler ops; shared types via Pydantic/Zod | Less horizontal scaling; but v1 doesn't need it |
| **PostgreSQL for everything** | ACID, JSONB, pgvector, TimescaleDB-ready; single DB to manage | Not optimized for massive time-series; but v1 data volume fits |
| **APScheduler in-process** | No Redis/Celery needed; persistent job store in PostgreSQL | Single point of failure; but personal machine = acceptable |
| **OpenRouter only (v1)** | Single API, 100+ models, fallback, usage tracking | Vendor lock-in; but standard OpenAI SDK = easy migration |
| **Polars over pandas** | 10-50x faster, streaming, lazy, better memory | Learning curve; but scientific data demands performance |
| **Deterministic anomaly detection** | Scientific credibility; reproducible; auditable | Less "magic" than deep learning; but that's the point |
| **LLM only for synthesis** | Anti-hallucination; evidence traceability | Slower than pure LLM pipeline; but scientifically rigorous |
| **9 dashboard pages from start** | Observatory aesthetic is core product differentiator | More frontend work; but avoids "add UI later" trap |

---

## Risk Mitigation

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| NASA API rate limits / changes | High | High | Adapter abstraction; fallback chain; caching; monitoring |
| OpenRouter cost overruns | Medium | Medium | Daily token budgets; model selection (cheaper for embeddings); usage alerts |
| Gaia/TESS dataset sizes | High | High | Metadata-first; selective download; streaming Polars; disk quotas |
| LLM hallucination in extraction | High | Critical | Structured output (Instructor); confidence scoring; human-in-loop verification |
| PostgreSQL pgvector performance | Low | Medium | HNSW indexes; proper filtering; fallback to exact search |
| Dashboard performance with large graphs | Medium | Medium | Virtualization; pagination; server-side aggregation |
| Single-machine failure | Medium | High | Daily backup script; Docker volumes; git-tracked config |
| Scientific validation gaps | Medium | Critical | 3-pronged validation from Day 1; automated regression tests |