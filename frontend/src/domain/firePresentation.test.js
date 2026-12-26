import assert from "node:assert/strict";
import test from "node:test";
import {
  formatCoordinates,
  formatDetectionObservedAt,
  formatFrp,
} from "./firePresentation.js";

test("formats detection time and location for the explorer", () => {
  assert.equal(
    formatDetectionObservedAt({ acq_date: "2026-09-23", acq_time: "915" }),
    "23 September 2026 at 09:15 UTC",
  );
  assert.equal(formatCoordinates(42.12345, -8.54321), "42.1234, -8.5432");
});

test("localizes UTC observation dates in Spanish and Galician", () => {
  const fire = { acq_date: "2026-12-08", acq_time: 1246 };
  assert.equal(formatDetectionObservedAt(fire, "es-ES"), "8 de diciembre de 2026, 12:46 UTC");
  assert.equal(formatDetectionObservedAt(fire, "gl-ES"), "8 de decembro de 2026, 12:46 UTC");
});

test("keeps the acquisition date when the time is missing or malformed", () => {
  for (const acq_time of [null, undefined, "", "abc", "2400", "1260", "12345"]) {
    const fire = { acq_date: "2026-12-08", acq_time };
    assert.equal(formatDetectionObservedAt(fire, "es-ES"), "8 de diciembre de 2026");
    assert.equal(formatDetectionObservedAt(fire, "gl-ES"), "8 de decembro de 2026");
    assert.equal(formatDetectionObservedAt(fire, "en-GB"), "8 December 2026");
  }
  const midnight = { acq_date: "2026-12-08", acq_time: 0 };
  assert.equal(formatDetectionObservedAt(midnight, "es-ES"), "8 de diciembre de 2026, 0:00 UTC");
  assert.equal(formatDetectionObservedAt({ acq_time: "1246" }), "Unknown");
});

test("formats FRP with two decimals and the separator of each language", () => {
  assert.equal(formatFrp(18.4), "18.40 MW");
  assert.equal(formatFrp(1234.5, "en-GB"), "1234.50 MW");
  assert.equal(formatFrp(18.4, "es-ES"), "18,40 MW");
  assert.equal(formatFrp(18.4, "gl-ES"), "18,40 MW");
});

test("does not expose invalid coordinates as a real location", () => {
  assert.equal(formatCoordinates("invalid", null), "Location unavailable");
});
