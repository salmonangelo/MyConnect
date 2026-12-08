# MY CONNECT — API Contracts (`/api/v1`)

## Conventions
- Base URL: `/api/v1`
- Auth: `Authorization: Bearer <access_token>` (plus HTTP-only or secure refresh rotation flow via `/auth/refresh`).
- Errors: Standard JSON `{ "detail": "...", "code": "..." }`.
- Pagination: `?page=1&page_size=25` returning `{ "items": [...], "total": N, "page": 1, "page_size": 25 }`.

## 1. Health & Auth
- `GET /health` -> `{ "status": "ok", "database": "ok", "redis": "ok" }`
- `POST /auth/login` -> `{ "email", "password", "organization_slug"? }` -> `{ "access_token", "refresh_token", "token_type": "bearer", "user": {...} }`
- `POST /auth/refresh` -> `{ "refresh_token" }` -> rotated `{ "access_token", "refresh_token" }`
- `POST /auth/logout` -> revokes current refresh session family
- `GET /auth/me` -> current user profile, role, permissions, branch, extension

## 2. Organization, Branches, Teams, Employees (`super_admin`, `branch_admin`, `team_leader`)
- `GET /organization` -> current org details
- `GET /branches` / `POST /branches` (`super_admin`) / `PATCH /branches/{branch_id}` (`super_admin`)
- `GET /teams` / `POST /teams` / `PATCH /teams/{team_id}` / `POST /teams/{team_id}/members`
- `GET /users` / `POST /users` / `PATCH /users/{user_id}` / `POST /users/{user_id}/deactivate` / `POST /users/{user_id}/activate`
- `GET /employees` / `PATCH /employees/{user_id}/extension` (enforces org-unique extension & E.164 phone)

## 3. Central Telephony Config (`super_admin` ONLY — branches get 403)
- `GET /telephony/config` -> masked Exotel config + provider mode + numbers (never returns encrypted secrets)
- `PUT /telephony/config` -> updates provider mode (`simulator` | `exotel`), Exotel region/SID/encrypted credentials, recording settings
- `PUT /telephony/numbers` -> transactionally configures the **exact two numbers** (`incoming` + `outgoing`), rejects >1 per direction or duplicate numbers
- `POST /telephony/health-check` -> runs `provider.health_check()` and records result + audit log

## 4. CRM: Customers, Leads & CSV Import
- `GET /customers` / `GET /customers/{customer_id}` / `GET /customers/{customer_id}/timeline`
- `GET /leads` (filters: `status`, `priority`, `branch_id` [super_admin only], `assigned_to_user_id`, `search`, `page`, `page_size`)
- `POST /leads` / `GET /leads/{lead_id}` / `PATCH /leads/{lead_id}`
- `POST /leads/assign` -> bulk/single assign or reassign within permitted scope
- `POST /leads/imports/preview` -> multipart `.csv`/`.xlsx` upload, returns detected headers, sample rows, duplicate check preview, formula-injection check
- `POST /leads/imports/confirm` -> executes validated import (sync for small <=500 rows or Celery async + progress polling)
- `GET /leads/imports/{import_id}` -> import job status + `import_errors`

## 5. Telephony Calls, Dispositions, Webhooks & Recordings
- `POST /calls/initiate` -> `{ "lead_id" }` -> validates scope & employee extension/phone, creates `calls` row, invokes `TelephonyProvider.initiate_outgoing_call()`, broadcasts `call.ringing`/`queued`
- `GET /calls` / `GET /calls/{call_id}` (includes `call_legs`, `call_events`, `disposition`, and `recording_available: bool` — NEVER recording URL for employees!)
- `POST /calls/{call_id}/disposition` -> `{ "disposition", "notes", "follow_up"?: { "title", "due_at", "notes" } }` -> validates call belongs to actor (or admin in scope), marks disposition completed, updates lead status & customer timeline
- `POST /calls/{call_id}/simulate-event` -> simulator-only endpoint (`ringing`, `connected`, `completed`, `busy`, `no_answer`, `failed`) for deterministic UI/E2E demos
- `POST /telephony/webhooks/simulator/incoming` -> triggers a simulated inbound call to central incoming number & routes to eligible employee
- `POST /telephony/webhooks/exotel/status` -> Exotel `StatusCallback` (JSON or form-data), validates webhook token/IP, deduplicates via `call_events`, enforces state transitions
- `GET /telephony/webhooks/exotel/incoming-route` -> Exotel Connect Applet dynamic URL, returns `text/plain` E.164 target number(s)
- `GET /telephony/webhooks/exotel/passthru` -> Exotel Passthru Applet handler (`200` / `302`)
- `POST /recordings/{call_id}/access-url` -> **Admin-only (`recordings:read` + `recording_access_authorized`)**. Employees always get `403`. Logs `audit_logs` and returns short-lived (`60s`) signed token URL `/api/v1/recordings/stream/{token}`.
- `GET /recordings/stream/{token}` -> verifies short-lived HMAC token & streams audio bytes from private MinIO/local storage (`Cache-Control: no-store`).

## 6. Follow-ups, Notifications, Analytics & Audit Logs
- `GET /follow-ups` / `POST /follow-ups` / `PATCH /follow-ups/{id}` / `POST /follow-ups/{id}/complete` / `POST /follow-ups/{id}/reassign`
- `GET /notifications` / `POST /notifications/{id}/read` / `POST /notifications/read-all`
- `GET /analytics/summary` (`?date_from=&date_to=&branch_id=`) -> role-scoped DB aggregations
- `GET /analytics/export` (`?date_from=&date_to=&branch_id=`) -> formula-safe CSV download
- `GET /audit-logs` (`super_admin` only)
- `WS /ws/events?token=<access_token>` -> authenticated WebSocket receiving scoped Redis Pub/Sub events.

