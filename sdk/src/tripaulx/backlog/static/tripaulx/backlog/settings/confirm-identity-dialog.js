/** Password or passkey of whoever adds a trusted domain. */

import { dialogShell, openDialog } from "../core/dialog.js";
import { alertBox, button, h, setChildren, whileBusy } from "../core/dom.js";
import { getAssertion, passkeysSupported } from "./webauthn.js";

/**
 * Ask for the proof and add `domain`. Resolves with the new settings, or
 * `null` when the dialog is closed. Errors show INSIDE the dialog, and it
 * does not close while something is being sent.
 */
export function confirmIdentity(root, t, { client, domain, methods }) {
  return new Promise((resolve) => {
    let result = null;
    const canPasskey = methods.passkey && passkeysSupported();
    const feedback = h("div", { "aria-live": "assertive" });
    const fail = (message) =>
      setChildren(feedback, alertBox("danger", t("identity.failedTitle"), message));

    async function send(control, proof) {
      dialog.locked = true;
      try {
        result = await whileBusy(control, async () =>
          client.addDomain({ domain, ...(await proof()) }),
        );
        dialog.locked = false;
        dialog.close();
      } catch (error) {
        dialog.locked = false;
        fail(
          error?.name === "NotAllowedError"
            ? t("identity.cancelled")
            : error?.message || t("identity.failed"),
        );
      }
    }

    const password = h("input", {
      class: "input",
      id: "password",
      type: "password",
      autocomplete: "current-password",
    });
    const confirm = button(t("identity.confirm"), {
      variant: canPasskey ? "" : "primary",
      type: "submit",
    });
    const passkey = button(t("identity.passkey"), {
      variant: methods.password ? "" : "primary",
      iconName: "key",
      onclick: () =>
        send(passkey, async () => {
          const challenge = await client.passkeyChallenge();
          return {
            ticket: challenge.ticket,
            credential: await getAssertion(challenge.options),
          };
        }),
    });
    const form = h(
      "form",
      {
        class: "field",
        onsubmit: (event) => {
          event.preventDefault();
          if (password.value) send(confirm, async () => ({ password: password.value }));
          else password.focus();
        },
      },
      h("label", { for: "password" }, t("identity.password")),
      h("div", { class: "row" }, h("div", { class: "grow" }, password), confirm),
    );

    const body = [h("p", null, t("identity.body", { domain }))];
    if (canPasskey) body.push(h("div", { class: "row" }, passkey));
    if (canPasskey && methods.password) {
      body.push(h("div", { class: "divider" }, t("identity.or")));
    }
    if (methods.password) body.push(form);
    if (!canPasskey && !methods.password) {
      body.push(alertBox("warning", t("identity.noMethodTitle"), t("identity.noMethod")));
    }
    body.push(feedback);

    const dialog = openDialog(root, {
      className: "modal modal--sm",
      label: t("identity.title"),
      content: dialogShell(t, {
        title: t("identity.title"),
        onClose: () => dialog.close(),
        body,
      }),
    });
    dialog.addEventListener("close", () => resolve(result));
    (methods.password ? password : passkey).focus();
  });
}
