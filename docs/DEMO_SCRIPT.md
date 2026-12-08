# MY CONNECT — Hackathon Live Demonstration Script

> **Mode**: Deterministic Simulator Mode (`TELEPHONY_PROVIDER=simulator`, zero external carrier flakiness).

## Pre-Demo Verification
1. Ensure MySQL 8, Redis 7, and S3 storage are running (`docker compose up -d mysql redis s3`).
2. Ensure FastAPI (`http://localhost:8000`) and Next.js (`http://localhost:3000`) are running and seeded (`python -m app.db.seed`).

## 21-Step Live Walkthrough
1. **Login as Super Admin**: Navigate to `/login`, click `Super Admin` quick-fill (`superadmin@myconnect.demo` / `DemoPass@123!`), sign in.
2. **Organization Dashboard**: Show live KPI cards (Branches, Active Agents, Leads, Call Attempts vs Connected Calls, Conversion Rate, Follow-up SLA) and Branch Comparison chart.
3. **Three Branches**: Open `/team` -> highlight `Bengaluru HQ (BLR)`, `Mumbai West (BOM)`, `Delhi NCR (DEL)`.
4. **Central Telephony Two-Number Invariant**: Open `/telephony` -> show single central Exotel/Simulator configuration with **exact two virtual numbers** (`+918040001000` Incoming, `+918040002000` Outgoing).
5. **Branches Cannot Create Numbers**: Explain/show in `/team` that branch creation has zero telephony fields and `Branch Admin` sees Access Denied on `/telephony`.
6. **Unique Extensions**: Show employee directory (`EXT-101` .. `EXT-106`, `EXT-201` .. `EXT-203`) with E.164 phone endpoints.
7. **Import 100 Leads**: Open `/leads` -> `CSV / Excel Import` -> upload 100-row CSV -> show preview (valid/duplicate/formula-sanitized) -> `Confirm Import`.
8. **Assign Leads Across Branches**: Select leads -> choose employee -> click `Assign`.
9. **Sign Out & Login as Employee**: Sign out -> login as `emp1.blr@myconnect.demo` -> lands directly in mobile-optimized `/workspace`.
10. **Open Assigned Lead**: Select an assigned lead in the Lead Queue.
11. **Initiate Simulated Outgoing Call**: Click `Start Call` -> call bridges via central outgoing number `+918040002000`, status badge shows `ringing`.
12. **Real-Time Call Status Transitions**: Click `Simulate Answered` -> status transitions to `connected`, live duration timer starts ticking.
13. **End Call**: Click `End Call (Completed)` -> status becomes `completed`.
14. **Mandatory Disposition Prompt**: Highlight the automatically opened `Mandatory Post-Call Disposition` panel.
15. **Save Interested**: Select `Interested`, add brief notes.
16. **Schedule Follow-up**: Keep `Schedule follow-up reminder` checked, enter title & due time, click `Save Disposition & Update CRM`.
17. **Customer Interaction Timeline**: Click `Timeline` on the lead -> show unified chronological history (Call, Disposition, Follow-up, Lead Status update).
18. **Branch Admin Performance**: Sign out -> login as `blr.admin@myconnect.demo` -> show Bengaluru-only analytics & branch call history (including authorized recording playback!).
19. **Super Admin Consolidated Performance**: Sign out -> login as `superadmin@myconnect.demo` -> show organization-wide totals across all 3 branches.
20. **Employee Recording Access Denial**: Demonstrate in `/calls` (or API) that employees have no playback button and receive `403 Forbidden` even if calling `/api/v1/recordings/{call_id}/access-url` directly.
21. **Audit Logs**: Open `/audit-logs` as Super Admin -> show recorded events (`recording.accessed`, `lead.imported`, `telephony.numbers_updated`, `auth.login_success`).
