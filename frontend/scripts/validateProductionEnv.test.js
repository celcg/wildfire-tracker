import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import test from "node:test";

const script = fileURLToPath(new URL("./validateProductionEnv.js", import.meta.url));
const directory = fileURLToPath(new URL("..", import.meta.url));

function validate(apiUrl) {
  return spawnSync(process.execPath, [script], {
    cwd: directory,
    encoding: "utf8",
    env: {
      ...process.env,
      VITE_API_URL: apiUrl,
      VITE_FIREBASE_API_KEY: "test-key",
      VITE_FIREBASE_APP_ID: "test-app-id",
      VITE_FIREBASE_PROJECT_ID: "test-project",
      VITE_RECAPTCHA_ENTERPRISE_SITE_KEY: "test-site-key",
    },
  });
}

test("production validator accepts only the approved EU and US origins", () => {
  for (const apiUrl of [
    "https://wildfire-api-440479996053.europe-west1.run.app",
    "https://wildfire-map-api-440479996053.us-east1.run.app",
  ]) {
    assert.equal(validate(apiUrl).status, 0, `${apiUrl} should be accepted`);
  }

  for (const apiUrl of [
    "https://api.example.com",
    "https://wildfire-map-api-preview-440479996053.us-east1.run.app",
    "https://wildfire-map-api-440479996053.us-east1.run.app/preview",
  ]) {
    assert.notEqual(validate(apiUrl).status, 0, `${apiUrl} should be rejected`);
  }
});
