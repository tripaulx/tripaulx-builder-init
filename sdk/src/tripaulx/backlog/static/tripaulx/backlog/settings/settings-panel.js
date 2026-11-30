/** The settings tab: who is notified, who reports and the outside notices. */

import { alertBox, button, h, setChildren, whileBusy } from "../core/dom.js";
import { createDomainsSection } from "./domains-section.js";
import { createEmailsSection } from "./emails-section.js";
import { createPeopleSelect } from "./people-select.js";

/**
 * Build the panel and load the settings. `onChanged()` runs after anything
 * is saved. Returns the node.
 */
export function createSettingsPanel(root, t, { client, onChanged }) {
  const node = h("div", { class: "page" }, h("p", { class: "muted" }, t("page.loading")));
  const feedback = h("div", { "aria-live": "polite" });
  let domains = null;
  let emails = null;

  // Answers of the domain and e-mail routes only refresh THEIR sections: the
  // people pickers are filled once, so an edit in progress is never wiped.
  function applyOutside(settings) {
    domains.update(settings);
    emails.update(settings);
    onChanged();
  }

  function build(settings) {
    const picker = (name, selected) =>
      createPeopleSelect(t, {
        label: t(`settings.${name}.title`),
        placeholder: t(`settings.${name}.empty`),
        users: settings.users,
        selected,
      });
    const notified = picker("notified", settings.notified_users);
    const reporters = picker("reporters", settings.reporters);
    const save = button(t("settings.save"), {
      variant: "primary",
      onclick: () =>
        whileBusy(save, async () => {
          try {
            await client.saveSettings({
              notified_users: notified.value(),
              reporters: reporters.value(),
            });
            setChildren(feedback, alertBox("success", "", t("settings.saved")));
            onChanged();
          } catch (error) {
            setChildren(
              feedback,
              alertBox("danger", t("settings.saveFailed"), error.message ?? ""),
            );
          }
        }),
    });
    domains = createDomainsSection(root, t, { client, onSettings: applyOutside });
    emails = createEmailsSection(t, { client, onSettings: applyOutside });
    domains.update(settings);
    emails.update(settings);

    const section = (name, control) =>
      h(
        "div",
        { class: "subsection" },
        h("h4", null, t(`settings.${name}.title`)),
        h("p", { class: "help" }, t(`settings.${name}.help`)),
        control.node,
      );
    setChildren(
      node,
      h(
        "section",
        { class: "section" },
        section("notified", notified),
        section("reporters", reporters),
        h("div", { class: "row" }, save),
        feedback,
      ),
      h(
        "section",
        { class: "section" },
        h("h3", null, t("settings.outside")),
        domains.node,
        emails.node,
      ),
    );
  }

  client
    .settings()
    .then(build)
    .catch((error) =>
      setChildren(node, alertBox("danger", t("settings.failed"), error.message || t("list.retry"))),
    );
  return node;
}
