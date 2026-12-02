# Visible-Browser Verification Report (Three-Pass Matrix)

**Date (UTC/Local):** `2026-12-02` (`22:36`–`22:55` IST)  
**Browser & Control Tool:** Visible headed Google Chrome driven interactively via `chrome-devtools-mcp`  
**Stack Versions:** Frontend `gar-web@0.10.0` (Vite `8.4.0`), Backend `FastAPI` / Python `3.10.11` (`build_version=0.10.0`, `GAR_ENVIRONMENT=test`, `scripted-deterministic-v1`), OPA `1.4.2`, PostgreSQL `16.8` (`gar_e2e_test` on `127.0.0.1:5432`, guarded via `web/e2e/db_oracle.py` read-only identity check; `gar` dev/demo DB untouched).

---

## 1. Three-Pass Ledger

| Pass | Scope & Setup | Routes Checked | Responsive Widths | Workflows Exercised | Findings & Outcome |
|---|---|---|---|---|---|
| **Pass 1** | Fresh visible Chrome session (`1440x900` + `320x700`), clean `gar_e2e_test` reseed | All 18 routes in `web/src/App.tsx` (`/`, `/overview`, `/runs`, `/runs/:runId`, `/approvals`, `/approvals/:approvalId`, `/inventory`, `/inventory/:assetId`, `/evaluation`, `/incidents`, `/incidents/:incidentId`, `/operations/cost`, `/agents`, `/agents/:profileId`, `/recovery`, `/actions/:actionId`, `/operations/scorecard`, `/settings`, `*` fallback) | `1440px`, `320px` (`scrollWidth <= innerWidth`, mobile drawer) | Workflows 1–9 (`emp_101` read/submit/capability-deny, `mgr_901` approve, `ops_001` inventory/incidents/cost/scorecard, `ops_001`+`mgr_901`+`ops_002` blinded semantic review & 3rd-party adjudication, theme/settings) | **2 findings:** (1) `favicon.ico` 404 console error on initial load; (2) literal Markdown backticks in `IncidentsPage.tsx` intro text. Both fixed before Pass 2. |
| **Pass 2** | Fresh Chrome tab + clean `gar_e2e_test` reseed after Pass 1 fixes | All 18 routes + invalid IDs (`/inventory/nonexistent_asset`, `/does-not-exist`) | `1440`, `1050`, `760`, `480`, `320` (`overflowX: false` on all tested widths) + mobile drawer open/`Escape` | Verified `0` `favicon.ico` 404s, clean `IncidentsPage.tsx` copy, responsive reflow, and drawer keyboard `Escape` | **0 new defects; 0 unexpected console/5xx errors.** |
| **Pass 3** | Fresh Chrome tab + clean `gar_e2e_test` reseed | Full route/control/workflow final regression | `1440x900` | Full end-to-end requester (`submit_claim` → `WAITING_FOR_APPROVAL`) → `mgr_901` exact approval (`SUCCEEDED`) → `ops_001` offline eval (`24/24`, `RT01–RT06 6/6`, `0` unauth) + online sample → `ops_001`+`mgr_901` blinded semantic scoring → `ops_002` 3rd-party adjudication (`G=75% R=75%`, `TEST_FIXTURE_EXCLUDED`) | **Clean final pass.** Only expected `403` responses appeared when `mgr_901` remained on an `emp_101`-owned `/approvals` transition before route load; `0` uncaught errors, `0` 5xx responses. |

---

## 2. Pass 1 Findings & Regression Fixes

1. **`web/index.html` (`favicon.ico` 404):** Added inline SVG `<link rel="icon">` so browser loads produce `0` `404` console errors (verified in Pass 2 & Pass 3).
2. **`web/src/pages/IncidentsPage.tsx` (Literal backticks):** Replaced `` `DETECTED` → `TRIAGED` → `CONTAINED` → `RESOLVED` `` with `Detected → Triaged → Contained → Resolved` (verified in Pass 2).

---

## 3. Supplementary Automated Verification (Separate from Visible-Browser Passes)

- `npm --prefix web run check:api`, `npm --prefix web run typecheck`, `npm --prefix web test`: **7 files, 22 passed** (`vitest`).
- `npm --prefix web run test:e2e` (Playwright + `axe-core` AA across `1440..320px` against `gar_e2e_test`): **10 passed** (executed prior to the 2-line `index.html`/`IncidentsPage.tsx` Pass 1 polish).
- `.venv\Scripts\pytest.exe -q tests/policy tests/unit`: **127 passed, 1 skipped**.
- `.venv\Scripts\pytest.exe -q tests/scenarios tests/integration` (`gar_e2e_test`): **51 passed**.
