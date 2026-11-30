/**
 * Rules of the trusted domains in the browser (the server repeats them all):
 * an address outside the application may only receive the notice when its
 * domain is in the trusted list.
 */

const DOMAIN = /^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;
const EMAIL = /^[^\s@]+@[^\s@]+$/;

/** " @Example.COM " -> "example.com"; invalid -> null. */
export function normalizeDomain(value) {
  const domain = String(value || "")
    .trim()
    .toLowerCase()
    .replace(/^@+/, "")
    .replace(/\.+$/, "");
  return DOMAIN.test(domain) ? domain : null;
}

/** Lowercase domain of an e-mail (empty without an "@"). */
export function emailDomain(email) {
  const index = email.lastIndexOf("@");
  return index < 0 ? "" : email.slice(index + 1).trim().toLowerCase();
}

/**
 * Why an outside address cannot be added, as a translation key with its
 * params, or null when it can.
 */
export function noticeEmailProblem(email, domains) {
  if (!EMAIL.test(email)) return { key: "emails.invalid" };
  const domain = emailDomain(email);
  if (!normalizeDomain(domain)) return { key: "emails.invalid" };
  if (!domains.includes(domain)) return { key: "emails.untrusted", params: { domain } };
  return null;
}
