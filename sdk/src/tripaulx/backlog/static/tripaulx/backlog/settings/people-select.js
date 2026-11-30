/** A multi-select of users: a summary line that opens a searchable list. */

import { h, icon, setChildren } from "../core/dom.js";

/**
 * Build the control. Returns `{ node, value() }`, where `value()` is the
 * list of selected user ids.
 */
export function createPeopleSelect(t, { label, placeholder, users, selected }) {
  const chosen = new Set(selected);
  const summary = h("span", { class: "summary" });
  const list = h("div", { class: "people__list" });
  const search = h("input", {
    class: "input",
    type: "search",
    placeholder: t("people.search"),
    "aria-label": t("people.search"),
    oninput: () => drawList(),
  });

  function drawSummary() {
    const names = users.filter((user) => chosen.has(user.id)).map((user) => user.name);
    summary.textContent = names.length ? names.join(", ") : placeholder;
    summary.classList.toggle("muted", names.length === 0);
    count.textContent = names.length ? t("people.count", { count: names.length }) : "";
  }

  function drawList() {
    const term = search.value.trim().toLowerCase();
    const visible = users.filter(
      (user) =>
        !term ||
        user.name.toLowerCase().includes(term) ||
        user.email.toLowerCase().includes(term),
    );
    setChildren(
      list,
      visible.length
        ? visible.map((user) =>
            h(
              "label",
              null,
              h("input", {
                type: "checkbox",
                checked: chosen.has(user.id),
                onchange: (event) => {
                  if (event.target.checked) chosen.add(user.id);
                  else chosen.delete(user.id);
                  drawSummary();
                },
              }),
              h("span", null, user.name),
              user.name !== user.email ? h("small", null, user.email) : null,
            ),
          )
        : h("p", { class: "muted" }, t("people.none")),
    );
  }

  const count = h("span", { class: "badge tone-neutral" });
  const node = h(
    "details",
    { class: "people" },
    h("summary", { "aria-label": label }, summary, count, icon("down")),
    h("div", { class: "people__panel" }, search, list),
  );
  drawSummary();
  drawList();
  return { node, value: () => users.filter((user) => chosen.has(user.id)).map((user) => user.id) };
}
