// Thin wrapper around fetch. Every request carries the X-User header, which
// stands in for real login until that exists.

const USER_KEY = "ipms.user";
export const DEFAULT_USER = "dev.user";

export function getApiUser(): string {
  return localStorage.getItem(USER_KEY) ?? DEFAULT_USER;
}

export function setApiUser(username: string): void {
  localStorage.setItem(USER_KEY, username);
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const UNREACHABLE_MESSAGE = "Could not reach the backend. Is it running on port 8000?";

export async function apiGet<T>(path: string, params: Record<string, string> = {}): Promise<T> {
  const url = new URL(path, window.location.origin);
  for (const [key, value] of Object.entries(params)) {
    if (value !== "") url.searchParams.set(key, value);
  }

  let response: Response;
  try {
    response = await fetch(url, { headers: { "X-User": getApiUser(), Accept: "application/json" } });
  } catch {
    throw new ApiError(0, UNREACHABLE_MESSAGE);
  }

  if (!response.ok) {
    let detail: string | undefined;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      // Not JSON: usually the dev proxy reporting that the backend is down.
    }
    if (!detail && response.status >= 500) detail = UNREACHABLE_MESSAGE;
    throw new ApiError(response.status, detail ?? response.statusText);
  }
  return (await response.json()) as T;
}
