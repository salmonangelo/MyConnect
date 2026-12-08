# MY CONNECT — Master Implementation Plan

> Synthesized from `planner` and `architect` reviews, strictly aligned to the 24 required tables (+ `user_sessions`), 4 roles (`super_admin`, `branch_admin`, `team_leader`, `employee`), Next.js App Router PWA frontend, and FastAPI + MySQL 8 + Redis + Celery + MinIO backend.

## Execution Phases & Gates

- **Phase 0 (Done)**: Reconnaissance, Context7/Exotel verification, PRD, Architecture, Data Model, API Contracts, Security Spec, Exotel Integration Spec, Test Plan, Technical Decisions, `DESIGN.md`.
- **Phase 1 — Foundation**: Git init, monorepo structure, `docker-compose.yml` (`mysql:8.0`, `redis:7-alpine`, `minio`, `minio-init`, `api`, `celery-worker`, `celery-beat`, `web`), FastAPI app + `/api/v1/health`, SQLAlchemy 2.x models (all 24 required tables + `user_sessions`), async Alembic migration `0001_initial_schema`, Next.js 15 App Router scaffold + Tailwind + shadcn/ui tokens.
  - *Gate*: Docker stack healthy, Alembic migration runs cleanly on MySQL 8, healthcheck & initial schema tests pass.
- **Phase 2 — Identity, RBAC & Org Hierarchy**: Argon2id + JWT access/refresh family rotation, RBAC permissions & `ActorContext` scoping, Organizations, Branches, Teams, Team Members, Users, Employee Profiles (org-unique extensions, E.164 normalization), idempotent synthetic seed data (1 org, 3 branches, 1 super_admin, 3 branch_admins, 3 team_leaders, 6+ employees, 100+ leads, customers, calls, follow-ups).
  - *Gate*: Auth rotation, reuse-revocation, RBAC, extension uniqueness, and cross-branch/cross-org isolation tests pass.
- **Phase 3 — CRM & CSV/Excel Import**: Customer master, Leads CRUD/filters/search, scoped assignment/reassignment, Lead Activities timeline, 3-step CSV/Excel import (preview, duplicate detection, row errors, formula-injection protection, async/sync execution).
  - *Gate*: Lead lifecycle, duplicate detection, CSV formula sanitization, and branch scoping tests pass.
- **Phase 4 — Telephony Engine**: `TelephonyProvider` ABC, `ExotelProvider` (Voice v1 `/Calls/connect`, Connect Applet `text/plain`, Passthru, `StatusCallback`, Call Details), `SimulatedTelephonyProvider` (deterministic transitions + synthetic WAV audio to MinIO), AES-256-GCM credential encryption, Two-Number Invariant service + DB constraint, `calls`/`call_legs`/`call_events`/`call_recordings`/`call_dispositions`, webhook idempotency & state machine, admin-only 60s signed recording stream + audit logs.
  - *Gate*: Simulator call lifecycle, webhook idempotency, two-number invariant, and employee recording-denial tests pass.
- **Phase 5 — Follow-ups & Real-Time**: Follow-ups CRUD/overdue/complete/reassign, Celery Beat periodic reminder & overdue scanner, Notifications API, Redis Pub/Sub multiplexed WebSocket fan-out with single-use tickets & reconnect handling.
  - *Gate*: Follow-up reminder job and scoped WebSocket isolation tests pass.
- **Phase 6 — Analytics & Reporting**: Real SQL aggregations per role (`super_admin`, `branch_admin`, `team_leader`, `employee`), branch comparison, conversion rate calculation, date-range filters, formula-safe CSV export.
  - *Gate*: Analytics reconciliation & CSV export security tests pass.
- **Phase 7 — Next.js Frontend & PWA**: All 12 enterprise screens matching `DESIGN.md`, mobile-optimized Employee Calling Workspace, Recharts analytics, WebSocket live updates + polling fallback, `manifest.ts` + `sw.js` (static shell only, zero PII/API caching) + offline banner + frontend Vitest component tests.
  - *Gate*: `next typecheck`, `lint`, `vitest`, `next build` pass cleanly.
- **Phase 8 — Security Review & Verification**: Full Pytest suite (unit + integration + security + >=80% coverage), Playwright 20-step full-stack E2E test against live stack, ECC `code-reviewer` and `security-reviewer` passes, fix all release blockers.
  - *Gate*: All Pytest & Playwright tests green; test report documented.
- **Phase 9 — Demo & Canva Presentation**: Capture live app screenshots via Playwright, build 12-slide 16:9 Canva presentation via Canva MCP, inspect/verify slides, write `DEMO_SCRIPT.md` and final implementation report.
  - *Gate*: Reproducible demo + verified Canva presentation link.
