/**
 * The error every call of the kit throws when the server says no.
 *
 * The backend answers errors as `{detail, code, ...extra}`; validation errors
 * also carry `{field: [messages]}` and the same messages under `fields`
 * (older servers send only the field keys). Both are folded into one shape, so
 * screens branch on `code` and `status` and show `detail` (already translated
 * by the server) or the per-field messages in `fields`.
 */

/** Fields of a {@link TripaulxApiError}. */
export interface TripaulxApiErrorInit {
  status: number;
  code?: string;
  detail?: string;
  retryAfter?: number;
  fields?: Record<string, string[]>;
  body?: unknown;
}

/** An HTTP error (or a network failure, `status` 0) of the backend. */
export class TripaulxApiError extends Error {
  /** HTTP status; 0 when the request never got an answer. */
  readonly status: number;
  /** Stable machine-readable code (e.g. `invalid_password`, `locked`). */
  readonly code?: string;
  /** Message for people, translated by the server. */
  readonly detail?: string;
  /** Seconds to wait before trying again (lockouts and throttles). */
  readonly retryAfter?: number;
  /** Messages per field of a form. */
  readonly fields?: Record<string, string[]>;
  /** The parsed body, for anything this class does not model. */
  readonly body?: unknown;

  constructor(init: TripaulxApiErrorInit) {
    super(init.detail || init.code || `HTTP ${init.status}`);
    this.name = "TripaulxApiError";
    this.status = init.status;
    this.code = init.code;
    this.detail = init.detail;
    this.retryAfter = init.retryAfter;
    this.fields = init.fields;
    this.body = init.body;
  }

  /** Whether the caller must wait (`retryAfter`) before trying again. */
  get isLockout(): boolean {
    return this.status === 429 || this.status === 423;
  }
}

/** Boolean flags older answers carry instead of a `code`, by priority. */
const FLAG_CODES = [
  "password_required",
  "passkey_required",
  "passkey_unavailable",
  "email_verification_required",
] as const;

const STATUS_CODES: Record<number, string> = {
  401: "unauthorized",
  403: "forbidden",
  404: "not_found",
  423: "locked",
  429: "throttled",
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function messages(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) return value.filter((item): item is string => typeof item === "string");
  return [];
}

/** Parse a `Retry-After` value: seconds or an HTTP date. */
export function parseRetryAfter(value: unknown, now: number = Date.now()): number | undefined {
  if (typeof value === "number" && Number.isFinite(value)) return Math.max(0, Math.ceil(value));
  if (typeof value !== "string" || !value.trim()) return undefined;
  const seconds = Number(value);
  if (Number.isFinite(seconds)) return Math.max(0, Math.ceil(seconds));
  const date = Date.parse(value);
  return Number.isNaN(date) ? undefined : Math.max(0, Math.ceil((date - now) / 1000));
}

function fieldsOf(body: Record<string, unknown>): Record<string, string[]> | undefined {
  const fields: Record<string, string[]> = {};
  if (typeof body.field === "string" && typeof body.detail === "string") {
    fields[body.field] = [body.detail];
  }
  // The SDK envelope lists every field under "fields", so a field named
  // "code" or "detail" keeps its messages; older answers only have top-level
  // arrays (a field may be named "code" there too: arrays are always fields).
  const listed = isRecord(body.fields) ? body.fields : {};
  for (const [key, value] of [...Object.entries(body), ...Object.entries(listed)]) {
    if (key === "detail" || !Array.isArray(value)) continue;
    const found = messages(value);
    if (found.length) fields[key] = found;
  }
  return Object.keys(fields).length ? fields : undefined;
}

function codeOf(status: number, body: Record<string, unknown>, fields?: object): string | undefined {
  if (typeof body.code === "string" && body.code) return body.code;
  const flag = FLAG_CODES.find((name) => body[name] === true);
  if (flag) return flag;
  if (status === 400 && fields) return "invalid";
  return STATUS_CODES[status];
}

/** Build the error of an answer from its status, parsed body and headers. */
export function parseApiError(
  status: number,
  body: unknown,
  retryAfterHeader?: string | null,
): TripaulxApiError {
  const record = isRecord(body) ? body : {};
  const fields = fieldsOf(record);
  const detail =
    messages(record.detail)[0] ??
    messages(record.non_field_errors)[0] ??
    (fields ? Object.values(fields)[0]?.[0] : undefined);
  const retryAfter = parseRetryAfter(record.retry_after) ?? parseRetryAfter(retryAfterHeader);
  return new TripaulxApiError({
    status,
    code: codeOf(status, record, fields),
    detail,
    retryAfter,
    fields,
    body,
  });
}

/** The error of a request that never got an answer (offline, CORS, DNS). */
export function networkError(cause: unknown): TripaulxApiError {
  const error = new TripaulxApiError({ status: 0, code: "network" });
  (error as { cause?: unknown }).cause = cause;
  return error;
}
