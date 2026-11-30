/**
 * Shared styles: tokens, controls and dialogs.
 *
 * Every colour comes from a `--tripaulx-backlog-*` custom property with a
 * neutral default, so a host application themes the components from its own
 * stylesheet. `theme="dark"` switches the defaults; `theme="auto"` follows
 * the operating system.
 */

const DARK = `
  --_bg: var(--tripaulx-backlog-bg, #111827);
  --_surface: var(--tripaulx-backlog-surface, #1f2937);
  --_text: var(--tripaulx-backlog-text, #f1f5f9);
  --_muted: var(--tripaulx-backlog-muted, #9aa7b8);
  --_border: var(--tripaulx-backlog-border, #334155);
  --_accent: var(--tripaulx-backlog-accent, #f8fafc);
  --_accent-text: var(--tripaulx-backlog-accent-text, #0f172a);
  --_danger: #fca5a5; --_danger-bg: #450a0a;
  --_warning: #fcd34d; --_warning-bg: #422006;
  --_info: #93c5fd; --_info-bg: #172554;
  --_violet: #c4b5fd; --_violet-bg: #2e1065;
  --_success: #86efac; --_success-bg: #052e16;
  --_neutral: #cbd5e1; --_neutral-bg: #1e293b;
  color-scheme: dark;
`;

export const BASE_CSS = `
:host {
  --_bg: var(--tripaulx-backlog-bg, #ffffff);
  --_surface: var(--tripaulx-backlog-surface, #f8fafc);
  --_text: var(--tripaulx-backlog-text, #0f172a);
  --_muted: var(--tripaulx-backlog-muted, #64748b);
  --_border: var(--tripaulx-backlog-border, #e2e8f0);
  --_accent: var(--tripaulx-backlog-accent, #0f172a);
  --_accent-text: var(--tripaulx-backlog-accent-text, #ffffff);
  --_radius: var(--tripaulx-backlog-radius, 10px);
  --_overlay: var(--tripaulx-backlog-overlay, rgb(15 23 42 / 0.55));
  --_danger: #b91c1c; --_danger-bg: #fef2f2;
  --_warning: #a16207; --_warning-bg: #fefce8;
  --_info: #1d4ed8; --_info-bg: #eff6ff;
  --_violet: #6d28d9; --_violet-bg: #f5f3ff;
  --_success: #15803d; --_success-bg: #f0fdf4;
  --_neutral: #475569; --_neutral-bg: #f1f5f9;
  color-scheme: light;
  font-family: var(--tripaulx-backlog-font, inherit);
  font-size: 14px;
  line-height: 1.5;
  color: var(--_text);
}
:host([theme="dark"]) { ${DARK} }
@media (prefers-color-scheme: dark) { :host([theme="auto"]) { ${DARK} } }
*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }
.icon { flex: none; }
.muted { color: var(--_muted); }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
h2, h3, p { margin: 0; }

.tone-danger { --tone: var(--_danger); --tone-bg: var(--_danger-bg); }
.tone-warning { --tone: var(--_warning); --tone-bg: var(--_warning-bg); }
.tone-info { --tone: var(--_info); --tone-bg: var(--_info-bg); }
.tone-violet { --tone: var(--_violet); --tone-bg: var(--_violet-bg); }
.tone-success { --tone: var(--_success); --tone-bg: var(--_success-bg); }
.tone-neutral { --tone: var(--_neutral); --tone-bg: var(--_neutral-bg); }

.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  min-height: 36px; padding: 0 14px; border-radius: var(--_radius);
  border: 1px solid var(--_border); background: var(--_bg); color: var(--_text);
  font: inherit; font-weight: 600; cursor: pointer; white-space: nowrap;
}
.btn:hover:not(:disabled) { background: var(--_surface); }
.btn:disabled { opacity: 0.55; cursor: not-allowed; }
.btn:focus-visible, .input:focus-visible, .tab:focus-visible, .entry:focus-visible,
.menu__item:focus-visible, .choice:focus-within, .chip button:focus-visible,
.thumb:focus-visible {
  outline: 2px solid var(--_accent); outline-offset: 2px;
}
.btn--primary { background: var(--_accent); border-color: var(--_accent); color: var(--_accent-text); }
.btn--primary:hover:not(:disabled) { background: var(--_accent); opacity: 0.9; }
.btn--ghost { border-color: transparent; background: transparent; }
.btn--danger { color: var(--_danger); }
.btn--sm { min-height: 30px; padding: 0 10px; font-size: 13px; }
.btn--icon { min-height: 30px; width: 30px; padding: 0; border-color: transparent; background: transparent; }

.field { display: grid; gap: 6px; }
.field > label, .label { font-weight: 600; font-size: 13px; }
.help { font-size: 13px; color: var(--_muted); }
.error { font-size: 13px; color: var(--_danger); }
.input {
  width: 100%; min-height: 36px; padding: 7px 10px; border-radius: var(--_radius);
  border: 1px solid var(--_border); background: var(--_bg); color: var(--_text); font: inherit;
}
textarea.input { min-height: 96px; resize: vertical; }
.row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.row--end { justify-content: flex-end; }
.grow { flex: 1 1 180px; min-width: 0; }

.badge {
  display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px;
  border-radius: 999px; background: var(--tone-bg); color: var(--tone);
  font-size: 12px; font-weight: 600; white-space: nowrap;
}
.badge:empty { display: none; }
.alert {
  display: grid; gap: 2px; padding: 10px 12px; border-radius: var(--_radius);
  background: var(--tone-bg); color: var(--tone); font-size: 13px;
}
.alert span { color: var(--_text); }

dialog {
  padding: 0; border: 1px solid var(--_border); border-radius: calc(var(--_radius) + 4px);
  background: var(--_bg); color: var(--_text); font: inherit;
  box-shadow: 0 24px 60px rgb(0 0 0 / 0.25);
}
dialog::backdrop { background: var(--_overlay); }
dialog.modal { width: min(520px, calc(100vw - 32px)); max-height: calc(100vh - 32px); }
dialog.modal--sm { width: min(420px, calc(100vw - 32px)); }
dialog.drawer {
  margin: 0 0 0 auto; width: min(560px, 100vw); height: 100vh; max-height: none;
  border-radius: 0; border-width: 0 0 0 1px;
}
.dialog { display: flex; flex-direction: column; max-height: inherit; height: 100%; }
.dialog__head {
  display: flex; align-items: flex-start; gap: 12px; padding: 18px 20px 0;
}
.dialog__head h2 { font-size: 17px; line-height: 1.3; flex: 1; }
.dialog__body { display: grid; gap: 16px; padding: 16px 20px; overflow: auto; align-content: start; flex: 1; }
.dialog__foot {
  display: flex; justify-content: flex-end; gap: 8px; padding: 14px 20px;
  border-top: 1px solid var(--_border); flex-wrap: wrap;
}
`;
