/**
 * Decision Layer API client.
 *
 * Same-origin "/api/*" (proxied by the dev server to the FastAPI backend).
 * The Supabase session access token is attached as a Bearer token — the
 * backend verifies it and enforces authorisation itself.
 */

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export interface ApiRequestOptions {
  method?: string;
  body?: unknown;
}

function apiBaseUrl(): string {
  const injected = process.env.NEXT_PUBLIC_API_URL;
  if (injected) return injected.replace(/\/$/, "");
  return ""; // same-origin
}

export async function apiFetch<T = unknown>(
  path: string,
  accessToken: string | null,
  options: ApiRequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (accessToken) headers["Authorization"] = `Bearer ${accessToken}`;

  const res = await fetch(`${apiBaseUrl()}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    // Always fresh: the app reads the live state of the case workspace
    cache: "no-store",
  });

  if (res.status === 204) return undefined as T;

  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok) {
    const message =
      (data as { detail?: string } | null)?.detail ??
      `Request failed (${res.status})`;
    throw new ApiError(res.status, message);
  }
  return data as T;
}
