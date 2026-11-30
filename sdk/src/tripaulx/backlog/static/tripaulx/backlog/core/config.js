/**
 * Global defaults of the backlog components.
 *
 * Each element may override them with its own attributes (`api-base`, `lang`)
 * and its `getToken` property; `configure()` sets them once for the page.
 */

const config = {
  apiBase: "/api/v1/backlog/",
  /** `async (forceRefresh) => accessToken`; called again with `true` on a 401. */
  getToken: null,
  /** "en" or "pt-BR"; empty follows the page language. */
  locale: "",
};

/** Set the defaults used by every backlog element on the page. */
export function configure(options = {}) {
  for (const key of Object.keys(config)) {
    if (options[key] !== undefined) config[key] = options[key];
  }
}

/** The defaults in force (read-only by convention). */
export function getConfig() {
  return config;
}

/** Fired on `document` after a request is sent, handled or deleted. */
export const CHANGED_EVENT = "tripaulx-backlog:changed";

/** Fired on `document` whenever the permission (and "new" count) is re-read. */
export const PERMISSION_EVENT = "tripaulx-backlog:permission";

/** Marks the components' own UI, which never enters a screenshot. */
export const UI_ATTRIBUTE = "data-tripaulx-backlog-ui";
