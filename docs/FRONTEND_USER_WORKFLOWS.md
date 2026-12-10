# MY CONNECT — Frontend Architecture & Role-by-Role User Workflows

> **Audience**: Frontend Engineer  
> **Scope**: Exact authentication rules, route architecture, data scoping, and top-to-bottom user journeys for all 4 roles (**Super Admin**, **Branch Admin**, **Team Leader**, **Employee**).

---

## 1. Why There Is No Public "User Register" Page (Enterprise Tenancy Model)

In MY CONNECT, **users do not self-register** into an existing company workspace:
- Every user belongs to exactly one `Organization` and (for non-Super-Admins) one `Branch`.
- Allowing public sign-up into `apex-enterprise` would expose internal CRM leads and customer phone numbers.
- **How users are created**:
  - **Super Admin** creates **Branch Admins**, **Team Leaders**, and **Employees** in `/team` (`POST /api/v1/users`).
  - **Branch Admin** creates **Team Leaders** and **Employees** within their own branch in `/team` (`POST /api/v1/users`).
- **Optional Future Flow (`/register` — Workspace Onboarding)**: If you add self-serve SaaS onboarding later, `/register` should **only** create a brand-new `Organization` + its first `Super Admin` (never join an existing org).

---

## 2. Seeded Login Credentials (Synthetic Demo Data)

Defined in `apps/api/app/db/seed.py` (`L26, L104–L248`).  
- **Organization Workspace Slug**: `apex-enterprise`  
- **Password (all seeded accounts)**: `DemoPass@123!`

| Role | Email | Branch / Scope | Extension | Recording Access |
| :--- | :--- | :--- | :--- | :--- |
| **Super Admin** | `superadmin@myconnect.demo` | Organization-wide | `—` | Allowed (`true`) |
| **Branch Admin (BLR)** | `blr.admin@myconnect.demo` | Bengaluru HQ (`BLR`) | `—` | Allowed (`true`) |
| **Branch Admin (BOM)** | `bom.admin@myconnect.demo` | Mumbai West (`BOM`) | `—` | Denied (`false`) |
| **Branch Admin (DEL)** | `del.admin@myconnect.demo` | Delhi NCR (`DEL`) | `—` | Denied (`false`) |
| **Team Leader (BLR)** | `blr.tl@myconnect.demo` | `BLR` — BLR Alpha Pod | `EXT-201` | Never Allowed |
| **Team Leader (BOM)** | `bom.tl@myconnect.demo` | `BOM` — BOM Enterprise Pod | `EXT-202` | Never Allowed |
| **Team Leader (DEL)** | `del.tl@myconnect.demo` | `DEL` — DEL Growth Pod | `EXT-203` | Never Allowed |
| **Employee 1 (BLR)** | `emp1.blr@myconnect.demo` | `BLR` — BLR Alpha Pod | `EXT-101` | Never Allowed |
| **Employee 2 (BLR)** | `emp2.blr@myconnect.demo` | `BLR` — BLR Alpha Pod | `EXT-102` | Never Allowed |
| **Employee 1 (BOM)** | `emp1.bom@myconnect.demo` | `BOM` — BOM Enterprise Pod | `EXT-103` | Never Allowed |
| **Employee 2 (BOM)** | `emp2.bom@myconnect.demo` | `BOM` — BOM Enterprise Pod | `EXT-104` | Never Allowed |
| **Employee 1 (DEL)** | `emp1.del@myconnect.demo` | `DEL` — DEL Growth Pod | `EXT-105` | Never Allowed |
| **Employee 2 (DEL)** | `emp2.del@myconnect.demo` | `DEL` — DEL Growth Pod | `EXT-106` | Never Allowed |

---

## 3. Frontend Architecture & Navigation Map

### Auth & Session Flow
1. User submits `/login` (`organization_slug`, `email`, `password`) -> `POST /api/v1/auth/login`.
2. Backend returns `access_token` (15m), `refresh_token` (7d), and `user` profile (`role`, `permissions[]`, `branch_id`, `recording_access_authorized`).
3. **Post-login landing route**:
   - `employee` -> `/workspace`
   - `super_admin`, `branch_admin`, `team_leader` -> `/dashboard`
4. **Token refresh**: `apiFetch` handles `401` with single-flight `POST /api/v1/auth/refresh` (refresh token rotation).
5. **WebSocket lifecycle**: `AppShell` requests a one-time ticket (`POST /api/v1/auth/ws-ticket`), opens `WS /api/v1/ws/events?ticket=...`, and distributes live events via `RealtimeContext`.
6. **Logout / Role switch**: Clears tokens, calls `POST /api/v1/auth/logout`, and clears the TanStack Query cache (`queryClient.clear()`) so previous tenant/role data never leaks on screen.

### Role-Based Route Access Matrix

| Route | Super Admin | Branch Admin | Team Leader | Employee |
| :--- | :---: | :---: | :---: | :---: |
| `/dashboard` | Org-wide KPIs | Branch KPIs | Team KPIs | Personal KPIs |
| `/workspace` | Allowed | Allowed | Allowed | **Primary Home** |
| `/leads` | All branches | Own branch | Team scope | Assigned leads only |
| `/customers/[id]` | Org timeline | Branch-scoped | Team-scoped | Assigned-scoped |
| `/calls` + audio | All + Playback* | Branch + Playback* | Team (No audio) | Own calls (No audio) |
| `/follow-ups` | All branches | Own branch | Team scope | Own follow-ups |
| `/analytics` + CSV | Org + Branch filter | Own branch | Team scope | Personal stats |
| `/team` | Create branches, users, teams | Create branch users & teams | View team | Hidden (`403`) |
| `/telephony` | **Full Access (2 numbers + Exotel)** | Hidden (`403`) | Hidden (`403`) | Hidden (`403`) |
| `/audit-logs` | **Full Access** | Hidden (`403`) | Hidden (`403`) | Hidden (`403`) |

*\*Playback additionally requires `user.recording_access_authorized === true`.*

---

## 4. Top-to-Bottom Workflows by Persona

### A. Super Admin Workflow (Organization Governance)
**Goal**: Configure central telephony once, structure branches/teams/staff, oversee consolidated CRM, analytics, and security audit logs.

1. **Login -> `/dashboard`**
   - Sees org-wide totals across all 3 branches, branch comparison table, incoming vs outgoing split, and conversion rate.
2. **Central Telephony Setup -> `/telephony`** *(Exclusive to Super Admin)*
   - Chooses provider (`simulator` or `exotel`), enters Exotel SID / API Key / Token / Webhook Token (masked after save; encrypted at rest via AES-256-GCM).
   - Configures **exactly 2 central virtual numbers**: 1 `incoming` (`+918040001000`) and 1 `outgoing` (`+918040002000`).
   - Runs **Health Check** (`POST /api/v1/telephony/health-check`).
3. **Branch & Staff Provisioning -> `/team`**
   - Creates branches (`POST /api/v1/branches`).
   - Creates Branch Admins, Team Leaders, and Employees (`POST /api/v1/users`) with org-unique extensions (`EXT-101`, etc.) and phone endpoints.
   - Controls who among Branch Admins has `recording_access_authorized`.
4. **Consolidated CRM & Imports -> `/leads`**
   - Filters leads by branch, status, or search; creates leads or runs the 3-step CSV/Excel import (`Preview` -> `Confirm`); assigns leads across branches.
5. **Calls & Recordings -> `/calls`**
   - Inspects call legs, webhook events, dispositions, and plays 60s short-lived recording streams.
6. **Analytics & Compliance -> `/analytics` & `/audit-logs`**
   - Filters by date range and branch, exports CSV, and audits sensitive events (`telephony.updated`, `recording.access_url_issued`, `user.created`).

---

### B. Branch Admin Workflow (Branch Operations & Quality)
**Goal**: Manage their single branch (`BLR`, `BOM`, or `DEL`), onboard branch agents, import & distribute leads, monitor conversion and call quality.

1. **Login -> `/dashboard`**
   - Sees only their branch's metrics (backend strips/ignores other branches).
2. **Team & Agent Setup -> `/team`**
   - Cannot create branches or touch `/telephony`.
   - Creates Team Leaders and Employees inside their own branch (`POST /api/v1/users`), creates teams, and assigns agents to teams.
3. **Lead Ingestion & Distribution -> `/leads`**
   - Imports CSV/Excel lead lists into their branch (`POST /api/v1/leads/imports/preview` -> `/confirm`).
   - Bulk-selects `New` leads and assigns/reassigns them to branch Team Leaders or Employees (`POST /api/v1/leads/assign`).
4. **Call Quality & Recording Review -> `/calls`**
   - Reviews branch calls and dispositions.
   - If `recording_access_authorized === true` (e.g., `blr.admin@myconnect.demo`), clicks **Load Recording** -> plays 60s signed audio stream.
   - If `recording_access_authorized === false` (e.g., `bom.admin@myconnect.demo`), recording player is hidden and API returns `403`.
5. **Follow-up SLA & Branch Reporting -> `/follow-ups` & `/analytics`**
   - Monitors `Due` / `Overdue` branch follow-ups, reassigns stalled follow-ups, and exports branch CSV reports.

---

### C. Team Leader Workflow (Pod Execution & Coaching)
**Goal**: Keep their assigned team/pod productive, balance lead workloads, and prevent overdue follow-ups.

1. **Login -> `/dashboard`**
   - Sees team-scoped call volume, lead funnel, and pending follow-ups.
2. **Pod Roster -> `/team`**
   - Views team members in their pod (read-only team visibility).
3. **Workload Balancing -> `/leads`**
   - Views team leads, creates manual leads, and reassigns leads among members of their team (`POST /api/v1/leads/assign`).
4. **Follow-up Oversight -> `/follow-ups`**
   - Tracks `Pending`, `Due`, and `Overdue` tasks for their pod; reassigns follow-ups if an agent is unavailable.
5. **Calling & Call Review -> `/workspace` & `/calls`**
   - Can place calls via `/workspace` (`EXT-201`) and inspect team call outcomes/dispositions in `/calls`.
   - **Strictly blocked from call recordings** (UI hidden, API returns `403`).

---

### D. Employee Workflow (High-Speed Mobile-First Calling Loop)
**Goal**: Work through assigned leads rapidly on desktop or mobile PWA with zero distractions.

```text
[1. Open /workspace]
        │
        ▼
[2. Select Assigned Lead] ──► (Optional: Open /customers/[id] for full history)
        │
        ▼
[3. Click "Call" (Phone-Bridge)] ──► POST /api/v1/calls/initiate (Caller ID = central outgoing ExoPhone)
        │
        ▼
[4. Call State Updates via WebSocket]
   queued ─► ringing ─► connected (live timer) ─► completed / busy / no_answer / failed
        │
        ├── If busy/no_answer/failed ──► Show "Retry Call" banner (not counted as connected)
        │
        └── If completed ──► [5. Mandatory Post-Call Disposition Panel auto-opens]
                                     │
                                     ├── Choose: Interested | Not Interested | Follow-up Required |
                                     │           Converted | Invalid Number | Call Back Later
                                     ├── Add conversation notes
                                     └── (Optional) Schedule follow-up (title + due date/time)
                                     │
                                     ▼
                             [6. Submit Disposition] ──► POST /api/v1/calls/{id}/disposition
                                     │
                                     ▼
                     Lead status + Timeline + Follow-ups + Analytics updated atomically
```

**Employee Guardrails**:
- Sees **only** leads, calls, and follow-ups assigned to them.
- **Never** sees `/team`, `/telephony`, `/audit-logs`, or any recording audio/URL (`403` enforced on backend).
- Receives real-time `call.ringing` and `followup.due` notifications via WebSocket in `AppShell` + `/follow-ups`.
