/** Where a token may go: the address checks shared by the sessions. */

/** Origin to resolve against when the base is relative (no `location`). */
const RELATIVE = "http://relative.invalid/";

/** Encoded `/` or `\`: a server may decode them into a path of its own. */
const ENCODED_SEPARATOR = /%(2f|5c)/i;

/** Whether `url`, once normalised, is `base` or below it (no encoded separators). */
export function isInside(url: string, base: string): boolean {
  try {
    const root = new URL(`${base.replace(/\/+$/, "")}/`, RELATIVE);
    const target = new URL(url, RELATIVE);
    if (ENCODED_SEPARATOR.test(target.pathname)) return false;
    return target.origin === root.origin && target.pathname.startsWith(root.pathname);
  } catch {
    return false;
  }
}
