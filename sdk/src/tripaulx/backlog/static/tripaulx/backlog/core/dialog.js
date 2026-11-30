/** Native `<dialog>` helpers: top layer, focus trap and Esc come for free. */

import { button, h, icon } from "./dom.js";

/**
 * Show `content` in a modal dialog appended to `root` (a shadow root). The
 * dialog removes itself when closed; `dialog.locked = true` blocks Esc and
 * backdrop clicks while something is being sent.
 */
export function openDialog(root, { className = "modal", label, content }) {
  const dialog = h("dialog", { class: className, "aria-label": label }, content);
  dialog.locked = false;
  dialog.addEventListener("cancel", (event) => {
    if (dialog.locked) event.preventDefault();
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog && !dialog.locked) dialog.close();
  });
  dialog.addEventListener("close", () => dialog.remove());
  root.append(dialog);
  dialog.showModal();
  return dialog;
}

/** The usual dialog layout: a title with a close button, a body and a foot. */
export function dialogShell(t, { title, onClose, body, foot }) {
  return h(
    "div",
    { class: "dialog" },
    h(
      "div",
      { class: "dialog__head" },
      h("h2", null, title),
      h(
        "button",
        {
          type: "button",
          class: "btn btn--icon",
          "aria-label": t("common.close"),
          onclick: onClose,
        },
        icon("x", 18),
      ),
    ),
    h("div", { class: "dialog__body" }, body),
    foot ? h("div", { class: "dialog__foot" }, foot) : null,
  );
}

/** Ask a yes/no question; resolves `true` only on the confirm button. */
export function confirmDialog(root, t, { title, body, confirmLabel, danger }) {
  return new Promise((resolve) => {
    let answer = false;
    const confirm = button(confirmLabel, {
      variant: danger ? "danger" : "primary",
      onclick: () => {
        answer = true;
        dialog.close();
      },
    });
    const dialog = openDialog(root, {
      className: "modal modal--sm",
      label: title,
      content: dialogShell(t, {
        title,
        onClose: () => dialog.close(),
        body: [].concat(body).map((text) => h("p", null, text)),
        foot: [button(t("common.cancel"), { onclick: () => dialog.close() }), confirm],
      }),
    });
    dialog.addEventListener("close", () => resolve(answer));
    confirm.focus();
  });
}
