import assert from "node:assert/strict";
import { test } from "node:test";

import {
  MIN_CROP,
  captureScale,
  cropInPixels,
  fitWithin,
  isValidCrop,
  rectBetween,
  rootMargins,
  shouldOpenMenu,
} from "../../../src/tripaulx/backlog/static/tripaulx/backlog/capture/geometry.js";

/** A fake element that matches when one of its tags is in the selector list. */
function node(...tags) {
  return {
    matches: (selector) => selector.split(",").some((part) => tags.includes(part)),
  };
}
const plain = { defaultPrevented: false, shiftKey: false, path: [node("div")] };

test("opens on an empty area", () => {
  assert.equal(shouldOpenMenu(plain), true);
  assert.equal(shouldOpenMenu({ ...plain, path: undefined }), true);
});

test("stays quiet when another handler took the event or Shift is held", () => {
  assert.equal(shouldOpenMenu({ ...plain, defaultPrevented: true }), false);
  assert.equal(shouldOpenMenu({ ...plain, shiftKey: true }), false);
});

test("leaves the browser menu on fields, links and marked areas", () => {
  for (const tag of ["input", "textarea", "select", "a[href]", "video", "iframe"]) {
    assert.equal(shouldOpenMenu({ ...plain, path: [node(tag)] }), false, tag);
  }
  assert.equal(
    shouldOpenMenu({ ...plain, path: [node("span"), node("[data-backlog-native-menu]")] }),
    false,
  );
});

test("sees a native target inside a shadow root through the composed path", () => {
  const path = [node("input"), node("div"), {}, node("my-widget"), node("body")];
  assert.equal(shouldOpenMenu({ ...plain, path }), false);
});

test("leaves the browser menu when text is selected", () => {
  assert.equal(shouldOpenMenu(plain, "some text"), false);
  assert.equal(shouldOpenMenu(plain, "   "), true);
});

test("rectBetween works in any direction and stays inside the limit", () => {
  const limit = { width: 100, height: 80 };
  assert.deepEqual(rectBetween({ x: 10, y: 20 }, { x: 40, y: 60 }, limit), {
    x: 10,
    y: 20,
    width: 30,
    height: 40,
  });
  assert.deepEqual(rectBetween({ x: 40, y: 60 }, { x: 10, y: 20 }, limit), {
    x: 10,
    y: 20,
    width: 30,
    height: 40,
  });
  assert.deepEqual(rectBetween({ x: -30, y: 50 }, { x: 500, y: 900 }, limit), {
    x: 0,
    y: 50,
    width: 100,
    height: 30,
  });
});

test("a click without a drag is not a valid crop", () => {
  assert.equal(isValidCrop(null), false);
  assert.equal(isValidCrop({ x: 0, y: 0, width: MIN_CROP - 1, height: 50 }), false);
  assert.equal(isValidCrop({ x: 0, y: 0, width: MIN_CROP, height: MIN_CROP }), true);
});

test("cropInPixels follows the density and never leaves the canvas", () => {
  const rect = { x: 10.4, y: 20.6, width: 30.2, height: 40.1 };
  assert.deepEqual(cropInPixels(rect, 1, { width: 200, height: 200 }), {
    x: 10,
    y: 20,
    width: 31,
    height: 41,
  });
  assert.deepEqual(cropInPixels(rect, 2, { width: 400, height: 400 }), {
    x: 20,
    y: 41,
    width: 62,
    height: 81,
  });
  assert.deepEqual(
    cropInPixels({ x: 90, y: 90, width: 50, height: 50 }, 2, { width: 200, height: 200 }),
    { x: 180, y: 180, width: 20, height: 20 },
  );
});

test("captureScale is the screen density, between 1 and 2", () => {
  assert.equal(captureScale(0.5), 1);
  assert.equal(captureScale(1.5), 1.5);
  assert.equal(captureScale(3), 2);
  assert.equal(captureScale(undefined), 1);
});

test("rootMargins restores the body margins, shifted by the window scroll", () => {
  const none = { marginTop: "0px", marginLeft: "0px", marginRight: "0px", marginBottom: "0px" };
  assert.deepEqual(rootMargins(none, { x: 0, y: 0 }), none);
  const body = { marginTop: "8px", marginLeft: "8px", marginRight: "8px", marginBottom: "8px" };
  assert.deepEqual(rootMargins(body, { x: 20, y: 300 }), {
    marginTop: "-292px",
    marginLeft: "-12px",
    marginRight: "8px",
    marginBottom: "8px",
  });
  assert.equal(rootMargins({}, { x: 0, y: 0 }).marginTop, "0px");
});

test("fitWithin keeps small crops and reduces huge ones in proportion", () => {
  assert.deepEqual(fitWithin(800, 600), { width: 800, height: 600 });
  const reduced = fitWithin(6880, 2646);
  assert.ok(reduced.width * reduced.height <= 8_000_000);
  assert.ok(Math.abs(reduced.width / reduced.height - 6880 / 2646) < 0.01);
  assert.deepEqual(fitWithin(4000, 1000, 1_000_000), { width: 2000, height: 500 });
});
