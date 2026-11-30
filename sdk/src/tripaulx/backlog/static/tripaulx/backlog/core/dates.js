/** Dates of the timeline (browser time zone, the component's locale). */

function dayKey(date) {
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
}

/** "Today", "Yesterday" or the full date ("November 25, 2026"). */
export function dayLabel(iso, t, now = new Date()) {
  const date = new Date(iso);
  if (dayKey(date) === dayKey(now)) return t("day.today");
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (dayKey(date) === dayKey(yesterday)) return t("day.yesterday");
  return date.toLocaleDateString(t.locale, {
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

/** Group items (already newest first) by day, keeping their order. */
export function groupByDay(items, t, now = new Date()) {
  const groups = [];
  for (const item of items) {
    const day = dayLabel(item.created_at, t, now);
    const last = groups[groups.length - 1];
    if (last && last.day === day) last.items.push(item);
    else groups.push({ day, items: [item] });
  }
  return groups;
}

/** Date and time in the locale's short numeric form. */
export function formatDateTime(iso, locale) {
  return new Date(iso).toLocaleString(locale, {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** "just now", "2 minutes ago", "3 hours ago", "yesterday", "4 days ago"... */
export function relativeTime(iso, t, now = new Date()) {
  const seconds = Math.round((new Date(iso).getTime() - now.getTime()) / 1000);
  const abs = Math.abs(seconds);
  if (abs < 45) return t("time.now");
  const format = new Intl.RelativeTimeFormat(t.locale, { numeric: "auto" });
  if (abs < 3600) return format.format(Math.round(seconds / 60), "minute");
  if (abs < 86400) return format.format(Math.round(seconds / 3600), "hour");
  if (abs < 86400 * 30) return format.format(Math.round(seconds / 86400), "day");
  if (abs < 86400 * 365) {
    return format.format(Math.round(seconds / (86400 * 30)), "month");
  }
  return format.format(Math.round(seconds / (86400 * 365)), "year");
}

/** "Ana Souza" -> "AS"; "Maria" -> "MA"; "ana.lima@example.com" -> "AL". */
export function initials(name) {
  const text = String(name || "");
  const base = text.includes("@") && !text.includes(" ") ? text.split("@")[0] : text;
  const parts = base.trim().split(/[\s._-]+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}
