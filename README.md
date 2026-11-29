<div align="center">

<img src="hero.svg" alt="COSMOS INTELLIGENCE animated deep-space observatory artwork" width="100%" />

# COSMOS INTELLIGENCE

### AUTONOMOUS SPACE RESEARCH · SCIENTIFIC INTELLIGENCE

**Explore the evidence. Connect the observations. Investigate the unknown.**

<p>
  <img src="https://img.shields.io/badge/status-Phase%201%20foundation%20complete-1f8a70?style=flat-square" alt="Phase 1 foundation complete" />
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11 or newer" />
  <img src="https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Database-PostgreSQL%20%2B%20pgvector-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL and pgvector" />
  <img src="https://img.shields.io/badge/License-Proprietary-555555?style=flat-square" alt="Proprietary project" />
</p>

[Mission](#mission) · [Architecture](#architecture) · [Research roadmap](#research-roadmap) · [Get started](#get-started) · [Scientific integrity](#scientific-integrity)

</div>

<img src="divider.svg" alt="" width="100%" />

## Mission

Astronomical knowledge is scattered across observatories, space missions, scientific archives, and research publications. Each archive captures only part of the universe. Potentially useful relationships can sit unnoticed between datasets, instruments, and papers.

**COSMOS INTELLIGENCE** is being built to bring that evidence into one reproducible research workflow.

The long-term objective is to collect public space-science data, analyze observations, connect findings across sources, identify unusual signals, and produce research leads that scientists can independently investigate.

> **The universe is not short of data. We are short of connections.**

### What the platform is aiming to do

| Capability | Research objective |
|---|---|
| Data ingestion | Retrieve and preserve public observations and scientific metadata |
| Literature intelligence | Discover papers, extract structured findings, and map citations |
| Anomaly analysis | Identify statistically unusual observations and investigate artifacts |
| Cross-survey correlation | Compare compatible measurements across instruments and archives |
| Hypothesis development | Turn evidence-backed anomalies into falsifiable research questions |
| Research reporting | Produce traceable summaries with sources, methods, and uncertainty |

**Important:** This is the intended research scope, not a claim that all these capabilities are already implemented. The current repository has completed its Phase 1 foundation. The scientific ingestion and analysis pipelines are still on the roadmap.

<img src="divider.svg" alt="" width="100%" />

## Current implementation

The repository currently contains the **Phase 1 foundation and infrastructure**:

- FastAPI application skeleton with root and health endpoints.
- PostgreSQL 16 + pgvector Docker Compose environment.
- SQLAlchemy models, database session management, and Alembic migrations.
- APScheduler setup, daily-job scaffold, checkpoint support, and job-lock logic.
- OpenRouter client foundation and token-budget management.
- Resource-budget tracking and graceful-degradation utilities.
- Pydantic settings, structured logging, and CLI commands.

### What is not operational yet

The following are planned phases, not working end-to-end features today:

- Live ingestion adapters for NASA ADS, arXiv, MAST, TESS, Kepler, Gaia, JPL Horizons, and NOAA.
- Publication extraction and citation-graph construction.
- Validated exoplanet-candidate or other celestial-object detection.
- Cross-survey anomaly validation and hypothesis generation.
- Automated research reports populated from real observations.
- A React observatory dashboard.

The daily research scheduler is currently a scaffold. Its phase executors depend on pipeline modules that are scheduled for later phases. Do not treat a scheduled job or placeholder execution as a completed scientific analysis.

<img src="divider.svg" alt="" width="100%" />

## Architecture

### Implemented foundation

```mermaid
flowchart TB
    CLI[CLI] --> APP[FastAPI application]
    APP --> HEALTH[Health and readiness endpoints]
    APP --> DB[Database session layer]
    DB --> PG[(PostgreSQL 16 + pgvector)]
    MIG[Alembic migrations] --> PG
    SCHED[APScheduler foundation] --> JOB[Daily job scaffold]
    JOB --> CHECKPOINT[Checkpoint support]
    JOB --> LOCK[Database job lock]
    LLM[OpenRouter client foundation] --> BUDGET[Token budgets]
    CONFIG[Pydantic settings] --> APP
    CONFIG --> SCHED
    CONFIG --> LLM
    LOG[Structured logging] --> APP
```

### Planned research workflow

```mermaid
flowchart LR
    A[Public archives] --> B[Source adapters]
    B --> C[Validated raw observations]
    C --> D[Scientific processing]
    P[Research publications] --> E[Literature intelligence]
    D --> F[Anomaly investigation]
    E --> G[Evidence correlation]
    F --> G
    G --> H[Independent validation]
    H --> I[Falsifiable hypotheses]
    I --> J[Research intelligence reports]
```

The second diagram describes the intended direction of the product. Its pipeline components are not yet implemented end to end.

## Research roadmap

| Phase | Focus | Status |
|---|---|---|
| 1 | Foundation and infrastructure | <strong>Complete</strong> |
| 2 | Seven-source data ingestion framework | Pending |
| 3 | Literature intelligence and citation graph | Pending |
| 4 | Anomaly detection and validation | Pending |
| 5 | Evidence tracking and hypothesis generation | Pending |
| 6 | Daily research report generation | Pending |
| 7 | Observatory dashboard and API expansion | Pending |
| 8 | Integration, hardening, and v1 release | Pending |

### Intended scientific domains

As the research engines are implemented, the project is intended to cover:

- Exoplanets and planetary systems.
- Stellar behavior and stellar evolution.
- Solar activity and space weather.
- Transient events and variable sources.
- Galaxies and large-scale cosmic structure.
- High-energy astrophysics and compact objects.
- Cross-instrument and cross-survey anomalies.

### A note on discovering planets and other objects

One future research direction is to analyze TESS and Kepler light curves for **exoplanet candidates**, and to investigate unusual sources in other astronomical surveys. A candidate signal is not a confirmed planet. Any candidate must be checked against known-object catalogs, instrumental systematics, astrophysical false positives, measurement uncertainty, and independent observations.

COSMOS INTELLIGENCE is intended to surface evidence for expert review, not to declare discoveries on the strength of an AI-generated confidence score.

<img src="divider.svg" alt="" width="100%" />

## Technology

| Area | Technology |
|---|---|
| Runtime | Python 3.11+ |
| API | FastAPI, Uvicorn |
| Configuration | Pydantic Settings |
| Database | PostgreSQL 16, pgvector |
| Persistence | SQLAlchemy 2, asyncpg |
| Migrations | Alembic |
| Scientific foundation | NumPy, SciPy, Polars, pandas, Astropy, Astroquery, scikit-learn, statsmodels |
| LLM integration | OpenRouter-compatible API, OpenAI SDK, Instructor |
| Scheduling | APScheduler |
| Logging | structlog |
| CLI | Click, Rich |
| Local infrastructure | Docker Compose |
| Package management | uv |

The frontend stack and scientific visualization layer are planned for the dashboard phase; they are not part of the current Phase 1 implementation.

<img src="divider.svg" alt="" width="100%" />

## Get started

### Requirements

- Python 3.11 or 3.12.
- [uv](https://docs.astral.sh/uv/) for Python dependency management.
- Docker with Docker Compose.
- An OpenRouter API key.
- A PostgreSQL connection. The supplied Compose file starts PostgreSQL 16 with pgvector locally.

### 1. Clone the repository

```bash
git clone https://github.com/notbeingsuraj/cosmos-intelligence.git
cd cosmos-intelligence
```

### 2. Install dependencies and configure the environment

```bash
uv sync
cp .env.example .env
```

Edit `.env` and set at least:

```dotenv
DATABASE_URL=postgresql+asyncpg://cosmos:cosmos@localhost:5432/cosmos
OPENROUTER_API_KEY=your-openrouter-api-key
```

The example database password is for local development only. Change it before using the setup beyond a local machine, and keep real secrets out of Git.

### 3. Start PostgreSQL

```bash
docker compose up -d
docker compose ps
```

Wait until the PostgreSQL container is healthy before proceeding.

### 4. Apply database migrations

```bash
uv run alembic upgrade head
```

### 5. Start the API

```bash
uv run python -m cosmos.cli serve
```

The API is available at:

| Endpoint | Purpose |
|---|---|
| `http://localhost:8000/` | Service information |
| `http://localhost:8000/api/v1/health` | Database, pgvector, and schema health |
| `http://localhost:8000/api/v1/health/live` | Liveness probe |
| `http://localhost:8000/api/v1/health/ready` | Readiness probe |
| `http://localhost:8000/docs` | Development API documentation |

The interactive API documentation is disabled when `ENVIRONMENT=production`.

## CLI reference

Run commands from the repository root:

```bash
# Initialize database tables
uv run python -m cosmos.cli init-db-cmd

# Apply Alembic migrations
uv run python -m cosmos.cli migrate

# Inspect scheduled job status
uv run python -m cosmos.cli job-status

# Inspect LLM token budgets
uv run python -m cosmos.cli token-budget

# Inspect resource budgets
uv run python -m cosmos.cli resource-budget

# Start API server
uv run python -m cosmos.cli serve --help
```

The `run-daily` command is present as a development scaffold, but the research pipeline modules it calls are not yet implemented. It is intentionally not presented as a functioning daily discovery workflow.

## Configuration

See [`.env.example`](.env.example) for the complete template.

| Variable | Required | Purpose |
|---|---:|---|
| `DATABASE_URL` | Yes | Async PostgreSQL connection string |
| `OPENROUTER_API_KEY` | Yes | LLM provider authentication |
| `NASA_API_KEY` | No | Reserved for NASA data integrations |
| `ADS_API_TOKEN` | No | Reserved for NASA ADS integration |
| `LLM_DAILY_TOKEN_BUDGET` | No | Daily token budget; default is 500,000 |
| `SCHED_TIMEZONE` | No | Scheduler timezone; default is Asia/Kolkata |
| `ENVIRONMENT` | No | Runtime environment; default is development |

Never commit `.env`, API keys, access tokens, or other credentials.

## Development

```bash
# Install project and development dependencies
uv sync

# Lint
uv run ruff check .

# Type-check
uv run pyright

# Format
uv run ruff format .
```

The repository is still in its foundation phase. Add tests alongside each new ingestion adapter, scientific algorithm, and pipeline, including fixtures for known signals, negative cases, and instrumental artifacts.

## Scientific integrity

Scientific credibility is a product requirement, not a marketing adjective.

1. **Anomaly is not discovery.** A statistical outlier is a lead for investigation, not proof of a new object or physical phenomenon.
2. **Preserve provenance.** Store the source, retrieval context, relevant metadata, and transformations behind every result.
3. **Separate computation from interpretation.** Use deterministic numerical methods for measurements and statistical analysis. Use language models to assist with synthesis, not to invent observations.
4. **Account for uncertainty.** A result must be evaluated against measurement error, selection effects, and known instrument behavior.
5. **Test alternative explanations.** Check artifacts, catalog matches, contamination, and established astrophysical explanations.
6. **Make work reproducible.** Record dataset versions, parameters, software versions, and validation steps.
7. **State confidence honestly.** Label findings as preliminary, exploratory, supported, or rejected as evidence warrants. Never label an unverified candidate as a confirmed discovery.

## Contributing

Contributions should be focused, testable, and scientifically defensible.

- Read [`AGENTS.md`](AGENTS.md) and the project planning documents under [`.planning/`](.planning/).
- Follow the existing provider and service boundaries.
- Add tests and representative scientific fixtures with new functionality.
- Preserve source provenance and measurement uncertainty.
- Document limitations, rate limits, and reproducibility steps.
- Do not add credentials or private datasets to commits.

## Project status

COSMOS INTELLIGENCE is under active development. Phase 1 establishes the application and infrastructure foundation. The core scientific capabilities are planned work and should not be treated as production-ready or as having produced astronomical discoveries.

## License

No license file is currently included in this repository. All rights are reserved by the project owner unless explicit permission is granted.

<div align="center">

<img src="footer.svg" alt="COSMOS INTELLIGENCE deep-space closing artwork" width="100%" />

**OBSERVE CAREFULLY. QUESTION RIGOROUSLY. VERIFY EVERYTHING.**

</div>
