/**
 * Full-screen layer over the FROZEN screen: the person drags a rectangle
 * around what they want to show. A modal `<dialog>` puts it in the top layer,
 * above anything the host application has open.
 */

import { button, h, icon } from "../core/dom.js";
import { isValidCrop, rectBetween } from "./geometry.js";

/**
 * Resolves `{ action: "use", rect }`, `{ action: "full" }` or
 * `{ action: "cancel" }`.
 */
export function openCropOverlay(root, t, capture) {
  return new Promise((resolve) => {
    const limit = { width: capture.width, height: capture.height };
    let start = null;
    let rect = null;
    let result = { action: "cancel" };

    const size = h("span", { class: "crop__size" });
    const box = h("div", { class: "crop__rect", hidden: true }, size);
    const dim = h("div", { class: "crop__dim" });
    const use = button(t("crop.use"), {
      variant: "primary",
      small: true,
      disabled: true,
      onclick: () => finish({ action: "use", rect }),
    });
    const bar = h(
      "div",
      { class: "crop__bar", onpointerdown: (event) => event.stopPropagation() },
      icon("crop"),
      h("span", { class: "hint" }, t("crop.hint")),
      button(t("crop.full"), {
        variant: "ghost",
        small: true,
        iconName: "maximize",
        onclick: () => finish({ action: "full" }),
      }),
      button(t("common.cancel"), {
        variant: "ghost",
        small: true,
        iconName: "x",
        onclick: () => finish({ action: "cancel" }),
      }),
      use,
    );

    function draw() {
      const visible = !!rect && rect.width > 0;
      box.hidden = !visible;
      dim.hidden = visible;
      if (visible) {
        Object.assign(box.style, {
          left: `${rect.x}px`,
          top: `${rect.y}px`,
          width: `${rect.width}px`,
          height: `${rect.height}px`,
        });
        size.textContent = `${Math.round(rect.width)} × ${Math.round(rect.height)}`;
      }
      use.disabled = !isValidCrop(rect);
    }

    const stage = h(
      "div",
      {
        class: "crop__stage",
        onpointerdown: (event) => {
          if (event.button !== 0) return;
          stage.setPointerCapture(event.pointerId);
          start = { x: event.clientX, y: event.clientY };
          rect = rectBetween(start, start, limit);
          bar.hidden = true;
          draw();
        },
        onpointermove: (event) => {
          if (!start) return;
          rect = rectBetween(start, { x: event.clientX, y: event.clientY }, limit);
          draw();
        },
        onpointerup: release,
        onpointercancel: release,
      },
      dim,
      box,
    );
    function release() {
      start = null;
      bar.hidden = false;
    }

    // The frozen image is the capture's own canvas: nothing is re-encoded.
    const frozen = h("div", { class: "crop__frozen", "aria-hidden": "true" }, capture.canvas);
    const dialog = h(
      "dialog",
      { class: "crop", "aria-label": t("crop.label") },
      frozen,
      stage,
      bar,
    );
    function finish(value) {
      result = value;
      dialog.close();
    }
    dialog.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && isValidCrop(rect)) {
        event.preventDefault();
        finish({ action: "use", rect });
      }
    });
    dialog.addEventListener("close", () => {
      dialog.remove();
      resolve(result);
    });
    root.append(dialog);
    dialog.showModal();
  });
}
