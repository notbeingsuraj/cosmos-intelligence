# Project State: COSMOS INTELLIGENCE

## Project Reference

See: .planning/PROJECT.md (updated 2026-11-30 after initialization)

**Core value:** Systematically extract reliable, reproducible scientific insight from humanity's publicly available astronomical and space-science data
**Current focus:** Phase 1: Foundation & Infrastructure

---

## Phase Status

| Phase | Name | Status | Started | Completed | Notes |
|-------|------|--------|---------|-----------|-------|
| 1 | Foundation & Infrastructure | **Complete** | 2026-11-30 | 2026-11-30 | DB schema, FastAPI, Scheduler, Docker, LLM, Budgets, CLI |
| 2 | Data Ingestion | **Complete** | 2026-11-30 | 2026-11-30 | 7-source adapter framework, parsers, normalization, dedup, validation, enrichment, CLI |
| 3 | Literature Intelligence | **Implemented** | 2026-12-01 | 2026-12-01 | 4 plans implemented, models/migrations/code complete |
| 4 | Anomaly Detection | **Executing** | 2026-12-01 | — | Wave 1 executing (LightCurve + SolarWind) |
| 5 | Verification & Hypothesis | Pending | — | — | Evidence tracking + hypothesis gen |
| 6 | Daily Report Generation | Pending | — | — | 9-section automated report |
| 7 | Dashboard & API | Pending | — | — | 9-page React observatory dashboard |
| 8 | Hardening & v1 Release | Pending | — | — | Integration, performance, docs |

---

## Requirement Status

| Requirement | Phase | Status | Notes |
|-------------|-------|--------|-------|
| INGEST-01 to INGEST-07 | 2 | **Complete** | 7-source ingestion framework |
| LIT-01 to LIT-06 | 3 | **Complete** | Literature analysis + citation graph |
| ANOM-01 to ANOM-07 | 4 | **In Progress** | Wave 1 executing (LightCurve + SolarWind) |
| VER-01 to VER-05 | 5 | Pending | Evidence tracking + hypothesis generation |
| REPORT-01 to REPORT-05 | 6 | Pending | 9-section daily report |
| DASH-01 to DASH-11 | 7 | Pending | 9-page dashboard |
| INFRA-01 | 1 | **Complete** | Database schema & migrations |
| INFRA-02 | 1 | **Complete** | FastAPI app skeleton |
| INFRA-03 | 1 | **Complete** | Scheduler & core services |
| INFRA-04 | 1 | **Complete** | APScheduler daily job |
| INFRA-06 | 1 | **Complete** | Structured logging |
| INFRA-07 | 1 | **Complete** | Pydantic Settings config |
| INFRA-08 | 1 | **Complete** | Resource budgets |
| INFRA-09 | 1 | **Complete** | Graceful degradation |
| INFRA-05 | 7 | Pending | Frontend infra |

**Total v1 Requirements:** 48
**Completed:** 21 (Phase 1 + Phase 2 + Phase 3)
**In Progress:** 7 (Phase 4 context/planning)
**Pending:** 20

---

## Active Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| v1 Scope = Ingestion + Anomaly Detection + Daily Report | Proves core value with minimum viable surface area | — Pending |
| PostgreSQL + pgvector (not SQLite/DuckDB) | Production parity, full SQL + vector search, scientific data types | — Pending |
| OpenRouter as primary LLM provider | Single API, model routing, fallback chain, access to all frontier models | — Pending |
| APScheduler in-process (not cron/Celery) | Simple, reliable for single-machine, no extra infrastructure | — Pending |
| Full React dashboard (not Streamlit/CLI) | Scientific UI quality matters; observatory control room aesthetic is core | — Pending |
| Anti-hallucination framework = mandatory v1 | Scientific credibility depends on evidence traceability | — Pending |
| YOLO mode, parallel execution, git-tracked planning | Fast iteration, autonomous progress, planning history in version control | ✓ Good |
| All three anomaly validation approaches | Comprehensive validation from day one; builds trust in detection pipeline | — Pending |

---

## Blockers & Risks

| Blocker | Severity | Mitigation | Owner |
|---------|----------|------------|-------|
| NASA API keys needed | Medium | Apply for ADS token, Exoplanet Archive key; use public endpoints where possible | Phase 2 |
| OpenRouter API key needed | High | Add to .env; budget monitoring from Day 1 | Phase 1 |
| Gaia Archive access | Medium | Use TAP/ADQL via astroquery; test query limits early | Phase 2 |
| PyMC Bayesian modeling complexity | Medium | Spike in Phase 4; fallback to scipy.stats if needed | Phase 4 |
| Single-machine resource limits | Medium | Disk quota (50GB), token budget (500k/day), memory monitoring | Phase 1 |

---

## Session History

| Date | Phase | Action | Artifacts |
|------|-------|--------|-----------|
| 2026-11-30 | 1 | Project initialization | PROJECT.md, REQUIREMENTS.md, ROADMAP.md, STATE.md, AGENTS.md, research/* |
| 2026-11-30 | 1 | Phase 1 context gathering | 01-CONTEXT.md, 01-DISCUSSION-LOG.md |
| 2026-11-30 | 1 | Phase 1 planning | 01-foundation-01-PLAN.md, 01-foundation-02-PLAN.md, 01-foundation-03-PLAN.md |
| 2026-11-30 | 1 | Phase 1 execution | Database schema, FastAPI, Scheduler, LLM, Budgets, CLI, Docker |
| 2026-11-30 | 2 | Phase 2 context gathering | 02-CONTEXT.md, 02-DISCUSSION-LOG.md |
| 2026-11-30 | 2 | Phase 2 planning | 02-ingestion-01-PLAN.md, 02-ingestion-02-PLAN.md, 02-ingestion-03-PLAN.md, 02-ingestion-04-PLAN.md |
| 2026-11-30 | 2 | Phase 2 execution | Adapter framework, 7 adapters, parsers, normalization, dedup, validation, enrichment, CLI |
| 2026-11-30 | 3 | Phase 3 context gathering | 03-CONTEXT.md, 03-DISCUSSION-LOG.md |
| 2026-12-01 | 3 | Phase 3 research | 03-RESEARCH.md |
| 2026-12-01 | 3 | Phase 3 planning | 03-literature-01-PLAN.md, 03-literature-02-PLAN.md, 03-literature-03-PLAN.md, 03-literature-04-PLAN.md |
| 2026-12-01 | 4 | Phase 4 context gathering | 04-CONTEXT.md, 04-DISCUSSION-LOG.md |
| 2026-12-01 | 4 | Phase 4 planning | 04-anomaly-01-PLAN.md, 04-anomaly-02-PLAN.md, 04-anomaly-03-PLAN.md, 04-anomaly-04-PLAN.md, 04-anomaly-05-PLAN.md, 04-anomaly-06-PLAN.md |

## Next Actions

1. **Immediate**: Set up PostgreSQL with pgvector extension to run migrations and test Phase 3
2. **This Week**: Run `alembic upgrade head` to create tables, test Phase 3 pipeline, then begin Phase 4 execution
3. **Next Week**: Execute Phase 4 Wave 1 (LightCurveAnalyzer, SolarWindAnalyzer, GaiaOutlierAnalyzer)

---

## Metrics

| Metric | Current | Target | Phase |
|--------|---------|--------|-------|
| Sources integrated | 7 | 7 | 2 |
| Papers indexed | 0 | 10,000+ | 3 |
| Anomalies detected (validated) | 0 | 100+ | 4 |
| Hypotheses generated | 0 | 50+ | 5 |
| Daily reports generated | 0 | 7 consecutive | 6 |
| Dashboard pages | 0 | 9 | 7 |
| Daily cycle time | N/A | < 30 min | 8 |
| OpenRouter daily cost | $0 | < $10 | 8 |

---

## Context for Agents

**Key files to read:**
- `.planning/PROJECT.md` — Full project context, requirements, constraints
- `.planning/REQUIREMENTS.md` — 48 v1 requirements with REQ-IDs
- `.planning/ROADMAP.md` — 8 phases with plans, success criteria, dependencies
- `.planning/research/SUMMARY.md` — Synthesized research findings
- `.planning/config.json` — Workflow config (YOLO, parallel, git-tracked)

**Tech stack:**
- Backend: Python 3.11+, FastAPI, SQLAlchemy 2.0, PostgreSQL 16+ pgvector, APScheduler
- Scientific: Polars, NumPy, SciPy, Astropy, astroquery, scikit-learn, statsmodels
- LLM: OpenRouter (OpenAI-compatible), Instructor, text-embedding-3-large
- Frontend: React 18, Vite, TypeScript, Tailwind, Radix, TanStack Query, Recharts/Plotly
- DevOps: Docker Compose, uv, pnpm, ruff/pyright, GitHub Actions

**Scientific principles (NON-NEGOTIABLE):**
1. Never present AI hypothesis as discovery — enforce vocabulary (finding/anomaly/hypothesis/speculation)
2. Every claim traceable to source — provenance on every field
3. Deterministic algorithms for numerical analysis — LLM only for synthesis
4. 3-pronged validation for anomalies — synthetic + historical + cross-validation
5. Measurement uncertainty propagated everywhere — deviation > 3× combined uncertainty
6. Confidence classification on every claim — 6 levels (Established → Rejected)

---

*Last updated: 2026-12-01 after Phase 4 Wave 1 start*