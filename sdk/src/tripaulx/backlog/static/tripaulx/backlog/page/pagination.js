/** Numbered pagination of the timeline. */

import { h, icon } from "../core/dom.js";

/**
 * Pages to show around `current`: the first, the last and `radius` on each
 * side, with "gap" where pages are skipped. `pageWindow(5, 10)` gives
 * `[1, "gap", 4, 5, 6, "gap", 10]`.
 */
export function pageWindow(current, total, radius = 1) {
  const wanted = new Set([1, total]);
  for (let page = current - radius; page <= current + radius; page += 1) {
    if (page >= 1 && page <= total) wanted.add(page);
  }
  const pages = [...wanted].filter((page) => page >= 1).sort((a, b) => a - b);
  const out = [];
  for (const page of pages) {
    const previous = out[out.length - 1];
    if (typeof previous === "number" && page - previous > 1) out.push("gap");
    out.push(page);
  }
  return out;
}

/** How many pages `count` items fill. */
export function pageCount(count, pageSize) {
  return Math.max(1, Math.ceil((count || 0) / pageSize));
}

/** Render the pager, or nothing when there is a single page. */
export function renderPagination(t, { page, pages, onPage }) {
  if (pages <= 1) return null;
  const step = (label, iconName, target) =>
    h(
      "button",
      {
        type: "button",
        class: "btn btn--icon",
        "aria-label": label,
        disabled: target < 1 || target > pages,
        onclick: () => onPage(target),
      },
      icon(iconName),
    );
  return h(
    "nav",
    { class: "pagination", "aria-label": t("pagination.label") },
    step(t("pagination.previous"), "left", page - 1),
    pageWindow(page, pages).map((entry) =>
      entry === "gap"
        ? h("span", { class: "gap", "aria-hidden": "true" }, "…")
        : h(
            "button",
            {
              type: "button",
              class: "btn btn--sm",
              "aria-label": t("pagination.page", { page: entry }),
              "aria-current": entry === page ? "page" : null,
              onclick: () => onPage(entry),
            },
            String(entry),
          ),
    ),
    step(t("pagination.next"), "right", page + 1),
  );
}
