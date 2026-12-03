import { describe, expect, it } from "vitest";

import { TripaulxApiError, parseApiError, parseRetryAfter } from "../src/core/errors";
import { createTripaulxClient } from "../src/core/client";
import { fakeServer } from "./fake-server";

describe("parseApiError", () => {
  it("reads the SDK envelope with code, retry_after and the extra flags", () => {
    const error = parseApiError(429, { detail: "Too many attempts.", code: "locked", retry_after: 120 });
    expect(error).toBeInstanceOf(TripaulxApiError);
    expect(error.status).toBe(429);
    expect(error.code).toBe("locked");
    expect(error.detail).toBe("Too many attempts.");
    expect(error.retryAfter).toBe(120);
    expect(error.isLockout).toBe(true);
  });

  it("derives a code from the boolean flags of older servers", () => {
    expect(parseApiError(403, { detail: "x", password_required: true }).code).toBe("password_required");
    expect(parseApiError(400, { detail: "x", passkey_unavailable: true }).code).toBe("passkey_unavailable");
    expect(parseApiError(401, { detail: "x" }).code).toBe("unauthorized");
    expect(parseApiError(429, { detail: "Request was throttled." }).code).toBe("throttled");
  });

  it("collects DRF field errors and the single-field form", () => {
    const drf = parseApiError(400, { email: ["Enter a valid e-mail address."], code: ["Required."] });
    expect(drf.fields).toEqual({ email: ["Enter a valid e-mail address."], code: ["Required."] });
    expect(drf.code).toBe("invalid");
    expect(drf.detail).toBe("Enter a valid e-mail address.");
    const single = parseApiError(400, { detail: "Too short.", code: "password_rejected", field: "password" });
    expect(single.fields).toEqual({ password: ["Too short."] });
    expect(single.code).toBe("password_rejected");
    expect(parseApiError(400, { non_field_errors: ["Nope."] }).detail).toBe("Nope.");
  });

  it("reads the fields of the SDK validation envelope, a field named code included", () => {
    const body = {
      email: ["Enter a valid e-mail address."],
      detail: "Enter a valid e-mail address.",
      code: "invalid",
      fields: { email: ["Enter a valid e-mail address."], code: ["This field is required."] },
    };
    const error = parseApiError(400, body);
    expect(error.code).toBe("invalid");
    expect(error.detail).toBe("Enter a valid e-mail address.");
    expect(error.fields).toEqual({
      email: ["Enter a valid e-mail address."],
      code: ["This field is required."],
    });
  });

  it("falls back to the Retry-After header, in seconds or as a date", () => {
    expect(parseApiError(429, { detail: "x" }, "30").retryAfter).toBe(30);
    const now = Date.parse("2026-01-01T00:00:00Z");
    expect(parseRetryAfter("Thu, 01 Jan 2026 00:01:00 GMT", now)).toBe(60);
    expect(parseRetryAfter("soon")).toBeUndefined();
    expect(parseApiError(429, { retry_after: 5 }, "30").retryAfter).toBe(5);
  });

  it("survives bodies that are not JSON objects", () => {
    expect(parseApiError(502, undefined).code).toBeUndefined();
    expect(parseApiError(500, "<html>").detail).toBeUndefined();
  });
});

describe("errors from requests", () => {
  it("turns a network failure into status 0", async () => {
    const client = createTripaulxClient({
      baseUrl: "https://app.example.com",
      fetch: () => Promise.reject(new TypeError("Failed to fetch")),
    });
    await expect(client.central.workspaces()).rejects.toMatchObject({ status: 0, code: "network" });
  });

  it("reads the header of a real answer", async () => {
    const server = fakeServer().on("POST", "/api/central/start/", {
      status: 429,
      body: { detail: "Request was throttled." },
      headers: { "Retry-After": "42" },
    });
    const client = createTripaulxClient({ baseUrl: "https://app.example.com", fetch: server.fetch });
    await expect(client.central.start("a@example.com")).rejects.toMatchObject({ status: 429, retryAfter: 42 });
  });
});
