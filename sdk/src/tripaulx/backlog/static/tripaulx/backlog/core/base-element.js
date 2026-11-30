/** Base of the backlog elements: shadow root, styles, client and translator. */

import { createClient } from "./api.js";
import { CHANGED_EVENT, getConfig } from "./config.js";
import { createTranslator, resolveLocale } from "./i18n.js";
import { BASE_CSS } from "./styles.js";
import { VIEWS_CSS } from "./styles-views.js";

let sharedSheet = null;

function adoptStyles(root) {
  const css = BASE_CSS + VIEWS_CSS;
  if (typeof CSSStyleSheet === "function" && "adoptedStyleSheets" in root) {
    if (!sharedSheet) {
      sharedSheet = new CSSStyleSheet();
      sharedSheet.replaceSync(css);
    }
    root.adoptedStyleSheets = [sharedSheet];
    return;
  }
  const style = document.createElement("style");
  style.textContent = css;
  root.append(style);
}

export class BacklogElement extends HTMLElement {
  #getToken = null;
  #translator = null;

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    adoptStyles(this.shadowRoot);
    // A property set before the element was defined would shadow the
    // accessor below: move it through the setter.
    if (Object.hasOwn(this, "getToken")) {
      const value = this.getToken;
      delete this.getToken;
      this.getToken = value;
    }
  }

  /** `async (forceRefresh) => accessToken`; falls back to `configure()`. */
  get getToken() {
    return this.#getToken ?? getConfig().getToken;
  }

  set getToken(value) {
    this.#getToken = typeof value === "function" ? value : null;
  }

  get locale() {
    return resolveLocale(
      this.getAttribute("lang") ||
        getConfig().locale ||
        this.closest("[lang]")?.getAttribute("lang") ||
        document.documentElement.lang ||
        navigator.language,
    );
  }

  /** The translator of the current locale (rebuilt when the locale changes). */
  get t() {
    const locale = this.locale;
    if (this.#translator?.locale !== locale) {
      this.#translator = createTranslator(locale);
    }
    return this.#translator;
  }

  get client() {
    return createClient({
      apiBase: this.getAttribute("api-base") || getConfig().apiBase,
      getToken: (force) => this.getToken?.(force),
      locale: this.locale,
    });
  }

  /** Tell the other backlog elements (and the host) that data changed. */
  emitChanged() {
    document.dispatchEvent(new CustomEvent(CHANGED_EVENT, { detail: { source: this } }));
  }
}

/** Define a custom element once (safe when the module is loaded twice). */
export function define(name, constructor) {
  if (!customElements.get(name)) customElements.define(name, constructor);
}
