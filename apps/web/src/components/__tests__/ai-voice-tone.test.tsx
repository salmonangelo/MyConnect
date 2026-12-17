import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ExotelGeminiVoicePage from "@/app/(app)/ai-voice/page";
import KnowledgeBasePage from "@/app/(app)/knowledge-base/page";
import { htmlElementToMarkdown, markdownToHtml } from "@/components/ai/KnowledgeBaseEditor";
import { apiFetch } from "@/lib/api-client";

const mockUser = {
  id: "user-admin-1",
  organization_id: "org-1",
  branch_id: "br-klp",
  email: "headoffice@slamfit.example",
  full_name: "Head Office",
  phone_e164: "+919000000100",
  is_active: true,
  role: "super_admin" as const,
  permissions: [
    "ai:config_read",
    "ai:config_write",
    "ai:sessions_run",
    "ai:sessions_read",
    "ai:takeover",
  ],
  team_ids: [],
};

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: mockUser,
    hasPermission: (perm: string) => mockUser.permissions.includes(perm),
  }),
}));

vi.mock("@/lib/api-client", () => ({
  ApiError: class extends Error {
    status: number;
    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  },
  apiFetch: vi.fn(),
}));

const sampleLead = {
  id: "lead-exotel-1",
  organization_id: "org-1",
  branch_id: "br-klp",
  branch_name: "Kilpauk Head Office",
  customer_id: "cust-1",
  customer_name: "Arjun Krishnan",
  customer_phone_e164: "+915555000001",
  status: "Assigned",
  source: "website_form",
  goal: "Weight Loss",
  location_input: "Kilpauk",
  consent_given: true,
  do_not_call: false,
  assignment_status: "assigned",
  created_at: "2026-12-17T00:00:00Z",
};

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ExotelGeminiVoicePage />
    </QueryClientProvider>
  );
}

describe("Exotel + Gemini Live AI Voice Page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("initiates an Exotel + Gemini Live call, masks phone PII, and loads the Knowledge Base", async () => {
    vi.mocked(apiFetch).mockImplementation(async (path, opts) => {
      if (path.startsWith("/leads")) {
        return { items: [sampleLead], total: 1, page: 1, page_size: 50, total_pages: 1 };
      }
      if (path === "/ai/config") {
        return {
          organization_id: "org-1",
          is_enabled: true,
          kill_switch_active: false,
          text_enabled: true,
          browser_voice_enabled: false,
          exotel_voice_enabled: true,
          tone_voice_enabled: false,
          default_language: "ta-IN",
          tts_speaker: "Zephyr",
          respect_business_hours: false,
          max_attempts_per_lead: 3,
          cooldown_minutes: 60,
        };
      }
      if (path === "/ai/knowledge-base") {
        return { content: "## Studio Locations\n- **Adyar Studio:** South Chennai" };
      }
      if (path === "/ai/voice/exotel/calls" && opts?.method === "POST") {
        return {
          exotel_call_sid: "exotel-sid-123",
          exotel_status: "in-progress",
          from_number: "+914446311143",
          to_number: "+915555000001",
          caller_id: "04446311143",
          session: {
            id: "sess-exotel-1",
            organization_id: "org-1",
            branch_id: "br-klp",
            lead_id: "lead-exotel-1",
            customer_id: "cust-1",
            channel: "exotel_voice",
            direction: "outbound",
            provider: "gemini_live",
            status: "completed",
            language: "ta-IN",
            turn_count: 3,
            summary: "Arjun Krishnan: Weight Loss",
            started_at: "2026-12-17T00:00:00Z",
            messages: [],
          },
        };
      }
      throw new Error(`Unexpected apiFetch path: ${path}`);
    });

    renderPage();

    expect(await screen.findByText("Exotel + Gemini Live AI Voice")).toBeInTheDocument();

    const callBtn = await screen.findByRole("button", { name: /Call via Exotel \+ Gemini/i });
    const card = callBtn.closest("div.space-y-4") as HTMLElement;
    expect(within(card).getByText(/Phone:\s*\+91•+0001/)).toBeInTheDocument();

    fireEvent.click(callBtn);

    await waitFor(() => {
      expect(screen.getByText("exotel-sid-123")).toBeInTheDocument();
    });

    // Also render dedicated Knowledge Base page & verify KB loading + Markdown serialization
    const qc2 = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc2}>
        <KnowledgeBasePage />
      </QueryClientProvider>
    );
    expect(await screen.findByText(/Adyar Studio:/)).toBeInTheDocument();

    // Verify rich in-place Markdown <-> DOM serialization preserves headings, bullets, and bold text
    const div = document.createElement("div");
    div.innerHTML = markdownToHtml("## Studio Hours\n- **Mon-Sat:** 5:30 AM - 10:00 PM");
    expect(htmlElementToMarkdown(div)).toBe("## Studio Hours\n- **Mon-Sat:** 5:30 AM - 10:00 PM");
  });
});
