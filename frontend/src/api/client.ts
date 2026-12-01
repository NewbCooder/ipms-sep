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

interface ValidationItem {
  loc?: (string | number)[];
  msg?: string;
}

/** Turn FastAPI's error body into one readable sentence. */
function errorMessage(body: unknown): string | undefined {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return (detail as ValidationItem[])
      .map((d) => {
        const field = d.loc?.filter((p) => p !== "body").at(-1);
        return field ? `${String(field).replace(/_/g, " ")}: ${d.msg}` : d.msg;
      })
      .join("; ");
  }
  return undefined;
}

async function request<T>(method: string, url: URL, body?: BodyInit, json = false): Promise<T> {
  const headers: Record<string, string> = { "X-User": getApiUser(), Accept: "application/json" };
  if (json) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(url, { method, headers, body });
  } catch {
    throw new ApiError(0, UNREACHABLE_MESSAGE);
  }

  if (!response.ok) {
    let detail: string | undefined;
    try {
      detail = errorMessage(await response.json());
    } catch {
      // Not JSON: usually the dev proxy reporting that the backend is down.
    }
    if (!detail && response.status >= 500) detail = UNREACHABLE_MESSAGE;
    throw new ApiError(response.status, detail ?? response.statusText);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function toUrl(path: string, params: Record<string, string> = {}): URL {
  const url = new URL(path, window.location.origin);
  for (const [key, value] of Object.entries(params)) {
    if (value !== "") url.searchParams.set(key, value);
  }
  return url;
}

export function apiGet<T>(path: string, params: Record<string, string> = {}): Promise<T> {
  return request<T>("GET", toUrl(path, params));
}

export function apiSend<T = void>(method: "POST" | "PATCH" | "PUT" | "DELETE", path: string, body?: unknown): Promise<T> {
  return request<T>(method, toUrl(path), body === undefined ? undefined : JSON.stringify(body), body !== undefined);
}

export function apiUpload<T>(path: string, form: FormData): Promise<T> {
  return request<T>("POST", toUrl(path), form);
}

/**
 * Download a file through fetch (not a plain link), so the X-User header is sent
 * and the audit log records who downloaded it. Returns the file name used.
 */
export async function apiDownload(path: string, params: Record<string, string> = {}): Promise<string> {
  let response: Response;
  try {
    response = await fetch(toUrl(path, params), { headers: { "X-User": getApiUser() } });
  } catch {
    throw new ApiError(0, UNREACHABLE_MESSAGE);
  }
  if (!response.ok) {
    let detail: string | undefined;
    try {
      detail = errorMessage(await response.json());
    } catch {
      // ignore
    }
    throw new ApiError(response.status, detail ?? (response.status >= 500 ? UNREACHABLE_MESSAGE : response.statusText));
  }
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "download";
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return filename;
}

export function downloadUrl(attachmentId: number): string {
  return `/api/attachments/${attachmentId}/download`;
}
