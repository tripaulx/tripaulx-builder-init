/** Translations of the components: English is the source, pt-BR a mirror. */

import en from "./messages/en.js";
import ptBR from "./messages/pt-BR.js";

export const CATALOGS = { en, "pt-BR": ptBR };

/** Map any language tag to a catalog we ship ("pt", "pt-br" -> "pt-BR"). */
export function resolveLocale(value) {
  return String(value || "").toLowerCase().startsWith("pt") ? "pt-BR" : "en";
}

/**
 * Return `t(key, params)`: `{name}` placeholders are replaced, and a key with
 * `_one`/`_other` forms is picked by `params.count`. A missing key falls back
 * to English, then to the key itself.
 */
export function createTranslator(locale) {
  const catalog = CATALOGS[locale] ?? en;
  const rules = new Intl.PluralRules(locale);
  const lookup = (key) => catalog[key] ?? en[key];
  function t(key, params = {}) {
    let text = lookup(key);
    if (text === undefined && params.count !== undefined) {
      text = lookup(`${key}_${rules.select(params.count)}`) ?? lookup(`${key}_other`);
    }
    if (text === undefined) return key;
    return text.replace(/\{(\w+)\}/g, (match, name) =>
      params[name] === undefined ? match : String(params[name]),
    );
  }
  t.locale = locale;
  return t;
}
