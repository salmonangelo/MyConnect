import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch, setStoredTokens } from "../api-client";

describe("apiFetch single-flight refresh lock", () => {
  beforeEach(() => {
    setStoredTokens("expired-access", "valid-refresh");
    vi.restoreAllMocks();
  });

  it("coalesces concurrent 401 responses into a single refresh call", async () => {
    let refreshCalls = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        refreshCalls += 1;
        return new Response(
          JSON.stringify({
            access_token: "fresh-access",
            refresh_token: "fresh-refresh",
            token_type: "bearer",
            expires_in: 900,
          }),
          { status: 200 }
        );
      }

      const authHeader = new Headers(init?.headers).get("Authorization");
      if (authHeader === "Bearer expired-access") {
        return new Response(JSON.stringify({ detail: "Expired" }), { status: 401 });
      }
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    const [a, b, c] = await Promise.all([
      apiFetch<{ ok: boolean }>("/leads"),
      apiFetch<{ ok: boolean }>("/calls"),
      apiFetch<{ ok: boolean }>("/follow-ups"),
    ]);

    expect(a.ok).toBe(true);
    expect(b.ok).toBe(true);
    expect(c.ok).toBe(true);
    expect(refreshCalls).toBe(1);
  });
});
