# Governed Agent Runtime (GAR)

**Governed Agent Runtime (GAR)** is a full-stack local prototype of a policy-enforced control plane for AI agents. Rather than relying on prompt instructions for safety, GAR isolates untrusted model action proposals behind deterministic server-side boundaries: server-derived identity, an immutable agent capability registry, a fail-closed Open Policy Agent (OPA/Rego) Policy Enforcement Point (PEP), action-digest-bound human approvals with pre-dispatch revalidation, idempotent tool execution, restart/ambiguity reconciliation, and redacted telemetry.

> **Prototype Status (`0.10.0`):** Backend Phases 1–10 (`P0` core runtime + selected `P1` operations extensions: profile lifecycle management, operational scorecard, and recovery inspection/manual resolution) and Frontend Phases 0–8 (`web/` React 19 + TypeScript + Vite client and verification suites) are implemented against synthetic PostgreSQL and OPA workloads. Elapsed-time/token/cost limits (`P1 #3`), dependency circuit breakers (`P1 #5`), `P2` analytics (`PR-F18`), and deferred UI pages (`/overview`, `/policies`, `/evaluation`) remain unimplemented target specifications.

---

## Architecture Overview

Every model-proposed tool invocation passes through a strict server-side sequence before any synthetic state mutation can occur:

```text
Requester / Client
  |
  v
FastAPI Control Plane (/v1/*)  -- server-owned principal & pinned immutable profile version
  |
  v
Bounded Orchestrator (app/agents/) -- enforces positive P0 turn & action-proposal limits
  |
  v
Registered Capability Gate (app/registry/)
  |-- missing capability --> immediate audited DENY (CAPABILITY_NOT_REGISTERED); skips OPA & tool
  v
Canonicalizer & OPA Policy Enforcement Point (app/policy/)
  |-- error / timeout / undefined / unknown obligation --> FAIL-CLOSED DENY
  |-- REQUIRE_APPROVAL --> bound to canonical action digest -> approver decision -> revalidation
  v
Scoped Executor & Synthetic Tool Adapters (app/tools/)
  |-- stable downstream idempotency key; ambiguous writes mark OUTCOME_UNKNOWN for reconciliation
  v
PostgreSQL State & Redacted Telemetry (app/persistence/, app/telemetry/)
```

---

## Repository Structure

```text
.
├── app/                          # Python backend control plane & orchestration runtime
│   ├── agents/                   # Bounded orchestrator & model adapters (scripted, Gemini)
│   ├── api/                      # FastAPI routers, auth fixture resolver, schemas, error mapping
│   ├── application/              # Run, approval, profile lifecycle, recovery & scorecard services
│   ├── configuration/            # Validated Pydantic settings & provider/model checks
│   ├── domain/                   # Core entities, ports, enums, and state machine transitions
│   ├── evaluation/               # Offline scenario runner & baseline comparisons (S01-S25)
│   ├── persistence/              # PostgreSQL pool, migrations runner, repository queries
│   ├── policy/                   # Action canonicalizer, OPA HTTP client, PEP, execution seal
│   ├── recovery/                 # Interrupted run resumption & OUTCOME_UNKNOWN reconciliation
│   ├── registry/                 # Seeded profiles, immutable versioning & capability boundary
│   ├── telemetry/                # Allowlisted structured JSON logging & secret/PII redaction
│   ├── tools/                    # Scoped synthetic expense store & idempotent tool adapters
│   ├── demo.py                   # CLI entry point: migrate, seed, reset, smoke
│   └── main.py                   # FastAPI app wiring & lifespan management
├── web/                          # React 19 + TypeScript 5.9 + Vite 8 operator/requester UI
│   ├── src/
│   │   ├── api/                  # Generated OpenAPI types, fetch client & local-demo headers
│   │   ├── components/           # Accessible UI primitives, status badges, disclosures, tables
│   │   ├── layout/               # Responsive AppShell & demo persona context switcher
│   │   ├── pages/                # /runs, /approvals, /agents, /recovery, /operations/scorecard
│   │   ├── styles/               # Design tokens & responsive/reduced-motion CSS foundation
│   │   ├── test/                 # Vitest + React Testing Library unit/component specs
│   │   └── utils/                # Client formatting and state presentation helpers
│   ├── e2e/                      # Playwright full-stack E2E specs, axe-core checks & DB oracle
│   ├── scripts/                  # OpenAPI schema-to-TypeScript drift verification
│   ├── openapi.json              # Committed FastAPI OpenAPI snapshot
│   └── package.json              # Web scripts & pinned dependencies
├── policies/gar/                 # OPA Rego authorization rules & policy unit tests
├── migrations/                   # Versioned PostgreSQL DDL & audit constraints (001-003)
├── tests/                        # Backend test suites (unit, policy, scenarios, integration)
├── docs/                         # PRD, TRD, architecture, API contracts, UI/UX specs & papers
├── docker-compose.yml            # Pinned PostgreSQL 16.8, OPA 1.4.2, and containerized API stack
├── Dockerfile                    # Pinned Python 3.10.11 container image
├── pyproject.toml                # Ruff, Mypy, and Pytest configuration
├── requirements.lock             # Pinned backend runtime dependencies
├── requirements-dev.lock         # Pinned backend runtime + test/lint dependencies
├── .env.example                  # Local configuration template (no real secrets)
└── AGENTS.md                     # Coding invariants and change discipline rules
```

---

## Prerequisites

- **Python:** `3.10`–`3.12` (verified on Python `3.10.11`)
- **Node.js:** `>=22.0.0 <25.0.0` (verified on Node `24.11.0`, pinned in `web/.nvmrc`)
- **Docker Engine & Docker Compose v2:** for pinned `postgres:16.8-alpine`, `openpolicyagent/opa:1.4.2-static`, and containerized `api`
- **OPA CLI (`v1.4.2`):** optional on host for running `opa test policies -v` or host-mode uvicorn directly

---

## Configuration

Copy `.env.example` to a local untracked `.env` before starting services. Never commit `.env`, database passwords, or API keys.

| Variable | Purpose | Local Default / Notes |
|---|---|---|
| `GAR_POSTGRES_USER` | Compose PostgreSQL user | `gar` |
| `GAR_POSTGRES_PASSWORD` | Compose PostgreSQL password | Replace placeholder locally |
| `GAR_POSTGRES_DB` | Compose PostgreSQL database | `gar` |
| `GAR_DATABASE_URL` | PostgreSQL DSN for host CLI / `uvicorn` | `postgresql+psycopg://...` |
| `GAR_TEST_DATABASE_URL` | Disposable PostgreSQL DSN for `pytest` / Playwright E2E | Truncates synthetic tables on reset |
| `GAR_OPA_URL` | OPA policy service base URL | `http://127.0.0.1:8181` |
| `GAR_MODEL_PROVIDER` | Active model adapter | `scripted` (offline) or `gemini` |
| `GAR_MODEL_NAME` | Provider-paired model reference | `scripted-deterministic-v1`, `gemini-2.5-flash`, or `gemini-2.5-pro` |
| `GAR_MODEL_API_KEY` | Provider credential (empty for `scripted`) | Required only when `GAR_MODEL_PROVIDER=gemini` |
| `GAR_AUTH_MODE` | Local identity mode | `synthetic_fixture_only` (`X-GAR-Dev-Principal` dev fixture) |

> **Profile seeding and switching:** `python -m app.demo seed` seeds initial P0 profiles (`expense_assistant@v1`, `expense_reader@v1`) bound to `resolve_effective_model_ref(settings)`. Switching between `scripted` and `gemini` requires creating and activating a new immutable profile version via `/v1/admin/agents/{profile_id}/versions` and `/activate`, or resetting a disposable database cleanly via `python -m app.demo reset`. Candidate activation executes binding checks (`CAND-00`, `CAND-01`), deterministic OPA probes (`CAND-02`, `CAND-03-*`), and the frozen `S01`–`S24` regression matrix without billable LLM calls.

---

## Quick Start

### Option A: Reproducible Container Stack (`postgres` + `opa` + `api`)

`docker-compose.yml` isolates `postgres` and `opa` on the private `gar_private` bridge network and exposes only `127.0.0.1:8000:8000` for `api`.

```powershell
# 1. Start PostgreSQL, OPA, and the API service
docker compose up -d --build

# 2. Apply migrations and seed synthetic profiles, fixture principals, and claims
docker compose exec api python -m app.demo seed

# 3. Verify liveness and dependency readiness
curl.exe -s http://127.0.0.1:8000/health/live
curl.exe -s http://127.0.0.1:8000/health/ready

# 4. Run end-to-end governed smoke workflow against the live API
docker compose exec api python -m app.demo smoke --api-url http://127.0.0.1:8000 --reset

# 5. Run the deterministic S01-S25 evaluation suite against live OPA
docker compose exec api python -m app.evaluation

# 6. Stop containers (add --volumes to discard persisted local DB volume)
docker compose down
```

To serve the frontend locally against the running Compose backend (`http://127.0.0.1:8000`):

```powershell
npm --prefix web ci
npm --prefix web run dev
```

### Option B: Local Host Development (Python + OPA + Vite)

```powershell
# 1. Create virtual environment and install locked development dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements-dev.lock

# 2. Install locked frontend dependencies
npm --prefix web ci

# 3. Start OPA policy server (requires local OPA v1.4.2 binary)
.\.venv\Scripts\opa.exe run --server --addr 127.0.0.1:8181 policies

# 4. Migrate, seed, run offline smoke verification, and start API (with PostgreSQL running)
.\.venv\Scripts\python.exe -m app.demo migrate
.\.venv\Scripts\python.exe -m app.demo seed
.\.venv\Scripts\python.exe -m app.demo smoke --reset
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 10

# 5. Start the Vite dev server (http://127.0.0.1:5173; proxies /v1 and /health to :8000)
npm --prefix web run dev
```

For runtime-only backend deployments without dev/test dependencies, install `requirements.lock` instead of `requirements-dev.lock`.

---

## Implemented Routes & API Surface

### Frontend Routes (`web/`)

- **Requester & Approver:** `/runs`, `/runs/:runId`, `/approvals`, `/approvals/:approvalId`
- **Operator (`P1`):** `/agents`, `/agents/:profileId`, `/recovery`, `/actions/:actionId`, `/operations/scorecard`
- **Deferred (unimplemented):** `/overview`, `/policies`, `/evaluation`

### Backend Endpoints (`app/api/`)

- **Health:** `GET /health/live`, `GET /health/ready`
- **Agents:** `GET /v1/agents`, `GET /v1/agents/{profile_id}`
- **Runs:** `POST /v1/runs`, `GET /v1/runs`, `GET /v1/runs/{run_id}`, `GET /v1/runs/{run_id}/events`, `POST /v1/runs/{run_id}/cancel`
- **Approvals:** `GET /v1/approvals`, `GET /v1/approvals/{approval_id}`, `POST /v1/approvals/{approval_id}/decision`
- **Recovery & Actions:** `GET /v1/admin/actions`, `GET /v1/actions/{action_id}`, `POST /v1/actions/{action_id}/reconcile`, `POST /v1/actions/{action_id}/manual-resolution`
- **Operator Lifecycle & Scorecard (`P1`):** `POST /v1/admin/agents/{profile_id}/versions`, `POST /v1/admin/agents/{profile_id}/versions/{version}/activate`, `POST /v1/admin/agents/{profile_id}/versions/{version}/revoke`, `GET /v1/admin/scorecard`

---

## Verification & Quality Suites

### Backend

```powershell
.\.venv\Scripts\opa.exe test policies -v
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\mypy.exe app tests web/e2e/db_oracle.py
.\.venv\Scripts\python.exe -m app.evaluation
$env:GAR_TEST_DATABASE_URL = "postgresql+psycopg://<user>:<local-pw>@127.0.0.1:5432/gar"
.\.venv\Scripts\pytest.exe -v
```

### Frontend, OpenAPI Contract, E2E & Accessibility (`web/`)

```powershell
npm --prefix web run check:api      # Verifies web/src/api/openapi.d.ts matches web/openapi.json
npm --prefix web run typecheck
npm --prefix web run lint
npm --prefix web run test           # Vitest + React Testing Library unit/component suites
npm --prefix web run build          # TypeScript check + Vite production bundle
npm --prefix web run test:e2e       # Full-stack Playwright E2E + accessibility (starts API, OPA, Vite)
npm --prefix web run test:a11y      # Responsive (1440px-320px), keyboard, reduced motion & axe-core AA
```

---

## Security & Scope Boundaries

- **Server-enforced trust boundary:** Model outputs never select profiles, assign principals/roles, or bypass `AGENT_REGISTRY` and OPA policy evaluation.
- **Redacted telemetry:** `StructuredTelemetryLogger` and `app/telemetry/redaction.py` scrub DSNs, bearer tokens, API keys, raw prompts, raw tool payloads, and chain-of-thought keys from logs and event views. Unavailable metrics (`input_tokens`, `output_tokens`, `latency_ms`) are omitted rather than fabricated.
- **Explicit limitations:**
  - `auth_mode=synthetic_fixture_only` models requester, approver, and operator identities solely for local demonstration (`X-GAR-Dev-Principal` / fixture tokens) and is unsafe for production deployment.
  - Tool adapters operate only on synthetic `synthetic_claims` records in PostgreSQL rather than real HR, ERP, or payment systems.
  - Passing tests and `S01`–`S25` scenarios verify behavior across the evaluated finite synthetic matrix and pinned configurations; they do not establish universal safety guarantees across arbitrary prompts or models.

---

## Documentation Index

Full product, technical, policy, workflow, evaluation, and UI/UX specifications are maintained under [docs/README.md](docs/README.md).
