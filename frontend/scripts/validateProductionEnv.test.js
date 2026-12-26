import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test, { after, before } from "node:test";
import { fileURLToPath } from "node:url";
import { readGaliciaActivity } from "./galiciaActivity.js";

// Same shape as the file written by ml/src/wildfire_risk/galicia_activity.py.
const DAY = {
  start: "2024-07-11", end: "2024-07-11", detections: 0, clusters: 0,
  detections_per_day: 0, mean_span_hours: null, clusters_with_span: 0,
  provinces: [{ name: "Lugo", detections: 0 }, { name: "Sin asignar", detections: 0 }],
};
const PERIOD = {
  ...DAY, id: "all", end: "2024-07-12", detections: 3, clusters: 1,
  detections_per_day: 1.5, mean_span_hours: 8.92, clusters_with_span: 1,
  daily: [{ date: "2024-07-11", detections: 0 }, { date: "2024-07-12", detections: 3 }],
  provinces: [{ name: "Lugo", detections: 3 }, { name: "Sin asignar", detections: 0 }],
};
const DAYS = { "2024-07-11": DAY };
const ACTIVITY = JSON.stringify({ periods: [PERIOD], days: DAYS }) + "\n";
let directory;
let activityFile;

before(() => {
  directory = mkdtempSync(join(tmpdir(), "wildfire-production-env-"));
  activityFile = writeActivity("activity.json", ACTIVITY);
});

after(() => rmSync(directory, { recursive: true, force: true }));

function writeActivity(name, content) {
  const path = join(directory, name);
  writeFileSync(path, content);
  return path;
}

// The temporary working directory and explicit environment keep out both the
// developer's .env files and the variables of their shell.
function run(script, overrides = {}) {
  const path = fileURLToPath(new URL(script, import.meta.url));
  const options = {
    cwd: directory,
    env: {
      SystemRoot: process.env.SystemRoot,
      VITE_API_URL: "https://wildfire-api-440479996053.europe-west1.run.app",
      VITE_FIREBASE_API_KEY: "test-key",
      VITE_FIREBASE_APP_ID: "test-app",
      VITE_FIREBASE_PROJECT_ID: "test-project",
      VITE_RECAPTCHA_ENTERPRISE_SITE_KEY: "test-site-key",
      VITE_GALICIA_WEATHER_PREVIEW: "true",
      GALICIA_ACTIVITY_FILE: activityFile,
      ...overrides,
    },
  };
  return new Promise((resolve) => {
    execFile(process.execPath, [path], options, (error, stdout, stderr) =>
      resolve({ status: error ? error.code : 0, stderr }));
  });
}

const validate = (overrides) => run("./validateProductionEnv.js", overrides);

async function assertRejected(overrides, message) {
  const result = await validate(overrides);
  assert.equal(result.status, 1);
  assert.match(result.stderr, message);
}

test("a complete production environment is accepted", async () => {
  assert.deepEqual(await validate(), { status: 0, stderr: "" });
});

test("the existing API and Firebase checks still apply", () => Promise.all([
  assertRejected({ VITE_FIREBASE_APP_ID: undefined }, /VITE_FIREBASE_APP_ID/),
  assertRejected({ VITE_API_URL: "https://api.example.com" }, /approved production API origin/),
]));

test("the Galicia flag must be exactly true", () => Promise.all(
  [undefined, "", "TRUE", " true"].map((value) =>
    assertRejected({ VITE_GALICIA_WEATHER_PREVIEW: value }, /VITE_GALICIA_WEATHER_PREVIEW/)),
));

test("validation fails without a usable activity file", () => Promise.all([
  assertRejected({ GALICIA_ACTIVITY_FILE: undefined }, /GALICIA_ACTIVITY_FILE must be/),
  assertRejected({ GALICIA_ACTIVITY_FILE: join(directory, "missing.json") }, /not an existing file/),
  assertRejected({
    GALICIA_ACTIVITY_FILE: writeActivity("malformed.json", '{"periods":[1],"days":[1]}'),
  }, /malformed/),
]));

test("the activity file must match the page contract", () => {
  const read = (path) => readGaliciaActivity({ GALICIA_ACTIVITY_FILE: path });
  assert.throws(() => read(directory), /not an existing file/);
  for (const [content, message] of [
    ["{", /not valid JSON/],
    ["null", /"periods" must be/],
    [ACTIVITY.padEnd(2_000_001), /exceeds 2000000 bytes/],
  ]) {
    assert.throws(() => read(writeActivity("invalid.json", content)), message);
  }
  const malformed = (periods, days, message) => assert.throws(
    () => read(writeActivity("invalid.json", JSON.stringify({ periods, days }))), message);
  malformed([1], [1], /"periods" must be/);
  malformed({ a: 1 }, { a: 1 }, /"periods" must be/);
  malformed([], DAYS, /"periods" must be/);
  for (const change of [
    { start: "2024-02-30" }, { end: "12/07/2024" }, { end: "2024-07-10" },
    { detections: "3" }, { clusters: null }, { detections_per_day: undefined },
    { clusters_with_span: -1 }, { mean_span_hours: "8" },
    { provinces: undefined }, { provinces: [] }, { provinces: [null] }, { provinces: [{ name: "Lugo" }] },
  ]) {
    malformed([{ ...PERIOD, ...change }], DAYS, /"periods" must be/);
  }
  malformed([PERIOD], [DAY], /"days" must be/);
  malformed([PERIOD], {}, /"days" is empty/);
  malformed([PERIOD], { a: DAY }, /invalid entry: a/);
  malformed([PERIOD], { ...DAYS, "2024-07-12": 1 }, /invalid entry: 2024-07-12/);
  assert.equal(read(writeActivity("limit.json", ACTIVITY.padEnd(2_000_000))).length, 2_000_000);
});

test("the activity file is copied to the configured output directory", async () => {
  const copy = (overrides) => run("./copyGaliciaActivity.js", overrides);
  const [byDefault, custom, missing] = await Promise.all([
    copy(),
    copy({ VITE_OUT_DIR: join(directory, "custom") }),
    copy({ GALICIA_ACTIVITY_FILE: undefined }),
  ]);
  assert.deepEqual([byDefault.status, custom.status, missing.status], [0, 0, 1]);
  for (const output of ["dist", "custom"]) {
    assert.equal(
      readFileSync(join(directory, output, "galicia-data", "activity.json"), "utf8"),
      ACTIVITY,
    );
  }
});
