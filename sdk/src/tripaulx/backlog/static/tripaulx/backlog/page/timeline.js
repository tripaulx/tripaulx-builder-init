/** The timeline: requests grouped by day, newest first. */

import { formatDateTime, groupByDay, initials, relativeTime } from "../core/dates.js";
import { h, icon } from "../core/dom.js";
import { kindMeta, statusMeta } from "../core/meta.js";

/** A coloured pill with the label of a kind or status. */
export function badge(tone, text) {
  return h("span", { class: `badge tone-${tone}` }, text);
}

function entry(t, item, { isAdmin, now, onOpen }) {
  const kind = kindMeta(item.kind);
  const status = statusMeta(item.status);
  return h(
    "button",
    { type: "button", class: "entry", onclick: () => onOpen(item) },
    h("span", { class: `marker tone-${kind.tone}` }, icon(kind.icon)),
    h(
      "span",
      null,
      h(
        "span",
        { class: "entry__head" },
        h("span", { class: "entry__number" }, `#${item.number}`),
        badge(kind.tone, t(`kind.${item.kind}`)),
        badge(status.tone, t(`status.${item.status}`)),
        item.has_screenshot
          ? h(
              "span",
              { class: "muted", title: t("list.withScreenshot") },
              icon("image", 14),
              h("span", { class: "sr" }, t("list.withScreenshot")),
            )
          : null,
        h(
          "span",
          { class: "entry__meta" },
          isAdmin
            ? [
                h(
                  "span",
                  { class: "avatar", "aria-hidden": "true" },
                  initials(item.created_by_label),
                ),
                h("span", null, item.created_by_label),
                h("span", { "aria-hidden": "true" }, "·"),
              ]
            : null,
          h(
            "time",
            {
              datetime: item.created_at,
              title: formatDateTime(item.created_at, t.locale),
            },
            relativeTime(item.created_at, t, now),
          ),
        ),
      ),
      h("span", { class: "entry__text" }, item.description),
    ),
  );
}

/** Render the groups; an empty list shows the empty state. */
export function renderTimeline(t, items, options) {
  if (!items.length) {
    return h("div", { class: "empty" }, h("strong", null, t("list.empty")));
  }
  const now = options.now ?? new Date();
  return groupByDay(items, t, now).map((group) =>
    h(
      "section",
      { class: "day" },
      h("h3", null, group.day),
      group.items.map((item) => entry(t, item, { ...options, now })),
    ),
  );
}

/** Refresh the relative times in place (called once a minute). */
export function refreshTimes(root, t, now = new Date()) {
  for (const node of root.querySelectorAll("time[datetime]")) {
    node.textContent = relativeTime(node.getAttribute("datetime"), t, now);
  }
}
