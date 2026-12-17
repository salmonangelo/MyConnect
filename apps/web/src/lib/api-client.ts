import type { TokenResponse } from "./types";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api/v1";

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

interface AuthTokensStore {
  accessToken: string | null;
  refreshToken: string | null;
}

let memoryTokens: AuthTokensStore = { accessToken: null, refreshToken: null };
let refreshPromise: Promise<string | null> | null = null;
let onSessionExpiredCallback: (() => void) | null = null;

const SESSION_KEY = "myconnect_session_tokens";

export function setSessionExpiredHandler(cb: () => void) {
  onSessionExpiredCallback = cb;
}

export function getStoredTokens(): AuthTokensStore {
  if (memoryTokens.accessToken) return memoryTokens;
  if (typeof window !== "undefined") {
    try {
      const raw = window.sessionStorage.getItem(SESSION_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as AuthTokensStore;
        memoryTokens = parsed;
      }
    } catch {
      // Ignore storage error
    }
  }
  return memoryTokens;
}

export function setStoredTokens(accessToken: string | null, refreshToken: string | null) {
  memoryTokens = { accessToken, refreshToken };
  if (typeof window !== "undefined") {
    try {
      if (accessToken && refreshToken) {
        window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(memoryTokens));
      } else {
        window.sessionStorage.removeItem(SESSION_KEY);
      }
    } catch {
      // Ignore storage error
    }
  }
}

async function refreshAccessTokenSingleFlight(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    const { refreshToken } = getStoredTokens();
    if (!refreshToken) return null;

    try {
      const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!resp.ok) {
        setStoredTokens(null, null);
        onSessionExpiredCallback?.();
        return null;
      }
      const data = (await resp.json()) as TokenResponse;
      setStoredTokens(data.access_token, data.refresh_token);
      return data.access_token;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

function extractErrorDetail(errBody: unknown, fallbackStatus: number): string {
  if (!errBody || typeof errBody !== "object") return `HTTP ${fallbackStatus}`;
  const detail = (errBody as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (item && typeof item === "object" && "msg" in item) {
          const loc = Array.isArray((item as { loc?: unknown[] }).loc)
            ? (item as { loc: unknown[] }).loc.slice(1).join(".")
            : "";
          return loc ? `${loc}: ${String((item as { msg: unknown }).msg)}` : String((item as { msg: unknown }).msg);
        }
        return String(item);
      })
      .join("; ");
  }
  return `HTTP ${fallbackStatus}`;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<T> {
  const { accessToken } = getStoredTokens();
  const headers = new Headers(options.headers || {});
  if (accessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!headers.has("ngrok-skip-browser-warning")) {
    headers.set("ngrok-skip-browser-warning", "true");
  }

  const resp = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (resp.status === 401 && retryOn401 && !path.startsWith("/auth/login") && !path.startsWith("/auth/refresh")) {
    const newAccess = await refreshAccessTokenSingleFlight();
    if (newAccess) {
      const retryHeaders = new Headers(options.headers || {});
      retryHeaders.set("Authorization", `Bearer ${newAccess}`);
      if (!(options.body instanceof FormData) && !retryHeaders.has("Content-Type")) {
        retryHeaders.set("Content-Type", "application/json");
      }
      if (!retryHeaders.has("ngrok-skip-browser-warning")) {
        retryHeaders.set("ngrok-skip-browser-warning", "true");
      }
      const retryResp = await fetch(`${API_BASE_URL}${path}`, {
        ...options,
        headers: retryHeaders,
      });
      if (!retryResp.ok) {
        const errBody = await retryResp.json().catch(() => ({}));
        throw new ApiError(extractErrorDetail(errBody, retryResp.status), retryResp.status, errBody.code);
      }
      if (retryResp.status === 204) return undefined as T;
      return (await retryResp.json()) as T;
    }
  }

  if (!resp.ok) {
    const errBody = await resp.json().catch(() => ({}));
    throw new ApiError(extractErrorDetail(errBody, resp.status), resp.status, errBody.code);
  }
  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}

export function getApiRootOrigin(): string {
  return API_BASE_URL.replace(/\/api\/v1\/?$/, "");
}
