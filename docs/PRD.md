# MY CONNECT — Product Requirements Document (PRD)

## 1. Product Vision
MY CONNECT is a centralized, cloud-based Enterprise Telecalling ERP & CRM Platform built for multi-branch organizations. All branches share one centralized Exotel telephony configuration and **exactly two organization-wide virtual numbers** (one incoming ExoPhone, one outgoing ExoPhone), while maintaining strict branch-level data isolation, role-based access control (RBAC), real-time call lifecycle tracking, mandatory post-call dispositions, follow-up automation, and database-driven analytics.

## 2. Core Organizational Invariants
1. **Single Central Telephony Configuration per Organization**: Only `Super Admin` may configure Exotel credentials and the two virtual numbers. Branches can **never** create, view credentials for, or own telephony accounts or virtual numbers.
2. **Two-Number Invariant**: Each organization has **at most and exactly one active incoming virtual number** and **one active outgoing virtual number** when telephony is active. Attempting to activate a third number or second number of the same direction is rejected at both service and database constraint levels.
3. **Tenant & Branch Isolation**: Every record carries `organization_id` and (where scoped) `branch_id`, `team_id`, and `assigned_to_user_id`. All scope resolution comes strictly from the authenticated user's validated session — never from client-supplied IDs.
4. **Recording Confidentiality**: Employees (`employee`) must **never** retrieve, list signed URLs for, or play call recordings, even via direct ID guessing or URL manipulation. Only `super_admin` and `branch_admin` with explicit `recordings:read` permission (within their scope) can access short-lived signed recording links, and every access is written to `audit_logs`.
5. **Telephony Outcome vs. CRM Disposition**: Telephony call states (`queued`, `ringing`, `connected`, `completed`, `missed`, `busy`, `failed`, `no_answer`, `cancelled`) remain strictly separate from CRM dispositions (`Interested`, `Not Interested`, `Follow-up Required`, `Converted`, `Invalid Number`, `Call Back Later`).

## 3. Roles & Personas
| Role | Key | Scope | Primary Responsibilities |
| :--- | :--- | :--- | :--- |
| Super Admin | `super_admin` | Organization-wide | Manage branches, branch admins, teams, employees, extensions, central Exotel config & 2 virtual numbers, consolidated CRM & analytics, audit logs, authorized recordings. |
| Branch Admin | `branch_admin` | Single Branch | Manage teams & employees within branch, create extensions, import CSV/Excel leads, assign/reassign leads, monitor branch calls/follow-ups, branch analytics, authorized recordings. |
| Team Leader | `team_leader` | Assigned Team(s) | Manage assigned team members, monitor team leads & calls, assign/reassign leads within team scope, track pending/overdue follow-ups, team analytics. |
| Employee | `employee` | Personal / Assigned | Mobile-friendly PWA calling workspace, view assigned leads, initiate authorized outgoing calls, receive incoming call alerts, view customer timeline, submit mandatory post-call dispositions, manage follow-ups, view personal KPIs. Never accesses recordings. |

## 4. Functional Modules
- **Auth & RBAC**: Argon2id password hashing, JWT access tokens, rotating refresh tokens with reuse detection & revocation, account activation/deactivation, granular permission checks.
- **Organization, Branch, Team & Employee Management**: Multi-branch hierarchy, unique E.164 employee phone endpoints, unique organization-scoped extensions.
- **Centralized CRM & Lead Management**: Organization-level customer master (E.164 normalized), branch-scoped leads, priority & status lifecycle (`New`, `Assigned`, `Contacted`, `Interested`, `Not Interested`, `Follow-up`, `Converted`, `Lost`), CSV/Excel bulk import with preview, duplicate detection, row-level errors, and spreadsheet formula-injection protection.
- **Telephony Engine (`TelephonyProvider`)**:
  - `SimulatedTelephonyProvider`: Deterministic local/demo engine supporting outgoing call lifecycle (`queued` -> `ringing` -> `connected` -> `completed`/`busy`/`no_answer`/`failed`), incoming call simulation, and simulated private audio recording storage.
  - `ExotelProvider`: Exotel Programmable Voice v1 (`/v1/Accounts/{sid}/Calls/connect`), Connect Applet `text/plain` routing response, Passthru handling, `StatusCallback` idempotent ingestion, call details sync, and authenticated recording retrieval.
- **Follow-ups & Background Jobs**: Celery + Redis worker & beat scheduler for follow-up status transitions (`Pending` -> `Due` -> `Overdue`), reminder notifications, and async CSV imports.
- **Real-Time WebSockets**: Authenticated WebSocket server backed by Redis Pub/Sub delivering scoped events (`call.ringing`, `call.answered`, `call.completed`, `call.failed`, `call.missed`, `lead.assigned`, `followup.created`, `followup.due`, `notification.created`) with reconnect + polling fallback.
- **Analytics & CSV Exports**: Real SQL aggregations per role with date-range filtering, branch comparisons, documented conversion rate formula (`converted_leads / eligible_leads`, excluding `Invalid Number` / deleted), and formula-safe CSV export.
- **PWA Employee Workspace**: Installable Next.js PWA (`manifest.ts`, `sw.js` caching static shell only—never CRM data, tokens, or recordings), offline connectivity banner, mobile-first dialer & disposition drawer.

## 5. Non-Functional Requirements
- MySQL 8 as sole relational database via SQLAlchemy 2.x + Alembic.
- FastAPI as sole backend framework.
- UTC timestamps persisted in DB; localized in frontend.
- Minimum 80% backend test coverage on core logic; full Playwright 20-step E2E verification.

