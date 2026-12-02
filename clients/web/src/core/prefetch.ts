/**
 * Fetch the passkey options BEFORE the click.
 *
 * Safari runs `navigator.credentials.get` only inside the user gesture. If
 * the click handler first awaits a request for the options, the gesture is
 * gone and the ceremony fails with NotAllowedError. So the options are
 * fetched ahead (when the unlock screen opens) and the click uses them at
 * once. Fetching early is safe: a ceremony never started does not consume the
 * server challenge, and asking again replaces it.
 */

import type { PasskeyOptionsResult, RequestOptionsJSON } from "./types";

/**
 * Longest time prefetched options are reused.
 *
 * The server keeps the challenge for `expires_in` seconds (300 by default),
 * and a ceremony through a phone (QR code) easily takes 60 to 90 seconds. So
 * options are reused for at most 90 s, and never past a third of the server
 * window, leaving the rest for the ceremony itself.
 */
export const PASSKEY_OPTIONS_MAX_AGE_MS = 90_000;

export interface PasskeyPrefetch {
  /** Fetch (or refetch) the options; errors are kept quiet. */
  prefetch(): Promise<void>;
  /** The fresh options, once: a second `take` returns null until refetched. */
  take(): RequestOptionsJSON | null;
  /** Forget what was fetched. */
  clear(): void;
}

export function createPasskeyPrefetch(
  load: () => Promise<PasskeyOptionsResult>,
  opts: { maxAgeMs?: number; now?: () => number } = {},
): PasskeyPrefetch {
  const now = opts.now ?? Date.now;
  const maxAge = opts.maxAgeMs ?? PASSKEY_OPTIONS_MAX_AGE_MS;
  let cached: { options: RequestOptionsJSON; freshUntil: number } | null = null;
  let pending: Promise<void> | null = null;
  let epoch = 0;

  return {
    prefetch() {
      if (pending) return pending;
      const mine = ++epoch;
      pending = load()
        .then((found) => {
          if (mine !== epoch) return;
          const window = found.expiresIn > 0 ? (found.expiresIn * 1000) / 3 : maxAge;
          cached = { options: found.options, freshUntil: now() + Math.min(maxAge, window) };
        })
        .catch(() => {
          if (mine === epoch) cached = null;
        })
        .finally(() => {
          if (mine === epoch) pending = null;
        });
      return pending;
    },
    take() {
      const found = cached;
      cached = null;
      return found && found.freshUntil > now() ? found.options : null;
    },
    clear() {
      epoch += 1;
      cached = null;
      pending = null;
    },
  };
}
