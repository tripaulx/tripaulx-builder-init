/** The form that sends a request: crop preview, kind and description. */

import { dialogShell, openDialog } from "../core/dialog.js";
import { alertBox, button, h, icon, setChildren, whileBusy } from "../core/dom.js";
import { KINDS } from "../core/meta.js";
import { screenContext } from "./screenshot.js";

function kindChoices(t, selected) {
  return h(
    "div",
    { class: "choices", role: "radiogroup", "aria-label": t("report.kind") },
    KINDS.map((kind) =>
      h(
        "label",
        { class: `choice tone-${kind.tone}` },
        h("input", {
          type: "radio",
          name: "kind",
          value: kind.value,
          checked: kind.value === selected,
        }),
        h("span", { class: "choice__icon" }, icon(kind.icon)),
        h(
          "span",
          null,
          h("strong", null, t(`kind.${kind.value}`)),
          h("small", null, t(`kind.${kind.value}.help`)),
        ),
      ),
    ),
  );
}

function payload(form, crop) {
  const data = new FormData();
  if (crop) data.append("screenshot", crop, "screenshot.png");
  data.append("kind", form.elements.kind.value);
  data.append("description", form.elements.description.value.trim());
  data.append("page_url", (location.pathname + location.search).slice(0, 2000));
  data.append("page_title", document.title.slice(0, 300));
  data.append("context", JSON.stringify(screenContext()));
  return data;
}

/**
 * Open the form. `crop` is the PNG blob (or null), `warning` explains a
 * failed capture, `draft` restores what was typed before "redo the crop".
 * `onRedo(draft)` and `onSent(item)` are optional callbacks.
 */
export function openReportDialog(root, t, options) {
  const { client, crop, warning, draft = {}, onRedo, onSent } = options;
  const previewUrl = crop ? URL.createObjectURL(crop) : null;
  const feedback = h("div", { "aria-live": "polite" });
  const description = h("textarea", {
    class: "input",
    id: "description",
    name: "description",
    required: true,
    maxlength: 5000,
    placeholder: t("report.placeholder"),
    value: draft.description ?? "",
  });
  const send = button(t("report.send"), { variant: "primary", type: "submit" });
  const currentDraft = () => ({
    kind: form.elements.kind.value,
    description: description.value,
  });

  const preview = previewUrl
    ? h(
        "div",
        { class: "field" },
        h(
          "div",
          { class: "thumb thumb--static" },
          h("img", { src: previewUrl, alt: t("report.cropAlt") }),
        ),
        onRedo
          ? h(
              "div",
              { class: "row" },
              button(t("report.redo"), {
                small: true,
                iconName: "crop",
                onclick: () => {
                  const value = currentDraft();
                  dialog.close();
                  onRedo(value);
                },
              }),
            )
          : null,
      )
    : null;

  const form = h(
    "form",
    {
      class: "dialog",
      novalidate: true,
      onsubmit: async (event) => {
        event.preventDefault();
        if (!description.value.trim()) {
          description.focus();
          return;
        }
        dialog.locked = true;
        try {
          const item = await whileBusy(send, () =>
            client.submitItem(payload(form, crop)),
          );
          showSent(item);
          onSent?.(item);
        } catch (error) {
          setChildren(
            feedback,
            alertBox("danger", t("report.failedTitle"), error.message || t("report.failed")),
          );
        } finally {
          dialog.locked = false;
        }
      },
    },
    dialogShell(t, {
      title: t("report.title"),
      onClose: () => dialog.close(),
      body: [
        h("p", { class: "muted" }, t("report.subtitle")),
        preview,
        warning ? alertBox("warning", t("report.captureFailedTitle"), warning) : null,
        h("div", { class: "field" }, h("span", { class: "label" }, t("report.kind")), kindChoices(t, draft.kind ?? "bug")),
        h(
          "div",
          { class: "field" },
          h("label", { for: "description" }, t("report.description")),
          description,
        ),
        h(
          "div",
          { class: "field" },
          h("span", { class: "label" }, t("report.page")),
          h("div", { class: "path" }, location.pathname + location.search),
        ),
        feedback,
      ],
      foot: [button(t("common.cancel"), { onclick: () => dialog.close() }), send],
    }),
  );
  // dialogShell returns its own wrapper: unwrap it so the form is the layout.
  form.replaceChildren(...form.firstElementChild.childNodes);

  function showSent(item) {
    setChildren(
      form,
      ...dialogShell(t, {
        title: t("report.sentTitle", { number: item.number }),
        onClose: () => dialog.close(),
        body: alertBox("success", "", t("report.sentBody")),
        foot: button(t("common.close"), {
          variant: "primary",
          onclick: () => dialog.close(),
        }),
      }).childNodes,
    );
  }

  const dialog = openDialog(root, { label: t("report.title"), content: form });
  dialog.addEventListener("close", () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
  });
  description.focus();
  return dialog;
}
