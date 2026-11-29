# Research Synthesis: COSMOS INTELLIGENCE

## Project Context
Autonomous scientific intelligence platform for space research. Ingests NASA/ESA/arXiv data, processes scientific datasets, runs anomaly detection, builds citation graphs, generates daily reports, serves React dashboard. Deployment: personal machine (PostgreSQL + pgvector, FastAPI, APScheduler, OpenRouter LLM).

---

## Key Findings

### Stack (from STACK.md)

**Backend Core**: Python 3.11+, FastAPI 0.115+, Pydantic 2.10+, SQLAlchemy 2.0+, asyncpg
**Database**: PostgreSQL 16+ + pgvector 0.7+ (HNSW indexes, hybrid vector+metadata queries)
**Scientific Computing**: Polars 1.15+ (primary), NumPy 2.0+, SciPy 1.14+, Astropy 7.0+, astroquery 0.4.7+, scikit-learn 1.5+, statsmodels 0.14+, PyMC 5.15+ (Bayesian)
**Data Ingestion**: httpx 0.27+, APScheduler 3.10+, PyMuPDF, h5py, PyArrow
**LLM**: OpenRouter (single API, 100+ models) + Instructor (structured output) + text-embedding-3-large
**Frontend**: React 18.3+, Vite 5.4+, TypeScript 5.6+, Tailwind 3.4+, Radix UI, Recharts/Plotly, TanStack Query, Zustand
**DevOps**: Docker Compose, uv (Python), pnpm (Node), ruff/pyright, GitHub Actions

**What NOT to use**: Celery/Redis (v1), SQLite, DuckDB, pandas (primary), LangChain, Next.js, Material UI, Airflow, GraphQL, WebSockets (v1)

### Table Stakes (from FEATURES.md)

**Ingestion (P0)**:
- 7-source adapter framework (NASA ADS, arXiv, Exoplanet Archive, MAST, JPL Horizons, Gaia, NOAA)
- Incremental sync with checkpointing, rate limiting, raw preservation, deduplication
- Metadata-first discovery, unified scientific data model, provenance per field

**Literature (P0)**:
- Daily publication discovery (ADS + arXiv)
- Structured LLM extraction (question, methodology, findings, numbers, limitations)
- Citation graph (PostgreSQL + pgvector) + semantic search

**Anomaly Detection (P0)**:
- TESS/Kepler light curves (IsolationForest, LOF, DBSCAN)
- Solar wind/geomagnetic (change-point, seasonal decomposition)
- Gaia stellar outliers (5D IsolationForest, EllipticEnvelope)
- Cross-dataset correlation engine (temporal/spatial alignment)
- **3-pronged validation**: synthetic injection + historical reproduction + cross-validation

**Reporting (P0)**:
- 9-section daily report (Executive, Discoveries, Anomalies, Overlooked, Cross-Disciplinary, Papers, Hypotheses, What Changed, Priorities)
- Markdown + JSON persistence, historical comparison, confidence classification (6 levels)

**Dashboard (P0)**:
- 9 pages: Command Center, Research Explorer, Discovery Intelligence, Anomaly Observatory, Knowledge Graph, Daily Reports, Agent Monitor, Source Registry, Hypothesis Lab
- Observatory aesthetic (charcoal/off-white/scientific teal)

**Infrastructure (P0)**:
- PostgreSQL schema, APScheduler daily 07:00 IST, OpenRouter abstraction, structured logging, config management

### Differentiators (Competitive Advantage)

1. **Scientific rigor first**: Deterministic anomaly detection, LLM only for synthesis, evidence traceability mandatory
2. **Anti-hallucination framework**: Structured output, confidence classification, provenance on every claim
3. **Cross-source entity resolution**: Unified objects across Gaia/Exoplanet/SIMBAD
4. **Contradiction detection**: Papers disagreeing on same phenomenon
5. **Bayesian anomaly scoring**: Posterior probability with uncertainty propagation
6. **Hypothesis generation with falsifiable predictions**: Not just "interesting patterns"
7. **Observatory-grade UI**: High-density, keyboard-first, scientific visualization

### Watch Out For (from PITFALLS.md)

| Critical Risk | Mitigation |
|---------------|------------|
| **NASA/arXiv rate limits** | Token bucket per source, caching, priority queue, graceful degradation |
| **Gaia/TESS data volume** | Metadata-first, streaming Polars, disk quotas (50GB default) |
| **False positive flood** | Multi-stage filtering, effect size thresholds, artifact templates, 3σ/5σ gates |
| **Measurement uncertainty ignored** | Astropy Quantity + uncertainties package, require deviation > 3×combined_uncertainty |
| **LLM hallucination** | Instructor + Pydantic ONLY, source_span on every field, post-extraction verification |
| **Cost explosion** | Hard daily token budgets (500k default), per-task allocation, model routing |
| **pgvector performance** | HNSW (m=16, ef_construction=64), GIN on JSONB, monthly partitioning |
| **Daily job overlap** | Advisory lock, 4h max runtime, checkpoint every 5min, UTC scheduling (01:30 = 07:00 IST) |
| **Knowledge graph browser crash** | Server-side clustering, max 500 nodes/view, canvas renderer |
| **AI hypotheses presented as discoveries** | Enforced vocabulary, confidence badges on every claim, template lint |

### Architecture Highlights (from ARCHITECTURE.md)

**Component Boundaries**:
- Ingestion Layer: Adapters → Parsers → Validators → Pipelines (one per source)
- Processing Pipeline: Literature / Anomaly / Correlation / Verification / Hypothesis (modular, typed)
- Report Generation: Orchestrator → 9 SectionGenerators → Jinja2 → Markdown/JSON
- Scheduler: APScheduler + SQLAlchemyJobStore (persistent, no Redis)
- API: FastAPI REST + OpenAPI, single-user API key
- Frontend: 9 pages, TanStack Query, Radix + Tailwind, Recharts/Plotly

**Data Flow**: Daily 07:00 IST → Parallel ingestion (7 sources) → Literature analysis → Anomaly detection (3 domains + correlation) → Hypothesis generation → Report generation → Persist

**Build Order** (8 phases, ~12 weeks):
1. Foundation: DB schema, FastAPI skeleton, scheduler, Docker
2. Ingestion: 7 adapters, parsers, validators, checkpointing
3. Literature: Discovery, extraction, citation graph, semantic search
4. Anomaly Detection: 3 analyzers + correlation + validation (longest)
5. Hypothesis & Verification: Evidence tracker, generator, falsifiability
6. Reporting: 9 sections, templates, historical comparison
7. Dashboard: API + 9 pages + visualizations
8. Polish: Aesthetic, shortcuts, budgets, integration tests

---

## Recommendations for Roadmap

### Phase Structure (Standard Granularity: 5-8 phases)

| Phase | Goal | Key Deliverable | Success Criteria |
|-------|------|-----------------|------------------|
| **1: Foundation** | Working infrastructure | `python -m cosmos.db init` + `python -m cosmos.scheduler test` | PostgreSQL + pgvector running; Alembic migrations; APScheduler fires test job |
| **2: Ingestion** | 7 sources ingesting daily | `python -m cosmos.ingest --all --dry-run` → real run | All 7 adapters fetch metadata; incremental sync works; raw files preserved; rate limits respected |
| **3: Literature** | Papers discovered + analyzed | `python -m cosmos.literature --since yesterday` | New ADS/arXiv papers found; structured extraction F1 > 0.7; citation graph populated; semantic search works |
| **4: Anomaly Detection** | Validated anomalies on real data | `python -m cosmos.anomaly --validate` | 3 validation approaches pass; false positive rate < 50% after filtering; TESS/Kepler/Gaia/NOAA analyzers produce output |
| **5: Hypothesis & Verification** | Hypotheses with evidence | `python -m cosmos.hypothesis --from-anomalies` | Evidence tracker works; confidence classification applied; falsifiable predictions generated |
| **6: Reporting** | Daily report generated | `python -m cosmos.report --date today` | 9 sections render; Markdown+JSON saved; historical comparison works; confidence badges present |
| **7: Dashboard** | Full UI operational | `npm run dev` → 9 pages at localhost:5173 | All 9 pages load real data; charts render; search works; knowledge graph < 2s |
| **8: Hardening** | Production-ready v1 | Full daily cycle runs unattended | 07:00 job completes < 30 min; dashboard < 2s; costs < $10/day; documentation complete |

### Cross-Phase Dependencies

```
Phase 1 ──────────────────────┐
Phase 2 ────────────────┐     │
Phase 3 ───────────┐    │     │
Phase 4 ───────┐     │     │     ▼
Phase 5 ───┐   │     │     │  Phase 6 (Report needs all above)
Phase 7 ┐  │   │     │     │     │
Phase 8 │  │   │     │     │     │
        ▼  ▼   ▼     ▼     ▼     ▼
      [All feed into Report Generator → Dashboard]
```

### Resource Allocation

- **Backend-heavy**: Phases 1-6 (Python, scientific computing, data engineering)
- **Frontend-heavy**: Phase 7 (React, visualization, UX)
- **Integration**: Phase 8 (end-to-end, performance, docs)

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack choices | 98% | Well-established ecosystem; only PyMC complexity uncertain |
| Table stakes features | 95% | Clear from requirements; validation framework is key differentiator |
| Architecture | 90% | Monolithic v1 is right call; component boundaries clean |
| Phase breakdown | 85% | Phase 4 (anomaly) is highest risk; may need sub-phases |
| Timeline (12 weeks) | 75% | Ambitious; Phase 4 could be 3 weeks alone; buffer needed |
| Scientific validity | 90% | 3-pronged validation + deterministic methods + provenance = strong |

---

## Next Steps

1. **Approve this synthesis** → Proceed to REQUIREMENTS.md with v1 scope from Table Stakes
2. **Define REQ-IDs** for each Table Stakes feature (INGEST-01, LIT-01, ANOM-01, etc.)
3. **Spawn roadmapper** to create ROADMAP.md with phases, requirement mappings, success criteria
4. **Begin Phase 1** with `/gsd-plan-phase 1`