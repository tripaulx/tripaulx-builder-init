import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { NotificationCenter } from "../src/core/notification-center";
import { type AppNotification, createNotificationsApi, type NotificationsApi } from "../src/core/notifications";
import { createTripaulxClient } from "../src/core/client";
import { useNotifications } from "../src/react";
import { ORIGIN, WS_A, happyBackend } from "./fake-server";

afterEach(() => vi.useRealTimers());

const PATH = `/w/${WS_A}/api/v1/notifications/`;
const note = (id: string, read = false): AppNotification => ({
  id,
  kind: "order",
  tone: "info",
  title: id,
  body: "",
  url: "",
  data: {},
  read,
  created_at: "2026-01-01T00:00:00Z",
});

/** An in-memory server: `rows` newest first. */
function fakeApi(rows: AppNotification[]) {
  const api = {
    list: vi.fn(async ({ unread }: { unread?: boolean } = {}) => ({
      results: rows.filter((n) => !unread || !n.read),
      cursor: null as string | null,
    })),
    unread: vi.fn(async () => rows.filter((n) => !n.read).length),
    markRead: vi.fn(async (ids?: string[]) => {
      for (const n of rows) if (!ids || ids.includes(n.id)) n.read = true;
      return 1;
    }),
    preferences: vi.fn(),
    setPreference: vi.fn(),
  };
  return api as typeof api & NotificationsApi;
}

describe("createNotificationsApi", () => {
  const setup = () => {
    const server = happyBackend();
    const session = createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch }).workspace(WS_A);
    return { server, api: createNotificationsApi(session) };
  };

  it("lists with a cursor taken from the next link, whatever its host", async () => {
    const { server, api } = setup();
    server.on("GET", PATH, { body: { results: [note("a")], next: "http://internal/x/?cursor=cD0%3D&page_size=1" } });
    const page = await api.list({ pageSize: 1, unread: true });
    expect(page.cursor).toBe("cD0=");
    await api.list({ cursor: page.cursor });
    expect(server.to(PATH).map((c) => new URL(c.url).search)).toEqual(["?unread=true&page_size=1", "?cursor=cD0%3D"]);
  });

  it("marks all without ids, and an empty list marks nothing", async () => {
    const { server, api } = setup();
    server.on("POST", `${PATH}read/`, { body: { updated: 2 } });
    expect(await api.markRead([])).toBe(0);
    expect(server.to(`${PATH}read/`)).toHaveLength(0);
    expect(await api.markRead()).toBe(2);
    expect(await api.markRead(Array.from({ length: 201 }, (_, i) => String(i)))).toBe(4);
    const sizes = server.to(`${PATH}read/`).map((c) => (c.body as { ids?: string[] }).ids?.length);
    expect(sizes).toEqual([undefined, 200, 1]);
  });

  it("changes one preference", async () => {
    const { server, api } = setup();
    server.on("PATCH", `${PATH}preferences/`, { body: { channels: [], kinds: [] } });
    await api.setPreference("order", "email", false);
    expect(server.to(`${PATH}preferences/`)[0]!.body).toEqual({ kind: "order", channel: "email", enabled: false });
  });
});

describe("NotificationCenter", () => {
  it("announces only what arrives after the start, once", async () => {
    const rows = [note("old")];
    const onNew = vi.fn();
    const center = new NotificationCenter(fakeApi(rows), { onNew });
    await center.refresh();
    expect(center.getSnapshot().unread).toBe(1);
    expect(onNew).not.toHaveBeenCalled();
    await center.load();
    rows.unshift(note("new"));
    await center.refresh();
    await center.refresh();
    expect(onNew).toHaveBeenCalledTimes(1);
    expect(onNew.mock.calls[0]![0].map((n: AppNotification) => n.id)).toEqual(["new"]);
    expect(center.getSnapshot().items!.map((n) => n.id)).toEqual(["new", "old"]);
  });

  it("marks as read at once and keeps the server's count", async () => {
    const center = new NotificationCenter(fakeApi([note("a"), note("b")]));
    await center.load();
    const done = center.markRead(["a"]);
    expect(center.getSnapshot().items!.map((n) => n.read)).toEqual([true, false]);
    await done;
    expect(center.getSnapshot().unread).toBe(1);
    await center.markRead();
    expect(center.getSnapshot().unread).toBe(0);
  });

  it("goes back to the server's state when marking fails", async () => {
    const api = fakeApi([note("a")]);
    const failure = new Error("offline");
    api.markRead.mockRejectedValueOnce(failure);
    const center = new NotificationCenter(api);
    await center.load();
    await center.markRead();
    expect(center.getSnapshot()).toMatchObject({ unread: 1, error: failure });
    expect(center.getSnapshot().items![0]!.read).toBe(false);
  });

  it("adds the next page without repeating rows", async () => {
    const api = fakeApi([]);
    api.list.mockResolvedValueOnce({ results: [note("a"), note("b")], cursor: "c1" });
    api.list.mockResolvedValueOnce({ results: [note("b"), note("c")], cursor: null });
    const center = new NotificationCenter(api);
    await center.load();
    expect(center.getSnapshot().hasMore).toBe(true);
    await center.loadMore();
    await center.loadMore();
    expect(api.list).toHaveBeenCalledTimes(2);
    expect(center.getSnapshot().items!.map((n) => n.id)).toEqual(["a", "b", "c"]);
  });

  it("polls while visible and drops late answers after stop", async () => {
    vi.useFakeTimers();
    const api = fakeApi([note("a")]);
    const center = new NotificationCenter(api, { interval: 1000 });
    center.start();
    await vi.advanceTimersByTimeAsync(2000);
    expect(api.unread).toHaveBeenCalledTimes(3);
    const late = center.refresh();
    center.stop();
    await late;
    expect(center.getSnapshot()).toMatchObject({ unread: null, items: null });
    await vi.advanceTimersByTimeAsync(5000);
    expect(api.unread).toHaveBeenCalledTimes(4);
  });
});

describe("restart", () => {
  it("checks again at once when stopped and started during a check", async () => {
    const center = new NotificationCenter(fakeApi([note("a")]));
    center.start();
    center.stop();
    center.start();
    await waitFor(() => expect(center.getSnapshot().unread).toBe(1));
    center.stop();
  });
});

describe("useNotifications", () => {
  it("runs while enabled and forgets on sign-out", async () => {
    const session = { json: vi.fn(async (path: string) => (path.endsWith("unread/") ? { count: 1 } : { results: [note("a")], next: null })) };
    const source = session as unknown as Parameters<typeof useNotifications>[0];
    const { result, rerender } = renderHook(({ enabled }) => useNotifications(source, { enabled }), {
      initialProps: { enabled: true },
    });
    await waitFor(() => expect(result.current.unread).toBe(1));
    await act(() => result.current.load());
    expect(result.current.items).toHaveLength(1);
    rerender({ enabled: false });
    expect(result.current).toMatchObject({ unread: null, items: null });
  });
});
