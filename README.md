# COSMOS INTELLIGENCE

Autonomous scientific intelligence platform for space research. Continuously collects publicly accessible space-science information, investigates scientific datasets, analyzes research publications, identifies unusual observations, discovers overlooked relationships, formulates testable hypotheses, and generates comprehensive daily research intelligence reports.

## Vision

Systematically extract reliable, reproducible scientific insight from humanity's publicly available astronomical and space-science data.

## Quick Start

```bash
# Clone and setup
cd cosmos-intelligence

# Copy environment template
cp .env.example .env
# Edit .env with your API keys (DATABASE_URL, OPENROUTER_API_KEY required)

# Start PostgreSQL with pgvector
docker compose up -d

# Run migrations
uv run alembic upgrade head

# Initialize database
uv run python -m cosmos.cli init-db

# Start the API server
uv run python -m cosmos.cli serve

# Or run daily research job manually
uv run python -m cosmos.cli run-daily
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    COSMOS INTELLIGENCE                          │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │  Ingestion  │──│ Processing  │──│  Reporting  │             │
│  │  (7 sources)│  │  Pipeline   │  │  (Daily)    │             │
│  └─────────────┘  └─────────────┘  └─────────────┘             │
│         │               │               │                        │
│         ▼               ▼               ▼                        │
│  ┌─────────────────────────────────────────────┐               │
│  │           PostgreSQL + pgvector             │               │
│  │  Sources | Publications | Observations      │               │
│  │  Anomalies | Hypotheses | Reports           │               │
│  └─────────────────────────────────────────────┘               │
└─────────────────────────────────────────────────────────────────┘
```

## Data Sources (Phase 1: 7 sources)

- **NASA ADS** - Astrophysics publications
- **arXiv** - Preprints (astro-ph, gr-qc, hep-th, physics.space-ph)
- **NASA Exoplanet Archive** - Exoplanet data
- **MAST** - Multi-mission archive (TESS, Kepler, Hubble, JWST)
- **JPL Horizons** - Solar system ephemerides
- **ESA Gaia Archive** - Stellar astrometry
- **NOAA SWPC** - Space weather data

## Scientific Rigor (Non-Negotiable)

1. **No AI hypotheses as discoveries** - Enforced vocabulary (finding/anomaly/hypothesis/speculation)
2. **Full provenance** - Every claim traceable to source
3. **Deterministic algorithms** - LLM only for synthesis
4. **3-pronged validation** - Synthetic + historical + cross-validation
5. **Uncertainty propagation** - Deviation > 3× combined uncertainty
6. **Confidence classification** - 6 levels (Established → Rejected)

## Project Structure

```
cosmos-intelligence/
├── cosmos/                    # Main application package
│   ├── api/                   # FastAPI endpoints
│   ├── db/                    # Database models, sessions, migrations
│   ├── scheduler/             # APScheduler, daily research job
│   ├── llm/                   # OpenRouter client, token budgets
│   ├── core/                  # Budget management, graceful degradation
│   ├── ingestion/             # Data source adapters (Phase 2)
│   ├── literature/            # Publication analysis (Phase 3)
│   ├── anomaly/               # Anomaly detection (Phase 4)
│   ├── hypothesis/            # Hypothesis generation (Phase 5)
│   ├── reporting/             # Daily reports (Phase 6)
│   ├── config.py              # Pydantic Settings
│   ├── logging.py             # Structured logging
│   ├── main.py                # FastAPI app
│   └── cli.py                 # CLI commands
├── alembic/                   # Database migrations
├── docker-compose.yml         # PostgreSQL + pgvector
├── pyproject.toml             # Dependencies (uv)
├── .env.example               # Environment template
└── README.md
```

## CLI Commands

```bash
# Database
uv run python -m cosmos.cli init-db      # Initialize database
uv run python -m cosmos.cli migrate      # Run migrations

# Jobs
uv run python -m cosmos.cli run-daily    # Run daily research job
uv run python -m cosmos.cli run-daily --dry-run  # Preview
uv run python -m cosmos.cli job-status   # Check job status

# Budgets
uv run python -m cosmos.cli token-budget     # LLM token budgets
uv run python -m cosmos.cli resource-budget  # All resource budgets

# Server
uv run python -m cosmos.cli serve        # Start FastAPI server
```

## Development

```bash
# Install dependencies
uv sync

# Run tests
uv run pytest

# Lint
uv run ruff check .
uv run pyright

# Format
uv run ruff format .
```

## Configuration

Key environment variables (see `.env.example`):

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | Yes | PostgreSQL connection string |
| `OPENROUTER_API_KEY` | Yes | OpenRouter API key |
| `NASA_API_KEY` | No | NASA API key |
| `ADS_API_TOKEN` | No | ADS API token |
| `LLM_DAILY_TOKEN_BUDGET` | No | Daily token limit (default: 500k) |

## Roadmap

| Phase | Focus | Timeline |
|-------|-------|----------|
| 1 | Foundation & Infrastructure | Week 1-2 |
| 2 | Data Ingestion (7 sources) | Week 2-3 |
| 3 | Literature Intelligence | Week 3-4 |
| 4 | Anomaly Detection & Validation | Week 4-7 |
| 5 | Verification & Hypothesis | Week 7-8 |
| 6 | Daily Report Generation | Week 8-9 |
| 7 | Dashboard & API | Week 9-12 |
| 8 | Hardening & v1 Release | Week 12-14 |

## Scientific Methodology

The platform follows rigorous scientific principles:

- **Evidence-based**: Every claim linked to source data
- **Reproducible**: Deterministic algorithms, versioned analyses
- **Transparent**: Confidence levels on all findings
- **Self-correcting**: Tracks hypothesis status over time
- **Conservative**: Never presents speculation as discovery

## License

Proprietary - All rights reserved.

---

*COSMOS INTELLIGENCE - Turning humanity's space-science data into actionable intelligence.*