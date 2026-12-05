import type { AuthResponse } from "./types";

const BASE = "/api/v1";

/** An error answered by the API in the shared envelope: {error: {code, message, field_errors}}. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public fieldErrors: Record<string, string> = {},
  ) {
    super(message);
  }
}

// The access token lives in memory only (contract section 2). A reload restores it via refresh.
let accessToken: string | null = null;
let onSessionLost: (() => void) | null = null;
let onSession: ((session: AuthResponse) => void) | null = null;

/**
 * What a refresh attempt found:
 * - an AuthResponse: the session is alive and the token was renewed;
 * - "expired": the server refused it (or there is no session), so the user is signed out;
 * - "unavailable": the server could not be reached or was busy. The session may still be good,
 *   so nothing is thrown away and the caller can try again.
 */
export type RefreshResult = AuthResponse | "expired" | "unavailable";
let refreshing: Promise<RefreshResult> | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}
export function setSessionLostHandler(handler: (() => void) | null) {
  onSessionLost = handler;
}
/** Called after every successful refresh, so the app notices if another tab signed in as someone else. */
export function setSessionHandler(handler: ((session: AuthResponse) => void) | null) {
  onSession = handler;
}

function csrfToken(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)kk_csrf_token=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export function hasSessionHint(): boolean {
  return csrfToken() !== null;
}

/** Forget the session on this browser even if the server could not be told: without this cookie no refresh is accepted. */
export function clearSessionHint() {
  document.cookie = "kk_csrf_token=; Max-Age=0; path=/";
}

async function refreshOnce(): Promise<RefreshResult> {
  // Read the cookie inside the lock: another tab may have rotated it while this one waited.
  const csrf = csrfToken();
  if (!csrf) return "expired";
  try {
    const res = await fetch(`${BASE}/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": csrf },
    });
    if (res.status === 401 || res.status === 403) return "expired";
    if (!res.ok) return "unavailable";
    const data = (await res.json()) as AuthResponse;
    accessToken = data.access_token;
    onSession?.(data);
    return data;
  } catch {
    return "unavailable";
  }
}

/**
 * Rotates the refresh cookie. A replayed refresh token makes the server revoke every session of
 * the user, so refreshes must never overlap: callers in this tab share one request, and the Web
 * Lock makes tabs take turns.
 */
export function refreshSession(): Promise<RefreshResult> {
  if (!refreshing) {
    const run = () => refreshOnce();
    refreshing = (
      typeof navigator !== "undefined" && navigator.locks
        ? Promise.resolve(navigator.locks.request("kk-refresh", run)).then((result) => result as RefreshResult)
        : run()
    )
      .catch((): RefreshResult => "unavailable")
      .finally(() => setTimeout(() => (refreshing = null), 0));
  }
  return refreshing;
}

/** Resolves once any refresh already under way has finished. */
export const refreshSettled = () => (refreshing ?? Promise.resolve()).then(() => undefined);

// How many requests are in flight, so one bar at the top of the page can show that the app is working.
let active = 0;
const listeners = new Set<() => void>();
function track(delta: number) {
  active += delta;
  listeners.forEach((l) => l());
}
export const activity = {
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  busy: () => active > 0,
};

type Options = {
  method?: string;
  body?: unknown;
  form?: FormData;
  headers?: Record<string, string>;
  query?: Record<string, string | number | boolean | null | undefined>;
};

/** For answers that did not come from the API in its envelope, for example from a proxy in front of it. */
function fallbackCode(status: number): string {
  if (status === 413) return "FILE_TOO_LARGE";
  if (status === 429) return "RATE_LIMITED";
  if (status === 404) return "NOT_FOUND";
  return status >= 500 ? "INTERNAL_ERROR" : "UNKNOWN";
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const data = await res.json();
    const e = data?.error;
    if (e?.code) return new ApiError(res.status, e.code, e.message ?? "", e.field_errors ?? {});
  } catch {
    /* not JSON */
  }
  return new ApiError(res.status, fallbackCode(res.status), res.statusText);
}

export async function api<T>(path: string, opts: Options = {}, retried = false): Promise<T> {
  const url = new URL(BASE + path, window.location.origin);
  for (const [k, v] of Object.entries(opts.query ?? {})) {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  }
  const headers: Record<string, string> = { ...opts.headers };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";

  let res: Response;
  track(1);
  try {
    res = await fetch(url, {
      method: opts.method ?? "GET",
      headers,
      credentials: "include",
      body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
    });
  } catch {
    throw new ApiError(0, "NETWORK", "Network error");
  } finally {
    track(-1);
  }

  // Login, register and refresh answer 401 for their own reasons; everything else may just need a new token.
  const ownAuth = path === "/auth/login" || path === "/auth/register" || path === "/auth/refresh";
  if (res.status === 401 && !retried && !ownAuth) {
    const result = await refreshSession();
    if (typeof result === "object") return api<T>(path, opts, true);
    if (result === "unavailable") throw new ApiError(0, "NETWORK", "Session could not be renewed");
    if (accessToken) {
      accessToken = null;
      onSessionLost?.();
    }
  }
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** A random key for an idempotent request. Older browsers lack crypto.randomUUID, so build one by hand there. */
export function idempotencyKey(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Uploads a file with progress (0 to 100). fetch cannot report upload progress, so this uses
 * XMLHttpRequest; it follows the same auth, refresh-once and error rules as api().
 */
export function upload<T>(form: FormData, onProgress: (percent: number) => void, retried = false): Promise<T> {
  track(1);
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE}/files`);
    xhr.withCredentials = true;
    if (accessToken) xhr.setRequestHeader("Authorization", `Bearer ${accessToken}`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onerror = () => reject(new ApiError(0, "NETWORK", "Network error"));
    xhr.onload = async () => {
      if (xhr.status === 401 && !retried) {
        const result = await refreshSession();
        if (typeof result === "object") {
          resolve(upload<T>(form, onProgress, true));
          return;
        }
        if (result === "expired" && accessToken) {
          accessToken = null;
          onSessionLost?.();
        }
      }
      let data: { error?: { code?: string; message?: string; field_errors?: Record<string, string> } } | null = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        /* not JSON */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as T);
      else if (data?.error?.code) {
        reject(new ApiError(xhr.status, data.error.code, data.error.message ?? "", data.error.field_errors ?? {}));
      } else reject(new ApiError(xhr.status, fallbackCode(xhr.status), xhr.statusText));
    };
    xhr.send(form);
  }).finally(() => track(-1));
}
