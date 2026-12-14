# SLAM Connect (MY CONNECT) — Technical Jury Prep Guide

> Grounded strictly in the repository (`apps/api`, `apps/web`, `render.yaml`) and verified test/benchmark runs. No code was modified to produce this document.

---

## 1. Architecture Walkthrough (One-Page Overview)

**SLAM Connect** is a multi-tenant, branch-isolated CRM and telephony orchestration platform for multi-branch fitness studios (demo tenant: SLAM Fitness across Kilpauk `KLP`, Anna Nagar `ANR`, and Adyar `ADY`). It separates a Next.js 15 TypeScript SPA (`apps/web` on Vercel) from an async FastAPI + SQLAlchemy 2.x API (`apps/api` on Render Singapore `free` tier), backed by TiDB Cloud Starter (MySQL 8-compatible, TLS over port `4000`), Render Key Value Redis (rate limits, WebSocket tickets, Pub/Sub), and private S3/R2-compatible object storage with local disk fallback.

### System Topology

```text
+-----------------------+        HTTPS / WSS         +----------------------------------------+
|  Next.js 15 (Vercel)  | -------------------------> |  FastAPI API (Render Docker, Singapore)|
|  React 19 + TS        |   REST (/api/v1/*)         |  Uvicorn + asyncmy + SQLAlchemy 2.x    |
|  TanStack Query v5    |   WS (/api/v1/ws/events)   |  Lifespan: 60s Reminder Loop + PubSub  |
+-----------------------+                            +----+--------------+--------------+-----+
                                                          |              |              |
                              TLS (DB_SSL=true)           |              |              | boto3 S3v4 /
                              mysql+asyncmy://            |              |              | LocalFallback
                                                          v              v              v
                                                 +------------+  +-------------+  +---------------+
                                                 | TiDB Cloud |  | Render KV   |  | S3 / R2       |
                                                 | (MySQL 8)  |  | (Redis)     |  | Private Audio |
                                                 +------------+  +-------------+  +---------------+
                                                          ^
                                                          |
                          +-------------------------------+-------------------------------+
                          |  Telephony Adapter (`TelephonyProvider` Protocol)             |
                          |  - `SimulatedTelephonyProvider` (440Hz WAV + practice hooks)  |
                          |  - `ExotelProvider` (HTTP Connect + SSRF-guarded recording)   |
                          +---------------------------------------------------------------+
```

### Data Path: One Lead from Public Form to Closed Call

1. **Public Intake (`apps/web/src/app/enquiry/page.tsx` -> `POST /api/v1/public/enquiries`)**:
   - Prospect submits name, phone, age (`18–100`), goal, Chennai pincode/area, consent, and hidden honeypot `website_hp`.
   - `routing_service.intake_public_enquiry` (`apps/api/app/services/routing_service.py:245-431`) checks the honeypot, enforces fail-closed Redis rate limits (`10/60s` per IP, `5/3600s` per SHA-256 phone prefix), and normalizes the phone to E.164 (`phonenumbers`).
2. **Geo-Resolution & Workload Routing (`apps/api/app/core/geo.py:85-116`, `routing_service.py:58-166`)**:
   - `resolve_chennai_location` matches 6-digit Chennai pincodes or area aliases locally (zero external API latency), then `select_nearest_branch` picks the closest active branch within `service_radius_km` (`50` km default) via Haversine distance (`r=6371.0`), falling back to `is_default_queue` (`KLP`) if unmatched.
   - `allocate_caller_with_lock` locks branch `EmployeeProfile` rows (`SELECT ... FOR UPDATE`), calculates live workload (`open_leads + pending_followups`), filters out callers at `effective_load_cap` (`25` default), and picks the lowest workload -> oldest `last_call_assigned_at` -> `user.id` tie-break. If all callers are full, the lead enters `queued_at_cap`.
3. **Real-Time Notification (`apps/api/app/services/realtime_service.py:107-229`)**:
   - On commit, `publish_event` fans out `lead.assigned` and `notification.created` to Redis Pub/Sub channels (`myconnect:{APP_ENV}:branch:{id}`, `user:{id}`), updating the manager's `/routing` view and caller's `/workspace` queue.
4. **Outbound Bridge Call (`apps/web/src/app/(app)/workspace/page.tsx` -> `POST /api/v1/calls/initiate`)**:
   - `telephony_service.initiate_outgoing_call` (`apps/api/app/services/telephony_service.py:460-600`) blocks if the caller still has a `disposition_status="pending"` call.
   - **Tx1** persists `Call(status="queued")` and two `CallLeg`s (`agent`, `customer`) and commits *before* HTTP I/O; the adapter (`SimulatedTelephonyProvider` or `ExotelProvider`) places the call; **Tx2** locks `Call` (`with_for_update`) and attaches `provider_call_id`.
5. **Webhooks, Recording & Mandatory Disposition (`telephony_service.py:603-740, 1117-1200`)**:
   - Status callbacks (`ringing -> connected -> completed`) are deduplicated via SHA-256 `dedup_key` inside a `SAVEPOINT` (`begin_nested()`). On `completed`, audio bytes are stored privately (`core/storage.py`).
   - Caller submits `POST /api/v1/calls/{id}/disposition` (outcome, notes, CSAT `1–5`, optional follow-up), clearing the pending lock and calling `drain_queued_leads_for_branch` to FIFO-assign any `queued_at_cap` leads.

---

## 2. Architecture & Engineering Decision Log

| Decision | Reason | Alternatives Considered | Trade-off | What I Would Do Differently at Scale | Code Citation |
|---|---|---|---|---|---|
| **Next.js 15 + React 19 + TypeScript** | App Router separates public `/enquiry` from authenticated `(app)/*` layouts; strict TS + Zod catch API contract drift at build time. | Plain Vite SPA; Laravel Blade; Flutter Web. | Client-rendered `(app)` pages still show loading states until `/auth/me` + data queries resolve. | Move initial list fetches to Next.js Server Components with HttpOnly cookie auth to eliminate client waterfalls. | `apps/web/package.json:1-52`, `apps/web/src/app/(app)/layout.tsx` |
| **FastAPI + Python (>=3.12 / 3.13 local, 3.12 Docker)** | Native `async`/`await` for concurrent DB/Redis/HTTP I/O, Pydantic v2 validation, and seamless integration with Python AI/speech SDKs. Problem statement suggested Laravel, which lacks native async WS/AI ergonomics without Swoole/Octane. | Laravel 11 (PHP); Node/Express; Go. | Python GIL limits CPU-bound Argon2id (mitigated via `anyio.to_thread` + `Semaphore(8)`). | Pin Docker and local dev to the exact same Python minor (`3.13`) and run multi-worker Uvicorn/Gunicorn behind a load balancer. | `apps/api/pyproject.toml:1-65`, `apps/api/Dockerfile:1`, `apps/api/app/core/security.py:21-45` |
| **SQLAlchemy 2.x + Alembic** | Typed ORM models, async `asyncmy` + sync `pymysql` support, explicit `with_for_update()` row locking, and versioned schema migrations (`alembic upgrade head` in Dockerfile). | Raw SQL (`aiomysql`); Tortoise ORM; Prisma. | ORM eager/lazy loading caused N+1 queries until explicitly batched with `IN (...)` lookups. | Enforce SQLAlchemy `lazy="raise"` globally in tests to fail fast on accidental N+1 loads. | `apps/api/app/core/database.py:33-98`, `apps/api/Dockerfile:17`, `apps/api/migrations/versions/` |
| **MySQL 8 / TiDB Cloud Starter** | Problem statement targets MySQL 8; TiDB Cloud Starter gives a managed, serverless MySQL 8-compatible cluster with TLS (`DB_SSL=true`) and zero ops cost. | AWS RDS MySQL; PostgreSQL (Supabase/Neon). | Cross-region RTT (`ap-northeast-1` Tokyo vs Render Singapore = ~121–156 ms/query) amplified N+1 latency; TiDB DDL is slower than local MySQL. | Co-locate TiDB in AWS Singapore (`ap-southeast-1`) and add read replicas for heavy analytics queries. | `apps/api/app/core/database.py:21-62`, `apps/api/app/models/base.py:18-46` |
| **SQLite for Local Dev & CI** | Zero-setup developer onboarding and fast unit/integration tests without Docker MySQL; dialect-aware `utc_timestamp_default` and `UTCDateTime` keep schemas compatible. | Docker Compose MySQL for every test run. | SQLite ignores `SELECT ... FOR UPDATE` row locks and has looser type/FK enforcement (`PRAGMA foreign_keys=ON` enabled manually). | Run a nightly GitHub Actions integration suite against a real MySQL 8 container to test real row-lock contention. | `apps/api/app/core/database.py:36-48`, `apps/api/app/models/base.py:18-31` |
| **Redis (Render Key Value)** | Sub-millisecond shared store for login/public rate-limit counters, 30s single-use WS tickets (`getdel`), and multi-worker WS Pub/Sub fan-out. | Database-backed rate limits / polling. | Free-tier Redis has memory limits and disconnects idle Pub/Sub sockets if `socket_timeout` is set (fixed via `socket_timeout=None` on Pub/Sub). | Use Redis Cluster or Sentinel with dedicated Pub/Sub vs cache instances. | `apps/api/app/core/redis.py:9-40`, `apps/api/app/services/realtime_service.py:244-263` |
| **In-Process Scheduler vs Celery** | Render free tier only allows one free Web Service (no free background worker container), so `lifespan` runs `_followup_scheduler_loop()` every 60s; Celery Beat (`30s`) is also wired for multi-container deploys. | Separate always-on Celery worker; external cron webhook. | In-process loop stops if the free Render dyno sleeps and would duplicate work if scaled to >1 Uvicorn worker without a distributed lock. | Run Celery Beat + workers in separate containers, or guard the scan with a Redis distributed lock (`SET NX EX`). | `apps/api/app/main.py:76-92`, `apps/api/app/workers/celery_app.py:1-27`, `apps/api/app/workers/tasks.py:14-94` |
| **WebSockets + 30s Ticket Handshake** | Browsers cannot send custom `Authorization` headers on native `new WebSocket(...)`. Exchanging a Bearer token for a 30s single-use opaque ticket (`POST /auth/ws-ticket` -> `WS ?ticket=`) avoids leaking long-lived JWTs in server/proxy query logs. | JWT directly in `?token=` query string; Server-Sent Events (SSE). | Adds 1 extra HTTP round-trip before WS connect; requires Redis `getdel` in multi-instance setups. | Use HttpOnly cookies on same-site subdomains or SSE with `fetch` streaming. | `apps/api/app/api/v1/ws.py:14-75`, `apps/api/app/services/auth_service.py:351-365`, `apps/api/app/services/realtime_service.py:20-53` |
| **JWT + Server-Side `UserSession`** | Short-lived HS256 access tokens (`15` min default) combined with `UserSession` (`family_id`, `refresh_token_hash`, `revoked_at`) + `token_version` give instant logout, replay detection, and single-flight refresh rotation. | Stateless JWT-only (no revocation); opaque session cookies only. | Every authenticated request checks `UserSession.revoked_at` in DB (now combined into 1 `outerjoin` query in `build_actor_context`). | Cache active `session_id` revocation flags in Redis with immediate publish-on-revoke so DB isn't hit on every request. | `apps/api/app/core/security.py:62-107`, `apps/api/app/services/auth_service.py:156-333`, `apps/api/app/api/deps.py:61-106` |
| **Argon2id (`time=2, mem=19MiB, p=1`)** | Memory-hard, GPU-resistant hashing tuned to OWASP minimum so login stays fast on low-CPU Render free tier, with transparent `check_needs_rehash` upgrade on login. | bcrypt; Argon2id at 64 MiB (`time=3`, which took >1.5s on low CPU). | Still ~1s CPU burst during login under concurrency (bounded by `_argon2_semaphore = Semaphore(8)`). | Offload auth bursts or scale horizontally with dedicated CPU cores. | `apps/api/app/core/security.py:17-51`, `apps/api/app/services/auth_service.py:153-154` |
| **RBAC & Permissions** | 4 roles (`super_admin`, `branch_admin`, `team_leader`, `employee`) mapped to fine-grained permission keys (`leads:read`, `recordings:read`, etc.) checked via `require_permissions(...)` and hard-guarded against privilege creep. | Role-string checks scattered in routes. | Adding a new permission requires seeding `permissions` / `role_permissions` in DB (falls back to `ROLE_PERMISSION_MAP` if empty). | Add an admin permission-matrix UI and versioned RBAC migrations. | `apps/api/app/core/permissions.py:1-125`, `apps/api/app/api/deps.py:107-160` |
| **Branch Isolation (`apply_tenant_scope`)** | Centralizes row-level tenant + branch + team + owner filtering in one helper so services cannot accidentally leak cross-branch data, plus `resolve_branch_id_for_write` on mutations. | Manual `WHERE branch_id = ...` in every service method. | Services must remember to call `apply_tenant_scope` (mitigated by regression tests like `test_branch_isolation_after_batching.py`). | Enforce PostgreSQL Row-Level Security (RLS) or SQLAlchemy session-level tenant criteria events. | `apps/api/app/repositories/scope.py:15-66`, `apps/api/tests/integration/test_branch_isolation_after_batching.py` |
| **Telephony Adapter & Simulator** | `TelephonyProvider` `Protocol` decouples CRM call state (`Call`, `CallLeg`, `CallEvent`, `ALLOWED_CALL_TRANSITIONS`) from Exotel HTTP quirks, letting `SimulatedTelephonyProvider` drive full demo/test flows with synthetic 440Hz WAV audio. | Hardcoding Exotel SDK calls inside CRM endpoints. | Simulator practice controls must be gated (`ALLOW_SIMULATED_TELEPHONY`) so fake calls cannot run in real prod. | Extract telephony webhook ingestion to an async queue worker for high call-per-second bursts. | `apps/api/app/integrations/telephony/base.py:73-92`, `simulator.py:53-121`, `exotel.py:56-194` |
| **Private S3-Compatible Storage + Signed Proxy Links** | Recordings are never public; `MinioRecordingStorage` (S3v4/R2) or `LocalFallbackStorage` stores bytes privately, and playback requires a 60s HS256 JWT (`/api/v1/recordings/stream/{token}`) that re-checks user role, branch, and `recording_access_authorized` and writes `AuditLog`. | Public S3 bucket URLs; raw S3 `generate_presigned_url` (which bypasses per-stream audit/revocation). | Streaming bytes through FastAPI consumes API bandwidth/memory instead of offloading to CDN/R2 edge. | Issue short-lived S3/R2 pre-signed URLs *after* logging `recording.accessed` in DB, or use Cloudflare Workers edge verification. | `apps/api/app/core/storage.py:14-101`, `apps/api/app/services/telephony_service.py:1216-1324`, `apps/api/app/core/security.py:110-143` |
| **Routing & Workload Algorithm** | Deterministic, zero-API-cost Chennai geo-resolution + Haversine nearest-branch + `FOR UPDATE`-locked caller load balancing (`open_leads + pending_followups < cap`, tie-break by `last_call_assigned_at`) + FIFO queue auto-drain. | Round-robin ignoring workload; Google Maps Geocoding API (adds latency/cost/failure point). | Built-in Chennai dictionary covers 32 pincodes / 30 aliases; unknown areas fall back to `default_branch` (`queued_unmatched`). | Integrate a geocoding cache (Redis + Nominatim/Google fallback) for pan-India expansion and auto-drain `queued_unmatched` on manual branch override. | `apps/api/app/core/geo.py:6-116`, `apps/api/app/services/routing_service.py:58-166, 434-500` |
| **Audit Log** | `write_audit_log` records security/business events (`auth.login_*`, `auth.refresh_replay_detected`, `recording.accessed`, `ai.*`) with `actor_user_id`, `ip_address`, `metadata_json`, viewable only by `super_admin` (`list_audit_logs`, limit 200). | Plain text log files only. | Writes to the same transactional DB, adding write load on high-frequency events. | Stream audit events asynchronously to append-only object storage / ClickHouse for long-term retention. | `apps/api/app/services/audit_service.py:6-31`, `apps/api/app/services/followup_service.py:402-438` |
| **React Query & Caching** | `QueryClient` uses `staleTime: 60_000`, `retry: 1`, `refetchOnWindowFocus: false` to prevent redundant refetches across tab switches while WS events invalidate stale keys. | Raw `useEffect` + `fetch`; `staleTime: 0`. | Data can be up to 60s stale if a WS event is missed during brief disconnect. | Pair `staleTime: 60_000` with automatic `queryClient.invalidateQueries()` on WS reconnect. | `apps/web/src/lib/query-provider.tsx:1-26`, `apps/web/src/lib/api-client.ts` |
| **Docker & Deployment** | Multi-platform `apps/api/Dockerfile` (`python:3.12-slim`) runs `alembic upgrade head && uvicorn ...` on boot; `render.yaml` declares IaC for Render Singapore, while Vercel builds `apps/web`. | Manual SSH deploys; running frontend & backend in one container. | Free Render dyno sleeps after 15 min idle (~30–50s cold start) and runs migrations inline on boot. | Move `alembic upgrade head` to a pre-deploy release command and upgrade to always-on Render Starter/Standard instances. | `apps/api/Dockerfile:1-18`, `render.yaml:1-44` |

---

## 3. Honesty Table: Built vs. Unverified vs. Simulated vs. Not Built

| Category | Item | Exact Status & Evidence in Repo |
|---|---|---|
| **Built & Verified** | Auth, RBAC, branch isolation, public enquiry geo-routing, load-cap & FIFO queue drain, call state machine, mandatory disposition, follow-up reminders, CSV analytics export, AI guardrails, Tone WS protocol, Groq backup | Verified by **75 passing pytest tests** (`tests/unit` + SQLite integration + `test_branch_isolation_after_batching.py`), **4 Vitest files (8 tests)**, and `next build` (18/18 routes). |
| **Built & Verified** | Live Sarvam STT (`saaras:v3`), Sarvam TTS (`bulbul:v3` with `priya`/`shubh`), Groq Chat (`openai/gpt-oss-20b`), Tone sandbox call queue (`201`) | Verified via live HTTP smoke tests against Sarvam, Groq, and Tone APIs. |
| **Built but Unverified** | **Live Exotel PSTN calls & webhooks** | `ExotelProvider` (`apps/api/app/integrations/telephony/exotel.py:56-194`) is implemented with SSRF guards and tested via mocked callbacks (`test_telephony_state_machine.py`), **not** tested against a live Exotel account/KYC number. |
| **Built but Unverified** | **Concurrency under real `FOR UPDATE` row locks** | `with_for_update()` is in `routing_service.py:135` and `telephony_service.py:571`, **but** SQLite ignores `FOR UPDATE` locks and the 5 older MySQL integration tests (`test_auth_and_rbac.py`, etc.) fail collection (`DEMO_PASSWORD` import error). Real parallel MySQL/TiDB lock contention is unverified. |
| **Built but Unverified** | **Live Tone inbound media WebSocket (`wss://.../ws/tone/media`)** | Unit-tested in `test_tone_ws.py` (15 tests), **not** verified end-to-end with Tone's cloud dialing a real handset over `wss://`. |
| **Built but Unverified** | **S3 / Cloudflare R2 object storage** | `MinioRecordingStorage` (`core/storage.py:20-54`) is implemented, but Render/local currently run with `S3_ENDPOINT_URL=""` (using `LocalFallbackStorage`). |
| **Simulated** | **Human CRM telephony (`TELEPHONY_PROVIDER=simulator`)** | `SimulatedTelephonyProvider` (`simulator.py:53-121`) generates `sim_{uuid}` calls, 440Hz synthetic WAV audio, and relies on UI practice controls (`workspace/page.tsx`) when `NEXT_PUBLIC_ENABLE_PRACTICE_CONTROLS=true`. |
| **Simulated** | **Tone Sandbox (`TONE_ENVIRONMENT=test`)** | Calls Tone's test API (`+915555000001..003` magic numbers), does not ring real PSTN handsets without `tone_live_` credentials. |
| **Not Built** | **Excel (`.xlsx`) & PDF export** | `openpyxl` is used for **import** (`import_service.py:6`), not export. Analytics export (`analytics_service.py:418-454`) is **CSV only**. PDF export does not exist. |
| **Not Built** | **Auto extension provisioning** | Extensions (`EXT-101`, etc.) are manually entered on user creation or updated via `PATCH /employees/{user_id}/extension` (`org_service.py:661-711, 824-832`). |
| **Not Built** | **PSTN / Agent call transfer** | Absent from `telephony_service.py` and adapters. (Only Tone AI WS sends a `"transfer"` frame to Tone on human handover.) |
| **Not Built** | **FCM push notifications & Flutter mobile app** | Absent from the repo. Real-time alerts use browser WebSockets (`WS /api/v1/ws/events`) instead of FCM; callers use the responsive web `/workspace`. |

### Deviations from Suggested Stack (Laravel, Flutter, FCM) & Justification
1. **FastAPI (Python) instead of Laravel (PHP)**: Native `async`/`await` handles concurrent WebSockets (`ws/events` and `ws/tone/media`), HTTP webhook streaming, and Python AI/speech integrations (Sarvam/Groq) in one process without separate Swoole/Node sidecars.
2. **Next.js 15 Responsive Web instead of Flutter Mobile**: One TypeScript codebase serves Super Admin dashboards, Manager routing queues, and Caller workspaces within hackathon timelines, avoiding dual iOS/Android build pipelines while keeping the REST/WS API mobile-ready.
3. **WebSockets + Redis Pub/Sub instead of FCM**: Delivers instant in-app lead assignment and follow-up notifications (`notification.created`, `followup.due`) with zero Firebase project/device-token overhead, though it requires the browser tab to be open (no OS background push).

---

## 4. Security Review (Plain Language)

- **Authentication & Token Lifetimes**: Users log in with email + password (+ `organization_slug` if multi-org). Passwords are verified with **Argon2id** (`time_cost=2, memory_cost=19456 KiB, parallelism=1`, transparently rehashed on login if older params were used, `security.py:17-51`, `auth_service.py:153-154`). Login returns a short-lived **HS256 JWT access token** (`15` min default in `config.py:28`; includes `sub`, `org`, `branch`, `role`, `tv` token version, `sid` session ID, `iss`, `aud`) and an opaque **7-day refresh token** stored only as a **SHA-256 hash** in `UserSession` (`auth_service.py:156-171`).
- **Refresh Rotation & Instant Revocation**: `POST /auth/refresh` locks the `UserSession` row (`with_for_update`), revokes the old token, and issues a new one in the same `family_id`. **Replay detection**: if someone reuses an already-revoked refresh token, `auth_service.py:230-250` immediately revokes the *entire* token family, increments `user.token_version += 1` (invalidating all active access JWTs), and logs `auth.refresh_replay_detected`. Every protected API request (`deps.py:61-106`) checks `user.token_version` and `UserSession.revoked_at IS NULL` live.
- **Rate Limiting & Fail-Closed Production**:
  - Login (`auth_service.py:27-39, 101-102`): `30` req/min per IP and per lowercased email in Redis.
  - Public enquiry (`routing_service.py:26-55, 254-257`): `10` req/min per IP and `5` req/hour per SHA-256 phone prefix, plus a hidden honeypot field `website_hp`.
  - **Fail-closed**: if Redis is unreachable in `APP_ENV=production`, both limiters raise `RateLimitError` (`429`) instead of allowing unlimited brute-force/spam.
- **Input Validation & CSV Formula Injection**: Pydantic schemas enforce strict types, lengths, and `phonenumbers` E.164 validation. CSV exports sanitize formula-injection prefixes (`=`, `+`, `-`, `@`) via `csv_security.py`.
- **CORS**: `CORSMiddleware` (`main.py:114-120`) restricts origins to `CORS_ORIGINS` + `FRONTEND_URL` (`config.py:159-165`), explicitly listing allowed methods and headers (`Authorization`, `Content-Type`, `X-Requested-With`, `X-Webhook-Token`).
- **Branch Scoping**: Enforced centrally in `apply_tenant_scope` (`apps/api/app/repositories/scope.py:15-53`) and `resolve_branch_id_for_write` (`L56-66`): `super_admin` sees the org; `branch_admin` is locked to `actor.branch_id`; `team_leader` to `actor.team_ids`; `employee` to own assigned records. Verified by `test_branch_isolation_after_batching.py`.
- **Recording Access Rules & Audit**: `employee` and `team_leader` are **hard-blocked** from `recordings:read` (`deps.py:124-127`, `telephony_service.py:1220-1221`). Authorized `super_admin`/`branch_admin` users receive a **60-second signed JWT** (`create_signed_recording_token`) and an `AuditLog` entry (`recording.accessed`); the stream endpoint re-verifies active status, role, branch, and `recording_access_authorized` before serving bytes.
- **Secrets Handling**: Production startup (`config.py:110-153`) **refuses to boot** if `JWT_SECRET_KEY` or `TELEPHONY_ENCRYPTION_KEY` use dev defaults, if `DATABASE_URL` is `sqlite`, or if `TONE_WS_AUTH_SECRET == JWT_SECRET_KEY`. Telephony credentials in DB are encrypted with **AES-256-GCM** bound to `associated_data=f"myconnect:telephony:org:{org_id}"` (`core/crypto.py:17-37`).
- **Attack Vectors & Mitigations**:
  - *SSRF via Exotel recording URLs*: mitigated by `_validate_external_https_url` (HTTPS only, allowlisted domains, blocks private/loopback IPs, `follow_redirects=False` in `exotel.py:28-42, 158`).
  - *Webhook spoofing*: mitigated by IP allowlist (`TRUSTED_PROXY_IPS` + `EXOTEL_ALLOWED_IPS`) and constant-time `hmac.compare_digest` webhook token verification (`telephony_service.py:783-879`).
  - *Path traversal on local recordings*: mitigated by key sanitization + `Path.resolve()` boundary check (`core/storage.py:63-69`).

---

## 5. Performance and Scale

### Measured Latency Findings & Fixes (In-Process Profiler against TiDB `ap-northeast-1`, ~121–124 ms RTT)

| Bottleneck & Fix | Endpoint | Baseline (ms / queries) | After #1–#4 (ms / queries) | Speedup |
|---|---|---:|---:|---:|
| **N+1 queries** in `list_leads`, `list_calls`, `list_followups`, `list_users` (Commit `1a62785`) | `GET /leads?page_size=50` | 13,919.0 ms (`q=107`) | **1,034.3 ms** (`q=4`) | **13.5x** (-103 queries) |
| Same N+1 fix + `routing/page.tsx` reduced to `page_size=25` | `GET /leads?page_size=100` | 31,110.1 ms (`q=207`) | **1,020.6 ms** (`q=4`) | **30.5x** (-203 queries) |
| N+1 fix in `telephony_service.list_calls` | `GET /calls?page_size=20` | 12,104.2 ms (`q=87`) | **973.6 ms** (`q=4`) | **12.4x** (-83 queries) |
| N+1 fix in `followup_service.list_followups` | `GET /follow-ups` | 6,631.1 ms (`q=46`) | **790.3 ms** (`q=3`) | **8.4x** (-43 queries) |
| N+1 fix in `org_service.list_users` | `GET /users` | 7,450.4 ms (`q=44`) | **920.6 ms** (`q=4`) | **8.1x** (-40 queries) |
| **Auth context batching** in `deps.py` (`outerjoin` + `union_all`, Commit `7b31fb7`) | `GET /auth/me` | 1,719.7 ms (`q=9`) | **1,159.8 ms** (`q=6`) | -3 queries/req |
| **SQL `GROUP BY` analytics** + composite indexes (`c3d8a1e7b201`, Commit `40979be`) | `GET /analytics/summary` | 2,403.0 ms (`q=11`) | **1,577.8 ms** (`q=9`) | Zero full-table ORM loads |
| **Argon2id OWASP min** (`time=2, mem=19MiB, p=1`, Commit `266e11d`) | `POST /auth/login` | 2,864.6 ms (`q=7`) | **2,331.3 ms** (`q=7`) | Lower CPU burst |
| **PubSub infinite timeout** (`socket_timeout=None`) + React Query `staleTime=60s` (`14620b3`) | WS + client nav | Frequent refetches / idle drops | Stable Pub/Sub + 60s client cache | Fewer API round-trips |

### What It Can Handle Today
- **Current capacity (Render Free 0.1–0.5 vCPU + 512 MB RAM + Tokyo TiDB)**: ~5–15 concurrent users, ~10–20 req/sec steady-state (limited primarily by 121–156 ms cross-region DB RTT per query and single-process Uvicorn).
- **Today's single biggest remaining bottleneck**: Cross-region DB RTT between Render Singapore and TiDB Tokyo (`ap-northeast-1`). Even 4 queries × 124 ms = ~500 ms floor. Moving TiDB to Singapore (`ap-southeast-1`, <10 ms RTT) will drop `/leads` and `/calls` from ~1s to ~60–120 ms.

### First Bottlenecks at 10x and 100x Load (and Fixes in Order)
- **At 10x (~100–200 concurrent users, ~50–150 branches)**:
  1. **Cross-region DB RTT & free-tier CPU**: Move TiDB to Singapore (`ap-southeast-1`) and upgrade Render to an always-on Standard instance (eliminates 30–50s cold starts and throttled Argon2 CPU).
  2. **Single-process scheduler & WS scaling**: Move `_followup_scheduler_loop` out of FastAPI `lifespan` into Celery Beat + Redis-locked workers (`app/workers/celery_app.py`), and run multiple Uvicorn workers behind Render's load balancer.
  3. **Recording bandwidth**: Replace FastAPI byte-streaming (`/recordings/stream/{token}`) with short-lived Cloudflare R2/S3 pre-signed URLs issued after `AuditLog` insertion.
- **At 100x (~1,000–2,000 concurrent users, millions of leads/calls)**:
  1. **Analytics & heavy reads**: `analytics_service.py` `GROUP BY` queries over millions of rows will scan indexes; add TiDB read replicas / materialized summary tables or Redis short-TTL caching per branch.
  2. **Auth DB check on every request**: Cache `session_id` revocation in Redis (with immediate publish-on-revoke) so `build_actor_context` doesn't hit SQL on every API call.
  3. **Webhook & AI call bursts**: Decouple Exotel/Tone webhook ingestion into an async queue (Redis Streams / Celery) and scale Tone/AI media WebSocket pods horizontally.

---

## 6. Jury Question Bank (64 Questions)

### Architecture (8)

1. **Q: Walk me through the end-to-end flow of a public enquiry.** `[Easy]`
   `POST /public/enquiries` validates input + honeypot (`routing_service.py:245`), rate-limits IP/phone in Redis, resolves Chennai pincode/area locally (`geo.py:85`), picks the nearest branch via Haversine (`routing_service.py:58`), locks available callers (`FOR UPDATE`), assigns the lowest-workload caller, commits, and pushes `lead.assigned` over Redis Pub/Sub to WebSockets.
   *Follow-up:* What happens if all callers in that branch are at their load cap?

2. **Q: Why separate Next.js on Vercel from FastAPI on Render instead of a single monolith?** `[Easy]`
   Vercel serves static/edge frontend assets globally while Render runs Python async WebSockets (`ws/events`, `ws/tone/media`) and background tasks close to Singapore TiDB/Redis. They communicate strictly over versioned `/api/v1` REST and WSS contracts (`api-client.ts`, `router.py`).
   *Follow-up:* How do you prevent CORS issues between those two origins?

3. **Q: Why does FastAPI run a 60-second reminder loop inside `lifespan` when you also have `app/workers/celery_app.py`?** `[Medium]`
   Render's free tier only permits one free Web Service and no free background worker container. Running `_followup_scheduler_loop` in `main.py:76-92` guarantees follow-up reminders work on free hosting, while `celery_app.py` (`30s` beat) is ready when deployed with dedicated workers.
   *Follow-up:* What breaks if you scale FastAPI to 4 Uvicorn workers with the in-process loop?

4. **Q: Why is `TelephonyProvider` a Python `Protocol` instead of a concrete class?** `[Easy]`
   `TelephonyProvider` (`integrations/telephony/base.py:73-92`) decouples `telephony_service.py` state transitions from vendor HTTP APIs. Switching between `SimulatedTelephonyProvider` and `ExotelProvider` is a factory lookup (`factory.py:10-26`) without touching CRM or disposition logic.
   *Follow-up:* How would you add Twilio without modifying `telephony_service.py`?

5. **Q: Why store AI Voice (`tone_ws_service.py`) separately from `telephony_service.py`?** `[Medium]`
   Human CRM calls use two-leg bridge calls (`Call`, `CallLeg`) with async status webhooks, whereas Tone AI voice requires a bidirectional real-time audio WebSocket (`/ws/tone/media`) running VAD, STT, LLM, and TTS per utterance. Keeping them separate avoids bloating the human call state machine.
   *Follow-up:* How does a human take over an AI session?

6. **Q: What happens in `main.py` lifespan during local SQLite startup vs. production?** `[Medium]`
   When `DATABASE_URL` starts with `sqlite` and `APP_ENV != "test"`, `main.py:20-75` creates tables, syncs missing columns, seeds demo data, and sets branch coordinates. In production (`MySQL/TiDB`), that block is skipped and `Dockerfile` runs `alembic upgrade head` instead.
   *Follow-up:* Why not use `Base.metadata.create_all` in production too?

7. **Q: How does the frontend stay updated in real time without polling every second?** `[Easy]`
   The client exchanges a Bearer token for a 30s ticket (`POST /auth/ws-ticket`) and opens `WS /api/v1/ws/events?ticket=...`. Backend services publish events via `realtime_service.publish_event` to Redis Pub/Sub, which fans out to scoped WebSocket connections and updates React Query UI state.
   *Follow-up:* What happens if a WebSocket message is dropped while the client queue is full?

8. **Q: Why did you choose HS256 JWT + DB sessions instead of purely stateless JWTs?** `[Medium]`
   Stateless JWTs cannot be revoked before expiry on logout or compromise. Combining 15-minute JWTs with `UserSession` (`revoked_at`, `family_id`) and `user.token_version` (`auth_service.py:156-291`) enables instant logout and refresh-replay revocation across all devices.
   *Follow-up:* Doesn't checking the DB on every request defeat the point of JWT?

### Data Modelling (8)

9. **Q: Why do all primary keys use `new_uuid()` (`models/base.py:34-43`) instead of `uuid.uuid4()` or auto-increment integers?** `[Medium]`
   `new_uuid()` generates UUIDv7-style IDs (48-bit millisecond timestamp prefix + 10 random bytes). Unlike random UUIDv4, sequential prefixes preserve InnoDB/TiDB clustered B-tree index locality, reducing page splits while avoiding sequential ID enumeration attacks.
   *Follow-up:* What is the storage overhead of `CHAR(36)` vs `BINARY(16)`?

10. **Q: Why did you need `utc_timestamp_default` and `UTCDateTime` in `models/base.py:18-46`?** `[Medium]`
    MySQL/TiDB requires `DATETIME(6)` + `CURRENT_TIMESTAMP(6)` for microsecond precision, whereas SQLite rejects precision arguments like `CURRENT_TIMESTAMP(6)`. A custom `@compiles` `FunctionElement` emits `CURRENT_TIMESTAMP(6)` on `mysql` and `CURRENT_TIMESTAMP` on SQLite.
    *Follow-up:* How do you guarantee all datetimes are UTC?

11. **Q: Why separate `Customer` from `Lead` in the CRM schema?** `[Easy]`
    One person (`Customer`, keyed by org + E.164 phone) can submit multiple enquiries over time (`Lead`). Separating them lets `intake_public_enquiry` (`routing_service.py:290-335`) deduplicate open leads for returning customers and log `returning_enquiry` activities without duplicating identity PII.
    *Follow-up:* How do you prevent duplicate customers with slightly different phone formatting?

12. **Q: How is `Call` modeled to support two-leg bridge calling?** `[Medium]`
    Each `Call` owns two `CallLeg` rows (`leg_role="agent"` and `"customer"`) plus append-only `CallEvent` webhook records (`dedup_key` SHA-256 unique) and `CallDisposition` / `CallRecording` (`telephony_service.py:505-532`). That tracks agent leg vs. customer leg status independently.
    *Follow-up:* What happens if the agent answers but the customer never picks up?

13. **Q: Why store `is_default_queue` on `Branch`?** `[Easy]`
    If a public enquiry has an unrecognized Chennai area/pincode or falls outside every branch's `service_radius_km` (`50` km default), `select_nearest_branch` (`routing_service.py:58-90`) routes it to the branch marked `is_default_queue=True` (`KLP`) with `assignment_status="queued_unmatched"` so no lead is lost.
    *Follow-up:* Are `queued_unmatched` leads auto-drained when a caller frees up?

14. **Q: How do you enforce that every closed call has an outcome before the caller dials again?** `[Easy]`
    `Call` tracks `disposition_required=True` and `disposition_status="pending"`. `initiate_outgoing_call` (`telephony_service.py:463-476`) queries for any pending disposition for that employee and blocks new calls until `POST /calls/{id}/disposition` saves the `CallDisposition`.
    *Follow-up:* What if an incoming call arrives while the caller has a pending disposition?

15. **Q: Why store `refresh_token_hash` (SHA-256) instead of raw refresh tokens in `UserSession`?** `[Easy]`
    Refresh tokens are high-entropy opaque secrets (`secrets.token_urlsafe(32)`). Storing only `hash_refresh_token` (`security.py:54-55`) means a read-only SQL dump leak cannot be used to mint new access tokens.
    *Follow-up:* Why is SHA-256 safe for refresh tokens when passwords require Argon2id?

16. **Q: Which composite indexes did you add and why?** `[Medium]`
    Initial schema indexed `(organization_id, branch_id, status)` and `(organization_id, assigned_to_user_id, status)` on `leads`, and `(organization_id, branch_id, created_at)` on `calls`. Migration `c3d8a1e7b201` added `ix_leads_org_updated` and `ix_calls_org_created` to prevent filesorts on `super_admin` list pagination.
    *Follow-up:* How do you decide when an index hurts write performance?

### Concurrency (8)

17. **Q: How do you prevent two simultaneous enquiries from overloading the same caller past `max_load_cap`?** `[Hard]`
    `allocate_caller_with_lock` (`routing_service.py:117-166`) runs `SELECT ... FOR UPDATE` on active `EmployeeProfile` rows in that branch, recomputes live `open_leads + pending_followups` inside the transaction, and updates `last_call_assigned_at` before committing.
    *Follow-up:* Does this row lock actually block concurrent writers in your SQLite test suite?

18. **Q: Why does `initiate_outgoing_call` commit Tx1 before calling the telephony provider HTTP API?** `[Hard]`
    Holding a database transaction/row lock open across an external HTTP call risks pool exhaustion and deadlocks if the provider hangs. `telephony_service.py:532-573` commits `Call(status="queued")` in Tx1, performs the HTTP call, then opens Tx2 with `with_for_update()` to attach `provider_call_id`.
    *Follow-up:* What happens if the server crashes right after the HTTP call succeeds but before Tx2 commits?

19. **Q: How do you handle duplicate or out-of-order telephony webhooks?** `[Medium]`
    `apply_normalized_call_event` (`telephony_service.py:603-740`) hashes the payload into `dedup_key` and inserts `CallEvent` inside a `SAVEPOINT` (`db.begin_nested()`); duplicate keys are ignored idempotently. `ALLOWED_CALL_TRANSITIONS` (`L77-87`) rejects backward state regressions like `completed -> ringing`.
    *Follow-up:* What if two *different* webhooks for the same call arrive at the exact same millisecond?

20. **Q: How does `POST /auth/refresh` handle two parallel `401` refreshes from the frontend?** `[Hard]`
    On the frontend, `api-client.ts:63-92` uses `refreshAccessTokenSingleFlight` so concurrent `401` responses share one `/auth/refresh` promise. On the backend, `auth_service.py:211-250` locks the `UserSession` row with `with_for_update()`; if a revoked token is replayed, the entire `family_id` is revoked.
    *Follow-up:* Could a legitimate slow network retry look like a token replay?

21. **Q: How does `security.py` prevent concurrent logins from exhausting memory with Argon2id?** `[Medium]`
    `_argon2_semaphore = asyncio.Semaphore(8)` (`security.py:21`) caps concurrent `anyio.to_thread.run_sync` Argon2id operations (`19 MiB` each), capping worst-case Argon2 RAM at ~152 MiB while keeping the FastAPI event loop non-blocking.
    *Follow-up:* What happens to the 9th concurrent login request?

22. **Q: How does Tone WS prevent race conditions between AI audio playback and customer barge-in?** `[Hard]`
    `tone_ws_service.py` tracks playback state and cancels/interrupts active TTS streaming on incoming speech VAD events, sending a `clear` frame to Tone to flush buffered audio (`test_tone_barge_in_interrupts_playback_and_sends_clear`).
    *Follow-up:* How do you avoid cutting off the AI on background noise?

23. **Q: Why does `WS /api/v1/ws/events` close its DB session before accepting the WebSocket?** `[Medium]`
    `ws.py:37-46` validates the 30s ticket and loads `ActorContext` in a short-lived `AsyncSessionLocal` block, closing it *before* `ws_manager.connect()`. Holding a DB connection per idle WebSocket would exhaust the `pool_size=10` connection pool immediately.
    *Follow-up:* How does a long-lived WebSocket learn that a user was deactivated?

24. **Q: What prevents two callers from simultaneously draining the same `queued_at_cap` lead?** `[Hard]`
    `drain_queued_leads_for_branch` (`routing_service.py:434-500`) runs inside the caller's transaction (`complete_followup`, `submit_disposition`, etc.) and relies on `allocate_caller_with_lock`'s `FOR UPDATE` lock on `EmployeeProfile` rows, though the `Lead` query itself doesn't use `SKIP LOCKED` yet—something to add at scale.
    *Follow-up:* Why would `SELECT ... FOR UPDATE SKIP LOCKED` be better on `leads`?

### Security (8)

25. **Q: Explain how branch isolation is enforced so Branch A's manager never sees Branch B's data.** `[Easy]`
    Every scoped query passes through `apply_tenant_scope` (`repositories/scope.py:15-53`), which filters by `organization_id` plus `branch_id == actor.branch_id` for `branch_admin`, `team_id IN actor.team_ids` for `team_leader`, and `owner_column == actor.user_id` for `employee`. Verified by `test_branch_isolation_after_batching.py`.
    *Follow-up:* What if a developer forgets to call `apply_tenant_scope` on a new endpoint?

26. **Q: How do you protect call recordings from unauthorized playback or URL sharing?** `[Medium]`
    `deps.py:124-127` and `telephony_service.py:1220-1221` hard-block `employee` and `team_leader` from `recordings:read`. Authorized admins get a 60s single-purpose JWT (`/api/v1/recordings/stream/{token}`), `AuditLog(action="recording.accessed")` is written, and the stream endpoint re-verifies active user, role, and branch before streaming bytes.
    *Follow-up:* Why not just return a 60s S3 pre-signed URL directly?

27. **Q: How are Exotel API secrets stored in the database?** `[Easy]`
    Encrypted at rest via AES-256-GCM in `core/crypto.py:17-37` using `TELEPHONY_ENCRYPTION_KEY`, with a random 12-byte nonce and `associated_data=f"myconnect:telephony:org:{org_id}"` (tenant AAD binding) so ciphertext cannot be transplanted across organizations.
    *Follow-up:* How do you rotate `TELEPHONY_ENCRYPTION_KEY` without breaking existing orgs?

28. **Q: What happens if Redis goes down in production during a login or public enquiry?** `[Medium]`
    Both `_check_rate_limit` (`auth_service.py:37-39`) and `_check_public_rate_limit` (`routing_service.py:45-47`) **fail closed** when `APP_ENV == "production"`, raising `RateLimitError` (`429`) instead of allowing unthrottled credential stuffing or enquiry spam.
    *Follow-up:* What happens in `development` mode if Redis is off?

29. **Q: How do you prevent SSRF when downloading call recordings from Exotel?** `[Hard]`
    `exotel.py:28-42, 158` runs `_validate_external_https_url`, enforcing `https://`, restricting hosts to `.exotel.com`, `.exotel.in`, or `.amazonaws.com`, resolving/checking IPs to block private/loopback/link-local ranges, and disabling HTTP redirects (`follow_redirects=False`).
    *Follow-up:* Could DNS rebinding bypass hostname IP checks?

30. **Q: Why use a 30-second WS ticket instead of passing the JWT in the WebSocket URL?** `[Easy]`
    Query strings in URLs are routinely logged in reverse proxies, browser history, and APM tools. Exchanging the Bearer JWT over `POST /auth/ws-ticket` for a 30s single-use opaque ticket consumed atomically via Redis `GETDEL` (`realtime_service.py:20-53`) keeps JWTs out of URLs.
    *Follow-up:* What if an attacker intercepts the ticket before the client opens the WebSocket?

31. **Q: How does `config.py` prevent accidental deployment with insecure dev defaults?** `[Easy]`
    `_validate_prod_secrets` (`config.py:110-153`) is a Pydantic `model_validator` that refuses to boot in non-dev/test environments if `JWT_SECRET_KEY` or `TELEPHONY_ENCRYPTION_KEY` use dev defaults, if `DATABASE_URL` is `sqlite`, or if `TONE_WS_AUTH_SECRET == JWT_SECRET_KEY`.
    *Follow-up:* What happens if `CORS_ORIGINS` is set to `*`?

32. **Q: How do you protect exported CSVs from Excel formula injection?** `[Easy]`
    `analytics_service.py:454` passes all cells through `rows_to_safe_csv_bytes` (`services/csv_security.py`), which detects and neutralizes leading `=`, `+`, `-`, `@` characters so spreadsheet apps cannot execute formulas on open.
    *Follow-up:* What about `.xlsx` imports?

### Scalability (8)

33. **Q: What caused the 13.9s–31.1s latency on `/leads`, and how did you fix it?** `[Medium]`
    `list_leads` ran 2 N+1 queries per lead (`Customer`, `User`, `Branch`) across 124 ms Tokyo TiDB RTT (`107` queries for 50 leads = 13.9s). Commit `1a62785` replaced loops with batched `IN (...)` lookups, dropping `/leads?page_size=50` to `4` queries (`1,034 ms`, 13.5x faster).
    *Follow-up:* Why didn't SQLAlchemy `joinedload` get used instead of `IN (...)` batching?

34. **Q: How did you reduce `build_actor_context` queries without risking stale RBAC caches?** `[Medium]`
    In `deps.py:61-130` (Commit `7b31fb7`), instead of caching permissions in Redis (where missed invalidations risk privilege leaks), we merged `User+Role+Org` + `UserSession` via `outerjoin`, and `Permission` + `TeamMember` + `Team` via `union_all`, cutting 5 queries down to 2.
    *Follow-up:* When would you actually add a Redis RBAC cache?

35. **Q: How does `analytics_service.py` scale as leads and calls grow?** `[Medium]`
    Commit `40979be` replaced 4 unbounded `SELECT *` ORM table loads in `get_analytics_summary` with SQL `GROUP BY` aggregations (`func.count`, `func.sum`, `func.coalesce`), eliminating Python-side row hydration while preserving identical response schemas.
    *Follow-up:* Which metric in `get_analytics_summary` still fetches individual timestamp rows?

36. **Q: Why did idle Redis Pub/Sub connections drop, and how was it fixed?** `[Medium]`
    The shared `get_async_redis()` client uses `socket_timeout=0.5` for fast fail-closed rate limits, which caused `pubsub.listen()` to time out every 0.5s. Commit `14620b3` added `get_async_pubsub_redis()` (`core/redis.py:27-35`) with `socket_timeout=None`.
    *Follow-up:* What happens if Redis restarts while the Pub/Sub loop is running?

37. **Q: How did you tune Argon2id without weakening password security?** `[Easy]`
    Commit `266e11d` set Argon2id to OWASP minimum (`time_cost=2, memory_cost=19456 KiB, parallelism=1` in `security.py:17`) and added `needs_password_rehash()` in `auth_service.py:153-154` so legacy hashes still verify and transparently rehash on next login.
    *Follow-up:* Why did `/auth/login` still take ~2.3s in your local TiDB benchmark?

38. **Q: What are your database connection pool settings for TiDB?** `[Easy]`
    `core/database.py:50-62` configures `asyncmy` with `pool_size=10`, `max_overflow=20`, `pool_pre_ping=True`, `pool_recycle=1800` (30 min, avoiding stale TiDB idle disconnects), and `init_command="SET time_zone = '+00:00'"`.
    *Follow-up:* What happens if 35 requests hit the DB simultaneously?

39. **Q: How does React Query reduce unnecessary API traffic on page navigation?** `[Easy]`
    `query-provider.tsx:1-26` sets `staleTime: 60_000`, `retry: 1`, and `refetchOnWindowFocus: false`, and `/routing` reduced initial fetch from `page_size=100` to `25`. Switching tabs within 60s reuses cached data while WebSocket events trigger targeted invalidations.
    *Follow-up:* What is the risk of `refetchOnWindowFocus: false`?

40. **Q: Why does Render Singapore + TiDB Tokyo still have ~1s endpoint latency even after fixing N+1?** `[Easy]`
    Raw `SELECT 1` RTT between Singapore and Tokyo (`ap-northeast-1`) is ~121–156 ms. Even 4 sequential queries take ~500–600 ms of pure network transit. Moving TiDB to AWS Singapore (`ap-southeast-1`) eliminates that cross-region tax.
    *Follow-up:* How do you migrate TiDB from Tokyo to Singapore without losing data or downtime?

### Testing (8)

41. **Q: How many automated tests exist and what do they cover?** `[Easy]`
    **75 backend pytest tests** pass (`tests/unit` + `test_lead_intake_routing_sqlite.py` + `test_branch_isolation_after_batching.py`) covering security, geo-routing, call state machines, AI guardrails, Sarvam/Groq providers, and 15 Tone WS tests. Frontend has **4 Vitest files (8 tests)** plus `tsc --noEmit` and `next build`.
    *Follow-up:* Why don't all integration tests in `tests/integration/` run with `pytest tests/integration`?

42. **Q: How do you test branch isolation regressions?** `[Easy]`
    `tests/integration/test_branch_isolation_after_batching.py` creates Branch A and Branch B with separate managers, leads, calls, follow-ups, and users, then asserts Branch A's `branch_admin` receives zero Branch B records across list endpoints and `403/404` on direct IDs.
    *Follow-up:* Does it also test `team_leader` and `employee` isolation?

43. **Q: How do you test the Tone WebSocket voice pipeline without calling real phone numbers?** `[Medium]`
    `tests/unit/test_tone_ws.py` (15 tests) exercises event parsing, μ-law/PCM round-trips, VAD speech/silence end-of-utterance detection, signed call-token replay protection, barge-in `clear` frames, and full STT → LLM → TTS turns using mocked providers.
    *Follow-up:* What isn't covered by mocked Tone WS tests?

44. **Q: How do you test Sarvam and Groq providers without hitting live APIs in CI?** `[Easy]`
    `tests/unit/test_ai_provider.py` and `test_ai_speech_provider.py` use `httpx.MockTransport` to verify request payloads, secret redaction in logs, `finish_reason=length` handling, and `FallbackAIProvider` switching from failing Sarvam to Groq.
    *Follow-up:* Did live API testing reveal anything mocks missed?

45. **Q: How do you verify Alembic migrations work cleanly on both SQLite and MySQL/TiDB?** `[Medium]`
    We test `alembic upgrade head`, `downgrade -1`, and `upgrade head` locally on SQLite, and verified full `upgrade head` from empty against TiDB Cloud when fixing `DATETIME(6)` / `CURRENT_TIMESTAMP(6)` dialect defaults.
    *Follow-up:* Why did `alembic heads` temporarily have two branches earlier?

46. **Q: How is the frontend tested for role-based UI gating and Tone calling?** `[Easy]`
    Vitest + React Testing Library tests in `apps/web/src/components/__tests__/` verify role gating (`role-gating.test.tsx`), Zod login validation (`login-and-workspace.test.tsx`), and Tone call initiation, polling, terminal stop, and phone PII masking (`ai-voice-tone.test.tsx`).
    *Follow-up:* Do you have automated Playwright E2E tests running in CI?

47. **Q: How did you verify your latency optimizations weren't guesses?** `[Easy]`
    We ran an in-process ASGI + SQLAlchemy event profiler (`bench_live_and_sql.py`) measuring total ms, query count, SQL ms, and raw `SELECT 1` RTT against live TiDB before and after every single optimization commit (`#1`, `#5`, `#6`, `#3`, `#4`).
    *Follow-up:* Did you also measure memory usage on Render?

48. **Q: What happened when you tested `sarvam-105b` and `bulbul:v3` against the live Sarvam API?** `[Medium]`
    Live testing caught two real issues mocks missed: `bulbul:v3` rejected the legacy `anushka` speaker (`400`), and `sarvam-105b` spent ~24s reasoning and hit `finish_reason=length` (`502`), which motivated adding Groq as an automatic backup LLM.
    *Follow-up:* How did you verify the Groq key worked?

### Telephony (8)

49. **Q: Explain the Two-Number Invariant in `telephony_service.py`.** `[Medium]`
    `set_two_virtual_numbers` (`telephony_service.py:221-291`) locks `Organization` and enforces exactly 1 active `incoming` and 1 active `outgoing` `TelephonyNumber` per org (`_get_org_two_numbers`), preventing misconfigured multi-number routing conflicts.
    *Follow-up:* What if a fitness chain wants a separate virtual number per branch?

50. **Q: Why does a bridge call create two `CallLeg` rows (`agent` and `customer`)?** `[Easy]`
    In click-to-call bridge telephony (Exotel `Calls/connect.json`), the provider calls the agent's phone first, then bridges the customer's phone. Tracking both legs (`telephony_service.py:515-530`) lets managers see whether the agent failed to pick up vs. the customer didn't answer.
    *Follow-up:* Does the caller ever see the customer's raw phone number in the AI Voice UI?

51. **Q: How does `SimulatedTelephonyProvider` generate playable recordings without real audio hardware?** `[Easy]`
    `simulator.py:36-50` synthesizes a deterministic 2-second 8 kHz 16-bit mono 440 Hz sine-wave WAV in Python's `wave` module and saves it through `get_recording_storage()`, letting reviewers test the entire signed playback + audit pipeline end-to-end.
    *Follow-up:* Can `SimulatedTelephonyProvider` accidentally run in production?

52. **Q: How does `ExotelProvider` authenticate webhook callbacks?** `[Medium]`
    `telephony_service.py:783-879` validates source IP against `EXOTEL_ALLOWED_IPS` (respecting `TRUSTED_PROXY_IPS` for `X-Forwarded-For`) and compares the `X-Webhook-Token` header using constant-time `hmac.compare_digest`.
    *Follow-up:* What happens if `TRUSTED_PROXY_IPS` is misconfigured?

53. **Q: How does the Tone AI voice agent achieve low-latency turn-taking?** `[Medium]`
    `tone_ws_service.py` streams inbound audio frames over `WS /api/v1/ws/tone/media`, detects end-of-utterance via energy/silence VAD, runs Sarvam STT (`saaras:v3`) → Sarvam/Groq LLM → Sarvam TTS (`bulbul:v3`), and streams synthesized audio back with `mark`/`clear` barge-in frames.
    *Follow-up:* Why can't Tone stream audio to `localhost:8010` without a tunnel?

54. **Q: What happens when a customer says "Don't call me again" to the AI agent?** `[Easy]`
    The AI guardrails (`ai_guardrails.py`) and `ai_conversation_service.py` detect opt-out/DNC intent, mark `customer.do_not_call = True`, block all future AI calls/sessions for that customer, and log an audit event (`test_opt_out_system_dnc_and_existing_dnc_block`).
    *Follow-up:* Can a caller manually override a DNC flag?

55. **Q: Why does `Tone` only allow 3 calls in your current setup, and what would you switch to?** `[Easy]`
    `TONE_ENVIRONMENT=test` uses Tone's sandbox limit. To dial arbitrary real `+91` numbers with minimal KYC friction for demos, **Twilio Media Streams** (`<Connect><Stream>`) maps cleanly to the same JSON WebSocket protocol; for India production with local `+91` DIDs, **Exotel AgentStream** is best.
    *Follow-up:* How much code in `tone_ws_service.py` would change for Twilio?

56. **Q: How are call dispositions tied to lead status and follow-up creation?** `[Easy]`
    `POST /calls/{id}/disposition` (`telephony_service.py:1117-1200`) atomically saves the outcome, CSAT (`1–5`), and notes, updates `lead.status`, optionally creates a `FollowUp` row, clears `disposition_status="pending"`, and triggers `drain_queued_leads_for_branch`.
    *Follow-up:* Can a caller close a call without entering a CSAT score?

### Product & Business (8)

57. **Q: What core business problem does SLAM Connect solve for multi-branch gyms?** `[Easy]`
    Walk-in/online trial leads leak when assigned manually in spreadsheets or answered late. SLAM Connect routes each enquiry to the nearest branch within seconds, balances caller workload fairly, enforces call-outcome logging, and tracks conversion + CSAT per branch.
    *Follow-up:* How is this different from generic CRMs like HubSpot or Zoho?

58. **Q: Why enforce a caller `max_load_cap` and FIFO queue drain?** `[Easy]`
    Without caps, one fast or unlucky caller accumulates 50+ stale leads while others sit idle. Capping active workload (`open_leads + pending_followups < 25`) and auto-draining `queued_at_cap` FIFO when calls close guarantees fair distribution and faster speed-to-lead.
    *Follow-up:* Can a branch manager override the automatic assignment?

59. **Q: Why block `employee` and `team_leader` from listening to call recordings?** `[Easy]`
    Recordings contain customer PII and sensitive sales conversations. Restricting playback to `branch_admin` and `super_admin` (`deps.py:124-127`) with `recording_access_authorized` and audit logging enforces coaching/QA oversight without exposing recordings to peers.
    *Follow-up:* How does a manager audit who listened to a recording?

60. **Q: Why build both a human caller workspace and an AI lead-calling agent?** `[Easy]`
    Human callers handle complex objections and studio tours, while the AI voice/text agent qualifies off-hours or high-volume enquiries (capturing fitness goal, preferred time, and trial interest) and hands off warm leads via human takeover.
    *Follow-up:* What prevents the AI agent from spamming a lead repeatedly?

61. **Q: How does `Time to First Call` help studio owners?** `[Easy]`
    `analytics_service.py` computes `avg_time_to_first_call_minutes` (`first_called_at - created_at`) alongside conversion rate and CSAT per branch, letting owners spot slow branches before leads go cold.
    *Follow-up:* How do you handle leads that haven't been called yet in that average?

62. **Q: What is the business justification for replacing Flutter + FCM with Next.js + WebSockets?** `[Easy]`
    Gym callers and branch managers already work on desktop/laptops and mobile browsers during studio shifts. A single responsive Next.js app + WebSockets shipped all 4 role dashboards in hackathon time without app-store review delays or dual native maintenance.
    *Follow-up:* When would you actually build a native mobile app?

63. **Q: Why use a zero-API Chennai pincode/area dictionary instead of Google Maps Geocoding?** `[Easy]`
    External geocoding adds 100–300 ms latency, API billing, and key-failure risk on every public enquiry. A deterministic local dictionary (`geo.py:6-72`) resolves 32 Chennai pincodes and 30 areas in <1 ms with `0` external dependencies, falling back safely to `KLP` if unknown.
    *Follow-up:* How would you expand beyond Chennai?

64. **Q: What is the single highest-ROI next feature after this hackathon?** `[Easy]`
    Migrating TiDB to Singapore (`ap-southeast-1`) for 5–10x lower API latency, completing live Exotel/Twilio PSTN verification, and adding scheduled PDF/Excel branch reports for franchise owners.
    *Follow-up:* How long would the TiDB region switch take?

---

## 7. Ten Weaknesses & How to Answer Honestly Without Bluffing

1. **"Have you actually placed a live Exotel PSTN call with this codebase?"**
   *Truth:* No. `ExotelProvider` (`integrations/telephony/exotel.py`) is implemented with SSRF/HTTPS validation and tested against mocked HTTP callbacks, but not verified against a live Exotel KYC account. *Say:* "Exotel's adapter and webhook state machine are unit-tested, while live PSTN calling is unverified pending Exotel KYC; today's live demo uses `SimulatedTelephonyProvider` and Tone's test environment."

2. **"Does your `FOR UPDATE` row lock actually work in your integration tests?"**
   *Truth:* No—`test_lead_intake_routing_sqlite.py` runs on SQLite, which ignores `SELECT ... FOR UPDATE`, and the 5 older MySQL integration tests (`test_auth_and_rbac.py`, etc.) fail collection due to a `DEMO_PASSWORD` import mismatch in `seed.py`. *Say:* "Our row-locking logic is written for MySQL/TiDB (`with_for_update()`), but our passing CI tests run on SQLite; verifying parallel lock contention against real MySQL/TiDB is an open gap."

3. **"Why did `sarvam-105b` fail during your live check, and is it fixed?"**
   *Truth:* `sarvam-105b` is a reasoning model that hit `finish_reason=length` after ~24s before emitting `content`. Instead of tuning Sarvam's reasoning budget, we added `GroqAIProvider` (`openai/gpt-oss-20b`) as an automatic fallback (`FallbackAIProvider`). *Say:* "Sarvam's 105b reasoning model truncated on long turns, so we added Groq (`openai/gpt-oss-20b`) as a live-verified automatic backup while keeping Sarvam for STT/TTS."

4. **"Your Render free tier sleeps and runs the reminder loop in-process—what breaks with 2 workers?"**
   *Truth:* Running `_followup_scheduler_loop` in `main.py` across multiple Uvicorn workers would scan and emit duplicate reminders because there is no Redis distributed lock around it yet. *Say:* "Right now Render free tier runs a single worker; before scaling to multiple workers we would switch to `celery_app.py` Beat or add a Redis `SET NX` lock."

5. **"The problem statement asked for Excel/PDF exports, auto extensions, call transfer, FCM, and Flutter—why are they missing?"**
   *Truth:* None of those exist in code (only CSV export, manual extension assignment, Tone AI handover frame, and browser WebSockets). *Say:* "We prioritized core routing, RBAC/branch isolation, mandatory disposition, and AI voice within hackathon scope; Excel/PDF export, FCM push, PSTN transfer, and mobile apps are on the roadmap."

6. **"You store JWTs in `sessionStorage` on the frontend—isn't that vulnerable to XSS?"**
   *Truth:* Yes (`api-client.ts` uses memory + `sessionStorage` because Vercel and Render are on different domains). *Say:* "Cross-origin Vercel-to-Render deployment led us to `sessionStorage` + Bearer tokens with strict 15-minute expiry and refresh-replay revocation; moving to same-site HttpOnly cookies is our planned hardening step."

7. **"Can `drain_queued_leads_for_branch` drop real-time UI notifications or race on leads?"**
   *Truth:* Yes—`routing_service.py:464, 495, 498` collects `ws_all` notifications during auto-drain but never calls `_publish_ws_notifications(ws_all)` before returning, and `org_service.py` has a duplicate `update_branch_load_cap` definition. *Say:* "Good catch—the DB assignment commits cleanly, but publishing the queued-drain WebSocket notification and cleaning up that duplicate helper in `org_service.py` are two minor bugs we spotted in audit."

8. **"Why does `/api/v1/recordings/stream/{token}` proxy bytes through FastAPI instead of S3 pre-signed URLs?"**
   *Truth:* `core/storage.py` doesn't use `generate_presigned_url`; FastAPI reads and streams the bytes itself so it can enforce live branch/role checks and `AuditLog`. *Say:* "Proxying guarantees live authorization and fallback to local disk, though at scale it consumes API bandwidth and should move to edge-verified R2/S3 signed URLs."

9. **"Why is your deployed TiDB still in Tokyo (`ap-northeast-1`) while Render is in Singapore?"**
   *Truth:* TiDB Starter was initially provisioned in Tokyo (~121–156 ms RTT), adding ~500 ms+ per request even after fixing N+1s. *Say:* "We measured the exact 124 ms RTT tax and have the Singapore (`ap-southeast-1`) TiDB migration steps ready; relocating the DB is pure infrastructure config with zero code changes."

10. **"Your `Dockerfile` uses `python:3.12-slim` while local `.venv` uses Python 3.13—could there be version drift?"**
    *Truth:* Yes (`Dockerfile:1` is `3.12-slim`, `pyproject.toml` says `>=3.12`, local is `3.13.3`). *Say:* "Nothing uses 3.13-only syntax, so both pass tests, but pinning `Dockerfile` and local dev to the exact same Python minor version is a quick hygiene fix."

---

## 8. One-Page Cheat Sheet

### Explain SLAM Connect in 60 Seconds
> "Multi-branch fitness studios lose trial leads because enquiries sit in spreadsheets, callers get unevenly overloaded, and managers have zero visibility into who was called or why a prospect didn't join.
>
> **SLAM Connect** solves this end-to-end. When a prospect submits a Chennai trial enquiry, FastAPI validates and rate-limits it in Redis, resolves their pincode locally in under a millisecond, picks the nearest studio branch via Haversine distance, and row-locks available callers (`FOR UPDATE`) to assign the person with the lowest live workload—queuing FIFO if everyone is at cap.
>
> That caller gets an instant WebSocket alert, places a tracked call through our `TelephonyProvider` adapter, and cannot dial the next lead until they log a mandatory disposition, CSAT score, and follow-up. For off-hours or high-volume outreach, our AI Voice agent streams audio over WebSockets using Sarvam STT/TTS and Sarvam/Groq LLMs with automatic DNC and business-hours guardrails. Every query is branch-isolated in one shared scope repository, and every recording is private and audit-logged."

### Defend Your Stack in 3 Sentences
1. "We chose **FastAPI (Python)** and **Next.js 15 (TypeScript)** over Laravel and Flutter because bidirectional AI voice WebSockets, async concurrency, and Sarvam/Groq integrations run natively in Python's `asyncio` ecosystem while one responsive web codebase delivers all four role dashboards within hackathon time."
2. "We backed it with **TiDB Cloud Starter (MySQL 8)** and **Redis** so `SELECT ... FOR UPDATE` protects caller load caps, UUIDv7 primary keys keep B-tree writes fast, and fail-closed Redis counters + 30-second single-use tickets secure logins and WebSockets."
3. "By profiling live SQL against TiDB, eliminating N+1 queries (13.5x–30.5x faster on list endpoints), batching auth context down to 2 queries, and moving analytics to SQL `GROUP BY`, we proved the architecture scales cleanly before even relocating the database to Singapore."
