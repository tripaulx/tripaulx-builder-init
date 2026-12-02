/**
 * The one place the kit talks HTTP.
 *
 * JSON in, JSON out, errors as {@link TripaulxApiError}. Cookies always travel
 * (`credentials: "include"`): the refresh token and the central session live
 * in HttpOnly cookies the page cannot read. Nothing here logs: request bodies
 * and headers carry passwords and tokens.
 */

import { networkError, parseApiError } from "./errors";

/** The `fetch` the kit uses; tests and SSR pass their own. */
export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

/** Join a base URL (no trailing slash needed) and a path. */
export function joinUrl(base: string, path: string): string {
  return `${base.replace(/\/+$/, "")}/${path.replace(/^\/+/, "")}`;
}

/** Headers of a JSON request, plus `extra`. */
export function jsonHeaders(extra?: HeadersInit): Headers {
  const headers = new Headers(extra);
  headers.set("Accept", "application/json");
  return headers;
}

/** Send `init` and return the raw response; a network failure throws. */
export async function send(fetchImpl: FetchLike, url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetchImpl(url, { credentials: "include", ...init });
  } catch (cause) {
    if ((cause as { name?: string })?.name === "AbortError") throw cause;
    throw networkError(cause);
  }
}

/** Read the body of a response as JSON; empty or non-JSON bodies are `undefined`. */
export async function readJson(response: Response): Promise<unknown> {
  if (response.status === 204) return undefined;
  const text = await response.text();
  if (!text) return undefined;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return undefined;
  }
}

/** Turn a response into its JSON body, or throw its {@link TripaulxApiError}. */
export async function unwrap<T>(response: Response): Promise<T> {
  const body = await readJson(response);
  if (!response.ok) {
    throw parseApiError(response.status, body, response.headers.get("Retry-After"));
  }
  return body as T;
}

/** POST (or `method`) `body` as JSON and return the parsed answer. */
export async function requestJson<T>(
  fetchImpl: FetchLike,
  url: string,
  options: { method?: string; body?: unknown; headers?: HeadersInit; signal?: AbortSignal } = {},
): Promise<T> {
  const headers = jsonHeaders(options.headers);
  const init: RequestInit = { method: options.method ?? "GET", headers, signal: options.signal };
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    init.body = JSON.stringify(options.body);
  }
  return unwrap<T>(await send(fetchImpl, url, init));
}
