import React from "react";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AIVoiceDemoPage from "@/app/(app)/ai-voice/page";

const { authState, MockApiError, apiFetchMock } = vi.hoisted(() => {
  class HoistedApiError extends Error {
    status: number;
    code?: string;

    constructor(message: string, status: number, code?: string) {
      super(message);
      this.status = status;
      this.code = code;
    }
  }

  const state = {
    user: {
      id: "u-1",
      email: "aravind.klp@slamfit.example",
      full_name: "Aravind",
      role: "employee",
      organization_id: "org-1",
      branch_id: "br-1",
      extension: "1001",
      permissions: ["ai:sessions_run", "ai:sessions_read", "ai:config_read"],
    },
    hasPermission: (perm: string) => state.user.permissions.includes(perm),
  };

  return {
    authState: state,
    MockApiError: HoistedApiError,
    apiFetchMock: vi.fn(),
  };
});

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => authState,
}));

vi.mock("@/lib/api-client", () => ({
  apiFetch: (...args: unknown[]) => apiFetchMock(...args),
  ApiError: MockApiError,
}));

const SAMPLE_LEADS = {
  items: [
    {
      id: "lead-tone-1",
      organization_id: "org-1",
      branch_id: "br-1",
      branch_name: "Chennai - Kilpauk",
      team_id: null,
      customer_id: "cust-1",
      customer_name: "Tone Sandbox Caller",
      customer_phone_e164: "+915555000001",
      customer_email: null,
      customer_company: null,
      customer_city: "Chennai",
      assigned_to_user_id: "u-1",
      assigned_to_name: "Aravind",
      source: "website",
      status: "Assigned",
      priority: "high",
      goal: "Weight Loss",
      consent_given: true,
      do_not_call: false,
      notes: null,
      last_contacted_at: null,
      converted_at: null,
      created_at: "2026-12-11T10:00:00Z",
      updated_at: "2026-12-11T10:00:00Z",
    },
    {
      id: "lead-dnc-2",
      organization_id: "org-1",
      branch_id: "br-1",
      branch_name: "Chennai - Kilpauk",
      team_id: null,
      customer_id: "cust-2",
      customer_name: "Opted Out Lead",
      customer_phone_e164: "+919876543210",
      customer_email: null,
      customer_company: null,
      customer_city: "Chennai",
      assigned_to_user_id: "u-1",
      assigned_to_name: "Aravind",
      source: "website",
      status: "New",
      priority: "medium",
      goal: null,
      consent_given: true,
      do_not_call: true,
      notes: null,
      last_contacted_at: null,
      converted_at: null,
      created_at: "2026-12-11T10:05:00Z",
      updated_at: "2026-12-11T10:05:00Z",
    },
  ],
  total: 2,
  page: 1,
  page_size: 50,
};

const SAMPLE_CONFIG = {
  id: "cfg-1",
  organization_id: "org-1",
  is_enabled: true,
  kill_switch_active: false,
  text_enabled: true,
  browser_voice_enabled: true,
  exotel_voice_enabled: false,
  tone_voice_enabled: true,
  default_language: "en-IN",
  tts_speaker: "shubh",
  respect_business_hours: false,
  max_attempts_per_lead: 3,
  cooldown_minutes: 60,
};

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <AIVoiceDemoPage />
    </QueryClientProvider>
  );
}

describe("AI Voice Page — Tone Sandbox Integration", () => {
  beforeEach(() => {
    authState.user.permissions = ["ai:sessions_run", "ai:sessions_read", "ai:config_read"];
    apiFetchMock.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
    cleanup();
  });

  it("initiates Tone outbound call, polls session & messages, stops on terminal status, and masks phone PII", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });

    let sessionPollCount = 0;
    apiFetchMock.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path.startsWith("/leads")) return SAMPLE_LEADS;
      if (path === "/ai/config") return SAMPLE_CONFIG;
      if (path === "/ai/voice/tone/calls" && opts?.method === "POST") {
        expect(JSON.parse(String(opts.body))).toEqual({ lead_id: "lead-tone-1" });
        return {
          session: {
            id: "sess-tone-1",
            organization_id: "org-1",
            branch_id: "br-1",
            team_id: null,
            lead_id: "lead-tone-1",
            customer_id: "cust-1",
            assigned_user_id: "u-1",
            call_id: null,
            tone_call_id: "tone-call-abc",
            channel: "tone_voice",
            direction: "outbound",
            provider: "sarvam",
            status: "active",
            language: "en-IN",
            turn_count: 0,
            summary: null,
            extracted_intent_json: null,
            recommended_disposition: null,
            takeover_reason: null,
            taken_over_by_user_id: null,
            started_at: "2026-12-11T17:16:59Z",
            ended_at: null,
            created_at: "2026-12-11T17:16:59Z",
            updated_at: "2026-12-11T17:16:59Z",
            messages: [
              {
                id: "msg-greet",
                organization_id: "org-1",
                session_id: "sess-tone-1",
                role: "assistant",
                content_text: "Hi Tone, thanks for connecting with SLAM Fitness Studio!",
                created_at: "2026-12-11T17:16:59Z",
              },
            ],
          },
          tone_call_id: "tone-call-abc",
          tone_status: "in_progress",
          number_id: "num-1",
          idempotent_replay: false,
        };
      }
      if (path === "/ai/sessions/sess-tone-1") {
        sessionPollCount += 1;
        return {
          id: "sess-tone-1",
          organization_id: "org-1",
          branch_id: "br-1",
          team_id: null,
          lead_id: "lead-tone-1",
          customer_id: "cust-1",
          assigned_user_id: "u-1",
          call_id: null,
          tone_call_id: "tone-call-abc",
          channel: "tone_voice",
          direction: "outbound",
          provider: "sarvam",
          status: "completed",
          language: "en-IN",
          turn_count: 1,
          summary: "Tone Sandbox Caller: Goal: Weight Loss",
          extracted_intent_json: {
            fitness_goal: "Weight Loss",
            qualification_status: "in_progress",
          },
          recommended_disposition: null,
          takeover_reason: null,
          taken_over_by_user_id: null,
          started_at: "2026-12-11T17:16:59Z",
          ended_at: "2026-12-11T17:17:26Z",
          created_at: "2026-12-11T17:16:59Z",
          updated_at: "2026-12-11T17:17:26Z",
          messages: [],
        };
      }
      if (path === "/ai/sessions/sess-tone-1/messages") {
        return [
          {
            id: "msg-greet",
            organization_id: "org-1",
            session_id: "sess-tone-1",
            role: "assistant",
            content_text: "Hi Tone, thanks for connecting with SLAM Fitness Studio!",
            created_at: "2026-12-11T17:16:59Z",
          },
          {
            id: "msg-user-1",
            organization_id: "org-1",
            session_id: "sess-tone-1",
            role: "user",
            content_text: "Yes, I want to book a weight loss trial in Kilpauk.",
            stt_latency_ms: 573,
            created_at: "2026-12-11T17:17:12Z",
          },
          {
            id: "msg-ai-1",
            organization_id: "org-1",
            session_id: "sess-tone-1",
            role: "assistant",
            content_text: "Great! Would morning or evening work best for your Kilpauk visit?",
            llm_latency_ms: 737,
            tts_latency_ms: 2427,
            created_at: "2026-12-11T17:17:16Z",
          },
        ];
      }
      throw new Error(`Unexpected path: ${path}`);
    });

    renderPage();

    expect(await screen.findByText("AI Phone Calling — Tone Sandbox")).toBeInTheDocument();
    expect(screen.getByText("Start Voice Session")).toBeInTheDocument();

    const initiateBtn = screen.getByRole("button", { name: /Initiate AI Phone Call/i });
    await waitFor(() => expect(initiateBtn).toBeEnabled());

    const toneCard = initiateBtn.closest(".theme-card") as HTMLElement;
    expect(toneCard).toBeTruthy();
    expect(within(toneCard).getByText(/Phone:\s*\+91•+0001/)).toBeInTheDocument();
    expect(within(toneCard).queryByText(/\+915555000001/)).not.toBeInTheDocument();

    fireEvent.click(initiateBtn);

    expect(await screen.findByText("tone-call-abc")).toBeInTheDocument();
    expect(screen.getByText("sess-tone-1")).toBeInTheDocument();
    expect(screen.getByText("in_progress")).toBeInTheDocument();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2_600);
    });

    await waitFor(() => {
      expect(screen.getByText(/Session: completed/)).toBeInTheDocument();
    });

    expect(
      screen.getByText("Yes, I want to book a weight loss trial in Kilpauk.")
    ).toBeInTheDocument();
    expect(
      screen.getByText("Great! Would morning or evening work best for your Kilpauk visit?")
    ).toBeInTheDocument();
    expect(screen.getByText(/STT 573ms/)).toBeInTheDocument();
    expect(screen.getByText(/LLM 737ms/)).toBeInTheDocument();
    expect(screen.getByText(/Tone Sandbox Caller: Goal: Weight Loss/)).toBeInTheDocument();

    const pollsAfterCompletion = sessionPollCount;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });
    expect(sessionPollCount).toBe(pollsAfterCompletion);
  });

  it("renders sanitized backend 429 guardrail error and respects ai:sessions_run RBAC", async () => {
    apiFetchMock.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path.startsWith("/leads")) return SAMPLE_LEADS;
      if (path === "/ai/config") return SAMPLE_CONFIG;
      if (path === "/ai/voice/tone/calls" && opts?.method === "POST") {
        throw new MockApiError(
          "AI attempt limit (3) reached for this lead Bearer secret-tok-123",
          429,
          "ai_attempt_limit_reached"
        );
      }
      return {};
    });

    const { rerender } = renderPage();
    expect(await screen.findByText("AI Phone Calling — Tone Sandbox")).toBeInTheDocument();

    const btn = screen.getByRole("button", { name: /Initiate AI Phone Call/i });
    await waitFor(() => expect(btn).toBeEnabled());
    fireEvent.click(btn);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("AI attempt limit (3) reached for this lead");
    expect(alert.textContent).toContain("ai_attempt_limit_reached");
    expect(alert.textContent).not.toContain("secret-tok-123");

    authState.user.permissions = ["ai:sessions_read"];
    const qc2 = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    rerender(
      <QueryClientProvider client={qc2}>
        <AIVoiceDemoPage />
      </QueryClientProvider>
    );
    expect(screen.getByRole("button", { name: /Initiate AI Phone Call/i })).toBeDisabled();
    expect(screen.getByText(/lacks `ai:sessions_run` permission/i)).toBeInTheDocument();
  });

  it("cancels polling timers cleanly on unmount", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let pollCalls = 0;

    apiFetchMock.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path.startsWith("/leads")) return SAMPLE_LEADS;
      if (path === "/ai/config") return SAMPLE_CONFIG;
      if (path === "/ai/voice/tone/calls" && opts?.method === "POST") {
        return {
          session: {
            id: "sess-unmount-1",
            organization_id: "org-1",
            branch_id: "br-1",
            team_id: null,
            lead_id: "lead-tone-1",
            customer_id: "cust-1",
            assigned_user_id: "u-1",
            call_id: null,
            tone_call_id: "tone-unmount-1",
            channel: "tone_voice",
            direction: "outbound",
            provider: "sarvam",
            status: "active",
            language: "en-IN",
            turn_count: 0,
            summary: null,
            extracted_intent_json: null,
            recommended_disposition: null,
            takeover_reason: null,
            taken_over_by_user_id: null,
            started_at: null,
            ended_at: null,
            created_at: "2026-12-11T17:16:59Z",
            updated_at: "2026-12-11T17:16:59Z",
            messages: [],
          },
          tone_call_id: "tone-unmount-1",
          tone_status: "queued",
          number_id: "num-1",
          idempotent_replay: false,
        };
      }
      if (path.startsWith("/ai/sessions/")) {
        pollCalls += 1;
        return [];
      }
      return {};
    });

    const { unmount } = renderPage();
    expect(await screen.findByText("AI Phone Calling — Tone Sandbox")).toBeInTheDocument();

    const btn = screen.getByRole("button", { name: /Initiate AI Phone Call/i });
    await waitFor(() => expect(btn).toBeEnabled());
    fireEvent.click(btn);
    expect(await screen.findByText("tone-unmount-1")).toBeInTheDocument();

    unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });
    expect(pollCalls).toBe(0);
  });
});
