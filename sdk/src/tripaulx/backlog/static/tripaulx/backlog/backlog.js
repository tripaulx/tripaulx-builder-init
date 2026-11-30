/**
 * tripaulx backlog: web components for the backlog API.
 *
 *   <script type="module" src="/static/tripaulx/backlog/backlog.js"></script>
 *   <tripaulx-backlog-capture></tripaulx-backlog-capture>   in the signed-in layout
 *   <tripaulx-backlog-page></tripaulx-backlog-page>         on the /backlog route
 *
 * The host application supplies the access token, once for the page:
 *
 *   import { configure } from "/static/tripaulx/backlog/backlog.js";
 *   configure({ getToken: async (forceRefresh) => accessToken });
 *
 * or per element (`element.getToken = ...`). See the backlog guide for the
 * attributes, events and CSS custom properties.
 */

import { BacklogCaptureElement } from "./capture/capture-element.js";
import { createClient } from "./core/api.js";
import { define } from "./core/base-element.js";
import {
  CHANGED_EVENT,
  PERMISSION_EVENT,
  configure,
  getConfig,
} from "./core/config.js";
import { BacklogPageElement } from "./page/page-element.js";

define("tripaulx-backlog-capture", BacklogCaptureElement);
define("tripaulx-backlog-page", BacklogPageElement);

/**
 * Read `{ can_report, is_admin, new_count }` with the global configuration:
 * what a host menu needs to show its "Requests" item and the "new" badge.
 */
export function fetchPermission() {
  const { apiBase, getToken, locale } = getConfig();
  return createClient({
    apiBase,
    getToken: (force) => getToken?.(force),
    locale,
  }).permission();
}

export {
  BacklogCaptureElement,
  BacklogPageElement,
  CHANGED_EVENT,
  PERMISSION_EVENT,
  configure,
};
