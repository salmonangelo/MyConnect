# MY CONNECT — Security & Authorization Specification

## 1. Authentication & Session Security
- **Password Hashing**: Argon2id (`argon2-cffi` / `pwdlib[argon2]`) with strong memory/time parameters. Raw passwords are never logged or stored.
- **JWT Access + Rotating Refresh Tokens**:
  - Short-lived Access Token (`15m`, HS256/RS256 signed with `JWT_SECRET_KEY`) carrying `sub` (user_id), `org_id`, `branch_id`, `role`, `jti`, and `token_version`.
  - Long-lived Refresh Token (`7d`) stored as a SHA-256 hash in `user_sessions` (or Redis + DB) with `family_id` for **refresh token rotation**. Presenting an already-rotated refresh token immediately revokes the entire token family!
  - Account deactivation (`is_active = False`) increments `token_version` and revokes active sessions; `get_current_user` verifies `user.is_active` and `token_version` on every request and WebSocket connection.

## 2. Permission Matrix & Tenant Scoping
| Permission Key | Super Admin | Branch Admin | Team Leader | Employee |
| :--- | :---: | :---: | :---: | :---: |
| `org:read` / `org:manage` | Yes | Read own | Read own | Read own |
| `branches:create` / `branches:update` | Yes | No | No | No |
| `branches:read` | All in org | Own branch | Own branch | Own branch |
| `telephony:config_read` / `telephony:config_write` | Yes | **DENY** | **DENY** | **DENY** |
| `users:manage` | Org-wide | Branch-wide (TL & Emp) | View team | Self profile |
| `teams:manage` | Org-wide | Branch-wide | Own team view | Own team view |
| `extensions:manage` | Org-wide | Branch-wide | **DENY** | **DENY** |
| `leads:import` | Org-wide | Branch-wide | **DENY** | **DENY** |
| `leads:create` / `leads:assign` | Org-wide | Branch-wide | Team-wide | **DENY** (create self opt) |
| `leads:read` / `leads:update` | Org-wide | Branch-wide | Team-wide | Assigned only |
| `calls:initiate` | Yes | Yes (branch) | Yes (team) | Assigned leads only |
| `calls:read` | Org-wide | Branch-wide | Team-wide | Own calls only |
| `dispositions:write` | Org-wide | Branch-wide | Team-wide | Own calls only |
| `recordings:read` | Explicit grant | Explicit grant (branch) | **DENY** | **NEVER** |
| `followups:manage` | Org-wide | Branch-wide | Team-wide | Own follow-ups |
| `analytics:read` | Org-wide | Branch-wide | Team-wide | Personal |
| `audit_logs:read` | Org-wide | **DENY** | **DENY** | **DENY** |

- **Zero Client Trust**: Request payloads or query strings cannot override `organization_id`, `branch_id`, or `actor_user_id`. Cross-branch or cross-org record IDs always return `403` or `404` consistently without leaking existence across organizations.
- **Explicit Recording Guard**: Even if a role-permission row were misconfigured, `employee` and `team_leader` are hard-blocked in the `RecordingAuthorizationService` so an employee can never retrieve recording metadata or signed URLs.

## 3. Data Protection & Input/File Security
- **Exotel Credentials**: Encrypted at rest using Fernet (`cryptography.fernet`) keyed from `TELEPHONY_ENCRYPTION_KEY`. Masked (`****1234`) or omitted in all API responses and logs.
- **CSV Formula Injection Protection**:
  - On **CSV import**: reject or neutralize cells starting with `=`, `+`, `-`, `@`, `\t`, `\r` (except valid E.164 `+` phone numbers in the phone column, which are strictly validated against E.164 regex!).
  - On **CSV export**: prefix any string cell starting with `=`, `+`, `-`, `@`, `\t`, `\r` with a leading single quote `'` (unless numeric/safe phone export policy) or sanitize before serialization.
- **File Upload Validation**: Check extension (`.csv`, `.xlsx`), MIME signature, max size (`5MB`), and row count cap (`10,000` rows per batch).
- **Rate Limiting**: Redis sliding-window rate limiter on `/auth/login`, `/auth/refresh`, `/calls/initiate`, and webhook endpoints.
- **Sensitive-Data-Safe Logging**: Structured JSON logger redacting `password`, `token`, `authorization`, `api_key`, `api_token`, `secret`, `recording_url`.
- **PWA Offline Safety**: Service worker caches ONLY static Next.js build assets (`/_next/static/*`, `/icons/*`, `/offline`). All `/api/*`, auth headers, CRM data, and recordings use `NetworkOnly` and are never cached offline.

