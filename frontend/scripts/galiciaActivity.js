import { readFileSync, statSync } from "node:fs";

const MAX_ACTIVITY_BYTES = 2_000_000;

const isIsoDate = (value) => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  // The round trip rejects days such as 30 February.
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(value);
};

const isCount = (value) => Number.isFinite(value) && value >= 0;

// The fields that src/components/GaliciaActivity.jsx reads.
const isSummary = (value) =>
  isIsoDate(value?.start) &&
  isIsoDate(value.end) &&
  value.start <= value.end &&
  ["detections", "clusters", "detections_per_day", "clusters_with_span"].every(
    (field) => isCount(value[field]),
  ) &&
  // Null means that no cluster was seen at more than one instant.
  (value.mean_span_hours == null || isCount(value.mean_span_hours)) &&
  Array.isArray(value.provinces) &&
  value.provinces.length > 0 &&
  value.provinces.every(
    (province) =>
      typeof province?.name === "string" && isCount(province.detections),
  );

function findProblem(document) {
  const { periods, days } = document ?? {};
  if (!Array.isArray(periods) || !isSummary(periods[0])) {
    return '"periods" must be an array that starts with a complete summary';
  }
  if (typeof days !== "object" || days === null || Array.isArray(days)) {
    return '"days" must be an object keyed by date';
  }
  const entries = Object.entries(days);
  if (entries.length === 0) return '"days" is empty';
  const invalid = entries.find(([day, summary]) => !isIsoDate(day) || !isSummary(summary));
  return invalid && `"days" has an invalid entry: ${invalid[0]}`;
}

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
  const problem = findProblem(document);
  if (problem) {
    throw new Error(`GALICIA_ACTIVITY_FILE is malformed, ${problem}: ${path}`);
  }
  return content;
}
