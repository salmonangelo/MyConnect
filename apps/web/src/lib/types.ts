export type RoleName = "super_admin" | "branch_admin" | "team_leader" | "employee";

export interface UserProfile {
  id: string;
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  branch_id: string | NoneOrStr;
  branch_name: string | null;
  role: RoleName;
  permissions: string[];
  email: string;
  full_name: string;
  is_active: boolean;
  recording_access_authorized: boolean;
  extension: string | null;
  phone_e164: string | null;
  team_ids: string[];
}

type NoneOrStr = string | null;

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserProfile;
}

export interface Branch {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  city: string | null;
  latitude?: number | null;
  longitude?: number | null;
  service_radius_km?: number;
  is_default_queue?: boolean;
  default_caller_load_cap?: number;
  is_active: boolean;
  created_at: string;
}

export interface Team {
  id: string;
  organization_id: string;
  branch_id: string;
  leader_user_id: string | null;
  name: string;
  is_active: boolean;
  member_user_ids: string[];
}

export interface UserSummary {
  id: string;
  organization_id: string;
  branch_id: string | null;
  branch_name: string | null;
  role: RoleName;
  email: string;
  full_name: string;
  is_active: boolean;
  recording_access_authorized: boolean;
  extension: string | null;
  phone_e164: string | null;
  availability_status: string | null;
  is_on_leave?: boolean;
  max_load_cap?: number | null;
  team_ids: string[];
  created_at: string;
}

export interface TelephonyNumber {
  id: string;
  direction: "incoming" | "outgoing";
  phone_e164: string;
  exophone_sid: string | null;
  label: string | null;
  is_active: boolean;
}

export interface TelephonyConfig {
  id: string;
  organization_id: string;
  provider_type: "simulator" | "exotel";
  exotel_region: string;
  exotel_account_sid: string | null;
  exotel_api_key_masked: string | null;
  exotel_api_token_masked: string | null;
  exotel_subdomain: string | null;
  webhook_token_masked: string | null;
  recording_enabled: boolean;
  recording_channels: string;
  is_active: boolean;
  last_health_check_at: string | null;
  last_health_status: string | null;
  numbers: TelephonyNumber[];
}

export interface Lead {
  id: string;
  organization_id: string;
  branch_id: string;
  branch_name: string | null;
  team_id: string | null;
  customer_id: string;
  customer_name: string;
  customer_phone_e164: string;
  customer_email: string | null;
  customer_company: string | null;
  customer_city: string | null;
  assigned_to_user_id: string | null;
  assigned_to_name: string | null;
  source: string;
  status: string;
  priority: string;
  age?: number | null;
  goal?: string | null;
  location_input?: string | null;
  pincode?: string | null;
  assignment_status?: string;
  consent_given?: boolean;
  consent_at?: string | null;
  do_not_call?: boolean;
  first_called_at?: string | null;
  notes: string | null;
  last_contacted_at: string | null;
  converted_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaginatedLeads {
  items: Lead[];
  total: number;
  page: number;
  page_size: number;
}

export interface TimelineItem {
  id: string;
  item_type: string;
  title: string;
  summary: string;
  actor_name: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface CustomerDetail {
  customer: {
    id: string;
    full_name: string;
    phone_e164: string;
    email: string | null;
    company: string | null;
    city: string | null;
    notes: string | null;
    created_at: string;
  };
  leads: Lead[];
  timeline: TimelineItem[];
}

export interface CallDisposition {
  id: string;
  disposition: string;
  satisfaction_score?: number | null;
  summary?: string | null;
  notes: string | null;
  is_ai_auto_filled?: boolean;
  followup_at?: string | null;
  submitted_by_user_id: string;
  created_at: string;
}

export interface AIExtractedFields {
  interest_level?: number;
  preferred_callback_time?: string | null;
  goal_confirmed?: string;
  notes?: string;
  lead_status?: string;
  suggested_disposition?: string;
}

export interface AICallInitiateResponse {
  call_id: string;
  status: string;
  provider: string;
  call_status: string;
  disposition_status: string;
  recording_saved: boolean;
  extracted?: AIExtractedFields | null;
  fallback_used?: boolean;
  message?: string | null;
}

export interface ExotelCallInitResponse {
  session: AISessionDetail;
  exotel_call_sid: string;
  exotel_status: string;
  from_number: string;
  to_number: string;
  caller_id: string;
}

export interface CallRecord {
  id: string;
  organization_id: string;
  branch_id: string;
  team_id: string | null;
  lead_id: string | null;
  customer_id: string | null;
  customer_name: string | null;
  employee_user_id: string | null;
  employee_name: string | null;
  direction: "incoming" | "outgoing";
  provider: string;
  provider_call_id: string | null;
  from_e164: string;
  to_e164: string;
  caller_id_e164: string;
  status: string;
  started_at: string | null;
  answered_at: string | null;
  ended_at: string | null;
  duration_seconds: number;
  disposition_required: boolean;
  disposition_status: string;
  is_ai_call?: boolean;
  ai_transcript?: string | null;
  ai_extracted_json?: AIExtractedFields | null;
  recording_url?: string | null;
  recording_available: boolean;
  disposition: CallDisposition | null;
  created_at: string;
}

export interface CallDetail extends CallRecord {
  legs: Array<{
    id: string;
    leg_type: string;
    party_e164: string;
    status: string;
    duration_seconds: number;
  }>;
  events: Array<{
    id: string;
    event_type: string;
    provider: string;
    created_at: string;
  }>;
}

export interface FollowUpItem {
  id: string;
  organization_id: string;
  branch_id: string;
  lead_id: string;
  customer_id: string;
  customer_name: string | null;
  customer_phone_e164: string | null;
  assigned_to_user_id: string;
  assigned_to_name: string | null;
  title: string;
  notes: string | null;
  due_at: string;
  status: string;
  completed_at: string | null;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  event_type: string;
  title: string;
  body: string;
  entity_type: string | null;
  entity_id: string | null;
  is_read: boolean;
  created_at: string;
}

export interface AuditLogItem {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  actor_name: string | null;
  status: string;
  ip_address: string | null;
  metadata_json: Record<string, unknown> | null;
  created_at: string;
}

export interface AnalyticsSummary {
  scope_role: RoleName;
  total_branches: number;
  total_employees: number;
  total_leads: number;
  eligible_leads: number;
  converted_leads: number;
  conversion_rate_pct: number;
  total_calls: number;
  incoming_calls: number;
  outgoing_calls: number;
  answered_calls: number;
  missed_calls: number;
  busy_calls: number;
  failed_calls: number;
  no_answer_calls: number;
  total_call_duration_seconds: number;
  total_followups: number;
  completed_followups: number;
  pending_followups: number;
  overdue_followups: number;
  followup_completion_rate_pct: number;
  avg_csat_score?: number | null;
  avg_time_to_first_call_minutes?: number | null;
  queued_unmatched_leads?: number;
  queued_at_cap_leads?: number;
  ai_calls_total?: number;
  ai_calls_today?: number;
  ai_auto_filled_count?: number;
  ai_auto_fill_success_rate_pct?: number;
  lead_funnel: Array<{ status: string; count: number }>;
  leads_by_goal?: Array<{ goal: string; count: number }>;
  branch_comparison: Array<{
    branch_id: string;
    branch_name: string;
    branch_code: string;
    total_leads: number;
    converted_leads: number;
    conversion_rate_pct: number;
    total_calls: number;
    connected_calls: number;
    total_duration_seconds: number;
    avg_csat_score?: number | null;
    ai_calls_count?: number;
  }>;
  employee_performance: Array<{
    user_id: string;
    full_name: string;
    extension: string | null;
    branch_name: string | null;
    assigned_leads: number;
    converted_leads: number;
    total_calls: number;
    connected_calls: number;
    total_duration_seconds: number;
    pending_followups: number;
    avg_csat_score?: number | null;
    open_leads_load?: number;
    total_workload?: number;
    effective_load_cap?: number;
    is_on_leave?: boolean;
  }>;
}

export interface AIAgentConfigSummary {
  id: string;
  organization_id: string;
  is_enabled: boolean;
  kill_switch_active: boolean;
  text_enabled: boolean;
  browser_voice_enabled: boolean;
  exotel_voice_enabled: boolean;
  tone_voice_enabled: boolean;
  default_language: string;
  tts_speaker: string;
  respect_business_hours: boolean;
  max_attempts_per_lead: number;
  cooldown_minutes: number;
}

export interface AIMessageSummary {
  id: string;
  organization_id: string;
  session_id: string;
  role: string;
  content_text: string;
  stt_latency_ms?: number | null;
  llm_latency_ms?: number | null;
  tts_latency_ms?: number | null;
  created_at: string;
}

export interface AISessionSummary {
  id: string;
  organization_id: string;
  branch_id: string;
  team_id: string | null;
  lead_id: string;
  customer_id: string;
  assigned_user_id: string | null;
  call_id: string | null;
  tone_call_id?: string | null;
  channel: string;
  direction: string;
  provider: string;
  status: string;
  language: string;
  turn_count: number;
  summary: string | null;
  extracted_intent_json: Record<string, unknown> | null;
  recommended_disposition: string | null;
  takeover_reason: string | null;
  taken_over_by_user_id: string | null;
  started_at: string | null;
  ended_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AISessionDetail extends AISessionSummary {
  messages: AIMessageSummary[];
}

export interface AIBrowserVoiceSessionStart {
  session: AISessionDetail;
  greeting_text: string;
  audio_base64: string;
  audio_mime_type: string;
  tts_latency_ms: number;
}

export interface AIVoiceTurnResult {
  session: AISessionSummary;
  user_message: AIMessageSummary;
  assistant_message: AIMessageSummary;
  extraction: Record<string, unknown>;
  transcript: string;
  stt_latency_ms: number;
  llm_latency_ms: number;
  tts_latency_ms: number;
  audio_base64: string;
  audio_mime_type: string;
  idempotent_replay: boolean;
}

export interface ToneOutboundCallRequest {
  lead_id: string;
  number_id?: string | null;
  language?: string | null;
  idempotency_key?: string | null;
}

export interface ToneOutboundCallResponse {
  session: AISessionDetail;
  tone_call_id: string;
  tone_status: string;
  number_id: string;
  idempotent_replay: boolean;
}
