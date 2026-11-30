/** Pure (and testable) pieces of the screen capture. */

/** Targets where the right click stays the browser's own. */
export const NATIVE_TARGETS = [
  "input",
  "textarea",
  "select",
  "[contenteditable='']",
  "[contenteditable='true']",
  "a[href]",
  "video",
  "iframe",
  "[data-backlog-native-menu]",
].join(",");

/**
 * Should the right click open the "send a request" menu?
 *
 * It does not when another handler already took the event (the menus an
 * application has call `preventDefault`), when Shift is held (the shortcut to
 * the browser menu), when the target is a field, link or media, or when text
 * is selected (the person wants to copy it). `event.path` is the composed
 * path, so targets inside shadow roots are seen too.
 */
export function shouldOpenMenu(event, selection = "") {
  if (event.defaultPrevented || event.shiftKey) return false;
  const native = (event.path ?? []).some(
    (node) => typeof node?.matches === "function" && node.matches(NATIVE_TARGETS),
  );
  if (native) return false;
  return !selection.trim();
}

/** Rectangle between two drag points, in any direction, kept inside `limit`. */
export function rectBetween(a, b, limit) {
  const clamp = (value, max) => Math.min(Math.max(value, 0), max);
  const x1 = clamp(Math.min(a.x, b.x), limit.width);
  const y1 = clamp(Math.min(a.y, b.y), limit.height);
  const x2 = clamp(Math.max(a.x, b.x), limit.width);
  const y2 = clamp(Math.max(a.y, b.y), limit.height);
  return { x: x1, y: y1, width: x2 - x1, height: y2 - y1 };
}

/** A crop too small to be intentional (a click without a drag). */
export const MIN_CROP = 12;

export function isValidCrop(rect) {
  return !!rect && rect.width >= MIN_CROP && rect.height >= MIN_CROP;
}

/**
 * Convert a rectangle in SCREEN (CSS) pixels to pixels of the captured
 * canvas. The canvas has `scale` pixels per CSS pixel, and the crop must land
 * on the pixels the person saw: round outwards and clamp to the canvas, so no
 * missing pixel is ever requested.
 */
export function cropInPixels(rect, scale, canvas) {
  const x = Math.max(0, Math.floor(rect.x * scale));
  const y = Math.max(0, Math.floor(rect.y * scale));
  const x2 = Math.min(canvas.width, Math.ceil((rect.x + rect.width) * scale));
  const y2 = Math.min(canvas.height, Math.ceil((rect.y + rect.height) * scale));
  return { x, y, width: Math.max(1, x2 - x), height: Math.max(1, y2 - y) };
}

/** Density of the screenshot: the screen's, up to 2 (more only adds weight). */
export function captureScale(dpr = 1) {
  return Math.min(Math.max(dpr || 1, 1), 2);
}

/**
 * Margins of the cloned `<body>` so the picture is "what was on the screen".
 *
 * The screenshot library drops the margins of the node it captures, and a
 * bare `<body>` then gets the browser's default 8px back. Put the real ones
 * back, pulled up and left by the window scroll: the canvas has the size of
 * the window, so what was scrolled out of view falls outside of it.
 */
export function rootMargins(margins, scroll) {
  const px = (value) => Number.parseFloat(value) || 0;
  return {
    marginTop: `${px(margins.marginTop) - scroll.y}px`,
    marginLeft: `${px(margins.marginLeft) - scroll.x}px`,
    marginRight: `${px(margins.marginRight)}px`,
    marginBottom: `${px(margins.marginBottom)}px`,
  };
}

/** Most pixels sent in one crop: the server reduces the image further anyway. */
export const MAX_OUTPUT_PIXELS = 8_000_000;

/** Size that keeps the proportions of `width` x `height` within `maxPixels`. */
export function fitWithin(width, height, maxPixels = MAX_OUTPUT_PIXELS) {
  const ratio = Math.min(1, Math.sqrt(maxPixels / (width * height)));
  return {
    width: Math.max(1, Math.floor(width * ratio)),
    height: Math.max(1, Math.floor(height * ratio)),
  };
}
