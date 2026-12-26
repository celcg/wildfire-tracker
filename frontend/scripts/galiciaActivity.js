import { readFileSync, statSync } from "node:fs";

// Keep in step with ops/Build-GaliciaPreview.ps1.
const MAX_ACTIVITY_BYTES = 2_000_000;

const isFilled = (value) =>
  typeof value === "object" && value !== null && Object.keys(value).length > 0;

export function readGaliciaActivity(environment) {
  const path = environment.GALICIA_ACTIVITY_FILE?.trim();
  if (!path) {
    throw new Error(
      "GALICIA_ACTIVITY_FILE must be the path of the Galicia activity.json; " +
        "without it the activity calendar would have no data.",
    );
  }

  const file = statSync(path, { throwIfNoEntry: false });
  if (!file?.isFile()) {
    throw new Error(`GALICIA_ACTIVITY_FILE is not an existing file: ${path}`);
  }
  if (file.size > MAX_ACTIVITY_BYTES) {
    throw new Error(
      `GALICIA_ACTIVITY_FILE exceeds ${MAX_ACTIVITY_BYTES} bytes: ${path}`,
    );
  }

  const content = readFileSync(path);
  let document;
  try {
    document = JSON.parse(content);
  } catch {
    throw new Error(`GALICIA_ACTIVITY_FILE is not valid JSON: ${path}`);
  }
  if (!isFilled(document?.periods) || !isFilled(document?.days)) {
    throw new Error(
      `GALICIA_ACTIVITY_FILE needs non-empty "periods" and "days": ${path}`,
    );
  }
  return content;
}
