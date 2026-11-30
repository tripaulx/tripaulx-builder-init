/** Tiny DOM helpers: every text goes in as a text node, never as HTML. */

import { ICONS } from "./icons.js";

const PROPERTIES = new Set([
  "checked",
  "disabled",
  "hidden",
  "selected",
  "value",
  "textContent",
  "className",
  "htmlFor",
  "open",
]);

function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

/**
 * Create an element. `class` sets the class, `on*` functions become
 * listeners, known properties are assigned and the rest become attributes.
 */
export function h(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else if (PROPERTIES.has(key)) node[key] = value;
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  append(node, children);
  return node;
}

/** Replace the children of `node`. */
export function setChildren(node, ...children) {
  node.replaceChildren();
  append(node, children);
  return node;
}

const SVG = "http://www.w3.org/2000/svg";

/** A decorative 24x24 stroke icon from the static table in icons.js. */
export function icon(name, size = 16) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("icon");
  for (const d of ICONS[name] ?? []) {
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

/** A coloured notice: `tone` is danger, warning, info or success. */
export function alertBox(tone, title, text) {
  return h(
    "div",
    { class: `alert tone-${tone}`, role: tone === "danger" ? "alert" : "status" },
    title ? h("strong", null, title) : null,
    text ? h("span", null, text) : null,
  );
}

/** A button; `variant` is primary, ghost or danger, `iconName` is optional. */
export function button(label, { variant = "", iconName, small, ...props } = {}) {
  const classes = ["btn", variant && `btn--${variant}`, small && "btn--sm"];
  return h(
    "button",
    { type: "button", class: classes.filter(Boolean).join(" "), ...props },
    iconName ? icon(iconName, small ? 14 : 16) : null,
    h("span", null, label),
  );
}

/** Disable a button while `task` runs, whatever its outcome. */
export async function whileBusy(node, task) {
  node.disabled = true;
  node.setAttribute("aria-busy", "true");
  try {
    return await task();
  } finally {
    node.disabled = false;
    node.removeAttribute("aria-busy");
  }
}
