# Stack Research: COSMOS INTELLIGENCE

## Project Context
Autonomous scientific intelligence platform for space research. Ingests NASA/ESA/arXiv data, processes scientific datasets (FITS, HDF5, CSV, JSON), runs anomaly detection, builds citation graphs with vector search, generates daily reports, serves React dashboard. Deployment: personal machine (PostgreSQL + pgvector, FastAPI, APScheduler, OpenRouter LLM).

---

## Backend Stack

### Core Framework
| Component | Choice | Version | Rationale | Confidence |
|-----------|--------|---------|-----------|------------|
| **Language** | Python | 3.11+ | Best scientific ecosystem (Astropy, SciPy, scikit-learn, pandas/polars); 3.11 has significant performance gains | 100% |
| **API Framework** | FastAPI | 0.115+ | Async native, automatic OpenAPI, Pydantic integration, excellent for scientific APIs with streaming responses | 100% |
| **Validation** | Pydantic | 2.10+ | Rust-backed, 10-50x faster than v1, strict mode for scientific data integrity | 100% |
| **Settings** | Pydantic Settings | 2.6+ | Environment-based config, type-safe, secrets management | 100% |

### Database & Storage
| Component | Choice | Version | Rationale | Confidence |
|-----------|--------|---------|-----------|------------|
| **Primary DB** | PostgreSQL | 16+ | ACID, JSONB, arrays, ranges, extensions (pgvector, TimescaleDB), production parity | 100% |
| **Vector Search** | pgvector | 0.7+ | Native PostgreSQL extension, HNSW/IVF indexes, filters + vector combined queries | 95% |
| **ORM** | SQLAlchemy | 2.0+ | 2.0 is async-native, modern typing, better performance; asyncpg driver | 100% |
| **Migrations** | Alembic | 1.14+ | Standard with SQLAlchemy, version control for schema | 100% |
| **Connection Pool** | asyncpg | 0.29+ | Fastest PostgreSQL driver for Python async | 100% |
| **Cache/Queue** | Redis | 7.4+ | Only if Celery needed later; for v1: in-memory dict + APScheduler (no Redis dependency) | 90% |

### Scientific Computing
| Component | Choice | Version | Rationale | Confidence |
|-----------|--------|---------|-----------|------------|
| **Core Numerics** | NumPy | 2.0+ | Foundation; 2.0 has improved API, better dtype support | 100% |
| **DataFrames** | Polars | 1.15+ | 10-50x faster than pandas for large datasets, streaming, lazy evaluation, FITS/Parquet native | 95% |
| **Fallback DF** | pandas | 2.2+ | Only for Astropy/pandas interop; not primary | 80% |
| **Scientific Lib** | SciPy | 1.14+ | Statistics, optimization, signal processing, spatial | 100% |
| **Astronomy Core** | Astropy | 7.0+ | FITS, VOTable, coordinates, units, time, cosmology — THE standard | 100% |
| **Query/Access** | astroquery | 0.4.7+ | Unified interface to NASA ADS, MAST, Exoplanet Archive, JPL Horizons, Gaia, ESO, SIMBAD, VizieR | 100% |
| **Time Series** | statsmodels | 0.14+ | Seasonal decomposition, ARIMA, change-point detection | 90% |
| **ML/Anomaly** | scikit-learn | 1.5+ | IsolationForest, LOF, DBSCAN, GaussianMixture, robust scalers | 100% |
| **Bayesian** | PyMC | 5.15+ | Probabilistic programming for uncertainty quantification; or `pymc-experimental` for variational inference | 85% |
| **Plotting** | Matplotlib | 3.9+ | Publication-quality; headless backend for server | 100% |
| **Interactive Viz** | Plotly | 5.24+ | Dashboard charts, export to JSON for React | 95% |

### Data Ingestion & Processing
| Component | Choice | Version | Rationale | Confidence |
|-----------|--------|---------|-----------|------------|
| **HTTP Client** | httpx | 0.27+ | Async, HTTP/2, retry/backoff built-in, follows redirects | 100% |
| **HTML Parsing** | BeautifulSoup4 | 4.12+ | Permitted web extraction fallback | 95% |
| **PDF Processing** | PyMuPDF (fitz) | 1.24+ | Fastest PDF text extraction, table extraction, metadata | 95% |
| **FITS/HDF5** | Astropy + h5py | 3.11+ | Native FITS via Astropy; HDF5 via h5py for large arrays | 100% |
| **Parquet** | Polars + PyArrow | 17.0+ | Columnar, compression, predicate pushdown | 100% |
| **Streaming** | itertools + generators | stdlib | Memory-efficient pagination, checkpointing | 100% |
| **Scheduling** | APScheduler | 3.10+ | In-process, persistent job stores (SQLAlchemy), cron triggers, timezone-aware | 100% |

### LLM & AI Integration
| Component | Choice | Version | Rationale | Confidence |
|-----------|--------|---------|-----------|------------|
| **Primary Provider** | OpenRouter | API | Single endpoint for 100+ models (GPT-4o, Claude 3.5, Gemini 1.5, Llama 3.1), automatic fallback, usage tracking | 100% |
| **SDK** | openai | 1.55+ | OpenRouter is OpenAI-compatible; use `base_url` override | 100% |
| **Structured Output** | Instructor | 1.7+ | Pydantic-validated LLM responses, retries, streaming | 95% |
| **Embeddings** | OpenRouter (text-embedding-3-large) | API | 3072 dim, best quality/cost; pgvector HNSW index | 95% |
| **Local Fallback** | Ollama | Optional | Future: Llama 3.1 70B / Nemotron 3 Ultra for reasoning | 70% |

### Observability & Quality
| Component | Choice | Version | Rationale | Confidence |
|-----------|--------|---------|-----------|------------|
| **Logging** | structlog | 24.4+ | Structured JSON logs, context binding, processors | 100% |
| **Metrics** | Prometheus Client | 0.20+ | /metrics endpoint, custom counters/histograms | 95% |
| **Tracing** | OpenTelemetry | 1.27+ | Distributed tracing ready; optional for v1 | 80% |
| **Testing** | pytest | 8.3+ | Fixtures, parametrize, async support | 100% |
| **Type Checking** | pyright / mypy | 1.1+ / 1.11+ | Strict mode, scientific code needs types | 100% |
| **Linting** | ruff | 0.7+ | 100x faster than flake8, includes isort, formatter | 100% |
| **Formatting** | ruff format | 0.7+ | Black-compatible, fast | 100% |

---

## Frontend Stack

| Component | Choice | Version | Rationale | Confidence |
|-----------|--------|---------|-----------|------------|
| **Framework** | React | 18.3+ | Concurrent features, Server Components ready, mature ecosystem | 100% |
| **Build Tool** | Vite | 5.4+ | Instant HMR, optimized builds, TypeScript native | 100% |
| **Language** | TypeScript | 5.6+ | Strict types for scientific data contracts | 100% |
| **Styling** | Tailwind CSS | 3.4+ | Utility-first, dark mode, scientific aesthetic (charcoal/off-white), no runtime | 100% |
| **UI Primitives** | Radix UI | 1.1+ | Unstyled, accessible, composable (Dialog, Tabs, Select, Tooltip) | 95% |
| **Charts** | Recharts | 2.14+ | React-native, declarative, scientific chart types (scatter, area, composable) | 95% |
| **Alternative** | Plotly.js | 2.35+ | If Recharts lacks specific scientific viz (3D, sky maps) | 80% |
| **State** | TanStack Query | 5.59+ | Server state, caching, background refetch, optimistic updates | 100% |
| **Client State** | Zustand | 4.5+ | Minimal, hooks-based, no boilerplate | 95% |
| **Forms** | React Hook Form | 7.53+ | Performant, validation, TypeScript | 95% |
| **Validation** | Zod | 3.23+ | Schema validation shared with backend (Pydantic ↔ Zod) | 95% |
| **Icons** | Lucide React | 0.46+ | Clean, scientific-appropriate, tree-shakeable | 100% |
| **Date/Time** | date-fns | 4.1+ | Modular, timezone support, lightweight | 100% |

---

## DevOps & Tooling

| Component | Choice | Version | Rationale | Confidence |
|-----------|--------|---------|-----------|------------|
| **Container** | Docker | 27+ | PostgreSQL, optional Redis, reproducible env | 100% |
| **Compose** | Docker Compose | 2.29+ | Multi-service dev stack | 100% |
| **Package Mgmt** | uv | 0.4+ | 100x faster pip, lockfile, virtualenv management | 100% |
| **Node Mgmt** | pnpm | 9.14+ | Fast, disk-efficient, monorepo-ready | 95% |
| **Git Hooks** | pre-commit | 3.8+ | Ruff, pyright, pytest on commit | 100% |
| **CI** | GitHub Actions | Latest | Native, free for public, matrix testing | 100% |

---

## What NOT to Use (and Why)

| Rejected | Reason |
|----------|--------|
| **Celery + Redis (v1)** | Unnecessary infrastructure; APScheduler in-process handles daily cron + ad-hoc jobs; add in Phase 2 if horizontal scaling needed |
| **SQLite** | No pgvector, no JSONB indexing, no concurrent writes, no array/range types — scientific data needs PostgreSQL |
| **DuckDB** | Excellent for analytics but no pgvector, no ACID for transactional ingestion, no async driver |
| **pandas as primary** | Polars is 10-50x faster, streaming, lazy, better memory; pandas only for Astropy interop |
| **LangChain / LlamaIndex** | Overhead, abstraction leaks; direct OpenRouter + Instructor + Pydantic is simpler and more controllable |
| **Next.js** | Overkill for dashboard; Vite + React is faster, simpler, no SSR needed for scientific dashboard |
| **Material UI / Chakra** | Heavy, opinionated styling; Radix + Tailwind gives full control for observatory aesthetic |
| **Apache Airflow** | Massive overkill for daily cron; APScheduler is 50 lines vs 5000 |
| **Weights & Biases / MLflow** | Experiment tracking for model training; not needed for deterministic anomaly detection + LLM synthesis |
| **GraphQL** | REST + OpenAPI is simpler; TanStack Query handles caching; no complex nested queries needed |
| **WebSockets (v1)** | Polling + TanStack Query refetchInterval sufficient for daily updates; add for real-time agent monitor later |

---

## Version Pinning Strategy

```toml
# pyproject.toml - exact versions for reproducibility
[project]
requires-python = ">=3.11,<3.13"
dependencies = [
    "fastapi==0.115.*",
    "pydantic==2.10.*",
    "pydantic-settings==2.6.*",
    "sqlalchemy==2.0.*",
    "alembic==1.14.*",
    "asyncpg==0.29.*",
    "pgvector==0.7.*",
    "numpy==2.0.*",
    "polars==1.15.*",
    "pandas==2.2.*",
    "scipy==1.14.*",
    "astropy==7.0.*",
    "astroquery==0.4.7.*",
    "statsmodels==0.14.*",
    "scikit-learn==1.5.*",
    "pymc==5.15.*",
    "matplotlib==3.9.*",
    "plotly==5.24.*",
    "httpx==0.27.*",
    "beautifulsoup4==4.12.*",
    "pymupdf==1.24.*",
    "h5py==3.11.*",
    "pyarrow==17.0.*",
    "apscheduler==3.10.*",
    "openai==1.55.*",
    "instructor==1.7.*",
    "structlog==24.4.*",
    "prometheus-client==0.20.*",
    "opentelemetry-api==1.27.*",
    "pytest==8.3.*",
    "pytest-asyncio==0.23.*",
    "pytest-cov==5.0.*",
    "ruff==0.7.*",
    "pyright==1.1.*",
]
```

---

## Confidence Summary

| Area | Confidence |
|------|------------|
| Backend Core | 100% |
| Database | 100% |
| Scientific Computing | 98% |
| Data Ingestion | 99% |
| LLM Integration | 95% |
| Frontend | 98% |
| DevOps | 95% |

**Overall**: 98% — Stack is well-established in scientific Python and modern web dev. Only uncertainties: PyMC Bayesian modeling complexity (may simplify to scipy.stats), and whether Recharts covers all scientific viz needs (Plotly.js fallback ready).