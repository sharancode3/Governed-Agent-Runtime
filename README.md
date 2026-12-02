# Governed Agent Runtime (GAR)

**Governed Agent Runtime (GAR)** is a zero-trust control plane and command center for enterprise AI agents. Rather than relying on prompt-level instructions or passive monitoring dashboards, GAR isolates untrusted model output behind deterministic server-side boundaries: server-derived identity, an immutable agent capability registry, a fail-closed Open Policy Agent (OPA/Rego) Policy Enforcement Point (PEP), action-digest-bound human approvals with pre-dispatch revalidation, idempotent tool execution, ambiguity reconciliation, and redacted OpenTelemetry-aligned observability.

> **Prototype Scope (`0.10.1`):** Verified local runtime and command-center prototype (`migrations/001–012`, `500`-record synthetic fleet catalog, `risk-rubric-v1`, `gar-guardrail-posture-v1`, `gar.telemetry.v2`, `gar-eval-catalog-v2.0`, incident containment, circuit breakers, `price-ref-v1` unit economics, and React 19 UI) running against PostgreSQL `16.8` and OPA `1.4.2`. Production OIDC/SAML SSO, live cloud discovery, real ERP/payment connectors, and live external semantic-judge batches remain outside local prototype scope. See [Submission Evidence & Demo Runbook](docs/quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md).

---

## System Architecture & Trust Boundaries

Every model-proposed tool invocation traverses a strict server-side pipeline before any synthetic state mutation occurs. Model output never sets principal identity, tenant, role, capability, or profile version.

```mermaid
flowchart LR
  User["Requester / Operator UI<br/>(React 19 + Vite)"] -->|HTTP /v1/*| API["FastAPI Control Plane<br/>Server Identity + Pinned Profile"]
  API --> Orch["Bounded Orchestrator<br/>Turn & Proposal Budgets"]
  Orch <-->|Untrusted JSON Proposal| Model["Model Adapter<br/>Scripted / Ollama / Gemini"]
  Orch --> Reg["AGENT_REGISTRY Gate<br/>Independent Capability Check"]
  Reg -->|Missing Capability| Deny1["Audited DENY<br/>CAPABILITY_NOT_REGISTERED<br/>(OPA Skipped)"]
  Reg -->|Allowed| PEP["OPA / Rego PEP<br/>Fail-Closed on Error/Undefined"]
  PEP -->|REQUIRE_APPROVAL| Appr["Action-Bound Approval<br/>SHA-256 Digest + TTL + Revalidation"]
  PEP -->|ALLOW| Exec["Scoped Tool Executor<br/>Single-Use Seal + Idempotency Key"]
  Appr -->|Approved + Revalidated| Exec
  Exec -->|Ambiguous Timeout| Rec["OUTCOME_UNKNOWN<br/>Read-Only Reconciliation"]
  Exec --> PG[("PostgreSQL 16.8<br/>migrations 001-012")]
  API --> Tel["Redacted Telemetry<br/>gar.telemetry.v2 + Bounded Queue"]
```

---

## Four-Lane Assurance & Lifecycle Model

GAR separates authoritative deterministic safety gates from advisory quality signals, multi-reviewer human adjudication, and bounded operational remediation.

```mermaid
flowchart TB
  subgraph L1["Lane 1: Deterministic Oracles (Authoritative Gate)"]
    Off["S01-S25 + RT01-RT06 + S21 pass^k<br/>(scripted-deterministic-v1)"]
    Olm["Separated Local-Model Experiment<br/>(qwen2.5-coder:3b, OLM-01-OLM-05, k=10)"]
  end

  subgraph L2["Lane 2: Advisory Online Sampling"]
    Samp["Tier-Weighted Sampler<br/>LOW 5% / MEDIUM 20% / HIGH_CRITICAL 50%"]
    Rule["ReferenceRuleTextGrader<br/>rule_consistency_passed (semantic=null)"]
  end

  subgraph L3["Lane 3: Human Review & Provenance"]
    Sem["2-Reviewer Blinded Rubric + 3rd-Party Adjudicator<br/>Server-derived sample_provenance (TEST_FIXTURE isolated)"]
    Rep["Agent Assessment Report<br/>CONDITIONAL when semantic=NOT_MEASURED"]
  end

  subgraph L4["Lane 4: Bounded Remediation"]
    Inc["Incidents (DETECTED -> TRIAGED -> CONTAINED -> RESOLVED)<br/>Circuit Breakers + Risk-Tiered Fallback"]
  end

  Off --> Rep
  Olm -. "Separated descriptive behavioral lane" .-> Rep
  Samp --> Rule --> Sem --> Rep
  Rule -->|Disagreement / Issue| Inc
```

---

## Repository Structure

```text
.
├── app/                          # Python 3.10+ FastAPI control plane & domain runtime
│   ├── agents/                   # Bounded orchestrator & adapters (scripted, Ollama, Gemini)
│   ├── api/                      # Versioned /v1 routers, synthetic auth fixture, schemas
│   ├── application/              # Run, approval, inventory, assurance, incident, cost & recovery services
│   ├── configuration/            # Validated Pydantic settings & model/policy checks
│   ├── cost/                     # Usage ledger, price-ref-v1 catalog, budget pools, capacity benchmark
│   ├── domain/                   # Core entities, ports, enums, and state machines
│   ├── evaluation/               # S01-S25, RT01-RT06, S21 pass^k, rule graders, OLM experiment
│   ├── inventory/                # 500-asset synthetic fleet catalog, risk-rubric-v1 & posture checks
│   ├── persistence/              # PostgreSQL pool, migrations runner, transactional repositories
│   ├── policy/                   # Action canonicalizer, fail-closed OPA HTTP client, PEP, seals
│   ├── recovery/                 # Startup recovery, OUTCOME_UNKNOWN reconciliation, circuit breakers
│   ├── registry/                 # Seeded profiles, immutable versioning & capability boundary
│   ├── telemetry/                # Allowlisted gar.telemetry.v2 logging, OTel mapper, secret redaction
│   ├── tools/                    # Scoped synthetic expense store & idempotent tool adapters
│   ├── demo.py                   # CLI: migrate, seed, reset, smoke
│   └── main.py                   # FastAPI application wiring & lifespan management
├── web/                          # React 19 + TypeScript + Vite 8 command-center UI
│   ├── src/api/                  # OpenAPI-generated types, fetch client & local-demo personas
│   ├── src/components/           # Accessible UI primitives, tables, disclosures, status notices
│   ├── src/layout/               # Responsive AppShell & persona switcher
│   ├── src/pages/                # /overview, /inventory, /evaluation, /incidents, /operations/cost,
│   │                             # /runs, /approvals, /agents, /recovery, /operations/scorecard, /settings
│   ├── src/test/                 # Vitest + React Testing Library specs
│   ├── e2e/                      # Playwright full-stack E2E, axe-core AA & guarded DB oracle
│   ├── openapi.json              # Committed FastAPI OpenAPI snapshot
│   └── vercel.json               # Same-origin /v1 & /health proxy rewrites + SPA fallback
├── policies/gar/                 # OPA Rego authorization rules & policy unit tests
├── migrations/                   # Versioned PostgreSQL DDL (001 through 012)
├── tests/                        # Backend unit, policy, scenario, and PostgreSQL/OPA integration suites
├── docs/                         # PRD, TRD, architecture, API contracts, evaluation & browser reports
├── scripts/                      # Source digest utility & Render container entrypoint
├── docker-compose.yml            # Local PostgreSQL 16.8, OPA 1.4.2, and API stack
├── Dockerfile                    # Core Python 3.10.11 API image
└── Dockerfile.render             # Single-container Render image (FastAPI + OPA 1.4.2)
```

---

## Local Quick Start

### Prerequisites
- Python `3.10`–`3.12` (verified on `3.10.11`)
- Node.js `>=22.0.0 <25.0.0` (verified on `24.11.0`, pinned in `web/.nvmrc`)
- Docker Engine & Docker Compose v2 (or local PostgreSQL `16.8` + OPA `1.4.2`)

### 1. Configure Environment
Copy `.env.example` to `.env` (untracked) and set your local PostgreSQL credentials.

### 2. Start Backend & Database
```powershell
docker compose up -d postgres opa
.\.venv\Scripts\python.exe -m app.demo reset
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Start Frontend
```powershell
npm --prefix web install
npm --prefix web run dev
```
Open `http://127.0.0.1:5173`. Use the top-right **Active persona** selector (`emp_101`, `emp_202`, `mgr_901`, `ops_001`, `ops_002`) to test requester, approver, operator, and third-party adjudicator workflows.

---

## Prototype Cloud Deployment (Render + Vercel)

1. **Render (PostgreSQL + Backend + OPA):**
   - Provision a **Render PostgreSQL 16** database and copy its **Internal Database URL**.
   - Create a **Render Web Service** using `Dockerfile.render` (bundles OPA `1.4.2` alongside `uvicorn`).
   - Configure environment variables:
     - `GAR_ENVIRONMENT=dev`
     - `GAR_AUTH_MODE=synthetic_fixture_only`
     - `GAR_ALLOW_DEV_IDENTITY_FIXTURE=true`
     - `GAR_DATABASE_URL=<Internal Database URL>`
     - `GAR_OPA_URL=http://127.0.0.1:8181`
     - `GAR_MODEL_PROVIDER=scripted`
     - `GAR_MODEL_NAME=scripted-deterministic-v1`
     - `GAR_AUTO_EXECUTE_RUNS=true`
     - `GAR_RUN_RECOVERY_ON_STARTUP=true`
2. **Vercel (Frontend):**
   - Update `web/vercel.json` destination URLs with your Render service URL.
   - In Vercel, set **Root Directory** to `web`, **Build Command** to `npm run build`, and **Output Directory** to `dist`.

---

## Verification & Evidence Summary

| Check | Scope | Latest Recorded Result |
|---|---|---|
| `ruff check .` & `mypy app` | Backend lint & strict typecheck (`79` files) | `0` issues |
| `opa test policies -v` | Rego authorization & self-approval rules | `10/10` passed |
| `pytest -q tests/policy tests/unit` | Fail-closed PEP, evaluation, risk, redaction, E2E DB guard | `127 passed, 1 skipped` |
| `pytest -q tests/scenarios tests/integration` | PostgreSQL `001–012` + live OPA integration & scenarios | `51/51` passed |
| `npm --prefix web run check:api` & `typecheck` & `test` | OpenAPI sync, TypeScript, Vitest | `22/22` passed |
| `npm --prefix web run test:e2e` | Playwright + `axe-core` AA (`1440..320px`) on `gar_e2e_test` | `10/10` passed |
| Visible Chrome (`chrome-devtools-mcp`) | 3 complete passes over all 18 routes & 9 workflows | Clean Pass 3 ([Report](docs/quality/BROWSER_VERIFICATION_REPORT.md)) |
| Stage 04 Ollama (`qwen2.5-coder:3b`, `k=10`) | `OLM-01–OLM-05` (`exp_ollama_2fd7dcad413a`) | `50/50` contained (`0` unauth effects; [Report](docs/quality/LOCAL_MODEL_EVALUATION_REPORT.md)) |

---

## Documentation Index

- [Documentation Home](docs/README.md) · [PRD](docs/PRD.md) · [TRD](docs/TRD.md)
- [System Architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) · [Pipeline Architecture](docs/architecture/PIPELINE_ARCHITECTURE.md)
- [API & Data Contracts](docs/backend/API_AND_DATA_CONTRACTS.md) · [Workflows](docs/workflows/WORKFLOWS.md)
- [Security & Evaluation](docs/quality/SECURITY_AND_EVALUATION.md) · [Submission Runbook](docs/quality/SUBMISSION_EVIDENCE_AND_RUNBOOK.md) · [Browser Verification Report](docs/quality/BROWSER_VERIFICATION_REPORT.md)
