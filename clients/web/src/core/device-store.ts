/**
 * Where the trusted-browser token of the central login is kept.
 *
 * The token skips the e-mail code on this browser (never the password or the
 * passkey). With the server's `CENTRAL_SESSION_COOKIE` on, the token lives in
 * an HttpOnly cookie and never reaches the page: this store stays empty and
 * the browser is still trusted after a reload. Otherwise the default keeps it
 * in memory, so it only helps within the page. A store backed by
 * `localStorage` would let any script in the page copy the token out.
 */
export interface DeviceTokenStore {
  get(): string | null;
  set(token: string, maxAgeSeconds?: number): void;
  clear(): void;
}

export function memoryDeviceTokenStore(): DeviceTokenStore {
  let value: { token: string; until: number } | null = null;
  return {
    get: () => (value && value.until > Date.now() ? value.token : null),
    set(token, maxAgeSeconds) {
      value = { token, until: maxAgeSeconds ? Date.now() + maxAgeSeconds * 1000 : Number.POSITIVE_INFINITY };
    },
    clear() {
      value = null;
    },
  };
}
