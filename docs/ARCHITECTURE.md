# MY CONNECT — System Architecture

## 1. High-Level Topology
MY CONNECT is a modular monorepo with strict separation between the Next.js App Router PWA frontend (`apps/web`), the FastAPI + SQLAlchemy 2.x + Celery backend (`apps/api`), and Dockerized infrastructure (`MySQL 8`, `Redis 7`, `MinIO` private S3 storage).

```text
+-------------------------------------------------------------------+
|  apps/web (Next.js 15 App Router, TypeScript, Tailwind, shadcn/ui)|
|  - Role Dashboards (Super Admin, Branch Admin, TL, Employee PWA)  |
|  - Single-flight JWT Refresh + WS Ticket Client + Recharts        |
+---------------------------+-----------------------+---------------+
                            | HTTPS/REST            | WSS (/ws/events?ticket=...)
                            v                       v
+-------------------------------------------------------------------+
|  apps/api (FastAPI, Python 3.12/3.13, SQLAlchemy 2.x + asyncmy)   |
|  - Routers -> Auth/RBAC/Scope Deps -> Services -> Repositories    |
|  - TelephonyProvider ABC: ExotelProvider | SimulatedTelephony     |
|  - Multiplexed Redis Pub/Sub -> Scoped WebSocket Fan-Out          |
+-------+---------------------+----------------------+--------------+
        |                     |                      |
        v                     v                      v
+---------------+    +----------------+    +------------------------+
|   MySQL 8     |    |    Redis 7     |    |   MinIO (Private S3)   |
| 25 InnoDB Tbls|    | Pub/Sub, Rate  |    | Recordings & CSV Batch |
| UTC DATETIME6 |    | WS Tickets,    |    | (No public bucket ACL) |
+---------------+    | Celery Broker  |    +------------------------+
        ^            +-------+--------+              ^
        |                    |                       |
        +--------------------+-----------------------+
                             |
                   +---------+----------+
                   | Celery Worker/Beat |
                   | (PyMySQL Sync DB)  |
                   | Reminders, Imports |
                   | Recording Archival |
                   +--------------------+
```

## 2. Backend Layer Boundaries (`apps/api/app/`)
- **Routers (`api/v1/`)**: Thin transport layer using Pydantic v2 (`extra="forbid"` on write DTOs). No direct SQLAlchemy queries or commits.
- **Dependencies (`api/deps.py`)**:
  - `get_current_actor()`: Validates Bearer JWT (`iss`, `aud`, `exp`, `jti`, `token_version`), checks Redis revocation, loads authoritative `ActorContext` (`user_id`, `organization_id`, `branch_id`, `team_ids`, `role`, `permissions`, `recording_access_authorized`). Never trusts client-supplied tenant/branch/role headers or body IDs.
  - `require_permissions(*keys)`: Enforces capability RBAC.
- **Services (`services/`)**: Own transaction boundaries, domain invariants, post-commit Redis Pub/Sub & Celery dispatch, and AES-256-GCM encryption. Never hold open MySQL transactions across external HTTP calls (`Exotel` or `MinIO`).
- **Repositories (`repositories/`)**: Async SQLAlchemy 2.x queries with global `lazy="raise"` on ORM relationships (preventing accidental async lazy-load crashes). `TenantScopedRepository` mandates `ActorContext` filtering on every query.
- **Integrations (`integrations/telephony/`)**: `TelephonyProvider` protocol with `ExotelProvider` and `SimulatedTelephonyProvider`.
- **Workers (`workers/`)**: Celery tasks using synchronous `PyMySQL` engine (`SYNC_DATABASE_URL`) so forked worker processes never share async event loops.

## 3. Two-Virtual-Number Organizational Invariant
- `telephony_configs` has **no `branch_id` column** and `UNIQUE(organization_id)` — only `super_admin` may configure telephony.
- `telephony_numbers` uses MySQL 8 `GENERATED ALWAYS AS (...) STORED` columns:
  - `active_slot`: `CASE WHEN is_active = 1 THEN direction ELSE NULL END` with `UNIQUE(organization_id, active_slot)`
  - `active_phone_e164`: `CASE WHEN is_active = 1 THEN phone_e164 ELSE NULL END` with `UNIQUE(active_phone_e164)`
- Mutating numbers locks the parent `organizations` row `FOR UPDATE`, deactivates prior rows + `flush()`, inserts the new pair (`incoming` + `outgoing`, distinct E.164), and verifies both slots are active before enabling `telephony_configs.is_active`.

## 4. Scoped Real-Time & Security Highlights
- **WebSockets**: Browser requests `POST /api/v1/auth/ws-ticket` (30s single-use nonce in Redis), then connects to `/api/v1/ws/events?ticket=...`. Server consumes via `GETDEL` and subscribes only to DB-derived channels (`myconnect:{env}:org:{id}`, `branch:{id}`, `team:{id}`, `user:{id}`).
- **Recordings**: Stored privately in MinIO; employees and team leaders are hard-blocked (`403`). Authorized admins receive a 60-second signed proxy URL (`/api/v1/recordings/stream/{signed_token}`) which logs `audit_logs` and streams audio bytes with `Cache-Control: no-store`.
- **Passwords & Tokens**: Argon2id offloaded via `anyio.to_thread.run_sync` with concurrency semaphore; 15m JWT access token + rotating refresh token family with automatic family revocation on replay.
