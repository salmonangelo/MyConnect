# MY CONNECT — Test Plan

## 1. Test Pyramid & Tools
- **Backend Unit & Integration Tests**: `pytest`, `pytest-asyncio`, `httpx.AsyncClient` against an isolated MySQL 8 test database (`myconnect_test`) + Redis test DB / fakeredis, with `pytest-cov` targeting >=80% backend coverage.
- **Frontend Unit/Component Tests**: Vitest + React Testing Library (`login`, `role nav`, `lead table`, `assignment`, `call workspace`, `disposition form`, `follow-up form`).
- **End-to-End Tests**: Playwright (`apps/web/e2e/full-workflow.spec.ts`) executing the full 20-step multi-role enterprise journey against running Next.js + FastAPI + MySQL 8 + Redis + MinIO.

## 2. Critical Security & Invariant Test Matrix
1. **Cross-Organization & Cross-Branch Isolation (IDOR)**:
   - Branch Admin A fetching Branch B's leads, calls, follow-ups, or analytics -> `403` / `404`.
   - Team Leader fetching another team's leads -> `403`.
   - Employee fetching unassigned lead or saving disposition on another employee's call -> `403`.
   - Client supplying `organization_id` or `branch_id` in POST/PATCH body -> ignored or rejected; server session determines ownership.
2. **Recording Confidentiality**:
   - Employee requesting `POST /recordings/{call_id}/access-url` (for own call or any call) -> `403 Forbidden`.
   - Team Leader requesting recording -> `403 Forbidden`.
   - Branch Admin *without* `recording_access_authorized` -> `403 Forbidden`.
   - Authorized Branch Admin requesting Branch B call recording -> `403 Forbidden`.
   - Authorized Admin requesting own branch recording -> `200 OK` + short-lived signed stream + `audit_logs` entry written.
3. **Two-Number & Telephony Configuration Invariant**:
   - Branch Admin / Team Leader / Employee hitting `PUT /telephony/config` or `PUT /telephony/numbers` -> `403 Forbidden`.
   - Super Admin trying to register 2 active incoming numbers or 3 numbers total -> `400/422` + DB constraint verified.
   - Super Admin trying to activate config with missing incoming or outgoing number -> `422`.
4. **Extension Uniqueness & E.164 Normalization**:
   - Duplicate extension within same org -> `409 Conflict`.
   - Same extension across different orgs -> allowed.
   - Invalid Indian/international phone numbers -> `422`.
5. **Webhook Security & Idempotency**:
   - Invalid webhook token -> `401/403`.
   - Duplicate `StatusCallback` for same `CallSid` and status -> `200 OK` idempotent, 1 `call_events` row, no duplicate `calls`.
   - Out-of-order `ringing` callback arriving after `completed` -> ignored/logged without regressing call state.
6. **CSV Formula Injection**:
   - Importing `=CMD|'/C calc'!A0` or `+SUM(1,2)` in lead name/notes -> neutralized/rejected.
   - Exporting CSV with leading `=`, `+`, `-`, `@` -> escaped with leading `'`.
7. **WebSocket Authorization**:
   - Missing/invalid/revoked JWT -> closed with `WS 1008`.
   - Branch A user never receives Branch B `call.ringing` or `lead.assigned` events.

