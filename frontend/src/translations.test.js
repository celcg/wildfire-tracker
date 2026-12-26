import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";
import {
  INCIDENT_SEVERITY_LEVELS,
  INTENSITY_LEVELS,
  MAP_CONFIG,
  MAP_LAYERS,
  OBSERVATION_WINDOWS,
} from "./config/fireConfig.js";
import { formatDataAge } from "./domain/dataStatePresentation.js";
import {
  formatConfidence,
  formatCoordinates,
  formatFrp,
  formatObservedAt,
  formatSyncTime,
  getIntensityTitle,
} from "./domain/firePresentation.js";
import {
  formatDuration,
  formatTrend,
  getIncidentTitle,
} from "./domain/incidentPresentation.js";

const sourceUrl = new URL("./", import.meta.url);
const translations = JSON.parse(
  readFileSync(new URL("translations.json", sourceUrl), "utf8"),
);

function assertTranslated(key, source) {
  for (const language of ["es", "gl", "en"]) {
    assert.ok(
      translations[key]?.[language]?.trim(),
      `${source}: missing ${language} for "${key}"`,
    );
  }
}

test("every literal t() key has Spanish, Galician and English text", () => {
  const files = readdirSync(sourceUrl, { recursive: true })
    .map((file) => file.replaceAll("\\", "/"))
    .filter((file) => /\.jsx?$/.test(file) && !file.includes(".test."));
  let count = 0;
  for (const file of files) {
    const source = readFileSync(new URL(file, sourceUrl), "utf8");
    for (const [, , key] of source.matchAll(/\bt\(\s*(["'`])((?:(?!\1).)*)\1\s*,?\s*\)/g)) {
      assertTranslated(key, file);
      count += 1;
    }
  }
  assert.ok(count > 100, `expected to find the translated keys, found ${count}`);
});

test("text produced by configuration and domain functions is translated", () => {
  const keys = [
    MAP_CONFIG.attribution,
    ...[...MAP_LAYERS, ...OBSERVATION_WINDOWS].map(({ label }) => label),
    ...INTENSITY_LEVELS.flatMap(({ name, max }) => [name, getIntensityTitle(max - 1)]),
    ...INCIDENT_SEVERITY_LEVELS.flatMap(({ name, max }) => [name, getIncidentTitle(max - 1)]),
    ...["low", "nominal", "high", "unknown", null].map(formatConfidence),
    ...["increasing", "stable", "decreasing", null].map(formatTrend),
    formatDuration(0),
    formatFrp(null),
    formatCoordinates(null, null),
    formatObservedAt(null),
    formatSyncTime(null),
  ];
  for (const key of keys) assertTranslated(key, "domain");
});

test("data age uses singular and plural forms in each language", (context) => {
  context.mock.method(Date, "now", () => 7_200_000);
  const ages = (language) =>
    [7_140_000, 6_900_000, 3_600_000, 0, null].map((updatedAt) =>
      formatDataAge(updatedAt, (key) => translations[key][language]),
    );
  assert.deepEqual(ages("es"), [
    "hace 1 minuto", "hace 5 minutos", "hace 1 hora", "hace 2 horas", "actualización anterior",
  ]);
  assert.deepEqual(ages("gl"), [
    "hai 1 minuto", "hai 5 minutos", "hai 1 hora", "hai 2 horas", "actualización anterior",
  ]);
  assert.deepEqual(ages("en"), [
    "1 minute ago", "5 minutes ago", "1 hour ago", "2 hours ago", "an earlier update",
  ]);
});
