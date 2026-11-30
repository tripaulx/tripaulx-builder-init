/**
 * `<tripaulx-backlog-page>`: the timeline of requests.
 *
 * Admins see every request, handle them and reach the settings tab; whoever
 * may report sees only their own, read-only; anyone else gets a notice.
 * `?item=<id>` in the address opens that request directly.
 */

import { BacklogElement } from "../core/base-element.js";
import { CHANGED_EVENT } from "../core/config.js";
import { alertBox, h, setChildren } from "../core/dom.js";
import { createSettingsPanel } from "../settings/settings-panel.js";
import { listParams, renderFilters } from "./filters.js";
import { openItemDrawer } from "./item-drawer.js";
import { pageCount, renderPagination } from "./pagination.js";
import { refreshTimes, renderTimeline } from "./timeline.js";

const PAGE_SIZE = 20;

export class BacklogPageElement extends BacklogElement {
  #permission = null;
  #filters = { status: "", kind: "", person: "" };
  #page = 1;
  #tab = "items";
  #users = [];
  #listeners = null;
  #clock = null;
  #nodes = null;
  #request = 0;

  connectedCallback() {
    this.style.display = "block";
    this.#nodes = {
      tabs: h("div", { class: "tabs", role: "tablist", hidden: true }),
      notice: h("div", { "aria-live": "polite" }),
      filters: h("div"),
      list: h("div", { "aria-live": "polite" }),
      pager: h("div"),
      settings: h("div", { hidden: true, role: "tabpanel" }),
    };
    const n = this.#nodes;
    n.items = h("div", { class: "page", role: "tabpanel" }, n.notice, n.filters, n.list, n.pager);
    this.shadowRoot.append(h("div", { class: "page" }, n.tabs, n.items, n.settings));

    this.#listeners = new AbortController();
    document.addEventListener(
      CHANGED_EVENT,
      (event) => {
        if (event.detail?.source !== this) this.reload();
      },
      { signal: this.#listeners.signal },
    );
    this.#clock = setInterval(() => refreshTimes(this.shadowRoot, this.t), 60_000);
    this.#start();
  }

  disconnectedCallback() {
    this.#listeners?.abort();
    clearInterval(this.#clock);
    this.shadowRoot.replaceChildren();
  }

  get #isAdmin() {
    return !!this.#permission?.is_admin;
  }

  async #start() {
    const t = this.t;
    setChildren(this.#nodes.list, h("p", { class: "muted" }, t("page.loading")));
    try {
      this.#permission = await this.client.permission();
    } catch {
      setChildren(this.#nodes.list, alertBox("danger", t("list.failed"), t("list.retry")));
      return;
    }
    if (!this.#isAdmin && !this.#permission.can_report) {
      setChildren(this.#nodes.list, alertBox("info", "", t("page.noAccess")));
      return;
    }
    // Admins start on what still needs handling; reporters on everything.
    this.#filters.status = this.#isAdmin ? "open" : "";
    if (this.#isAdmin) {
      this.#drawTabs();
      this.client
        .settings()
        .then((settings) => {
          this.#users = settings.users;
          this.#drawFilters();
        })
        .catch(() => {});
    }
    this.#drawFilters();
    await this.reload();
    this.#openFromAddress();
  }

  #drawTabs() {
    const t = this.t;
    const tab = (name) =>
      h(
        "button",
        {
          type: "button",
          class: "tab",
          role: "tab",
          "aria-selected": String(this.#tab === name),
          onclick: () => this.#show(name),
        },
        t(`tab.${name}`),
      );
    this.#nodes.tabs.hidden = false;
    setChildren(this.#nodes.tabs, tab("items"), tab("settings"));
  }

  #show(name) {
    this.#tab = name;
    const { items, settings } = this.#nodes;
    items.hidden = name !== "items";
    settings.hidden = name !== "settings";
    // Built once and kept: an edit in progress survives a change of tab.
    if (name === "settings" && !settings.firstChild) {
      settings.append(
        createSettingsPanel(this.shadowRoot, this.t, {
          client: this.client,
          onChanged: () => this.emitChanged(),
        }),
      );
    }
    this.#drawTabs();
  }

  #drawFilters() {
    setChildren(
      this.#nodes.filters,
      renderFilters(this.t, {
        filters: this.#filters,
        users: this.#users,
        isAdmin: this.#isAdmin,
        onChange: (name, value) => {
          this.#filters[name] = value;
          this.#page = 1;
          this.reload();
        },
      }),
    );
  }

  /** Fetch the current page again and redraw the timeline. */
  async reload() {
    if (!this.#permission) return;
    const t = this.t;
    const request = ++this.#request;
    let data;
    try {
      data = await this.client.listItems(listParams(this.#filters, this.#page));
    } catch (error) {
      if (request !== this.#request) return;
      // A page that no longer exists (items were closed): go back to the first.
      if (error.status === 404 && this.#page > 1) {
        this.#page = 1;
        await this.reload();
        return;
      }
      setChildren(this.#nodes.list, alertBox("danger", t("list.failed"), t("list.retry")));
      return;
    }
    if (request !== this.#request) return;
    setChildren(
      this.#nodes.list,
      renderTimeline(t, data.results, {
        isAdmin: this.#isAdmin,
        onOpen: (item) => this.#open(item),
      }),
    );
    setChildren(
      this.#nodes.pager,
      renderPagination(t, {
        page: this.#page,
        pages: pageCount(data.count, PAGE_SIZE),
        onPage: (page) => {
          this.#page = page;
          this.reload();
        },
      }),
    );
  }

  #open(item) {
    const dialog = openItemDrawer(this.shadowRoot, this.t, {
      client: this.client,
      item,
      isAdmin: this.#isAdmin,
      onChanged: () => {
        this.emitChanged();
        this.reload();
      },
    });
    dialog.addEventListener("close", () => this.#clearAddress());
  }

  async #openFromAddress() {
    const id = new URLSearchParams(location.search).get("item");
    if (!id) return;
    try {
      this.#open(await this.client.getItem(id));
    } catch {
      setChildren(this.#nodes.notice, alertBox("warning", "", this.t("item.missing")));
      this.#clearAddress();
    }
  }

  /** Drop `?item=` so a reload does not reopen what was just closed. */
  #clearAddress() {
    const url = new URL(location.href);
    if (!url.searchParams.has("item")) return;
    url.searchParams.delete("item");
    history.replaceState(history.state, "", url);
  }
}
