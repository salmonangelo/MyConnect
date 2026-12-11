# SLAM Connect — Multi-Branch Telecalling ERP, Geo-Routed CRM & AI Lead Agent

> **Centralized governance, <60-second geo-routed lead assignment, mandatory post-call accountability, and guardrailed AI lead engagement for multi-studio fitness & franchise networks.**

SLAM Connect replaces fragmented branch spreadsheets and ungoverned local SIMs with a single, multi-tenant **Next.js 15 PWA + FastAPI + TiDB + Redis** platform. Every public trial enquiry is automatically matched to the nearest studio by pincode/coordinates, assigned to an available consultant under strict workload caps, bridged through a central two-number telephony architecture, and tracked from first dial to disposition, follow-up SLA, and CSAT.

---

## 1. The Problem & Quantified Pain Points

Multi-branch service businesses (fitness studios, clinics, coaching centers) lose revenue between **enquiry capture** and **first human conversation**:

| Pain Point | Industry Reality (With Numbers) | Impact on Business |
| :--- | :--- | :--- |
| **Slow Manual Lead Routing** | **35%–50%** of web/social leads go cold when routed manually via spreadsheets (**4–12 hours** average response time vs. **<5 minutes** optimal speed-to-lead). | Prospects book with competing studios before the first call happens. |
| **Fragmented Branch Telephony** | When **3–20+ branches** buy separate SIMs/numbers, **100%** of call logs and recordings live on personal phones with **0% auditability**. | Zero visibility into missed calls, script quality, or customer complaints when staff churn. |
| **Caller Overload & Blind Queues** | Without load caps, top callers receive **40–60+ open leads** while on-leave staff still receive assignments, causing **25%–40%** missed follow-ups. | Burnout for top performers and silent pipeline leakage. |
| **Unverified Outcomes & Vanity Metrics** | Without mandatory post-call dispositions, managers see raw dial counts instead of **Time-to-First-Call**, **Connected Rate**, **Conversion Rate**, and **CSAT**. | Head Office cannot compare branch performance objectively. |
| **Compliance & Data Exposure** | Unencrypted provider keys, shared recordings, and unguarded AI bots risk **DNC violations** and **PII leaks**. | Legal exposure and loss of customer trust. |

---

## 2. Proposed Solution

SLAM Connect enforces four architectural guarantees end-to-end:

1. **Zero-Friction Public Enquiry → Geo-Routed Auto-Assignment**:
   - Prospects submit a 30-second trial form (`/enquiry`) with age (`18+`), fitness goal, Chennai area/pincode, and explicit callback consent.
   - The routing engine ([geo.py](apps/api/app/core/geo.py), [routing_service.py](apps/api/app/services/routing_service.py)) computes Haversine distance to active studios, picks the nearest studio (deterministic tie-break), and assigns the least-loaded, non-on-leave consultant whose active workload (`open_leads + pending_followups`) is below `max_load_cap` (default `25`).
   - Overflow leads enter `queued_at_cap` / `queued_unmatched` and **automatically drain** when a manager raises a studio/caller cap.
2. **Centralized Telephony & Two-Number Invariant**:
   - Only `super_admin` configures central Exotel / Simulator credentials and **at most two active virtual numbers** per organization (`1 incoming`, `1 outgoing`), enforced at the database layer via MySQL 8 / TiDB `STORED` generated columns (`active_slot`, `active_phone_e164`) and `SELECT ... FOR UPDATE` row locking.
   - Branches can never own separate telephony accounts or bypass central caller IDs.
3. **Mandatory Post-Call Disposition, CSAT & Follow-Up SLA Loop**:
   - Completed calls lock the workspace until the consultant submits a structured outcome (`Interested`, `Trial booked`, `Call back`, `Price concern`, `Joined`, `Wrong number`), summary, **1–5 CSAT score**, and optional follow-up reminder.
   - An in-process **60-second reminder scheduler** + **Redis Pub/Sub WebSocket** fanout alerts consultants and managers in real time.
4. **Guardrailed AI Lead Conversation Agent** (`MockAIProvider` + `SarvamAIProvider`):
   - Multi-turn text qualification with strict **Do-Not-Call (DNC)** opt-out detection, business-hours enforcement, a **3-level kill switch** (Environment, Redis, Database), and instant **human takeover** (`POST /api/v1/ai/sessions/{id}/takeover`).

---

## 3. System Architecture & Design

### High-Level Architecture

```mermaid
flowchart TB
    subgraph Client["Client Layer (Vercel / PWA)"]
        WEB["Next.js 15 App Router PWA<br/>Tailwind + shadcn/ui + TanStack Query<br/>Dynamic CSP & Service Worker v2"]
    end

    subgraph API["Backend Layer (Render Docker - FastAPI)"]
        FASTAPI["FastAPI + Uvicorn<br/>REST API (/api/v1/*) + Scoped WebSockets"]
        SCHED["In-Process 60s Scheduler<br/>Follow-Up Reminders & SLA Scans"]
        GEO["Geo-Routing & Load Cap Engine<br/>Haversine + Least-Loaded Assignment"]
        AI["AI Conversation Service<br/>Guardrails + DNC + Kill Switch"]
    end

    subgraph Data["Data & Messaging Layer"]
        TIDB[("TiDB Cloud Starter (MySQL 8)<br/>27 Tables • TLS • Generated Unique Slots")]
        REDIS[("Render Key Value (Redis)<br/>Rate Limits • WS Tickets • Pub/Sub")]
        STORE[("Cloudflare R2 / Local Fallback<br/>Private Call Recordings")]
    end

    subgraph External["External Providers"]
        TEL["Exotel Voice v1 / Deterministic Simulator"]
        SARVAM["Sarvam AI (sarvam-105b / saarika:v2 / bulbul:v2)"]
    end

    WEB -- "HTTPS (JWT + CORS)" --> FASTAPI
    WEB -- "WSS (Single-Use Ticket)" --> FASTAPI
    FASTAPI --> GEO
    FASTAPI --> AI
    FASTAPI --> SCHED
    FASTAPI -- "asyncmy + TLS" --> TIDB
    FASTAPI --> REDIS
    FASTAPI --> STORE
    FASTAPI -- "HMAC/Token Webhooks" --> TEL
    AI -- "HTTPS (Tenant Key)" --> SARVAM
```

### End-to-End Lead-to-Analytics Sequence

```mermaid
sequenceDiagram
    participant P as Prospect (/enquiry)
    participant API as FastAPI + Geo-Router
    participant DB as TiDB / SQLite
    participant WS as Redis Pub/Sub WS
    participant C as Caller (/workspace)
    participant M as Manager & Owner

    P->>API: POST /api/v1/public/enquiries (pincode, consent)
    API->>DB: Nearest studio + least-loaded caller (< cap)
    API-->>WS: Publish lead.assigned
    WS-->>C: Live queue update
    C->>API: POST /api/v1/calls/initiate
    API-->>C: Bridge call (Simulator / Exotel)
    C->>API: POST /api/v1/calls/{id}/disposition (outcome, CSAT, follow-up)
    API->>DB: Save disposition + follow_up + audit_log
    Note over API,M: 60s scheduler detects due follow-ups & updates live KPIs
    M->>API: GET /analytics/summary & /dashboard
```

### Database & Multi-Tenant RBAC Model (27 Tables)

- **Tenancy & Hierarchy**: `organizations`, `branches` (with `latitude`, `longitude`, `service_radius_km`, `default_caller_load_cap`), `teams`, `team_members`.
- **Identity & RBAC**: `roles`, `permissions`, `role_permissions`, `users`, `user_sessions` (refresh token family tracking), `employee_profiles` (`extension`, `is_on_leave`, `max_load_cap`).
- **Central Telephony**: `telephony_configs`, `telephony_numbers` (two-number unique active-slot constraint), `calls`, `call_legs`, `call_recordings`, `call_dispositions` (`satisfaction_score`, `summary`), `call_events` (idempotent `dedup_key`).
- **CRM, Operations & AI**: `customers` (`do_not_call`, `dnc_reason`), `leads` (`assignment_status`, `consent_given`, `first_called_at`), `lead_activities`, `follow_ups`, `imports`, `import_errors`, `notifications`, `audit_logs`, `ai_agent_configs`, `ai_call_sessions`, `ai_messages`.
- **Server-Enforced Scope (`ActorContext`)**:
  - `super_admin` (Head Office): Full organization scope.
  - `branch_admin` (Studio Manager): Scoped strictly to their `branch_id`.
  - `team_leader` (Head Trainer): Scoped to their `team_ids`.
  - `employee` (Fitness Consultant): Scoped strictly to records assigned to them; never receives recording playback access (`403 Forbidden`).

---

## 4. Application Screenshots

### Authentication & Zero-Friction Public Enquiry
| Staff Sign In (`/login`) | Public Trial Enquiry (`/enquiry`) |
| :---: | :---: |
| ![Staff Sign In](docs/screenshots/01-login.png) | ![Public Enquiry](docs/screenshots/02-public-enquiry.png) |

### Studio Routing, Load Caps & Caller Calling Desk
| Studio Routing & Queue (`/routing`) | Consultant Calling Workspace (`/workspace`) |
| :---: | :---: |
| ![Routing and Queue](docs/screenshots/08-routing-and-queue.png) | ![Caller Workspace](docs/screenshots/05-employee-workspace-disposition.png) |

### Follow-Up SLAs, Cross-Branch Analytics & Executive Command Center
| Follow-Ups Queue (`/follow-ups`) | Studio & Caller Analytics (`/analytics`) |
| :---: | :---: |
| ![Follow-ups](docs/screenshots/09-followups.png) | ![Analytics](docs/screenshots/06-analytics.png) |

| Head Office Dashboard (`/dashboard`) | Central Telephony & Audit Logs (`/telephony`, `/audit-logs`) |
| :---: | :---: |
| ![Head Office Dashboard](docs/screenshots/02-super-admin-dashboard.png) | ![Central Telephony](docs/screenshots/03-central-telephony.png) |

---

## 5. Feasibility, Viability, Scalability & Sustainability

### Feasibility
- **Proven Stack**: Built on FastAPI, SQLAlchemy 2.0 async, Alembic, Next.js 15 App Router, TiDB Serverless (MySQL 8-compatible), and Redis—zero experimental runtimes.
- **Zero-Docker Local Mode**: Runs locally out-of-the-box with SQLite (`Base.metadata.create_all` / Alembic), in-memory WebSocket fallback, local recording fallback, and deterministic telephony simulator (`start-local.ps1`).
- **Cloud-Ready Today**: Deployed with Docker on Render (`apps/api/Dockerfile`), Next.js on Vercel (`apps/web/vercel.json`), TiDB Cloud Starter (TLS), and Render Key Value Redis.

### Viability
- **Immediate Cost Reduction**: Centralizing onto two organization-wide Exotel virtual numbers eliminates per-branch SIM/PBX hardware overhead and simplifies compliance.
- **Freemium-to-Enterprise Economics**: The entire production stack runs on serverless/free tiers during pilot (`Vercel` + `Render` + `TiDB Serverless`) and scales predictably with active call volume.
- **AI Cost Control**: `MockAIProvider` handles dev/testing at `$0`, while production `SarvamAIProvider` runs under strict attempt caps (`max_attempts_per_lead = 3`), cooldowns (`60 min`), and DNC gates so tokens/minutes are never wasted on invalid or opted-out leads.

### Scalability
- **Stateless Horizontal API**: WebSocket fanout uses Redis Pub/Sub channels (`myconnect:{env}:org:{org_id}:*`), allowing multiple API replicas without sticky sessions.
- **B-Tree Locality & Indexed Queries**: Primary keys use time-ordered UUIDv7 (`new_uuid()`) to prevent InnoDB/TiDB page fragmentation, paired with composite tenant indexes (`ix_leads_org_branch_status`, `ix_followups_assigned_status_due`, `ix_calls_org_branch_created`).
- **Idempotent Ingestion**: Webhook replays are deduplicated via `call_events.dedup_key` unique constraints; CSV imports run formula-injection sanitization and row-level error isolation (`import_errors`).

### Sustainability
- **Clean Layered Architecture**: Strict separation between HTTP routers (`app/api/v1/`), domain services (`app/services/`), SQLAlchemy models (`app/models/`), and external provider adapters (`app/integrations/`).
- **Reversible Schema Evolution**: All 27 tables are managed by three verified, reversible Alembic migrations (`5f050792e65f` → `8a91c2d3e4f5` → `9b4e1f2a3c4d`) with dialect-safe `CURRENT_TIMESTAMP(6)` support across SQLite, MySQL 8, and TiDB.
- **Automated Verification**: Protected by `40` backend unit tests, `3` routing integration tests, Vitest frontend unit tests, and Playwright E2E suites.

---

## 6. Security Architecture

- **Authentication & Session Hygiene**: Argon2id password hashing, HS256 JWT access tokens, and rotating refresh tokens with reuse-detection family revocation (`user_sessions.family_id`).
- **Scoped Real-Time WebSockets**: Single-use, 30-second Redis-backed WebSocket tickets (`POST /api/v1/auth/ws-ticket`) prevent JWTs from appearing in WebSocket URLs and restrict subscriptions to authorized org/branch/team/user channels.
- **Credential Encryption at Rest**: Exotel API keys/tokens and organization Sarvam AI keys are encrypted with **AES-256-GCM** bound to tenant-specific Associated Authenticated Data (`myconnect:telephony:org:{org_id}`).
- **Recording Confidentiality**: Employees and Team Leaders are strictly denied (`403 Forbidden`); authorized admins receive 60-second short-lived signed stream URLs with immutable `audit_logs` entries.
- **Production Guardrails**: `Settings` refuses default JWT/encryption keys and SQLite in production; Redis rate limiting fails closed on login and public enquiry endpoints in production; CSV exports sanitize spreadsheet formula payloads (`=`, `+`, `-`, `@`); `next.config.ts` enforces strict `Content-Security-Policy` headers derived from `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_WS_URL`.

---

## 7. Future Scope & Roadmap

1. **Full-Duplex AI Voice Calling (Exotel Voicebot + Sarvam AI)**: Stream live caller audio over WebSockets using `saarika:v2` (multilingual Indian STT: English, Tamil, Hindi, Tanglish) → `sarvam-105b` → `bulbul:v2` TTS, with sub-second barge-in and seamless warm transfer to a human Fitness Consultant.
2. **Omnichannel Lead Connectors**: Native webhooks for **WhatsApp Business API**, **Meta/Instagram Lead Ads**, and **Google Local Services**, feeding directly into the same geo-router and load-cap engine.
3. **Predictive Lead Scoring & Churn Alerts**: ML scoring over time-to-first-call, call duration, disposition text, and CSAT trends to prioritize high-intent trial bookings automatically.
4. **Dynamic Shift Rostering & Auto-Escalation**: Calendar-integrated consultant shifts, automatic SLA escalation to Studio Managers when overdue follow-ups cross threshold, and automated WhatsApp trial reminders.
5. **Franchise Billing & Native Mobile App**: Royalty/lead-attribution billing per franchisee studio and an offline-capable React Native / Capacitor companion app for floor trainers.

---

## 8. Quick Start & Verification

### Zero-Docker Local Development (Windows)

```powershell
# 1. Start FastAPI (:8010) + Next.js (:3010) with SQLite & Simulator
.\start-local.ps1
```

Or run manually:
```powershell
# Backend API (:8010)
cd apps/api
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8010 --reload

# Frontend Web (:3010)
cd apps/web
npx next dev -p 3010 -H 127.0.0.1
```

### Seeded Demo Accounts (`slam-fitness`)
All synthetic demo accounts use password **`DemoPass@123!`**:

| Role | Email | Scope | Recording Access |
| :--- | :--- | :--- | :--- |
| **Head Office (`super_admin`)** | `headoffice@slamfit.example` | All Chennai Studios | Authorized |
| **Studio Manager (`branch_admin`)** | `kilpauk.manager@slamfit.example` | Kilpauk Head Office (`KLP`) | Authorized |
| **Studio Manager (`branch_admin`)** | `annanagar.manager@slamfit.example` | Anna Nagar Studio (`ANR`) | Denied |
| **Head Trainer (`team_leader`)** | `kilpauk.trainer@slamfit.example` | Kilpauk Floor Team (`EXT-201`) | Denied |
| **Fitness Consultant (`employee`)** | `aravind.klp@slamfit.example` | Kilpauk (`EXT-101`) | Never Allowed |
| **Fitness Consultant (`employee`)** | `nithya.klp@slamfit.example` | Kilpauk (`EXT-102`) | Never Allowed |

### Verification Commands

```powershell
# Backend unit & routing integration tests
cd apps/api
.\.venv\Scripts\pytest.exe tests/unit tests/integration/test_lead_intake_routing_sqlite.py -v

# Frontend typecheck, Vitest & production build
cd apps/web
npm run typecheck
npm test
npm run build
```

---

## 9. Repository Structure & Additional Docs

```text
Isaii_Hackathon/
├── apps/
│   ├── api/                 # FastAPI + SQLAlchemy 2.x + Alembic + WebSockets + AI Agent
│   └── web/                 # Next.js 15 App Router PWA + Tailwind + shadcn/ui + Vitest
├── docs/
│   ├── ARCHITECTURE.md      # Deep-dive system architecture
│   ├── DATA_MODEL.md        # Entity relationships & invariants
│   ├── SECURITY.md          # Auth, encryption, RBAC, and audit design
│   ├── API_CONTRACTS.md     # Endpoint specifications
│   └── screenshots/         # Live application screenshots
├── render.yaml              # Render Docker web service blueprint
├── .env.example             # Environment variable template
└── start-local.ps1          # One-command local startup script
```

> *Disclaimer: SLAM Connect is a hackathon concept case study and is not affiliated with SLAM Fitness Studio. All seeded records and phone numbers (`+919000...`, `+914400...`) are synthetic.*
