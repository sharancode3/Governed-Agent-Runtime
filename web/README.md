# GAR Frontend Workspace (`web/`)

React + TypeScript + Vite thin client for the **Governed Agent Runtime (GAR)** backend control plane.

## Requirements

- **Node.js:** `>=22.0.0 <25.0.0` (verified on `v24.11.0`; pinned in `.nvmrc`)
- **Package manager:** `npm` (with committed `package-lock.json` via `npm ci`)

## Setup & Commands

```powershell
cd web
npm ci
npm run typecheck
npm run lint
npm run build
```

## API Origin & Local Demo Identity

- Local development uses Vite's proxy (`/v1/*` and `/health/*` -> `http://127.0.0.1:8000`). Set `VITE_API_BASE_URL` only if serving against a differently prefixed backend origin.
- Do not put database credentials, model API keys, or provider secrets in `VITE_*` variables.
- The **Demo identity** switcher is available only when local synthetic-fixture mode is enabled (`DEV` or `VITE_GAR_DEMO_IDENTITY=true` and not `"false"`). It sends the selected server-mapped development header (`X-GAR-Dev-Principal`), never identity or role claims inside request bodies.
