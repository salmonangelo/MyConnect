# Design System: MY CONNECT Enterprise Telecalling ERP & CRM

> Synthesized semantic design system (replacing unavailable Stitch MCP connection; structured per `design-md` + `shadcn/ui` + Enterprise SaaS Precision UI).

## 1. Visual Theme & Atmosphere
- **Aesthetic Philosophy**: *High-Precision Enterprise Operational Cockpit*. Calm, legible, utilitarian clarity designed for telecalling operators who spend 8 hours a day scanning lead queues, triggering rapid calls, and logging dispositions, alongside executive clarity for Branch Admins and Super Admins.
- **Density & Contrast**: Structured, crisp light-first surface hierarchy (warm-cool neutral slate canvas with pure white interactive surfaces) paired with a high-contrast deep midnight navy navigation rail. Zero decorative gradients, zero emoji icons, zero oversized vanity cards.
- **Iconography**: Single unified crisp stroke icon family (`lucide-react` / `@tabler/icons-react` standardized at `1.75px` stroke width across shadcn/ui components; no mixed icon sets, no emojis).

## 2. Color Palette & Semantic Roles
- **Canvas Background (`--background`)**: Cool Mist Slate (`#F8FAFC`) — reduces eye strain during long call shifts.
- **Elevated Card Surface (`--card`)**: Crisp Pure White (`#FFFFFF`) with subtle hairline border (`#E2E8F0`).
- **Sidebar / Rail Surface**: Deep Ink Slate (`#0F172A`) with muted slate rail text (`#94A3B8`) and crisp white active state (`#FFFFFF`).
- **Primary Brand Accent (`--primary`)**: Enterprise Cobalt (`#1D4ED8`, hover `#1E40AF`) — reserved strictly for primary CTAs (`Initiate Call`, `Save Disposition`, `Import Leads`, `Create Branch`).
- **Primary Ink (`--foreground`)**: Charcoal Slate (`#0F172A`), Secondary Ink (`#475569`), Muted Meta (`#64748B`).
- **Semantic Telephony & CRM Status Tokens**:
  - **Connected / Converted / Active**: Emerald Signal (`#059669` text on `#ECFDF5` tint, `#A7F3D0` border)
  - **Ringing / Queued / Follow-up Due**: Amber Pulse (`#D97706` text on `#FFFBEB` tint, `#FDE68A` border)
  - **Missed / Overdue / Failed / Access Denied**: Crimson Alert (`#DC2626` text on `#FEF2F2` tint, `#FECACA` border)
  - **Interested / In Progress**: Cobalt Info (`#2563EB` text on `#EFF6FF` tint, `#BFDBFE` border)
  - **Neutral / Not Interested / Closed**: Cool Ash (`#475569` text on `#F1F5F9` tint, `#CBD5E1` border)

## 3. Typography Rules
- **Primary Sans**: `Plus Jakarta Sans` (via `next/font/google`) — crisp geometric legibility for dashboards, forms, and lead tables.
- **Monospace / Telemetry**: `JetBrains Mono` (via `next/font/google`) — strictly for E.164 phone numbers, employee extensions (`EXT-101`), live call timers (`00:04:12`), provider Call SIDs, and audit IDs (`tabular-nums`).
- **Scale**:
  - Page Title: `24px` (`1.5rem`), `font-semibold`, `tracking-tight`, `#0F172A`
  - Section Header: `16px` (`1rem`), `font-semibold`, `#0F172A`
  - KPI Metric Value: `28px` (`1.75rem`), `font-bold`, `tabular-nums`
  - Table / Form Body: `14px` (`0.875rem`), `leading-5`
  - Micro Labels / Badges: `12px` (`0.75rem`), `font-medium`

## 4. Component Stylings (shadcn/ui Base)
- **Corner Radius Scale**: Unified `8px` (`rounded-lg`) for cards/panels, `6px` (`rounded-md`) for inputs/buttons/table wrappers, `9999px` (`rounded-full`) strictly for compact status pills and live call indicator dots.
- **Cards & Tables**: Flat white surfaces with `1px solid #E2E8F0` hairlines and whisper-soft `0 1px 2px rgba(15, 23, 42, 0.04)` elevation. Tables use sticky headers (`#F8FAFC`), `12px` uppercase muted column labels, `44px` comfortable row height, and explicit tabular numeric alignment.
- **Buttons**: Tactile single-line labels (`whitespace-nowrap`), `active:scale-[0.98]`, WCAG AA contrast verified (`#FFFFFF` on `#1D4ED8`, `#0F172A` on `#F1F5F9`).
- **Forms**: Labels always above inputs (`gap-1.5`), explicit helper/error messages below inputs, Zod-validated inline feedback.
- **Active Call Bar / Drawer**: Persistent, high-visibility telephony status bar in the Employee Calling Workspace showing live WebSocket connection status, call timer, simulated/Exotel provider badge, and mandatory post-call Disposition Modal upon disconnect.

## 5. Responsive & Mobile Employee Workspace
- **Desktop (`>= 1024px`)**: Fixed `240px` left navigation rail + `64px` top header bar (role badge, branch context, WebSocket live pill, notifications bell, user menu) + fluid `max-w-[1440px]` workspace.
- **Mobile Employee Workspace (`< 768px`)**: Bottom sticky 4-tab navigation (`Dial Queue`, `Leads`, `Follow-ups`, `My Stats`), single-tap E.164 call trigger, large `48px` minimum touch targets for call controls and disposition chips, and offline-shell indicator banner.

## 6. 12 Core Screen Blueprints
1. **Super Admin Dashboard**: 4 org KPIs + Branch Comparison bar chart + Live Call Outcome breakdown + Central Two-Number status pill + Recent Audit Feed.
2. **Branch Admin Dashboard**: Branch KPIs + Employee Leaderboard table + Follow-up SLA status + Lead funnel chart.
3. **Team Leader Dashboard**: Team call volume + Team lead pipeline + Pending/Overdue follow-up queue + Member activity table.
4. **Employee Calling Workspace (Mobile-Optimized)**: Assigned Lead Queue + Instant Customer Context Card + Live Call Bridge Control Bar (with Simulator Event Controls in Simulator Mode) + Mandatory Post-Call Disposition & Follow-up Drawer.
5. **CRM Lead Management**: Filterable/searchable paginated table, branch/status/priority facets, bulk assignment bar, and 3-step CSV/Excel Import Wizard (Upload -> Column Map & Preview -> Validation/Duplicates & Confirm).
6. **Customer Detail & Interaction Timeline**: Customer master header + E.164 contact + chronological timeline unifying calls, dispositions, lead notes, and follow-ups.
7. **Call History & Call Detail**: Direction/outcome filters, Call Legs inspector, raw/normalized Call Events log, and gated Recording Player (visible only to authorized Super Admin / Branch Admin; strictly hidden & API-blocked for Employees).
8. **Follow-up Management**: Overdue / Due Today / Upcoming tabs, quick complete/reschedule/reassign actions.
9. **Analytics & Reporting**: Date range picker, Role-scoped Recharts visualizations (Inbound vs Outbound, Outcome distribution, Conversion funnel, Branch/Employee comparison), and CSV Export.
10. **Telephony Configuration (Super Admin Only)**: Central Exotel Account Config (Region, SID, masked Key/Token, Provider Mode toggle `Simulator` vs `Exotel`, Test Connection) + **Strict Two-Number Registry** (`Incoming ExoPhone` slot + `Outgoing ExoPhone` slot with invariant enforcement).
11. **Employee & Team Management**: Branch/Team/User creation, unique Org Extension assignment (`EXT-xxx`), verified E.164 agent phone endpoint, and activation/deactivation toggle.
12. **Audit Logs (Super Admin Only)**: Immutable filterable security & administrative audit trail (`recording.accessed`, `telephony.updated`, `user.deactivated`, `lead.imported`, `auth.login_failed`).

