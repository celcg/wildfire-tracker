import assert from "node:assert/strict";
import test from "node:test";
import {
  formatCoordinates,
  formatDetectionObservedAt,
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
  assert.equal(formatDetectionObservedAt({ ...fire, acq_time: null }, "es-ES"), "Unknown");
});

test("does not expose invalid coordinates as a real location", () => {
  assert.equal(formatCoordinates("invalid", null), "Location unavailable");
});
