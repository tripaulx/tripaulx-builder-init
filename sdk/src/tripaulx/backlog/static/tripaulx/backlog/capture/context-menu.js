/** The "send a request" context menu, in the top layer when it can be. */

import { h, icon } from "../core/dom.js";

/**
 * Open the menu at (x, y). `items` are `{ label, iconName, onSelect }`.
 * Returns a function that closes it.
 */
export function openMenu(root, { x, y, items, hint }) {
  const buttons = items.map((item) =>
    h(
      "button",
      {
        type: "button",
        class: "menu__item",
        role: "menuitem",
        onclick: () => {
          close();
          item.onSelect();
        },
      },
      icon(item.iconName),
      item.label,
    ),
  );
  const menu = h(
    "div",
    { class: "menu", role: "menu" },
    buttons,
    hint ? h("div", { class: "menu__hint" }, hint) : null,
  );
  root.append(menu);
  if (typeof menu.showPopover === "function") {
    menu.setAttribute("popover", "manual");
    menu.showPopover();
  }
  const box = menu.getBoundingClientRect();
  menu.style.left = `${Math.max(8, Math.min(x, window.innerWidth - box.width - 8))}px`;
  menu.style.top = `${Math.max(8, Math.min(y, window.innerHeight - box.height - 8))}px`;

  const controller = new AbortController();
  const options = { capture: true, signal: controller.signal };
  let closed = false;
  function close() {
    if (closed) return;
    closed = true;
    controller.abort();
    menu.remove();
  }
  const outside = (event) => {
    if (!event.composedPath().includes(menu)) close();
  };
  document.addEventListener("pointerdown", outside, options);
  document.addEventListener("contextmenu", outside, options);
  document.addEventListener("scroll", close, options);
  window.addEventListener("resize", close, options);
  // In the capture phase the window also sees the blur of every element
  // (e.g. moving between items with the arrows): only the window's own counts.
  window.addEventListener(
    "blur",
    (event) => {
      if (event.target === window) close();
    },
    options,
  );
  menu.addEventListener("keydown", (event) => {
    const index = buttons.indexOf(root.activeElement);
    if (event.key === "Escape") close();
    else if (event.key === "ArrowDown") buttons[(index + 1) % buttons.length].focus();
    else if (event.key === "ArrowUp") {
      buttons[(index - 1 + buttons.length) % buttons.length].focus();
    } else return;
    event.preventDefault();
  });
  buttons[0]?.focus({ preventScroll: true });
  return close;
}
