# Features Research: COSMOS INTELLIGENCE

## Project Context
Autonomous scientific intelligence platform for space research. Ingests NASA/ESA/arXiv data, processes scientific datasets, runs anomaly detection, builds citation graphs, generates daily reports, serves React dashboard.

---

## Feature Categories

### 1. Data Ingestion & Collection

#### Table Stakes (Must Have for v1)
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **Multi-source ingestion framework** | Provider-based architecture with adapter pattern; each source (NASA ADS, arXiv, Exoplanet Archive, MAST, JPL Horizons, Gaia, NOAA) has dedicated adapter implementing common interface | High | httpx, astroquery, Pydantic |
| **Incremental sync with checkpointing** | Track last sync timestamp/ETag per source; resume interrupted jobs; deduplicate by source-specific ID | High | APScheduler, SQLAlchemy |
| **Rate limiting & backoff** | Per-source rate limits (NASA 1000/hr, arXiv 1/3sec); exponential backoff with jitter; circuit breaker | Medium | httpx, tenacity |
| **Raw data preservation** | Store original API responses + metadata in `data/raw/{source}/{date}/` with manifest; never discard source data | Medium | File storage, Polars |
| **Metadata-first discovery** | Query source metadata/catalogs first; relevance scoring; selective download only what's needed for analysis | High | Source APIs, scoring logic |

#### Differentiators (Competitive Advantage)
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **Unified scientific data model** | Normalized schema across all sources: Observation, Publication, Dataset, Instrument, Mission, Object, Coordinates, Units, Provenance | High | SQLAlchemy, Pydantic |
| **Cross-source entity resolution** | Match same astronomical object across catalogs (Gaia DR3 ↔ SIMBAD ↔ Exoplanet Archive) using coordinates + names + identifiers | Very High | Astropy coordinates, fuzzy matching |
| **Provenance tracking per field** | Every field tagged: `identified` (from source), `discovered` (by our analysis), `verified` (cross-checked), `user_provided`, `inferred` | High | SQLAlchemy, enum |

#### Anti-Features (Deliberately NOT Building)
| Feature | Reason |
|---------|--------|
| **Real-time streaming ingestion** | Batch daily is sufficient; streaming adds Kafka/Redis complexity |
| **Full-text PDF extraction from paywalls** | Legal/ethical; only open-access + permitted metadata |
| **All 50+ observatory integrations** | Start with 7 priority sources; others incremental |

---

### 2. Scientific Literature Analysis

#### Table Stakes
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **Publication discovery** | Daily query NASA ADS + arXiv (astro-ph, gr-qc, hep-th, physics.space-ph) for new papers; Crossref/Semantic Scholar for DOIs | Medium | ADS API, arXiv API, httpx |
| **Metadata extraction** | Title, authors, affiliation, abstract, DOI, categories, references, publication date, instrument mentions | Medium | PyMuPDF (for PDF), XML/JSON parsing |
| **Structured literature extraction** | LLM-assisted: research question, methodology, key findings, numerical results, limitations, assumptions, disagreements with prior work | High | OpenRouter + Instructor, Pydantic schemas |
| **Citation graph** | Nodes: papers, authors, objects, instruments, claims. Edges: cites, uses, observes, measures, disputes. Store in PostgreSQL + pgvector | High | SQLAlchemy, pgvector, networkx |
| **Semantic search** | Embed abstracts + full text (where permitted); vector search with metadata filters (date, instrument, object, category) | Medium | OpenRouter embeddings, pgvector HNSW |

#### Differentiators
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **Contradiction detection** | Flag papers that disagree on same object/phenomenon; track evolving consensus | Very High | Citation graph, LLM synthesis |
| **Research gap identification** | Find frequently cited but unresolved questions; topics with declining attention but open anomalies | High | Citation graph, temporal analysis |
| **Incremental reproduction tracking** | Record which findings have been independently reproduced vs. single-study claims | Medium | Literature extraction, verification workflow |

#### Anti-Features
| Feature | Reason |
|---------|--------|
| **Full-text search across all papers** | Copyright; embeddings + metadata search sufficient |
| **Author profiling / social graph** | Not core to scientific intelligence; privacy concerns |

---

### 3. Anomaly Detection & Scientific Analysis

#### Table Stakes
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **TESS/Kepler light curve anomalies** | Isolation Forest, LOF, DBSCAN on phased light curves; detect transit outliers, stellar variability anomalies, instrumental artifacts | High | scikit-learn, lightkurve, Astropy |
| **Solar wind/geomagnetic anomalies** | Time-series change-point detection (ruptures), seasonal decomposition, correlation with NOAA Kp/Ap indices | High | statsmodels, ruptures, NOAA API |
| **Gaia stellar parameter outliers** | Multivariate outlier detection (IsolationForest, EllipticEnvelope) on 5D astrometry + photometry; flag astrometric binaries, contaminated sources | High | scikit-learn, Gaia data, Astropy |
| **Cross-dataset correlation engine** | Temporal + spatial alignment across sources; account for coordinate systems, units, cadence, uncertainty; statistical significance testing | Very High | Astropy coordinates/units, custom alignment |
| **Validation framework** | Synthetic injection (known transits + outliers), historical anomaly reproduction (Boyajian's star, Tabby's star), cross-validation with Exoplanet Archive dispositions | High | lightkurve, NASA Exoplanet Archive, custom |

#### Differentiators
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **Bayesian anomaly scoring** | Posterior probability of anomaly vs. noise; incorporate measurement uncertainty, prior rates | Very High | PyMC, domain priors |
| **Multi-wavelength correlation** | Same object observed across X-ray, optical, radio; coincident variability | Very High | Multi-mission data, time alignment |
| **Hypothesis generation from anomalies** | LLM-assisted: given anomaly + context, generate testable hypotheses with falsifiable predictions | High | OpenRouter, literature context |

#### Anti-Features
| Feature | Reason |
|---------|--------|
| **Deep learning anomaly detection (autoencoders, VAEs)** | Black box; deterministic statistical methods preferred for scientific credibility |
| **Real-time alerting** | Daily batch sufficient; alerting adds notification infrastructure |

---

### 4. Daily Research Intelligence Report

#### Table Stakes
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **9-section report generation** | Executive Summary, New Discoveries, Anomalies, Overlooked Opportunities, Cross-Disciplinary, Papers Worth Reading, Hypotheses, What Changed, Tomorrow's Priorities | High | All analysis modules, Jinja2 templates |
| **Report persistence** | Markdown + JSON stored locally at `data/reports/{date}/`; versioned, searchable | Medium | File storage, Polars |
| **Historical comparison** | Diff today vs. yesterday vs. week ago: new anomalies, resolved hypotheses, confidence changes | Medium | Report storage, diff logic |
| **Confidence classification** | Every claim tagged: Established / Strongly Supported / Preliminary / Exploratory / Speculative / Rejected with evidence trail | High | Evidence framework, verification workflow |

#### Differentiators
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **Evidence traceability** | Click-through from report claim → source dataset/publication → raw data → analysis code | High | Provenance tracking, report linking |
| **Reproducibility package** | Each anomaly includes: data slice, analysis parameters, code version, environment hash | Medium | Git, Docker, parameter logging |

#### Anti-Features
| Feature | Reason |
|---------|--------|
| **Email/Telegram/Discord notifications (v1)** | Local files + dashboard sufficient; notifications Phase 2 |
| **PDF report generation (v1)** | Markdown + HTML view sufficient; PDF via browser print |

---

### 5. Web Dashboard

#### Table Stakes
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **Command Center** | System health, sources monitored, datasets indexed, publications analyzed, jobs running, anomalies detected, latest discoveries, last/next run | Medium | FastAPI, TanStack Query |
| **Research Explorer** | Unified search across papers, objects, missions, observatories, datasets, anomalies, hypotheses; advanced filters | High | PostgreSQL full-text + vector, React |
| **Discovery Intelligence** | New findings feed, underexplored observations, unusual patterns, verification status badges | Medium | Report data, React |
| **Anomaly Observatory** | Time-series plots, distribution histograms, sky coordinate maps (Aladin Lite?), statistical significance, metadata | High | Recharts/Plotly, Aladin Lite |
| **Knowledge Graph View** | Force-directed or hierarchical graph: publications ↔ objects ↔ instruments ↔ hypotheses | High | Cytoscape.js or React Flow |
| **Daily Reports Archive** | Calendar view, search, compare two dates, export Markdown/JSON | Medium | Report storage, React |
| **Agent Monitor** | Agent status, current task, queue depth, completed/failed, token usage, API costs, errors | Medium | APScheduler introspection, OpenRouter usage API |
| **Source Registry** | Enable/disable sources, API health, last sync, error rate, configure frequency | Medium | Source adapters, FastAPI |
| **Hypothesis Laboratory** | Hypothesis cards: evidence for/against, alternative explanations, confidence history, verification actions | High | Hypothesis schema, React |

#### Differentiators
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **Observatory aesthetic** | Deep charcoal (#0A0A0F), off-white (#F5F5F0), restrained accents (scientific teal #00B4A6, warning amber #E8A838), subtle grid, high-density layouts | Medium | Tailwind custom theme |
| **Keyboard-first navigation** | Command palette (Cmd+K), vim keys, shortcuts for power users | Medium | Radix, custom hooks |

#### Anti-Features
| Feature | Reason |
|---------|--------|
| **Multi-user / auth / teams (v1)** | Single-user personal deployment; Phase 2+ |
| **Mobile responsive (v1)** | Desktop-first; scientific dashboards need screen real estate |
| **Real-time WebSocket updates** | Polling + refetchInterval sufficient for daily data |

---

### 6. Infrastructure & Operations

#### Table Stakes
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **PostgreSQL + pgvector schema** | Tables: sources, publications, datasets, observations, anomalies, hypotheses, reports, agents, provenance | Medium | SQLAlchemy, Alembic |
| **APScheduler daily job** | 07:00 Asia/Kolkata; runs ingestion → analysis → report generation; persistent job store | Medium | APScheduler, SQLAlchemy jobstore |
| **OpenRouter abstraction** | Provider interface: `complete()`, `embed()`, `stream()`; config-driven model selection; fallback chain | Medium | openai SDK, Instructor |
| **Structured logging** | JSON logs with correlation IDs; request/response, job start/end, error context | Low | structlog |
| **Configuration** | Pydantic Settings from .env; all secrets optional; validation | Low | pydantic-settings |

#### Differentiators
| Feature | Description | Complexity | Dependencies |
|---------|-------------|------------|--------------|
| **Resource budgets** | Daily API call limits, LLM token budgets, storage quotas, processing time limits; enforced at scheduler level | Medium | Custom budget middleware |
| **Graceful degradation** | LLM unavailable → skip synthesis, keep deterministic analysis; source down → skip, alert, continue | Medium | Circuit breakers, fallbacks |

#### Anti-Features
| Feature | Reason |
|---------|--------|
| **Kubernetes / Helm (v1)** | Single machine; Docker Compose sufficient |
| **Distributed tracing (v1)** | Structured logs sufficient; OpenTelemetry Phase 2 |

---

## Complexity & Dependency Map

```
HIGHEST COMPLEXITY (Core Differentiators):
├── Cross-source entity resolution
├── Contradiction detection in literature
├── Cross-dataset correlation engine
├── Bayesian anomaly scoring
├── Multi-wavelength correlation
└── Hypothesis generation from anomalies

HIGH COMPLEXITY (Table Stakes):
├── Multi-source ingestion framework
├── Incremental sync with checkpointing
├── Structured literature extraction (LLM)
├── Citation graph + semantic search
├── TESS/Kepler light curve anomalies
├── Solar wind/geomagnetic anomalies
├── Gaia stellar parameter outliers
├── Validation framework (3 approaches)
├── 9-section report generation
├── Historical comparison + confidence
├── Research Explorer (unified search)
├── Anomaly Observatory (viz)
├── Knowledge Graph View
└── Hypothesis Laboratory

MEDIUM COMPLEXITY:
├── Rate limiting & backoff
├── Raw data preservation
├── Metadata-first discovery
├── Publication discovery
├── Metadata extraction
├── Evidence traceability
├── Reproducibility package
├── Command Center
├── Discovery Intelligence
├── Daily Reports Archive
├── Agent Monitor
├── Source Registry
├── PostgreSQL schema
├── APScheduler daily job
├── OpenRouter abstraction
├── Resource budgets
└── Graceful degradation

LOW COMPLEXITY:
├── Provenance tracking
├── Research gap identification
├── Incremental reproduction tracking
├── Report persistence
├── Confidence classification
├── Structured logging
├── Configuration
├── Observatory aesthetic
└── Keyboard-first navigation
```

---

## Priority Matrix for v1

| Priority | Features |
|----------|----------|
| **P0 (Blocker)** | Ingestion framework (7 sources), PostgreSQL schema, APScheduler daily run, Anomaly detection (3 domains), Validation framework, Report generation (9 sections), Command Center dashboard |
| **P1 (Core Value)** | Citation graph + semantic search, Research Explorer, Anomaly Observatory, Knowledge Graph, Hypothesis Lab, Source Registry, Agent Monitor |
| **P2 (Polish)** | Observatory aesthetic, keyboard navigation, historical comparison, evidence traceability, resource budgets, graceful degradation |
| **P3 (Deferred)** | Multi-user, notifications, PDF export, mobile, real-time WebSocket, additional observatories, fine-tuned models |