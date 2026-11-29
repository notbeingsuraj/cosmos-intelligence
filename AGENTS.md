# AGENTS.md — COSMOS INTELLIGENCE

> **GSD Workflow Enforcement Guidance** — This file ensures all agents follow the Get Shit Done methodology for this project.

---

## Project Context

**Project:** COSMOS INTELLIGENCE
**Code:** COSMOS
**Runtime:** opencode
**Core Value:** Systematically extract reliable, reproducible scientific insight from humanity's publicly available astronomical and space-science data

**Key Files:**
- `.planning/PROJECT.md` — Full project context, requirements, constraints, key decisions
- `.planning/REQUIREMENTS.md` — 48 v1 requirements with REQ-IDs (INGEST-01 through INFRA-09)
- `.planning/ROADMAP.md` — 8 phases with plans, success criteria, dependencies
- `.planning/STATE.md` — Current phase status, blockers, metrics, next actions
- `.planning/config.json` — Workflow config (YOLO mode, parallel, git-tracked)
- `.planning/research/SUMMARY.md` — Synthesized research (stack, features, architecture, pitfalls)

---

## GSD Workflow Rules

### 1. Phase Execution Protocol

**Before starting any phase:**
- Read `.planning/STATE.md` for current focus
- Read `.planning/ROADMAP.md` for phase plans and success criteria
- Read `.planning/REQUIREMENTS.md` for requirement mappings
- Run `/gsd-discuss-phase <N>` to gather context and clarify approach

**During phase execution:**
- Execute plans in order (or parallel if independent)
- Each plan = atomic commit with conventional commit message
- Update `.planning/STATE.md` after each plan completion
- Run tests after each plan; fix regressions immediately

**After phase completion:**
- Verify all success criteria met
- Update requirement statuses in REQUIREMENTS.md
- Run `/gsd-verify-work <N>` for UAT validation
- Run `/gsd-transition <N>` to advance to next phase

### 2. Commit Standards

**Every commit must:**
- Use conventional commits: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`
- Reference requirement IDs: `feat(INGEST-01): add NASA ADS adapter`
- Be atomic (one logical change)
- Pass all tests before commit

**Planning docs (in `.planning/`):**
- Commit immediately after creation/update
- Message format: `docs: <description>` (e.g., `docs: create roadmap (8 phases)`)

### 3. Quality Gates (Non-Negotiable)

**Scientific Rigor:**
- [ ] No AI-generated hypothesis presented as discovery
- [ ] Every claim traceable to source (provenance on every field)
- [ ] Deterministic algorithms for numerical analysis (LLM only for synthesis)
- [ ] 3-pronged validation for anomalies (synthetic + historical + cross-validation)
- [ ] Measurement uncertainty propagated (deviation > 3× combined uncertainty)
- [ ] Confidence classification on every claim (6 levels: Established → Rejected)

**Code Quality:**
- [ ] Type hints on all functions (pyright strict)
- [ ] Ruff linting passes (ruff check .)
- [ ] Tests pass (pytest -xvs)
- [ ] No hardcoded secrets (use .env + Pydantic Settings)

**Architecture:**
- [ ] Adapter pattern for all external sources
- [ ] Typed interfaces between components (Pydantic models)
- [ ] Idempotent operations (safe to re-run)
- [ ] Checkpointing for long-running jobs

### 4. Scientific Anti-Patterns (Reject Immediately)

| Anti-Pattern | Rejection Reason |
|--------------|------------------|
| "We discovered X" in reports | Use "Anomaly X warrants investigation" |
| LLM free-form output for facts | Use Instructor + Pydantic structured output only |
| Statistical anomaly = discovery | Anomaly ≠ discovery; requires validation |
| Ignoring measurement uncertainty | Deviation must exceed 3× combined uncertainty |
| Provenance gaps | Every DB row must have `created_by_job_id` |
| Single validation approach | Mandatory: synthetic + historical + cross-validation |

### 5. Agent-Specific Guidance

**Backend Agents (Python/FastAPI):**
- Follow `.planning/research/STACK.md` for library versions
- Use Polars (not pandas) for data processing
- Use Astropy for all coordinates/units/time
- Use asyncpg for database, httpx for HTTP
- Structured logging with structlog (JSON, correlation IDs)

**Scientific Analysis Agents:**
- Deterministic methods first (scikit-learn, SciPy, statsmodels)
- PyMC only for Bayesian scoring (Phase 4+)
- Validation framework from Day 1 (see PITFALLS.md)
- Artifact templates for known instrumental systematics

**Frontend Agents (React/TypeScript):**
- Observatory aesthetic: charcoal #0A0A0F, off-white #F5F5F0, teal #00B4A6, amber #E8A838
- Radix UI primitives + Tailwind (no Material UI)
- TanStack Query for server state (staleTime: 5min)
- Recharts for standard charts, Plotly for scientific viz
- Cytoscape canvas for knowledge graph (max 500 nodes/view)
- Keyboard-first: Cmd+K palette, vim keys, WCAG AA

**DevOps Agents:**
- Docker Compose for local (PostgreSQL, optional Redis)
- uv for Python packages, pnpm for Node
- GitHub Actions for CI (ruff, pyright, pytest, typecheck)
- Pre-commit hooks: ruff, pyright, pytest

---

## Phase 1 Immediate Next Steps

**Current Phase:** 1 — Foundation & Infrastructure
**Current Plan:** 01-foundation-01 — Database schema & migrations

**Todo:**
1. Create PostgreSQL schema with pgvector (sources, publications, observations, anomalies, hypotheses, reports, agent_jobs, provenance)
2. Alembic migrations with vector indexes (HNSW for embeddings, GIN for JSONB)
3. Docker Compose with PostgreSQL 16 + pgvector 0.7+
4. FastAPI app skeleton with config, logging, health endpoints
5. APScheduler with SQLAlchemyJobStore (daily 01:30 UTC = 07:00 IST)
6. OpenRouter client with Instructor + token budget middleware

**Commands to run:**
```bash
# Start infrastructure
docker compose up -d

# Run migrations
python -m cosmos.db init

# Test scheduler
python -m cosmos.scheduler test

# Start API
uvicorn cosmos.main:app --reload
```

---

## Escalation Path

**If blocked on scientific validity:** Consult `.planning/research/PITFALLS.md` and `.planning/research/ARCHITECTURE.md`
**If blocked on architecture:** Review component boundaries in ARCHITECTURE.md
**If blocked on requirements:** Check REQUIREMENTS.md traceability
**If blocked on workflow:** Run `/gsd-progress` for situational guidance

---

## Reminders

- **YOLO mode active** — Auto-approve, execute without confirmation prompts
- **Parallel execution enabled** — Independent plans run simultaneously
- **Git-tracked planning** — All `.planning/` changes committed
- **Research complete** — Stack, Features, Architecture, Pitfalls, Summary available
- **Next command:** `/gsd-discuss-phase 1` (then `/gsd-plan-phase 1`)

---

*Generated: 2026-11-30 during project initialization*
*Workflow: Get Shit Done (GSD) v2*