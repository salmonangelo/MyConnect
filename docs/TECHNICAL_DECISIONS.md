# MY CONNECT — Technical Decisions & Documentation Log

## 1. Documentation Sources Verified
| Area | Source / Tool | Verified Facts & Impact |
| :--- | :--- | :--- |
| FastAPI WebSockets | Context7 (`/websites/fastapi_tiangolo`) | Use `Depends`, `Query`, `Cookie`, `WebSocketException(code=status.WS_1008_POLICY_VIOLATION)` for authenticating WebSocket handshakes before `await websocket.accept()`. |
| SQLAlchemy 2.x & MySQL 8 | Context7 (`/websites/sqlalchemy_en_20_orm`) | Use `DeclarativeBase` + `AsyncAttrs`, `Mapped[]` / `mapped_column()`, `create_async_engine` (`mysql+asyncmy://`), and `async_sessionmaker(expire_on_commit=False)`. Set explicit `VARCHAR` lengths for MySQL 8 string columns. |
| Alembic Async | Context7 (`/websites/alembic_sqlalchemy_en`) | Bootstrap `env.py` using `async_engine_from_config` and `connection.run_sync(do_run_migrations)`. |
| Next.js App Router PWA | Context7 (`/vercel/next.js`) | Implement `app/manifest.ts` returning `MetadataRoute.Manifest`, serve `public/sw.js` with `Cache-Control: no-cache, no-store, must-revalidate` and strict security headers in `next.config.ts`. Never cache API responses, auth cookies/tokens, CRM records, or recordings in the service worker. |
| Celery + Redis | Context7 (`/websites/celeryq_dev_en_stable`) | Configure `broker_url` / `result_backend` via Redis and `app.conf.beat_schedule` with `UTC` timezone for periodic follow-up due/overdue checks. |
| Playwright E2E | Context7 (`/websites/playwright_dev`) | Configure `playwright.config.ts` with `baseURL` and `webServer` / Docker Compose services for deterministic full-stack E2E tests. |
| Exotel Programmable Voice v1 | Web Search (`developer.exotel.com`) | Outgoing bridge: `POST https://{api_host}/v1/Accounts/{account_sid}/Calls/connect` (`api.exotel.com` Singapore or `api.in.exotel.com` Mumbai) using HTTP Basic Auth (`API_KEY:API_TOKEN`) with `From`, `To`, `CallerId`, `Record=true`, `StatusCallback`, `StatusCallbackContentType=application/json`, `CustomField`. Call details: `GET /v1/Accounts/{account_sid}/Calls/{CallSid}.json?details=true`. Connect Applet dynamic routing MUST return `200 OK` with `Content-Type: text/plain` and comma-separated E.164 numbers (NOT JSON). |
| Exotel Webhook Security | Web Search (`developer.exotel.com`) | `X-Exotel-Signature` is documented for WhatsApp messaging webhooks, NOT standard Voice v1 `StatusCallback`. Therefore, Voice callbacks MUST NOT rely solely on an unverified HMAC header; instead we use a per-org secret webhook token in the callback URL/header, optional IP allowlist (`EXOTEL_ALLOWED_IPS`), `CustomField` signed correlation ID, and `call_events` deduplication. |

## 2. Environment Tooling Adjustments
| Tool / Requirement | Status in Environment | Documented Engineering Decision |
| :--- | :--- | :--- |
| **Stitch MCP** | Not installed/connected in current workspace MCP registry (`mcp_config.json`). | Synthesized `DESIGN.md` directly following the Stitch `design-md` semantic design system specification paired with `shadcn/ui` tokens, `design-taste-frontend`, and enterprise SaaS visual standards before generating frontend components. |
| **Canva MCP** | Connected (`canva`, account authenticated). | Will be used in Phase 9 after application verification and screenshot capture to build the 12-slide 16:9 presentation. |
| **S3-Compatible Object Storage** | Local Docker environment. | Use **MinIO** in `docker-compose.yml` (S3-compatible private bucket `myconnect-recordings` with short-lived pre-signed GET URLs) plus an encrypted/private local filesystem fallback for unit tests. |
| **MySQL 8 Driver** | Python 3.13 + FastAPI async. | Use `asyncmy` for FastAPI async engine and `pymysql` for sync Celery tasks/scripts where needed, avoiding `mysqlclient` C-build issues on Windows/Docker. |
| **Exotel Credentials** | Not supplied in local environment. | Default `TELEPHONY_PROVIDER=simulator` using `SimulatedTelephonyProvider` for deterministic demos and automated tests. Real `ExotelProvider` is fully implemented behind the `TelephonyProvider` interface and activates via environment/encrypted DB config without altering CRM logic; live Exotel network calls are marked **unverified against a live Exotel account** until credentials are supplied. |

## 3. Monorepo & Engineering Decisions
- **Monorepo Layout**: Follows the requested `apps/web`, `apps/api`, `docs/`, `infra/` structure at the repository root (`c:\Users\Asus\Desktop\Projects\Isaii_Hackathon`).
- **Conversion Rate Definition**: `converted_leads / eligible_leads * 100`, where `eligible_leads` = total leads in scope with status not in (`Invalid Number` / deleted). Connected call rate = `completed_connected_calls / total_calls * 100` (kept strictly separate from total call attempts).
- **Two-Number Invariant Enforcement**: In addition to transactional service locking (`SELECT ... FOR UPDATE` on `telephony_configs`), `telephony_numbers` enforces a generated/maintained `active_slot` column (`UNIQUE(organization_id, active_slot)` where `active_slot` is `'incoming'` or `'outgoing'` when `is_active = 1` and `NULL` when `is_active = 0`) so MySQL 8 natively rejects a second active incoming or outgoing number at the database constraint level!

