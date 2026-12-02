import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { createTripaulxClient } from "../src/core/client";
import { TripaulxProvider, useCentralLogin, useCountdown, useSwitchWorkspace, useWorkspaceSession } from "../src/react";
import { ORIGIN, WS_A, WS_B, happyBackend, user, workspace, type FakeServer } from "./fake-server";

afterEach(() => vi.useRealTimers());

function wrapperFor(server: FakeServer) {
  const client = createTripaulxClient({ baseUrl: ORIGIN, fetch: server.fetch });
  const wrapper = ({ children }: { children: ReactNode }) => <TripaulxProvider client={client}>{children}</TripaulxProvider>;
  return { client, wrapper };
}

describe("useCountdown", () => {
  it("counts seconds down to zero and restarts when the value changes", () => {
    vi.useFakeTimers();
    const { result, rerender } = renderHook(({ seconds }) => useCountdown(seconds), { initialProps: { seconds: 3 } });
    expect(result.current).toBe(3);
    act(() => vi.advanceTimersByTime(2000));
    expect(result.current).toBe(1);
    act(() => vi.advanceTimersByTime(5000));
    expect(result.current).toBe(0);
    rerender({ seconds: 10 });
    expect(result.current).toBe(10);
  });
});

describe("useCentralLogin", () => {
  it("drives the steps and exposes the resend countdown", async () => {
    const { wrapper } = wrapperFor(happyBackend());
    const { result } = renderHook(() => useCentralLogin({ restore: false }), { wrapper });
    expect(result.current.step).toBe("email");
    await act(() => result.current.actions.submitEmail("jane@example.com"));
    expect(result.current.step).toBe("code");
    expect(result.current.resendIn).toBeGreaterThanOrEqual(59);
    await act(() => result.current.actions.submitCode("123456"));
    expect(result.current.step).toBe("workspaces");
    expect(result.current.workspaces).toHaveLength(2);
  });

  it("restores a central session kept in the cookie", async () => {
    const { wrapper } = wrapperFor(happyBackend());
    const { result } = renderHook(() => useCentralLogin(), { wrapper });
    await waitFor(() => expect(result.current.step).toBe("workspaces"));
  });

  it("stays on the e-mail when there is no central session", async () => {
    const server = happyBackend().on("GET", "/api/central/workspaces/", {
      status: 401,
      body: { detail: "expired", code: "session_expired" },
    });
    const { wrapper } = wrapperFor(server);
    const { result } = renderHook(() => useCentralLogin(), { wrapper });
    await waitFor(() => expect(server.to("/api/central/workspaces/")).toHaveLength(1));
    await waitFor(() => expect(result.current.busy).toBe(false));
    expect(result.current.step).toBe("email");
    expect(result.current.error).toBeNull();
  });
});

describe("useWorkspaceSession", () => {
  it("checks the refresh cookie, then reports the user", async () => {
    const { wrapper } = wrapperFor(happyBackend());
    const { result } = renderHook(() => useWorkspaceSession(WS_A), { wrapper });
    expect(result.current.status).toBe("checking");
    await waitFor(() => expect(result.current.status).toBe("signed-in"));
    await waitFor(() => expect(result.current.me).toEqual(user));
  });

  it("settles on signed-out without a cookie", async () => {
    const server = happyBackend().on("POST", `/w/${WS_A}/api/auth/token/refresh/`, { status: 401, body: { detail: "no" } });
    const { wrapper } = wrapperFor(server);
    const { result } = renderHook(() => useWorkspaceSession(WS_A), { wrapper });
    await waitFor(() => expect(result.current.status).toBe("signed-out"));
  });
});

describe("useSwitchWorkspace", () => {
  it("enters the other workspace and drops the previous token", async () => {
    const all = [workspace(WS_A, { unlocked: true }), workspace(WS_B, { unlocked: true })];
    const server = happyBackend().on("GET", "/api/central/workspaces/", { body: { workspaces: all } });
    const { client, wrapper } = wrapperFor(server);
    const first = client.workspace(WS_A);
    await first.redeem(`${ORIGIN}/w/${WS_A}/api/auth/enter/`, "pass");
    const { result } = renderHook(() => useSwitchWorkspace(), { wrapper });
    let outcome = { needsUnlock: true };
    await act(async () => {
      outcome = await result.current.switchTo(WS_B);
    });
    expect(outcome).toEqual({ needsUnlock: false });
    expect(client.active()?.id).toBe(WS_B);
    expect(first.isSignedIn()).toBe(false);
    await waitFor(() => expect(server.to(`/w/${WS_A}/api/auth/logout/`)).toHaveLength(1));
    expect(result.current.switching).toBe(false);
  });

  it("asks for the unlock when the target is locked", async () => {
    const { wrapper } = wrapperFor(happyBackend());
    const { result } = renderHook(() => ({ switcher: useSwitchWorkspace(), login: useCentralLogin({ restore: false }) }), {
      wrapper,
    });
    let outcome = { needsUnlock: false };
    await act(async () => {
      outcome = await result.current.switcher.switchTo(WS_B);
    });
    expect(outcome).toEqual({ needsUnlock: true });
    expect(result.current.login.step).toBe("unlock");
    expect(result.current.login.selected?.id).toBe(WS_B);
  });
});
