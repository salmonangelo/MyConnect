# MY CONNECT — Exotel Telephony Integration Specification

## 1. Provider Abstraction (`TelephonyProvider`)
CRM, lead management, follow-up, and analytics services **never** import Exotel HTTP clients directly. All telephony operations go through `app/integrations/telephony/base.py`:

- `initiate_outgoing_call(request: OutgoingCallRequest) -> ProviderCallResult`
- `configure_or_resolve_incoming_route(request: IncomingRouteRequest) -> IncomingRouteResolution`
- `get_call_details(provider_call_id: str) -> ProviderCallDetails`
- `process_status_callback(payload: dict, headers: dict, query_params: dict) -> NormalizedCallEvent`
- `get_recording_reference(provider_call_id: str, recording_url: str | None) -> RecordingFetchResult`
- `health_check() -> ProviderHealth`

Two concrete implementations exist:
1. **`SimulatedTelephonyProvider`** (`simulator.py`): Deterministic telephony engine for local dev, automated tests, and live hackathon demos. Supports simulated call initiation, state progression triggers (`ringing` -> `connected` -> `completed` / `busy` / `no_answer` / `failed`), simulated incoming call webhook generation, and storing a synthetic WAV/MP3 audio sample in private MinIO/local storage so admin recording playback works end-to-end.
2. **`ExotelProvider`** (`exotel.py`): Production HTTP client targeting Exotel Programmable Voice v1.

## 2. Verified Exotel Programmable Voice v1 Contract
Based on official `developer.exotel.com` documentation:
- **Regional Hosts**:
  - Mumbai (India): `https://api.in.exotel.com`
  - Singapore: `https://api.exotel.com`
- **Authentication**: HTTP Basic Auth (`API_KEY:API_TOKEN`), encrypted at rest in `telephony_configs` via Fernet (`TELEPHONY_ENCRYPTION_KEY`) and never returned in API responses.
- **Outgoing Agent-Customer Bridge**:
  - Endpoint: `POST /v1/Accounts/{account_sid}/Calls/connect`
  - Form Fields:
    - `From`: Employee's verified E.164 phone endpoint
    - `To`: Customer's normalized E.164 phone number
    - `CallerId`: Organization's single active **outgoing** central ExoPhone (never a branch number)
    - `Record`: `"true"` when recording is enabled
    - `RecordingChannels`: `"dual"` (or `"single"`)
    - `StatusCallback`: `{PUBLIC_BASE_URL}/api/v1/telephony/webhooks/exotel/status?token={org_webhook_token}`
    - `StatusCallbackContentType`: `"application/json"`
    - `CustomField`: Signed correlation string (`call:{uuid}:sig:{hmac8}`)
- **Call Details Lookup**:
  - Endpoint: `GET /v1/Accounts/{account_sid}/Calls/{CallSid}.json?details=true`
- **Incoming Call Flow (Exotel Dashboard Setup)**:
  - Central **incoming** ExoPhone points to an Exotel Flow containing:
    1. Greeting / Recording-consent announcement ("This call may be recorded for quality and training purposes.")
    2. **Connect Applet (Dynamic URL)** -> `GET /api/v1/telephony/webhooks/exotel/incoming-route?token={org_webhook_token}`
       - Returns `200 OK` with `Content-Type: text/plain` and body containing E.164 target employee endpoint(s) (e.g. `+919876543210`), or fallback number / `""` if no employee is available or outside business hours.
    3. **Passthru Applet** (fallback / missed / after-hours logging) -> `GET /api/v1/telephony/webhooks/exotel/passthru?token={org_webhook_token}`
       - Returns `200 OK` (Choice A) when routed or `302 Found` (Choice B) to send to fallback voicemail/IVR message.
- **Unverified / Beta Features**:
  - Exotel Contact Center Management (CCM v3) APIs are documented as beta/account-gated and are **not** assumed available. Standard Voice v1 `/Calls/connect` + Connect/Passthru applets are used with safe fallbacks.
  - Real Exotel live account connectivity is marked **unverified in this environment** due to absence of live Exotel account credentials; all contract mapping is verified against official docs and covered by mocked HTTP tests + simulator parity.

## 3. Webhook Security, Replay & Out-of-Order Protection
Because Exotel Voice v1 `StatusCallback` does not guarantee an `X-Exotel-Signature` header (unlike Exotel Messaging/WhatsApp webhooks), MY CONNECT protects webhook endpoints with:
1. **Per-Organization Secret Webhook Token**: Validated via `hmac.compare_digest` from `?token=` or `X-Webhook-Token` (stored hashed/encrypted on `telephony_configs`).
2. **Optional IP Allowlist**: If `EXOTEL_ALLOWED_IPS` is configured, requests outside those CIDRs are rejected with `403 Forbidden`.
3. **Correlation Validation**: Outgoing callbacks must match an existing `calls.id` / `provider_call_id` (and `CustomField` signature when present); incoming callbacks must match the organization's active incoming virtual number.
4. **Idempotent Deduplication**: Every event computes `event_dedup_key = sha256(provider_call_id + ":" + raw_status + ":" + event_timestamp + ":" + leg)`. `call_events.dedup_key` is `UNIQUE`, so duplicate webhook deliveries return `200 OK` idempotently without duplicating calls or overwriting newer state.
5. **Monotonic State Machine**: Terminal states (`completed`, `missed`, `busy`, `failed`, `no_answer`, `cancelled`) cannot regress to `queued` or `ringing` if an out-of-order callback arrives late.

## 4. Call State Machine & Disposition Rules
- **Valid States**: `queued`, `ringing`, `connected`, `completed`, `missed`, `busy`, `failed`, `no_answer`, `cancelled`.
- **Mandatory Post-Call Disposition**: Employee-handled calls reaching `completed` remain `disposition_pending = True` until the assigned employee submits one of: `Interested`, `Not Interested`, `Follow-up Required`, `Converted`, `Invalid Number`, `Call Back Later`.
- **Failed / Busy / No Answer**: Marked `disposition_required = False` with one-click Retry Call or Schedule Follow-up actions, never counted as connected conversations.

## 5. Recording Confidentiality & Storage
- In `ExotelProvider`, when `RecordingUrl` arrives in callback, a Celery background job downloads the audio using Exotel Basic Auth and uploads it to private S3/MinIO (`myconnect-recordings/{org_id}/{call_id}.mp3`), storing only the internal object key in `call_recordings`—never exposing raw Exotel URLs or permanent S3 URLs to the frontend.
- In `SimulatedTelephonyProvider`, a synthetic WAV/MP3 tone artifact is stored in the same private MinIO bucket (or private local fallback in unit tests).
- Only `super_admin` and `branch_admin` with `recordings:read` (verified within branch/org scope) can request `POST /api/v1/recordings/{call_id}/access-url`, which generates a 60-second signed proxy/presigned URL and logs an `audit_logs` entry (`recording.accessed`). Employees always receive `403 Forbidden`.

