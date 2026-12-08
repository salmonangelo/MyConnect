# MY CONNECT — Database Schema & Data Model (MySQL 8)

## 1. Engine & Conventions
- **Database**: MySQL 8.0 (`utf8mb4_0900_ai_ci`, InnoDB).
- **Primary Keys**: `CHAR(36)` UUID strings (sequential time-ordered UUIDv7 helper `new_uuid()` to avoid InnoDB B-tree page fragmentation while keeping URLs non-sequential).
- **Timestamps**: `DATETIME(6)` stored in UTC (`server_default=func.now()`, `onupdate=func.now()`, MySQL connection `time_zone='+00:00'`).
- **Phone Numbers**: Normalized E.164 `VARCHAR(20)` (e.g., `+919876543210`).
- **Tenancy**: Every tenant-owned table includes `organization_id CHAR(36) NOT NULL` with enforced `FOREIGN KEY`. Branch-scoped tables include `branch_id CHAR(36)`. All ORM relationships configure `lazy="raise"` so async code never triggers implicit lazy-loading.

## 2. Tables Overview (24 Core Tables + `user_sessions`)

### Identity, RBAC & Organization
1. **`organizations`**: `id`, `name`, `slug` (UNIQUE), `timezone` (default `'Asia/Kolkata'`), `business_hours_json`, `is_active`, `created_at`, `updated_at`.
2. **`branches`**: `id`, `organization_id` (FK), `name`, `code` (UNIQUE per org), `city`, `is_active`, `created_at`, `updated_at`.
3. **`roles`**: `id`, `name` (`super_admin`, `branch_admin`, `team_leader`, `employee` — UNIQUE), `description`.
4. **`permissions`**: `id`, `key` (UNIQUE, e.g. `recordings:read`, `telephony:config_write`), `description`.
5. **`role_permissions`**: `role_id` (FK), `permission_id` (FK), composite PK `(role_id, permission_id)`.
6. **`users`**: `id`, `organization_id` (FK), `branch_id` (FK nullable for super_admin), `role_id` (FK), `email` (UNIQUE per org), `full_name`, `password_hash` (Argon2id), `is_active`, `token_version` (INT default 1), `recording_access_authorized` (BOOL default False), `last_login_at`, `created_at`, `updated_at`.
7. **`user_sessions`**: `id`, `user_id` (FK), `family_id`, `refresh_token_hash` (UNIQUE), `expires_at`, `revoked_at`, `replaced_by_session_id`, `user_agent`, `ip_address`, `created_at`.
8. **`employee_profiles`**: `id`, `organization_id` (FK), `branch_id` (FK), `user_id` (FK, UNIQUE), `extension` (`VARCHAR(16)`), `phone_e164` (`VARCHAR(20)`), `availability_status` (`available`, `on_call`, `busy`, `offline`), `last_call_assigned_at`, `created_at`, `updated_at`.
   - **Constraint**: `UNIQUE (organization_id, extension)` — extensions must be unique within an organization.
9. **`teams`**: `id`, `organization_id` (FK), `branch_id` (FK), `leader_user_id` (FK -> users), `name`, `is_active`, `created_at`, `updated_at`.
10. **`team_members`**: `id`, `organization_id` (FK), `team_id` (FK), `user_id` (FK), `created_at`.
   - **Constraint**: `UNIQUE (team_id, user_id)`.

### Central Telephony (Organization-Only)
11. **`telephony_configs`**: `id`, `organization_id` (FK, UNIQUE — max 1 config per org), `provider_type` (`simulator` | `exotel`), `exotel_region` (`in` | `sg`), `exotel_account_sid`, `exotel_api_key_encrypted` (TEXT, AES-256-GCM + AAD), `exotel_api_token_encrypted` (TEXT, AES-256-GCM + AAD), `exotel_subdomain`, `webhook_token_encrypted` (TEXT), `webhook_token_sha256` (`CHAR(64)`), `recording_enabled` (BOOL default True), `recording_channels` (`single` | `dual`), `is_active` (BOOL default False), `last_health_check_at`, `last_health_status`, `created_at`, `updated_at`.
    - **Invariant**: No `branch_id` column exists. Branches cannot own telephony configurations.
12. **`telephony_numbers`**: `id`, `organization_id` (FK), `telephony_config_id` (FK), `direction` (`incoming` | `outgoing`), `phone_e164` (`VARCHAR(20)`), `exophone_sid` (`VARCHAR(64)`), `label`, `is_active` (BOOL), `active_slot` (MySQL 8 `GENERATED ALWAYS AS (CASE WHEN is_active = 1 THEN direction ELSE NULL END) STORED`), `active_phone_e164` (MySQL 8 `GENERATED ALWAYS AS (CASE WHEN is_active = 1 THEN phone_e164 ELSE NULL END) STORED`), `created_at`, `updated_at`.
    - **Constraints**:
      - `UNIQUE (organization_id, active_slot)` -> guarantees at most 1 active `incoming` and 1 active `outgoing` virtual number per organization in MySQL 8 while allowing unlimited deactivated history rows (`NULL`)!
      - `UNIQUE (active_phone_e164)` -> guarantees an active virtual number maps unambiguously to a single organization for inbound routing.
      - Activation service locks parent `organizations` row `FOR UPDATE` (preventing InnoDB gap-lock deadlocks), deactivates prior rows + `flush()`, inserts/activates new pair, and requires **both** 1 active `incoming` and 1 active `outgoing` number before setting `telephony_configs.is_active = True`.

### CRM & Leads
13. **`customers`**: `id`, `organization_id` (FK), `full_name`, `phone_e164` (`VARCHAR(20)`), `alternate_phone_e164`, `email`, `company`, `city`, `notes`, `created_at`, `updated_at`.
    - **Constraint**: `UNIQUE (organization_id, phone_e164)` — centralized customer master per organization.
14. **`leads`**: `id`, `organization_id` (FK), `branch_id` (FK NOT NULL), `team_id` (FK nullable), `customer_id` (FK), `assigned_to_user_id` (FK nullable), `source`, `status` (`New`, `Assigned`, `Contacted`, `Interested`, `Not Interested`, `Follow-up`, `Converted`, `Lost`), `priority` (`low`, `medium`, `high`, `urgent`), `notes`, `last_contacted_at`, `converted_at`, `created_at`, `updated_at`.
    - **Indexes**: `(organization_id, branch_id, status)`, `(organization_id, assigned_to_user_id, status)`, `(organization_id, customer_id)`.
15. **`lead_activities`**: `id`, `organization_id` (FK), `branch_id` (FK), `lead_id` (FK), `customer_id` (FK), `actor_user_id` (FK nullable), `activity_type` (`lead_created`, `lead_assigned`, `status_changed`, `note_added`, `call_logged`, `disposition_saved`, `followup_scheduled`, `followup_completed`), `summary`, `metadata_json`, `created_at`.

### Telephony Lifecycle & Recordings
16. **`calls`**: `id`, `organization_id` (FK), `branch_id` (FK), `team_id` (FK nullable), `lead_id` (FK nullable), `customer_id` (FK nullable), `employee_user_id` (FK nullable), `telephony_number_id` (FK), `direction` (`incoming` | `outgoing`), `provider` (`simulator` | `exotel`), `provider_call_id` (`VARCHAR(128)` nullable), `from_e164`, `to_e164`, `caller_id_e164`, `status` (`queued`, `ringing`, `connected`, `completed`, `missed`, `busy`, `failed`, `no_answer`, `cancelled`), `started_at`, `answered_at`, `ended_at`, `duration_seconds` (INT default 0), `disposition_required` (BOOL default False), `disposition_status` (`pending` | `completed` | `not_required`), `created_at`, `updated_at`.
    - **Constraints & Indexes**: `UNIQUE (provider_call_id)` (MySQL allows multiple NULLs in UNIQUE index), indexes on `(organization_id, branch_id, created_at)`, `(employee_user_id, status)`, `(status)`.
17. **`call_legs`**: `id`, `organization_id` (FK), `call_id` (FK), `leg_type` (`agent` | `customer`), `party_e164`, `provider_leg_id`, `status`, `started_at`, `answered_at`, `ended_at`, `duration_seconds`.
18. **`call_recordings`**: `id`, `organization_id` (FK), `branch_id` (FK), `call_id` (FK UNIQUE), `storage_backend` (`minio` | `local`), `object_key` (`VARCHAR(512)`), `mime_type`, `duration_seconds`, `file_size_bytes`, `availability_status` (`pending` | `available` | `failed` | `unavailable`), `provider_source_ref` (`VARCHAR(512)` nullable — internal only, never returned in API), `created_at`, `updated_at`.
19. **`call_dispositions`**: `id`, `organization_id` (FK), `branch_id` (FK), `call_id` (FK UNIQUE), `lead_id` (FK nullable), `submitted_by_user_id` (FK), `disposition` (`Interested`, `Not Interested`, `Follow-up Required`, `Converted`, `Invalid Number`, `Call Back Later`), `notes`, `created_at`.
20. **`call_events`**: `id`, `organization_id` (FK), `call_id` (FK nullable), `provider` (`simulator` | `exotel`), `provider_call_id` (`VARCHAR(128)`), `event_type`, `dedup_key` (`CHAR(64)` UNIQUE), `raw_payload_json` (JSON), `processed_at`, `created_at`.

### Follow-ups, Imports, Notifications & Audit
21. **`follow_ups`**: `id`, `organization_id` (FK), `branch_id` (FK), `team_id` (FK nullable), `lead_id` (FK), `customer_id` (FK), `assigned_to_user_id` (FK), `created_by_user_id` (FK), `title`, `notes`, `due_at` (`DATETIME(6)` UTC), `status` (`Pending`, `Due`, `Overdue`, `Completed`, `Cancelled`), `reminder_sent_at`, `completed_at`, `created_at`, `updated_at`.
    - **Indexes**: `(organization_id, branch_id, due_at, status)`, `(assigned_to_user_id, status, due_at)`.
22. **`imports`**: `id`, `organization_id` (FK), `branch_id` (FK), `uploaded_by_user_id` (FK), `filename`, `file_size_bytes`, `status` (`pending`, `processing`, `completed`, `completed_with_errors`, `failed`), `total_rows`, `created_count`, `duplicate_count`, `error_count`, `column_mapping_json`, `created_at`, `completed_at`.
23. **`import_errors`**: `id`, `organization_id` (FK), `import_id` (FK), `row_number` (INT), `raw_row_json` (JSON), `error_message`, `created_at`.
24. **`notifications`**: `id`, `organization_id` (FK), `branch_id` (FK nullable), `user_id` (FK), `event_type`, `title`, `body`, `entity_type`, `entity_id`, `is_read` (BOOL default False), `created_at`.
25. **`audit_logs`**: `id`, `organization_id` (FK), `branch_id` (FK nullable), `actor_user_id` (FK nullable), `action`, `resource_type`, `resource_id`, `status` (`success` | `denied` | `failed`), `ip_address`, `metadata_json`, `created_at`.
