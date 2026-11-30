import assert from "node:assert/strict";
import { test } from "node:test";

import {
  ApiError,
  createClient,
  messageOf,
} from "../../../src/tripaulx/backlog/static/tripaulx/backlog/core/api.js";
import { listParams } from "../../../src/tripaulx/backlog/static/tripaulx/backlog/page/filters.js";
import {
  pageCount,
  pageWindow,
} from "../../../src/tripaulx/backlog/static/tripaulx/backlog/page/pagination.js";
import {
  base64urlToBytes,
  bytesToBase64url,
  decodeRequestOptions,
  encodeAssertion,
} from "../../../src/tripaulx/backlog/static/tripaulx/backlog/settings/webauthn.js";

function fakeFetch(...answers) {
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, ...init });
    const [status, body] = answers[Math.min(calls.length - 1, answers.length - 1)];
    return { status, ok: status < 400, json: async () => body, blob: async () => body };
  };
  return { calls, fetchImpl };
}

test("sends the bearer token, the locale and JSON bodies", async () => {
  const { calls, fetchImpl } = fakeFetch([200, { ok: true }]);
  const client = createClient({
    apiBase: "/api/v1/backlog",
    getToken: async () => "token-1",
    locale: "pt-BR",
    fetchImpl,
  });
  await client.updateItem("abc", { status: "done" });
  assert.equal(calls[0].url, "/api/v1/backlog/items/abc/");
  assert.equal(calls[0].method, "PATCH");
  assert.equal(calls[0].headers.Authorization, "Bearer token-1");
  assert.equal(calls[0].headers["Accept-Language"], "pt-BR");
  assert.equal(calls[0].body, '{"status":"done"}');
  await client.listItems({ page: 2, open: 1, kind: "" });
  assert.equal(calls[1].url, "/api/v1/backlog/items/?page=2&open=1");
  await client.removeDomain("a/b.example.com");
  assert.equal(calls[2].url, "/api/v1/backlog/settings/domains/a%2Fb.example.com/");
});

test("a 401 asks for a fresh token once and retries", async () => {
  const { calls, fetchImpl } = fakeFetch([401, {}], [200, { can_report: true }]);
  const asked = [];
  const client = createClient({
    apiBase: "/api/",
    getToken: async (force) => (asked.push(force), force ? "new" : "old"),
    fetchImpl,
  });
  assert.deepEqual(await client.permission(), { can_report: true });
  assert.deepEqual(asked, [false, true]);
  assert.equal(calls[1].headers.Authorization, "Bearer new");
});

test("errors carry the server message and the status", async () => {
  const { fetchImpl } = fakeFetch([400, { detail: "Wrong password." }]);
  const client = createClient({ apiBase: "/api/", fetchImpl });
  await assert.rejects(client.addDomain({}), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 400);
    assert.equal(error.message, "Wrong password.");
    return true;
  });
  assert.equal(messageOf({ description: ["This field is required."] }), "This field is required.");
  assert.equal(messageOf(null), "");
});

test("list parameters and pagination", () => {
  assert.deepEqual(listParams({ status: "open", kind: "", person: "" }, 1), {
    page: 1,
    open: 1,
  });
  assert.deepEqual(listParams({ status: "done", kind: "bug", person: "7" }, 3), {
    page: 3,
    status: "done",
    kind: "bug",
    created_by: "7",
  });
  assert.deepEqual(pageWindow(5, 10), [1, "gap", 4, 5, 6, "gap", 10]);
  assert.deepEqual(pageWindow(1, 3), [1, 2, 3]);
  assert.deepEqual(pageWindow(1, 1), [1]);
  assert.equal(pageCount(0, 20), 1);
  assert.equal(pageCount(41, 20), 3);
});

test("webauthn values survive the JSON round trip", () => {
  const bytes = Uint8Array.from([0, 250, 251, 252, 253, 254, 255, 62, 63]);
  const text = bytesToBase64url(bytes);
  assert.doesNotMatch(text, /[+/=]/);
  assert.deepEqual([...base64urlToBytes(text)], [...bytes]);

  const options = decodeRequestOptions({
    challenge: text,
    rpId: "acme.example.com",
    allowCredentials: [{ id: text, type: "public-key" }],
  });
  assert.deepEqual([...options.challenge], [...bytes]);
  assert.deepEqual([...options.allowCredentials[0].id], [...bytes]);
  assert.equal(decodeRequestOptions({ challenge: text }).allowCredentials.length, 0);

  const assertion = encodeAssertion({
    id: "cred",
    rawId: bytes.buffer,
    type: "public-key",
    response: {
      clientDataJSON: bytes.buffer,
      authenticatorData: bytes.buffer,
      signature: bytes.buffer,
      userHandle: null,
    },
  });
  assert.equal(assertion.rawId, text);
  assert.equal(assertion.response.signature, text);
  assert.equal(assertion.response.userHandle, null);
  assert.deepEqual(assertion.clientExtensionResults, {});
});
