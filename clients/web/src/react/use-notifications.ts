/** The bell and the notification list of a workspace. */

import { useEffect, useMemo, useRef, useSyncExternalStore } from "react";

import { NotificationCenter, type NotificationState } from "../core/notification-center";
import { type AppNotification, createNotificationsApi, type NotificationsApi } from "../core/notifications";
import type { WorkspaceSession } from "../core/workspace";

export interface UseNotificationsOptions {
  /** Pass false while nobody is signed in. Default: true. */
  enabled?: boolean;
  interval?: number;
  /** Notifications that arrived while the page was open (toast, sound). */
  onNew?: (items: AppNotification[]) => void;
}

export interface Notifications extends NotificationState {
  api: NotificationsApi;
  load(): Promise<void>;
  loadMore(): Promise<void>;
  markRead(ids?: string[]): Promise<void>;
  refresh(): Promise<void>;
}

/**
 * Call it once, in the signed-in layout, and pass the result down: each call
 * polls on its own. `session` needs only `json` (a `WorkspaceSession`, or an
 * object around the app's own HTTP client); keep the same object across renders.
 */
export function useNotifications(
  session: Pick<WorkspaceSession, "json">,
  { enabled = true, interval, onNew }: UseNotificationsOptions = {},
): Notifications {
  const latest = useRef(onNew);
  useEffect(() => {
    latest.current = onNew;
  });
  const api = useMemo(() => createNotificationsApi(session), [session]);
  const center = useMemo(
    () => new NotificationCenter(api, { interval, onNew: (items) => latest.current?.(items) }),
    [api, interval],
  );
  const state = useSyncExternalStore(center.subscribe, center.getSnapshot, center.getSnapshot);

  useEffect(() => {
    if (!enabled) return;
    center.start();
    return () => center.stop();
  }, [center, enabled]);

  const actions = useMemo(
    () => ({
      api,
      load: () => center.load(),
      loadMore: () => center.loadMore(),
      markRead: (ids?: string[]) => center.markRead(ids),
      refresh: () => center.refresh(),
    }),
    [api, center],
  );
  return { ...state, ...actions };
}
