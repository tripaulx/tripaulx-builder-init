/** Trusted domains: add (with the identity dialog) and remove. */

import { confirmDialog } from "../core/dialog.js";
import { alertBox, button, h, icon, setChildren } from "../core/dom.js";
import { emailDomain, normalizeDomain } from "../core/domains.js";
import { confirmIdentity } from "./confirm-identity-dialog.js";

/**
 * Build the section. `onSettings(settings)` receives every server answer.
 * Returns `{ node, update(settings) }`.
 */
export function createDomainsSection(root, t, { client, onSettings }) {
  let current = { trusted_domains: [], notice_emails: [], reauth: {} };
  const chips = h("div", { class: "chips" });
  const feedback = h("div", { "aria-live": "polite" });
  const input = h("input", {
    class: "input",
    id: "domain",
    placeholder: "example.com",
    autocomplete: "off",
    spellcheck: "false",
  });
  const error = (message) =>
    setChildren(feedback, message ? h("p", { class: "error" }, message) : null);

  async function add(event) {
    event.preventDefault();
    const domain = normalizeDomain(input.value);
    if (!domain) return error(t("domains.invalid"));
    error("");
    const settings = await confirmIdentity(root, t, {
      client,
      domain,
      methods: current.reauth ?? {},
    });
    if (!settings) return undefined;
    input.value = "";
    return onSettings(settings);
  }

  async function remove(domain) {
    const affected = current.notice_emails
      .map((entry) => entry.email)
      .filter((email) => emailDomain(email) === domain);
    const body = [t("domains.removeBody")];
    if (affected.length) {
      body.unshift(
        t("domains.removeAffected", { count: affected.length, list: affected.join(", ") }),
      );
    }
    const sure = await confirmDialog(root, t, {
      title: t("domains.removeTitle", { domain }),
      body,
      confirmLabel: t("domains.removeConfirm"),
      danger: true,
    });
    if (!sure) return;
    try {
      onSettings(await client.removeDomain(domain));
    } catch (failure) {
      setChildren(
        feedback,
        alertBox("danger", t("domains.failed"), failure.message ?? ""),
      );
    }
  }

  function update(settings) {
    current = settings;
    setChildren(
      chips,
      settings.trusted_domains.length
        ? settings.trusted_domains.map((domain) =>
            h(
              "span",
              { class: "chip" },
              domain,
              h(
                "button",
                {
                  type: "button",
                  "aria-label": t("domains.remove", { domain }),
                  onclick: () => remove(domain),
                },
                icon("x", 12),
              ),
            ),
          )
        : h("p", { class: "muted" }, t("domains.empty")),
    );
  }

  const node = h(
    "div",
    { class: "subsection" },
    h("h4", null, t("domains.title")),
    h("p", { class: "help" }, t("domains.help")),
    h(
      "form",
      { class: "field", onsubmit: add, novalidate: true },
      h("label", { for: "domain" }, t("domains.label")),
      h(
        "div",
        { class: "row" },
        h("div", { class: "grow" }, input),
        button(t("domains.add"), { type: "submit" }),
      ),
    ),
    feedback,
    chips,
  );
  return { node, update };
}
