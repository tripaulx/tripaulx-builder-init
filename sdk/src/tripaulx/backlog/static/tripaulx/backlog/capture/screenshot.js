/**
 * Freeze the visible screen in a canvas and crop it.
 *
 * Why `modern-screenshot`: it draws the DOM through an SVG `foreignObject`,
 * so the browser itself paints the CSS (modern colour functions included).
 * `getDisplayMedia` is not used: it asks for permission every single time.
 */

import { UI_ATTRIBUTE } from "../core/config.js";
import { captureScale, cropInPixels, fitWithin, rootMargins } from "./geometry.js";

/** The library is loaded on demand: only whoever reports ever gets here. */
export async function captureScreen() {
  const { domToCanvas } = await import("../vendor/modern-screenshot.mjs");
  const width = document.documentElement.clientWidth;
  const height = window.innerHeight;
  const scale = captureScale(window.devicePixelRatio);
  const body = getComputedStyle(document.body);
  const canvas = await domToCanvas(document.body, {
    width,
    height,
    scale,
    backgroundColor: body.backgroundColor,
    style: rootMargins(body, { x: window.scrollX, y: window.scrollY }),
    filter: (node) => !(node instanceof Element && node.hasAttribute(UI_ATTRIBUTE)),
    timeout: 8000,
  });
  return { canvas, scale, width, height };
}

/** Crop the capture into a PNG blob; without a rectangle, the whole screen. */
export function cropCapture(capture, rect) {
  const full = { width: capture.canvas.width, height: capture.canvas.height };
  const area = rect ? cropInPixels(rect, capture.scale, full) : { x: 0, y: 0, ...full };
  // A whole large screen at 2x is tens of megapixels: reduce it here, so the
  // upload stays small and inside the server limits.
  const size = fitWithin(area.width, area.height);
  const target = document.createElement("canvas");
  target.width = size.width;
  target.height = size.height;
  const context = target.getContext("2d");
  if (!context) return Promise.reject(new Error("Canvas unavailable."));
  context.drawImage(
    capture.canvas,
    area.x,
    area.y,
    area.width,
    area.height,
    0,
    0,
    size.width,
    size.height,
  );
  return new Promise((resolve, reject) =>
    target.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("Crop failed."))),
      "image/png",
    ),
  );
}

/** Wait for the browser to paint (the menu leaves the screen before the shot). */
export function afterPaint() {
  return new Promise((resolve) =>
    requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
  );
}

/** Screen metadata that helps to reproduce the problem. */
export function screenContext() {
  const root = document.documentElement;
  return {
    viewport: [root.clientWidth, window.innerHeight],
    dpr: window.devicePixelRatio || 1,
    browser: navigator.userAgent.slice(0, 400),
    language: root.lang || navigator.language || "",
    theme: root.dataset.theme || root.dataset.mode || "",
  };
}
