/** Detail of a request: the crop, the context and (for admins) the handling. */

import { confirmDialog, dialogShell, openDialog } from "../core/dialog.js";
import { alertBox, button, h, setChildren, whileBusy } from "../core/dom.js";
import { STATUSES, kindMeta, statusMeta } from "../core/meta.js";
import { badge } from "./timeline.js";

function screenshot(t, client, item, onUrl) {
  if (!item.has_screenshot) return h("p", { class: "muted" }, t("item.noScreenshot"));
  const holder = h("div", { "aria-busy": "true" }, h("p", { class: "muted" }, t("page.loading")));
  client
    .screenshot(item.id)
    .then((blob) => {
      const url = URL.createObjectURL(blob);
      onUrl(url);
      setChildren(
        holder,
        h(
          "button",
          {
            type: "button",
            class: "thumb",
            title: t("item.openFull"),
            onclick: () => window.open(url, "_blank", "noopener"),
          },
          h("img", { src: url, alt: t("item.screenshotAlt", { number: item.number }) }),
        ),
      );
    })
    .catch(() => setChildren(holder, alertBox("warning", "", t("item.screenshotFailed"))))
    .finally(() => holder.removeAttribute("aria-busy"));
  return holder;
}

function facts(t, item) {
  const context = item.context ?? {};
  const rows = [];
  // Only a path inside the application ever becomes a link.
  const safe = /^\/(?!\/)/.test(item.page_url || "");
  if (item.page_url) {
    rows.push([t("item.page"), safe ? h("a", { href: item.page_url }, item.page_url) : item.page_url]);
  }
  rows.push([t("item.sentBy"), item.created_by_label]);
  if (Array.isArray(context.viewport)) {
    rows.push([t("item.window"), `${context.viewport.join(" × ")} · ${context.dpr ?? 1}x`]);
  }
  if (context.browser) rows.push([t("item.browser"), String(context.browser)]);
  return h(
    "dl",
    null,
    rows.map(([name, value]) => [h("dt", null, name), h("dd", null, value)]),
  );
}

/**
 * Open the drawer for `item`. Admins change status and reply or delete;
 * `onChanged()` runs after either. Returns the dialog.
 */
export function openItemDrawer(root, t, { client, item, isAdmin, onChanged }) {
  let objectUrl = null;
  const feedback = h("div", { "aria-live": "polite" });
  const status = h(
    "select",
    { class: "input", id: "status" },
    STATUSES.map((entry) =>
      h(
        "option",
        { value: entry.value, selected: entry.value === item.status },
        t(`status.${entry.value}`),
      ),
    ),
  );
  const reply = h("textarea", { class: "input", id: "reply", maxlength: 5000, value: item.reply });
  const fail = (key, error) =>
    setChildren(feedback, alertBox("danger", t(key), error?.message ?? ""));

  const save = button(t("common.save"), {
    variant: "primary",
    onclick: () =>
      whileBusy(save, async () => {
        try {
          await client.updateItem(item.id, { status: status.value, reply: reply.value });
          onChanged();
          dialog.close();
        } catch (error) {
          fail("item.saveFailed", error);
        }
      }),
  });
  const remove = button(t("item.delete"), {
    variant: "danger",
    iconName: "trash",
    onclick: async () => {
      const sure = await confirmDialog(root, t, {
        title: t("item.deleteTitle", { number: item.number }),
        body: t("item.deleteBody"),
        confirmLabel: t("item.delete"),
        danger: true,
      });
      if (!sure) return;
      try {
        await whileBusy(remove, () => client.deleteItem(item.id));
        onChanged();
        dialog.close();
      } catch (error) {
        fail("item.deleteFailed", error);
      }
    },
  });

  const handling = isAdmin
    ? [
        h("div", { class: "field" }, h("label", { for: "status" }, t("item.status")), status),
        h(
          "div",
          { class: "field" },
          h("label", { for: "reply" }, t("item.reply")),
          reply,
          h("p", { class: "help" }, t("item.replyHelp")),
        ),
        feedback,
      ]
    : item.reply
      ? alertBox(item.status === "done" ? "success" : "info", t("item.replyTitle"), item.reply)
      : null;

  const kind = kindMeta(item.kind);
  const dialog = openDialog(root, {
    className: "drawer",
    label: t("item.title", { number: item.number }),
    content: dialogShell(t, {
      title: t("item.title", { number: item.number }),
      onClose: () => dialog.close(),
      body: h(
        "div",
        { class: "detail dialog__body", style: "padding:0;overflow:visible" },
        h(
          "div",
          { class: "row" },
          badge(kind.tone, t(`kind.${item.kind}`)),
          badge(statusMeta(item.status).tone, t(`status.${item.status}`)),
        ),
        screenshot(t, client, item, (url) => (objectUrl = url)),
        h(
          "div",
          { class: "field" },
          h("span", { class: "label" }, t("item.description")),
          h("p", { class: "prewrap" }, item.description),
        ),
        facts(t, item),
        handling,
      ),
      foot: isAdmin ? [remove, save] : null,
    }),
  });
  dialog.addEventListener("close", () => {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  });
  return dialog;
}
