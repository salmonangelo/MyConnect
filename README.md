# MY CONNECT — Enterprise Telecalling ERP & CRM Platform

Centralized, multi-branch cloud telecalling ERP and CRM built with **Next.js 15 App Router (PWA)**, **FastAPI**, **SQLAlchemy 2.x**, **Alembic**, **MySQL 8**, **Redis**, **Celery**, **SeaweedFS/S3-compatible Private Storage**, and **Exotel Programmable Voice v1 / Deterministic Simulator**.

## Core Architectural Guarantees
- **Single Central Telephony & Two-Number Invariant**: Only `Super Admin` configures Exotel credentials and the organization's **exact two virtual numbers** (1 incoming, 1 outgoing). Enforced via MySQL 8 generated active-slot unique constraints (`uq_telnum_org_active_slot`) and parent-row locking (`SELECT ... FOR UPDATE`). Branches can never own telephony accounts or numbers.
- **Multi-Tenant & Branch Isolation**: Centralized `ActorContext` + server-enforced query scoping (`Super Admin` -> Org, `Branch Admin` -> Branch, `Team Leader` -> Team, `Employee` -> Assigned records).
- **Recording Confidentiality**: Employees and Team Leaders are strictly denied recording playback (`403 Forbidden`). Authorized admins receive 60-second short-lived signed stream URLs with immutable `audit_logs` entries.
- **Security**: Argon2id password hashing, JWT access tokens + rotating refresh token family reuse detection, AES-256-GCM encrypted Exotel credentials with tenant AAD, spreadsheet formula-injection sanitization, idempotent webhook deduplication (`call_events`), and ticket-authenticated scoped WebSockets.

## Repository Structure
```text
my-connect/
├── apps/
│   ├── web/          # Next.js 15 App Router + TypeScript + Tailwind + shadcn/ui + PWA
│   └── api/          # FastAPI + SQLAlchemy 2.x + Alembic + Celery + WebSockets
├── docs/             # PRD, Architecture, Data Model, API Contracts, Security, Exotel, Demo Script
├── infra/            # MySQL config, S3 config
├── docker-compose.yml
├── .env.example
└── DESIGN.md
```

## Quick Start (Zero-Docker Local Development)

No Docker is required for local development. By default, `.env` uses local SQLite (`myconnect_local.db`), in-memory WebSocket ticket/event fallback, and `./local_recordings`, and auto-seeds all demo accounts and 108 leads on startup.

```powershell
# One-command start on Windows (Backend :8010 + Frontend :3010)
.\start-local.ps1
```
Open `http://127.0.0.1:3010/login` and click any demo account card (password: `DemoPass@123!`).

### Manual Two-Terminal Start (No Docker)
```powershell
# Terminal 1 — FastAPI Backend
cd apps/api
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8010 --reload

# Terminal 2 — Next.js Frontend
cd apps/web
npx next dev -p 3010 -H 127.0.0.1
```

## Cloud Deployment (Vercel + Render / Railway with Docker)

- **Frontend (Vercel)**:
  - Set Root Directory to `apps/web` (`apps/web/vercel.json` is preconfigured).
  - Set env vars:
    - `NEXT_PUBLIC_API_URL=https://<your-backend-domain>/api/v1`
    - `NEXT_PUBLIC_WS_URL=wss://<your-backend-domain>/api/v1/ws/events`
- **Backend (Render or Railway using Docker)**:
  - **Render**: Use root `render.yaml` (Docker runtime pointing to `apps/api/Dockerfile`, health check `/api/v1/health`).
  - **Railway**: Point service root to `apps/api` (`apps/api/railway.toml` + `apps/api/Dockerfile`, auto-binds `$PORT`).
  - Set production env vars: `APP_ENV=production`, `DATABASE_URL` (`mysql+asyncmy://...`), `SYNC_DATABASE_URL` (`mysql+pymysql://...`), `REDIS_URL`, `JWT_SECRET_KEY` (32+ chars), `TELEPHONY_ENCRYPTION_KEY`, `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`, `FRONTEND_URL`, `PUBLIC_BASE_URL`.

## Synthetic Demo Accounts
All seeded accounts belong to organization slug `apex-enterprise` and use password `DemoPass@123!`:

| Role | Email | Branch / Scope | Recording Access |
| :--- | :--- | :--- | :--- |
| Super Admin | `superadmin@myconnect.demo` | Organization-wide | Authorized |
| Branch Admin (BLR) | `blr.admin@myconnect.demo` | Bengaluru HQ | Authorized |
| Branch Admin (BOM) | `bom.admin@myconnect.demo` | Mumbai West | Denied (explicit toggle demo) |
| Team Leader (BLR) | `blr.tl@myconnect.demo` | BLR Alpha Pod (`EXT-201`) | Denied |
| Employee 1 (BLR) | `emp1.blr@myconnect.demo` | BLR Alpha Pod (`EXT-101`) | Never Allowed |
| Employee 1 (BOM) | `emp1.bom@myconnect.demo` | BOM Enterprise Pod (`EXT-103`) | Never Allowed |

## Verification Commands
```bash
# Backend Pytest + Coverage
cd apps/api && .venv/Scripts/pytest --cov=app --cov-report=term-missing -v

# Frontend Typecheck, Vitest & Build
cd apps/web && npm run typecheck && npm test && npm run build

# End-to-End Playwright (with API & Web running)
cd apps/web && npx playwright test
```
