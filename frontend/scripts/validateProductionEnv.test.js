import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test, { after, before } from "node:test";
import { fileURLToPath } from "node:url";
import { readGaliciaActivity } from "./galiciaActivity.js";

const ACTIVITY = '{"periods":[{"id":"all"}],"days":{"2024-07-11":{}}}\n';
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
]));

test("the activity file must match the page contract", () => {
  const read = (path) => readGaliciaActivity({ GALICIA_ACTIVITY_FILE: path });
  assert.throws(() => read(directory), /not an existing file/);
  for (const [content, message] of [
    ["{", /not valid JSON/],
    ["null", /non-empty/],
    ['{"periods":[],"days":{"2024-07-11":{}}}', /non-empty/],
    ['{"periods":[{"id":"all"}],"days":{}}', /non-empty/],
    [ACTIVITY.padEnd(2_000_001), /exceeds 2000000 bytes/],
  ]) {
    assert.throws(() => read(writeActivity("invalid.json", content)), message);
  }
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
