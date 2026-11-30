/** Outside addresses: add, type the 3-digit code, resend and remove. */

import { alertBox, button, h, icon, setChildren, whileBusy } from "../core/dom.js";
import { noticeEmailProblem } from "../core/domains.js";

/**
 * Build the section. `onSettings(settings)` receives every server answer.
 * Returns `{ node, update(settings) }`.
 */
export function createEmailsSection(t, { client, onSettings }) {
  let current = { trusted_domains: [], notice_emails: [] };
  const rows = h("ul", { class: "rows" });
  const feedback = h("div", { "aria-live": "polite" });
  const input = h("input", {
    class: "input",
    id: "notice-email",
    type: "email",
    autocomplete: "off",
  });
  const send = button(t("emails.send"), { type: "submit", iconName: "mail" });
  const form = h(
    "form",
    {
      class: "field",
      novalidate: true,
      onsubmit: (event) => {
        event.preventDefault();
        const email = input.value.trim().toLowerCase();
        const problem = noticeEmailProblem(email, current.trusted_domains);
        if (problem) return say("danger", t(problem.key, problem.params));
        return run(send, () => client.addEmail(email), () => (input.value = ""));
      },
    },
    h("label", { for: "notice-email" }, t("emails.label")),
    h("div", { class: "row" }, h("div", { class: "grow" }, input), send),
  );
  const needDomain = h("p", { class: "muted" }, t("emails.needDomain"));

  function say(tone, text) {
    setChildren(feedback, text ? alertBox(tone, "", text) : null);
  }

  /** Call the API, hand the new settings on, and report a failure inline. */
  async function run(control, call, after) {
    say("", "");
    try {
      const settings = await whileBusy(control, call);
      after?.();
      onSettings(settings);
    } catch (failure) {
      say("danger", failure.message || t("emails.failed"));
    }
  }

  function pending(entry) {
    const code = h("input", {
      class: "input code",
      inputmode: "numeric",
      maxlength: 3,
      placeholder: "000",
      autocomplete: "one-time-code",
      "aria-label": t("emails.codeLabel", { email: entry.email }),
      oninput: () => {
        code.value = code.value.replace(/\D/g, "").slice(0, 3);
        confirm.disabled = code.value.length !== 3;
      },
    });
    const confirm = button(t("emails.confirm"), {
      small: true,
      variant: "primary",
      disabled: true,
      onclick: () => run(confirm, () => client.confirmEmail(entry.id, code.value)),
    });
    const resend = button(t("emails.resend"), {
      small: true,
      variant: "ghost",
      onclick: () =>
        run(resend, () => client.resendEmail(entry.id), () =>
          queueMicrotask(() => say("info", t("emails.resent"))),
        ),
    });
    return [code, confirm, resend];
  }

  function row(entry) {
    const remove = h(
      "button",
      {
        type: "button",
        class: "btn btn--icon",
        "aria-label": t("emails.remove", { email: entry.email }),
        onclick: () => run(remove, () => client.removeEmail(entry.id)),
      },
      icon("x"),
    );
    return h(
      "li",
      null,
      h("span", { class: "address" }, entry.email),
      h(
        "span",
        { class: `badge tone-${entry.confirmed ? "success" : "warning"}` },
        t(entry.confirmed ? "emails.confirmed" : "emails.pending"),
      ),
      entry.confirmed ? null : pending(entry),
      remove,
    );
  }

  function update(settings) {
    current = settings;
    const hasDomain = settings.trusted_domains.length > 0;
    form.hidden = !hasDomain;
    needDomain.hidden = hasDomain;
    input.placeholder = hasDomain ? `name@${settings.trusted_domains[0]}` : "";
    setChildren(rows, settings.notice_emails.map(row));
  }

  const node = h(
    "div",
    { class: "subsection" },
    h("h4", null, t("emails.title")),
    h("p", { class: "help" }, t("emails.help")),
    needDomain,
    form,
    feedback,
    rows,
  );
  return { node, update };
}
