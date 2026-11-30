/** Kinds and statuses as the UI shows them: icon and colour tone. */

export const KINDS = [
  { value: "bug", icon: "bug", tone: "danger" },
  { value: "fix", icon: "wrench", tone: "warning" },
  { value: "suggestion", icon: "lightbulb", tone: "info" },
  { value: "question", icon: "help", tone: "violet" },
];

export const STATUSES = [
  { value: "new", tone: "info" },
  { value: "in_review", tone: "violet" },
  { value: "in_progress", tone: "warning" },
  { value: "done", tone: "success" },
  { value: "dismissed", tone: "neutral" },
];

export function kindMeta(value) {
  return KINDS.find((kind) => kind.value === value) ?? KINDS[1];
}

export function statusMeta(value) {
  return STATUSES.find((status) => status.value === value) ?? STATUSES[0];
}
