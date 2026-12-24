import { useQuery } from "@tanstack/react-query";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  const csrf = document.cookie
    .split("; ")
    .find((value) => value.startsWith("loglens_csrf="));
  if (csrf) headers.set("X-CSRF-Token", csrf.slice("loglens_csrf=".length));
  if (typeof options.body === "string")
    headers.set("Content-Type", "application/json");
  const response = await fetch("/api" + path, { ...options, headers });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail: unknown = payload?.detail;
    const message = Array.isArray(detail)
      ? detail.map((item) => item.field + " · " + item.message).join("; ")
      : typeof detail === "string"
        ? detail
        : `Request failed (${response.status})`;
    throw new ApiError(response.status, message);
  }
  return response.json() as Promise<T>;
}

export function useApi<T>(path: string, enabled = true) {
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => api<T>(path, { signal }),
    enabled,
  });
}

export function send<T>(path: string, method: string, value?: unknown) {
  return api<T>(path, {
    method,
    body: value === undefined ? undefined : JSON.stringify(value),
  });
}

export function query(
  params: Record<string, string | number | null | undefined>,
) {
  const result = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "")
      result.set(key, String(value));
  }
  return result.size ? "?" + result.toString() : "";
}
