import React from "react";
import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import CallsPage from "@/app/(app)/calls/page";
import TelephonyConfigPage from "@/app/(app)/telephony/page";

const mockUseAuth = vi.fn();

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => mockUseAuth(),
}));

vi.mock("@/lib/api-client", () => ({
  apiFetch: vi.fn(async () => ({ items: [], total: 0 })),
  ApiError: class extends Error {},
  getApiRootOrigin: () => "http://localhost:8000",
}));

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("Role-based UI security gating", () => {
  it("blocks Branch Admin from Central Telephony page", () => {
    mockUseAuth.mockReturnValue({
      user: {
        id: "u-ba",
        role: "branch_admin",
        permissions: ["leads:read", "calls:read"],
        recording_access_authorized: false,
      },
      hasPermission: () => false,
    });

    const { getByText } = renderWithQuery(<TelephonyConfigPage />);
    expect(getByText(/Access Denied/i)).toBeInTheDocument();
    expect(getByText(/Branches cannot configure telephony/i)).toBeInTheDocument();
  });

  it("never shows recording playback controls to Employees", () => {
    mockUseAuth.mockReturnValue({
      user: {
        id: "u-emp",
        role: "employee",
        permissions: ["leads:read", "calls:read"],
        recording_access_authorized: false,
      },
      hasPermission: (p: string) => p !== "recordings:read",
    });

    const { queryByText } = renderWithQuery(<CallsPage />);
    expect(queryByText(/Generate 60s Signed Playback Link/i)).not.toBeInTheDocument();
  });
});
