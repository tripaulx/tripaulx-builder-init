/** Styles of the views: context menu, crop overlay, timeline and settings. */

export const VIEWS_CSS = `
.menu {
  position: fixed; inset: auto; margin: 0; min-width: 260px; padding: 6px;
  border: 1px solid var(--_border); border-radius: var(--_radius);
  background: var(--_bg); color: var(--_text); box-shadow: 0 12px 32px rgb(0 0 0 / 0.18);
  z-index: 2147483000;
}
.menu__item {
  display: flex; align-items: center; gap: 10px; width: 100%; padding: 8px 10px;
  border: 0; border-radius: calc(var(--_radius) - 4px); background: transparent;
  color: inherit; font: inherit; text-align: left; cursor: pointer;
}
.menu__item:hover, .menu__item:focus-visible { background: var(--_surface); }
.menu__hint {
  margin-top: 4px; padding: 8px 10px 4px; border-top: 1px solid var(--_border);
  font-size: 12px; color: var(--_muted);
}

dialog.crop {
  inset: 0; width: 100vw; height: 100vh; max-width: none; max-height: none; margin: 0;
  border: 0; border-radius: 0; background: transparent; overflow: hidden;
  cursor: crosshair; user-select: none; touch-action: none;
}
dialog.crop::backdrop { background: transparent; }
.crop__frozen, .crop__stage { position: absolute; inset: 0; }
.crop__frozen canvas { display: block; width: 100%; height: 100%; }
.crop__dim { position: absolute; inset: 0; background: var(--_overlay); pointer-events: none; }
.crop__rect {
  position: absolute; border: 2px solid #ffffff; border-radius: 3px;
  box-shadow: 0 0 0 9999px var(--_overlay); pointer-events: none;
}
.crop__size {
  position: absolute; left: 0; top: -28px; padding: 1px 8px; border-radius: 6px;
  border: 1px solid var(--_border); background: var(--_bg); color: var(--_text);
  font: 11px ui-monospace, SFMono-Regular, Menlo, monospace; white-space: nowrap;
}
.crop__bar {
  position: absolute; left: 50%; top: 16px; transform: translateX(-50%);
  display: flex; align-items: center; gap: 8px; padding: 8px 12px; cursor: default;
  border: 1px solid var(--_border); border-radius: calc(var(--_radius) + 2px);
  background: var(--_bg); color: var(--_text); box-shadow: 0 12px 32px rgb(0 0 0 / 0.2);
  max-width: calc(100vw - 24px);
}
.crop__bar .hint { font-size: 13px; color: var(--_muted); margin-right: 8px; }
@media (max-width: 720px) { .crop__bar .hint { display: none; } }

.thumb {
  display: block; padding: 0; border: 1px solid var(--_border); border-radius: var(--_radius);
  background: var(--_surface); overflow: hidden; cursor: zoom-in; width: 100%;
}
.thumb img { display: block; width: 100%; max-height: 260px; object-fit: contain; }
.thumb--static { cursor: default; }
.choices { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); }
.choice {
  display: flex; gap: 10px; padding: 10px; border: 1px solid var(--_border);
  border-radius: var(--_radius); cursor: pointer;
}
.choice:has(input:checked) { border-color: var(--_accent); background: var(--_surface); }
.choice input { position: absolute; opacity: 0; pointer-events: none; }
.choice__icon {
  display: grid; place-items: center; width: 30px; height: 30px; flex: none;
  border-radius: 8px; background: var(--tone-bg); color: var(--tone);
}
.choice strong { display: block; font-size: 13px; }
.choice small { display: block; color: var(--_muted); font-size: 12px; line-height: 1.35; }
.path {
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--_muted);
  font: 12px ui-monospace, SFMono-Regular, Menlo, monospace;
}

.page { display: grid; gap: 20px; }
.tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--_border); }
.tab {
  padding: 8px 14px; border: 0; border-bottom: 2px solid transparent; margin-bottom: -1px;
  background: transparent; color: var(--_muted); font: inherit; font-weight: 600; cursor: pointer;
}
.tab[aria-selected="true"] { color: var(--_text); border-bottom-color: var(--_accent); }
.filters { display: flex; gap: 8px; flex-wrap: wrap; }
.filters .input { width: auto; min-width: 170px; }
.day { display: grid; gap: 2px; }
.day > h3 {
  font-size: 12px; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase;
  color: var(--_muted); padding: 4px 0 6px;
}
.entry {
  display: grid; grid-template-columns: 32px 1fr; gap: 12px; width: 100%; padding: 12px 8px;
  border: 0; border-top: 1px solid var(--_border); background: transparent; color: inherit;
  font: inherit; text-align: left; cursor: pointer; border-radius: 0;
}
.entry:hover { background: var(--_surface); }
.marker {
  display: grid; place-items: center; width: 32px; height: 32px; border-radius: 50%;
  background: var(--tone-bg); color: var(--tone);
}
.entry__head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.entry__number { font-weight: 700; font-variant-numeric: tabular-nums; }
.entry__meta { display: flex; align-items: center; gap: 6px; margin-left: auto; color: var(--_muted); font-size: 12px; }
.entry__text {
  margin-top: 4px; color: var(--_muted); display: -webkit-box; -webkit-line-clamp: 2;
  -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere;
}
.avatar {
  display: inline-grid; place-items: center; width: 22px; height: 22px; border-radius: 50%;
  background: var(--_neutral-bg); color: var(--_neutral); font-size: 10px; font-weight: 700;
}
.empty { padding: 40px 16px; text-align: center; color: var(--_muted); }
.empty strong { display: block; color: var(--_text); font-size: 15px; }
.pagination { display: flex; align-items: center; justify-content: center; gap: 4px; flex-wrap: wrap; }
.pagination .btn[aria-current="page"] { background: var(--_accent); color: var(--_accent-text); border-color: var(--_accent); }
.pagination .gap { padding: 0 4px; color: var(--_muted); }

.detail dl { display: grid; grid-template-columns: max-content 1fr; gap: 6px 14px; margin: 0; font-size: 13px; }
.detail dt { color: var(--_muted); }
.detail dd { margin: 0; overflow-wrap: anywhere; }
.prewrap { white-space: pre-wrap; overflow-wrap: anywhere; }

.section { display: grid; gap: 10px; padding-bottom: 20px; border-bottom: 1px solid var(--_border); }
.section:last-child { border-bottom: 0; }
.section h3 { font-size: 15px; }
.subsection { display: grid; gap: 10px; }
.subsection h4 { margin: 0; font-size: 14px; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; }
.chip {
  display: inline-flex; align-items: center; gap: 4px; padding: 2px 4px 2px 10px;
  border: 1px solid var(--_border); border-radius: 999px; font-size: 13px;
}
.chip button {
  display: grid; place-items: center; width: 20px; height: 20px; padding: 0; border: 0;
  border-radius: 50%; background: transparent; color: var(--_muted); cursor: pointer;
}
.chip button:hover { background: var(--_surface); color: var(--_text); }
.people { border: 1px solid var(--_border); border-radius: var(--_radius); }
.people > summary {
  display: flex; align-items: center; gap: 8px; padding: 8px 10px; cursor: pointer; list-style: none;
}
.people > summary::-webkit-details-marker { display: none; }
.people > summary .summary { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.people__panel { display: grid; gap: 8px; padding: 10px; border-top: 1px solid var(--_border); }
.people__list { display: grid; max-height: 220px; overflow: auto; }
.people__list label { display: flex; align-items: center; gap: 8px; padding: 5px 4px; cursor: pointer; }
.people__list small { color: var(--_muted); }
.rows { display: grid; }
.rows > li {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 0;
  border-top: 1px solid var(--_border);
}
.rows { list-style: none; margin: 0; padding: 0; }
.rows .address { flex: 1 1 200px; min-width: 0; overflow-wrap: anywhere; }
.code { width: 76px; text-align: center; letter-spacing: 0.3em; font-variant-numeric: tabular-nums; }
.divider { display: flex; align-items: center; gap: 10px; color: var(--_muted); font-size: 12px; }
.divider::before, .divider::after { content: ""; flex: 1; border-top: 1px solid var(--_border); }
`;
