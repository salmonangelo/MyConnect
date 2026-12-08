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

## Quick Start (Local Development)

### 1. Start Infrastructure (MySQL 8, Redis 7, S3 Storage)
```bash
cp .env.example .env
docker compose up -d mysql redis s3
```

### 2. Run Migrations, Seed Demo Data, and Start FastAPI + Celery
```bash
cd apps/api
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Optional Celery worker & beat (in separate terminals):
```bash
celery -A app.workers.celery_app:celery_app worker --loglevel=info
celery -A app.workers.celery_app:celery_app beat --loglevel=info
```

### 3. Start Next.js Web & PWA Frontend
```bash
cd apps/web
npm install --legacy-peer-deps
npm run dev
```
Open `http://localhost:3000`.

### Full Docker Compose Run
```bash
docker compose up --build
```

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
