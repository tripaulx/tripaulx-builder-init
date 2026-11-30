/** HTTP client of the backlog API (Bearer token from the host application). */

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** First human message of a DRF error body, or an empty string. */
export function messageOf(data) {
  if (!data || typeof data !== "object") return "";
  if (typeof data.detail === "string") return data.detail;
  for (const value of Object.values(data)) {
    if (typeof value === "string") return value;
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return "";
}

/**
 * Build the client. `getToken(forceRefresh)` returns the access token; after
 * a 401 it is asked once more with `true`, and the request is retried.
 */
export function createClient({ apiBase, getToken, locale, fetchImpl }) {
  const base = apiBase.endsWith("/") ? apiBase : `${apiBase}/`;
  const send = fetchImpl ?? ((...args) => fetch(...args));

  async function request(method, path, options = {}, retry = true) {
    const headers = { Accept: "application/json" };
    if (locale) headers["Accept-Language"] = locale;
    const token = getToken ? await getToken(!retry) : null;
    if (token) headers.Authorization = `Bearer ${token}`;
    let body = options.form ?? undefined;
    if (options.json !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(options.json);
    }
    const response = await send(base + path, { method, headers, body });
    if (response.status === 401 && retry && getToken) {
      return request(method, path, options, false);
    }
    if (!response.ok) {
      const data = await response.json().catch(() => null);
      throw new ApiError(messageOf(data), response.status);
    }
    if (options.blob) return response.blob();
    return response.status === 204 ? null : response.json();
  }

  const query = (params) => {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries(params ?? {})) {
      if (value !== "" && value != null) search.set(key, String(value));
    }
    const text = search.toString();
    return text ? `?${text}` : "";
  };
  const id = encodeURIComponent;

  return {
    permission: () => request("GET", "permission/"),
    listItems: (params) => request("GET", `items/${query(params)}`),
    getItem: (item) => request("GET", `items/${id(item)}/`),
    submitItem: (form) => request("POST", "items/", { form }),
    updateItem: (item, json) => request("PATCH", `items/${id(item)}/`, { json }),
    deleteItem: (item) => request("DELETE", `items/${id(item)}/`),
    screenshot: (item) =>
      request("GET", `items/${id(item)}/screenshot/`, { blob: true }),
    settings: () => request("GET", "settings/"),
    saveSettings: (json) => request("PATCH", "settings/", { json }),
    passkeyChallenge: () => request("POST", "settings/reauth/passkey/"),
    addDomain: (json) => request("POST", "settings/domains/", { json }),
    removeDomain: (domain) =>
      request("DELETE", `settings/domains/${id(domain)}/`),
    addEmail: (email) => request("POST", "settings/emails/", { json: { email } }),
    removeEmail: (email) => request("DELETE", `settings/emails/${id(email)}/`),
    confirmEmail: (email, code) =>
      request("POST", `settings/emails/${id(email)}/confirm/`, { json: { code } }),
    resendEmail: (email) =>
      request("POST", `settings/emails/${id(email)}/resend/`),
  };
}
