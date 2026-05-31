/**
 * Lightweight fetch client for the YouTube Script Studio backend.
 *
 * The backend is a local FastAPI server (`uvicorn backend.app:app --reload`).
 * Endpoints are intentionally not hard-coded here beyond a couple of helpers;
 * feature pages compose paths and pass them to `apiFetch` / `streamSSE`.
 */

/** Resolved backend base URL. Defaults to the local FastAPI dev server. */
export const API_URL: string =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ??
  "http://localhost:8000";

/** Error thrown when the backend responds with a non-2xx status. */
export class ApiError extends Error {
  readonly status: number;
  readonly body: string;

  constructor(status: number, body: string) {
    super(`API request failed (${status}): ${body || "no body"}`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

/** Join the base URL with a path, tolerating leading slashes. */
export function apiUrl(path: string): string {
  if (/^https?:\/\//.test(path)) return path;
  return `${API_URL}/${path.replace(/^\//, "")}`;
}

export interface ApiFetchOptions extends Omit<RequestInit, "body"> {
  /** JSON-serializable body. Sets the `Content-Type` header automatically. */
  json?: unknown;
  /** Raw body, used when `json` is not provided. */
  body?: BodyInit | null;
}

/**
 * Typed JSON fetch wrapper. Throws {@link ApiError} on non-2xx responses and
 * returns the parsed JSON body (or `undefined` for empty 204 responses).
 */
export async function apiFetch<T = unknown>(
  path: string,
  options: ApiFetchOptions = {},
): Promise<T> {
  const { json, headers, ...rest } = options;
  const init: RequestInit = {
    ...rest,
    headers: {
      Accept: "application/json",
      ...(json !== undefined ? { "Content-Type": "application/json" } : {}),
      ...headers,
    },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  };

  const res = await fetch(apiUrl(path), init);
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, text);
  }
  if (res.status === 204) return undefined as T;

  const contentType = res.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

/** Convenience verbs over {@link apiFetch}. */
export const api = {
  get: <T = unknown>(path: string, options?: ApiFetchOptions) =>
    apiFetch<T>(path, { ...options, method: "GET" }),
  post: <T = unknown>(
    path: string,
    json?: unknown,
    options?: ApiFetchOptions,
  ) => apiFetch<T>(path, { ...options, method: "POST", json }),
  put: <T = unknown>(
    path: string,
    json?: unknown,
    options?: ApiFetchOptions,
  ) => apiFetch<T>(path, { ...options, method: "PUT", json }),
  patch: <T = unknown>(
    path: string,
    json?: unknown,
    options?: ApiFetchOptions,
  ) => apiFetch<T>(path, { ...options, method: "PATCH", json }),
  delete: <T = unknown>(path: string, options?: ApiFetchOptions) =>
    apiFetch<T>(path, { ...options, method: "DELETE" }),
};

export interface StreamSSEOptions {
  /** HTTP method for the streaming request. Defaults to POST. */
  method?: string;
  /** Optional abort signal to cancel the stream. */
  signal?: AbortSignal;
  /** Extra headers merged onto the request. */
  headers?: Record<string, string>;
}

/** A single parsed Server-Sent Event frame. */
export interface SSEEvent {
  /** The `event:` name, or null for a default (unnamed) event. */
  event: string | null;
  /** The concatenated `data:` payload (a string; often JSON). */
  data: string;
}

async function openSSE(
  url: string,
  body: unknown,
  options: StreamSSEOptions,
): Promise<Response> {
  const res = await fetch(apiUrl(url), {
    method: options.method ?? "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...options.headers,
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal: options.signal,
  });
  if (!res.ok || !res.body) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, text);
  }
  return res;
}

/**
 * POST to an SSE endpoint and invoke `onEvent` for each fully-parsed event
 * frame (event name + data). This is the preferred helper: it lets callers
 * distinguish `delta`, `error`, and `done` events. Resolves once the stream
 * closes.
 */
export async function streamSSEEvents(
  url: string,
  body: unknown,
  onEvent: (event: SSEEvent) => void,
  options: StreamSSEOptions = {},
): Promise<void> {
  const res = await openSSE(url, body, options);
  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const flushEvent = (raw: string) => {
    let eventName: string | null = null;
    const dataLines: string[] = [];
    for (const line of raw.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).replace(/^ /, ""));
      }
    }
    if (dataLines.length === 0) return;
    onEvent({ event: eventName, data: dataLines.join("\n") });
  };

  // eslint-disable-next-line no-constant-condition
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const rawEvent = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      flushEvent(rawEvent);
    }
  }
  if (buffer.trim().length > 0) flushEvent(buffer);
}

/**
 * POST to an SSE endpoint and invoke `onChunk` for each `data:` payload as it
 * streams in. Resolves once the stream closes. A literal `data: [DONE]` line
 * is treated as the end-of-stream sentinel and is not forwarded.
 *
 * Prefer {@link streamSSEEvents} for endpoints that emit typed events.
 */
export async function streamSSE(
  url: string,
  body: unknown,
  onChunk: (chunk: string) => void,
  options: StreamSSEOptions = {},
): Promise<void> {
  await streamSSEEvents(
    url,
    body,
    (event) => {
      if (event.data === "[DONE]") return;
      onChunk(event.data);
    },
    options,
  );
}
