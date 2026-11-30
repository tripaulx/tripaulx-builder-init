import assert from "node:assert/strict";
import { test } from "node:test";

import {
  groupByDay,
  initials,
  relativeTime,
} from "../../../src/tripaulx/backlog/static/tripaulx/backlog/core/dates.js";
import {
  emailDomain,
  normalizeDomain,
  noticeEmailProblem,
} from "../../../src/tripaulx/backlog/static/tripaulx/backlog/core/domains.js";
import {
  CATALOGS,
  createTranslator,
  resolveLocale,
} from "../../../src/tripaulx/backlog/static/tripaulx/backlog/core/i18n.js";

const en = createTranslator("en");
const pt = createTranslator("pt-BR");
const now = new Date(2026, 10, 25, 12, 0, 0);
const ago = (seconds) => new Date(now.getTime() - seconds * 1000).toISOString();

test("both catalogs have the same keys and placeholders", () => {
  const placeholders = (text) => (text.match(/\{\w+\}/g) ?? []).sort().join();
  assert.deepEqual(Object.keys(CATALOGS["pt-BR"]).sort(), Object.keys(CATALOGS.en).sort());
  for (const [key, text] of Object.entries(CATALOGS.en)) {
    assert.equal(placeholders(CATALOGS["pt-BR"][key]), placeholders(text), key);
    assert.notEqual(CATALOGS["pt-BR"][key].trim(), "", key);
  }
});

test("translator fills placeholders, picks plurals and falls back", () => {
  assert.equal(en("item.title", { number: 7 }), "Request #7");
  assert.equal(pt("item.title", { number: 7 }), "Solicitação #7");
  assert.equal(en("people.count", { count: 1 }), "1 person");
  assert.equal(en("people.count", { count: 3 }), "3 people");
  assert.equal(pt("people.count", { count: 3 }), "3 pessoas");
  assert.equal(en("no.such.key"), "no.such.key");
  assert.equal(resolveLocale("pt"), "pt-BR");
  assert.equal(resolveLocale("pt-br"), "pt-BR");
  assert.equal(resolveLocale("fr"), "en");
  assert.equal(resolveLocale(""), "en");
});

test("relativeTime", () => {
  assert.equal(relativeTime(ago(10), en, now), "just now");
  assert.equal(relativeTime(ago(180), en, now), "3 minutes ago");
  assert.equal(relativeTime(ago(180), pt, now), "há 3 minutos");
  assert.equal(relativeTime(ago(3 * 3600), en, now), "3 hours ago");
  assert.equal(relativeTime(ago(86400), en, now), "yesterday");
  assert.equal(relativeTime(ago(4 * 86400), pt, now), "há 4 dias");
  assert.equal(relativeTime(ago(60 * 86400), en, now), "2 months ago");
  assert.equal(relativeTime(ago(800 * 86400), en, now), "2 years ago");
});

test("initials", () => {
  assert.equal(initials("Ana Souza"), "AS");
  assert.equal(initials("Maria"), "MA");
  assert.equal(initials("ana.lima@example.com"), "AL");
  assert.equal(initials("Ana de Souza Lima"), "AL");
  assert.equal(initials(""), "?");
  assert.equal(initials(null), "?");
});

test("groupByDay keeps the order and names today and yesterday", () => {
  const items = [
    { id: 1, created_at: ago(60) },
    { id: 2, created_at: ago(3600) },
    { id: 3, created_at: ago(86400) },
    { id: 4, created_at: ago(10 * 86400) },
  ];
  const groups = groupByDay(items, en, now);
  assert.deepEqual(
    groups.map((group) => [group.day, group.items.map((item) => item.id)]),
    [
      ["Today", [1, 2]],
      ["Yesterday", [3]],
      ["November 15, 2026", [4]],
    ],
  );
  assert.equal(groupByDay(items, pt, now)[0].day, "Hoje");
});

test("domains are normalized and outside addresses checked", () => {
  assert.equal(normalizeDomain(" @Example.COM. "), "example.com");
  assert.equal(normalizeDomain("partner.example.com"), "partner.example.com");
  for (const bad of ["", "example", "not a domain", "-x.example.com", "a..b.com"]) {
    assert.equal(normalizeDomain(bad), null, bad);
  }
  assert.equal(emailDomain("Lia@Partner.Example.com"), "partner.example.com");
  assert.equal(emailDomain("nothing"), "");
  const trusted = ["partner.example.com"];
  assert.equal(noticeEmailProblem("lia@partner.example.com", trusted), null);
  assert.deepEqual(noticeEmailProblem("lia", trusted), { key: "emails.invalid" });
  assert.deepEqual(noticeEmailProblem("lia@other.example.org", trusted), {
    key: "emails.untrusted",
    params: { domain: "other.example.org" },
  });
});
