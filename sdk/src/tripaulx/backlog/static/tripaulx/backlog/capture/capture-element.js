/**
 * `<tripaulx-backlog-capture>`: turns on "send a request" on right click for
 * whoever may report.
 *
 * Flow: own menu -> frozen screen -> crop -> form. The browser menu stays on
 * fields, links, selected text, on the menus the application already has and
 * with Shift + right click (see `shouldOpenMenu`).
 */

import { BacklogElement } from "../core/base-element.js";
import { CHANGED_EVENT, PERMISSION_EVENT, UI_ATTRIBUTE } from "../core/config.js";
import { openMenu } from "./context-menu.js";
import { openCropOverlay } from "./crop-overlay.js";
import { shouldOpenMenu } from "./geometry.js";
import { openReportDialog } from "./report-dialog.js";
import { afterPaint, captureScreen, cropCapture } from "./screenshot.js";

export class BacklogCaptureElement extends BacklogElement {
  #permission = null;
  #busy = false;
  #closeMenu = null;
  #listeners = null;

  /** The last permission read: `{ can_report, is_admin, new_count }` or null. */
  get permission() {
    return this.#permission;
  }

  connectedCallback() {
    this.setAttribute(UI_ATTRIBUTE, "");
    this.style.display = "contents";
    this.#listeners = new AbortController();
    const { signal } = this.#listeners;
    // Bubble phase on the document: the application's own menus run first
    // and mark `defaultPrevented`, and then this one stays quiet.
    document.addEventListener("contextmenu", (event) => this.#onContextMenu(event), {
      signal,
    });
    document.addEventListener(
      CHANGED_EVENT,
      (event) => {
        if (event.detail?.source !== this) this.refresh();
      },
      { signal },
    );
    this.refresh();
  }

  disconnectedCallback() {
    this.#listeners?.abort();
    this.#closeMenu?.();
  }

  /** Read the permission again and announce it on the document. */
  async refresh() {
    try {
      this.#permission = await this.client.permission();
    } catch {
      this.#permission = null;
    }
    document.dispatchEvent(
      new CustomEvent(PERMISSION_EVENT, { detail: this.#permission }),
    );
    return this.#permission;
  }

  /** Start the flow without a right click (e.g. from a button of the host). */
  async start({ fullScreen = false } = {}) {
    if (this.#busy) return;
    this.#busy = true;
    document.body.style.cursor = "progress";
    let capture = null;
    try {
      await afterPaint();
      capture = await captureScreen();
    } catch {
      capture = null;
    } finally {
      document.body.style.cursor = "";
    }
    try {
      await this.#afterCapture(capture, fullScreen, {});
    } finally {
      this.#busy = false;
    }
  }

  #onContextMenu(event) {
    if (!this.#permission?.can_report || this.#busy) return;
    const selection = window.getSelection()?.toString() ?? "";
    const described = {
      defaultPrevented: event.defaultPrevented,
      shiftKey: event.shiftKey,
      path: event.composedPath(),
    };
    if (!shouldOpenMenu(described, selection)) return;
    event.preventDefault();
    this.#closeMenu?.();
    const t = this.t;
    this.#closeMenu = openMenu(this.shadowRoot, {
      x: event.clientX,
      y: event.clientY,
      hint: t("menu.hint"),
      items: [
        { label: t("menu.area"), iconName: "message", onSelect: () => this.start() },
        {
          label: t("menu.full"),
          iconName: "maximize",
          onSelect: () => this.start({ fullScreen: true }),
        },
      ],
    });
  }

  /** Crop (unless the whole screen was asked) and open the form. */
  async #afterCapture(capture, fullScreen, draft) {
    const t = this.t;
    let crop = null;
    let warning = null;
    if (capture) {
      try {
        let rect = null;
        if (!fullScreen) {
          const choice = await openCropOverlay(this.shadowRoot, t, capture);
          if (choice.action === "cancel") return;
          rect = choice.action === "use" ? choice.rect : null;
        }
        crop = await cropCapture(capture, rect);
      } catch {
        capture = null;
      }
    }
    if (!capture) warning = t("report.captureFailed");
    const redo = await new Promise((resolve) => {
      let again = null;
      const dialog = openReportDialog(this.shadowRoot, t, {
        client: this.client,
        crop,
        warning,
        draft,
        onRedo: capture ? (value) => (again = value) : null,
        onSent: () => {
          this.emitChanged();
          this.refresh();
        },
      });
      dialog.addEventListener("close", () => resolve(again));
    });
    // "Redo the crop" goes back to the overlay with the same frozen screen.
    if (redo) await this.#afterCapture(capture, false, redo);
  }
}
