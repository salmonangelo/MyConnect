import React from "react";
import { render, fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import LoginPage from "@/app/login/page";
import FollowUpsPage from "@/app/(app)/follow-ups/page";

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: pushMock }),
  usePathname: () => "/login",
}));

const loginMock = vi.fn(async () => ({ role: "employee" }));
vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: { id: "u-1", role: "employee", permissions: ["followups:read", "followups:manage"] },
    login: loginMock,
    logout: vi.fn(),
    hasPermission: () => true,
  }),
}));

vi.mock("@/lib/api-client", () => ({
  apiFetch: vi.fn(async () => []),
  ApiError: class extends Error {},
}));

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("Login & Follow-up forms", () => {
  it("submits login form with Zod validation", async () => {
    const { getByLabelText, getByRole } = renderWithQuery(<LoginPage />);
    fireEvent.change(getByLabelText(/Studio Email/i), {
      target: { value: "aravind.klp@slamfit.example" },
    });
    fireEvent.change(getByLabelText(/Password/i), {
      target: { value: "DemoPass@123!" },
    });
    fireEvent.click(getByRole("button", { name: /Sign in/i }));
    await waitFor(() => expect(loginMock).toHaveBeenCalled());
  });

  it("renders follow-up scheduling UI", () => {
    const { getByText } = renderWithQuery(<FollowUpsPage />);
    expect(getByText("Follow-ups")).toBeInTheDocument();
    expect(getByText("Schedule Follow-up")).toBeInTheDocument();
  });
});
