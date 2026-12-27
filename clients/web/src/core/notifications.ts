/**
 * The notification center of one workspace (`tripaulx.notifications`).
 *
 * `createNotificationsApi` is the plain API. `NotificationCenter` keeps the
 * bell alive: it polls the badge while the page is visible, loads the list on
 * demand and says which notifications are new (to ring or show a toast).
 */

import type { WorkspaceSession } from "./workspace";

const BASE = "/api/v1/notifications/";
/** Most ids one "mark as read" takes (server limit). */
const MAX_IDS = 200;

export type NotificationTone = "info" | "success" | "warning" | "danger";

export interface AppNotification {
  id: string;
  /** Kind registered by the project: pick the icon from it. */
  kind: string;
  tone: NotificationTone;
  title: string;
  body: string;
  /** A path of the app or an https address; empty: nothing to open. */
  url: string;
  data: Record<string, unknown>;
  read: boolean;
  created_at: string;
}

export interface NotificationPage {
  results: AppNotification[];
  /** Pass it to `list` for the next page; null on the last one. */
  cursor: string | null;
}

export interface NotificationPreferences {
  channels: { channel: string; label: string }[];
  kinds: {
    kind: string;
    label: string;
    description: string;
    channels: { channel: string; enabled: boolean; locked: boolean }[];
  }[];
}

export interface ListOptions {
  cursor?: string | null;
  unread?: boolean;
  pageSize?: number;
}

export interface NotificationsApi {
  list(options?: ListOptions): Promise<NotificationPage>;
  unread(): Promise<number>;
  /** Mark these as read; without `ids`, all of them. */
  markRead(ids?: string[]): Promise<number>;
  preferences(): Promise<NotificationPreferences>;
  setPreference(kind: string, channel: string, enabled: boolean): Promise<NotificationPreferences>;
}

/** The `cursor` of a `next` link (the link itself may name another host). */
function cursorOf(next: string | null): string | null {
  return next ? new URLSearchParams(next.split("?")[1] ?? "").get("cursor") : null;
}

export function createNotificationsApi(session: Pick<WorkspaceSession, "json">): NotificationsApi {
  // `keepalive`: opening a notification marks it as read while the page leaves.
  const send = <T>(path: string, method: string, body: unknown) =>
    session.json<T>(`${BASE}${path}`, { method, body: JSON.stringify(body), keepalive: true });
  return {
    async list({ cursor, unread, pageSize } = {}) {
      const query = new URLSearchParams();
      if (cursor) query.set("cursor", cursor);
      if (unread) query.set("unread", "true");
      if (pageSize) query.set("page_size", String(pageSize));
      const suffix = query.size > 0 ? `?${query}` : "";
      const page = await session.json<{ results: AppNotification[]; next: string | null }>(`${BASE}${suffix}`);
      return { results: page.results, cursor: cursorOf(page.next) };
    },
    async unread() {
      return (await session.json<{ count: number }>(`${BASE}unread/`)).count;
    },
    async markRead(ids) {
      if (!ids) return (await send<{ updated: number }>("read/", "POST", {})).updated;
      // An empty list means "all" on the server: never send it by accident.
      let updated = 0;
      for (let at = 0; at < ids.length; at += MAX_IDS) {
        updated += (await send<{ updated: number }>("read/", "POST", { ids: ids.slice(at, at + MAX_IDS) })).updated;
      }
      return updated;
    },
    preferences: () => session.json<NotificationPreferences>(`${BASE}preferences/`),
    setPreference: (kind, channel, enabled) =>
      send<NotificationPreferences>("preferences/", "PATCH", { kind, channel, enabled }),
  };
}
