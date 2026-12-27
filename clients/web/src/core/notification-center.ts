/** The live state of the bell: badge, list and what just arrived. */

import type { AppNotification, NotificationsApi } from "./notifications";

export interface NotificationState {
  /** Number on the bell; null until the first answer. */
  unread: number | null;
  /** Null until `load()`. */
  items: AppNotification[] | null;
  hasMore: boolean;
  loading: boolean;
  /** The last `load`, `loadMore` or `markRead` that failed; null when fine. */
  error: unknown;
}

export interface NotificationCenterOptions {
  /** Milliseconds between two checks of the badge. Default: one minute. */
  interval?: number;
  /** Called once with the unread notifications that arrived since `start()`. */
  onNew?: (items: AppNotification[]) => void;
}

const INITIAL: NotificationState = { unread: null, items: null, hasMore: false, loading: false, error: null };

export class NotificationCenter {
  #api: NotificationsApi;
  #options: NotificationCenterOptions;
  #state: NotificationState = INITIAL;
  #listeners = new Set<() => void>();
  #cursor: string | null = null;
  #timer: ReturnType<typeof setInterval> | null = null;
  /** Bumped by `stop` and by every change made here: older answers are dropped. */
  #epoch = 0;
  #seen: Set<string> | null = null;
  /** Epoch of the check under way, so a restart never waits for an old one. */
  #checking: number | null = null;

  constructor(api: NotificationsApi, options: NotificationCenterOptions = {}) {
    this.#api = api;
    this.#options = options;
  }

  /** Stable object for `useSyncExternalStore`; replaced on every change. */
  getSnapshot = (): NotificationState => this.#state;

  subscribe = (listener: () => void): (() => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  /** Start checking the badge now, on the interval and when the tab is back. */
  start(): void {
    if (this.#timer !== null) return;
    this.#timer = setInterval(this.#tick, this.#options.interval ?? 60_000);
    if (typeof document !== "undefined") document.addEventListener("visibilitychange", this.#tick);
    void this.refresh();
  }

  /** Stop checking and forget everything (sign-out, another workspace). */
  stop(): void {
    if (this.#timer !== null) clearInterval(this.#timer);
    this.#timer = null;
    if (typeof document !== "undefined") document.removeEventListener("visibilitychange", this.#tick);
    this.#epoch += 1;
    this.#seen = null;
    this.#cursor = null;
    this.#set(INITIAL);
  }

  /** Check the badge; when something arrived, bring it (and update the list). */
  async refresh(): Promise<void> {
    const epoch = this.#epoch;
    if (this.#checking === epoch) return;
    this.#checking = epoch;
    try {
      const unread = await this.#api.unread();
      const newest = unread > 0 || this.#seen === null ? (await this.#api.list({ unread: true })).results : [];
      if (epoch !== this.#epoch) return;
      this.#set({ unread });
      this.#announce(newest);
    } catch {
      // Offline or signed out: the next check settles it.
    } finally {
      if (this.#checking === epoch) this.#checking = null;
    }
  }

  /** Load the first page of the list (opening the panel). */
  load(): Promise<void> {
    return this.#page(null);
  }

  /** Load the next page, if any. */
  async loadMore(): Promise<void> {
    if (this.#cursor !== null && !this.#state.loading) await this.#page(this.#cursor);
  }

  /** Mark some (or all) as read: at once here, then on the server. */
  async markRead(ids?: string[]): Promise<void> {
    if (ids && ids.length === 0) return;
    this.#epoch += 1;
    const chosen = ids ? new Set(ids) : null;
    const items = this.#state.items?.map((n) => (!chosen || chosen.has(n.id) ? { ...n, read: true } : n)) ?? null;
    this.#set({ items, loading: false, error: null, ...(chosen ? {} : { unread: 0 }) });
    const epoch = this.#epoch;
    try {
      await this.#api.markRead(ids);
      const unread = await this.#api.unread();
      if (epoch === this.#epoch) this.#set({ unread });
    } catch (error) {
      if (epoch !== this.#epoch) return;
      this.#set({ error });
      // Undo what the server did not do.
      await this.load();
      if (epoch === this.#epoch) this.#set({ error });
      await this.refresh();
    }
  }

  #tick = (): void => {
    if (typeof document === "undefined" || document.visibilityState === "visible") void this.refresh();
  };

  async #page(cursor: string | null): Promise<void> {
    const epoch = this.#epoch;
    this.#set({ loading: true, error: null });
    try {
      const page = await this.#api.list({ cursor });
      if (epoch !== this.#epoch) return;
      const before = cursor === null ? [] : (this.#state.items ?? []);
      const known = new Set(before.map((n) => n.id));
      this.#cursor = page.cursor;
      this.#set({
        items: [...before, ...page.results.filter((n) => !known.has(n.id))],
        hasMore: page.cursor !== null,
        loading: false,
      });
    } catch (error) {
      if (epoch === this.#epoch) this.#set({ loading: false, error });
    }
  }

  #announce(newest: AppNotification[]): void {
    const seen = this.#seen;
    this.#seen = new Set([...(seen ?? []), ...newest.map((n) => n.id)]);
    if (seen === null) return; // what was already waiting is not news
    const fresh = newest.filter((n) => !seen.has(n.id));
    if (fresh.length === 0) return;
    const items = this.#state.items;
    if (items) {
      const known = new Set(items.map((n) => n.id));
      this.#set({ items: [...fresh.filter((n) => !known.has(n.id)), ...items] });
    }
    this.#options.onNew?.(fresh);
  }

  #set(change: Partial<NotificationState>): void {
    this.#state = { ...this.#state, ...change };
    for (const listener of [...this.#listeners]) listener();
  }
}
