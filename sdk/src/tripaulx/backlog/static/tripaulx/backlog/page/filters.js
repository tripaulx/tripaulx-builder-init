/** The filters above the timeline: status, kind and (for admins) person. */

import { h } from "../core/dom.js";
import { KINDS, STATUSES } from "../core/meta.js";

/** Query parameters of the list for the chosen filters and page. */
export function listParams(filters, page) {
  const params = { page };
  if (filters.status === "open") params.open = 1;
  else if (filters.status) params.status = filters.status;
  if (filters.kind) params.kind = filters.kind;
  if (filters.person) params.created_by = filters.person;
  return params;
}

function select(label, value, options, onChange) {
  return h(
    "select",
    {
      class: "input",
      "aria-label": label,
      onchange: (event) => onChange(event.target.value),
    },
    options.map(([optionValue, text]) =>
      h("option", { value: optionValue, selected: optionValue === value }, text),
    ),
  );
}

/** Render the filter row; `onChange(name, value)` reports each change. */
export function renderFilters(t, { filters, users, isAdmin, onChange }) {
  const statuses = [
    ["open", t("filter.open")],
    ["", t("filter.allStatuses")],
    ...STATUSES.map((status) => [status.value, t(`status.${status.value}`)]),
  ];
  const kinds = [
    ["", t("filter.allKinds")],
    ...KINDS.map((kind) => [kind.value, t(`kind.${kind.value}`)]),
  ];
  const people = [
    ["", t("filter.allPeople")],
    ...users.map((user) => [String(user.id), user.name]),
  ];
  return h(
    "div",
    { class: "filters" },
    select(t("filter.status"), filters.status, statuses, (value) => onChange("status", value)),
    select(t("filter.kind"), filters.kind, kinds, (value) => onChange("kind", value)),
    isAdmin && users.length
      ? select(t("filter.person"), filters.person, people, (value) =>
          onChange("person", value),
        )
      : null,
  );
}
