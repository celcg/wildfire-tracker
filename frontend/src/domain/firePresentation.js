import { INTENSITY_LEVELS } from "../config/fireConfig.js";

const CONFIDENCE_LABELS = {
  l: "Low",
  low: "Low",
  n: "Nominal",
  nominal: "Nominal",
  h: "High",
  high: "High",
  unknown: "Unknown confidence",
};

/**
 * Maps satellite radiative power to the shared visual scale.
 *
 * Invalid FRP values intentionally fall back to the lowest level. This keeps a
 * usable detection visible while avoiding an unsupported high-severity claim.
 */
export function getIntensity(frp) {
  const power = Number(frp);

  if (!Number.isFinite(power)) {
    return INTENSITY_LEVELS[0];
  }

  return (
    INTENSITY_LEVELS.find((level) => power < level.max) ??
    INTENSITY_LEVELS[INTENSITY_LEVELS.length - 1]
  );
}

/** Whole phrases let each language order the noun and adjective correctly. */
export function getIntensityTitle(frp) {
  return `${getIntensity(frp).name} thermal intensity`;
}

/**
 * NASA encodes acquisition time as HHMM and may omit leading zeroes in JSON.
 * UTC is explicit because showing a local-looking time would be ambiguous.
 */
function acquisitionClock(value) {
  if (value === null || value === undefined || value === "") return null;
  const digits = String(value).padStart(4, "0");
  if (!/^([01]\d|2[0-3])[0-5]\d$/.test(digits)) return null;
  return digits.slice(0, 2) + ":" + digits.slice(2);
}

export function formatConfidence(value) {
  const normalized = String(value ?? "Unknown").toLowerCase();
  return CONFIDENCE_LABELS[normalized] ?? String(value ?? "Unknown");
}

/** Swapping the separator avoids relying on Galician data in each browser. */
export function formatDecimal(number, digits, locale = "en-GB") {
  const text = number.toFixed(digits);
  return locale.startsWith("en") ? text : text.replace(".", ",");
}

export function formatFrp(value, locale) {
  if (value === null || value === undefined || value === "") {
    return "Not available";
  }
  const power = Number(value);
  return Number.isFinite(power) ? formatDecimal(power, 2, locale) + " MW" : "Not available";
}

export function formatCoordinates(latitude, longitude) {
  if (
    latitude === null ||
    latitude === undefined ||
    latitude === "" ||
    longitude === null ||
    longitude === undefined ||
    longitude === ""
  ) {
    return "Location unavailable";
  }
  const parsedLatitude = Number(latitude);
  const parsedLongitude = Number(longitude);
  if (
    !Number.isFinite(parsedLatitude) ||
    !Number.isFinite(parsedLongitude) ||
    parsedLatitude < -90 ||
    parsedLatitude > 90 ||
    parsedLongitude < -180 ||
    parsedLongitude > 180
  ) {
    return "Location unavailable";
  }
  return `${parsedLatitude.toFixed(4)}, ${parsedLongitude.toFixed(4)}`;
}

/** The UTC day in long form. Some browsers fall back to Spanish for Galician. */
export function formatLongDate(date, locale) {
  if (locale === "gl-ES") {
    const months = [
      "xaneiro", "febreiro", "marzo", "abril", "maio", "xuño",
      "xullo", "agosto", "setembro", "outubro", "novembro", "decembro",
    ];
    return `${date.getUTCDate()} de ${months[date.getUTCMonth()]} de ${date.getUTCFullYear()}`;
  }
  return new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).format(date);
}

function formatUtc(value, locale = "en-GB", showTime = true) {
  if (!value) return "Unknown";
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "Unknown";
  if (!showTime) return formatLongDate(date, locale);
  if (locale === "gl-ES") {
    return `${formatLongDate(date, locale)}, ${date.toISOString().slice(11, 16)} UTC`;
  }
  return new Intl.DateTimeFormat(locale, {
    dateStyle: "long",
    timeStyle: "short",
    timeZone: "UTC",
  }).format(date) + " UTC";
}

export function formatObservedAt(value, locale) {
  return formatUtc(value, locale);
}

/** Keeps the acquisition date when NASA's time is missing or malformed. */
export function formatDetectionObservedAt(fire, locale) {
  const clock = acquisitionClock(fire.acq_time);
  return formatUtc(
    fire.acq_date && `${fire.acq_date}T${clock ?? "00:00"}:00Z`,
    locale,
    Boolean(clock),
  );
}

export function formatSyncTime(timestamp, locale) {
  if (!timestamp) {
    return "Awaiting sync";
  }

  return new Date(timestamp).toLocaleTimeString(locale, {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function getIntensityRange(levelIndex) {
  const level = INTENSITY_LEVELS[levelIndex];
  const lowerBound = levelIndex === 0 ? 0 : INTENSITY_LEVELS[levelIndex - 1].max;

  return Number.isFinite(level.max)
    ? lowerBound + "–" + level.max + " MW"
    : lowerBound + "+ MW";
}

/**
 * A composite key is preferable to the array index alone because the same
 * detection keeps its Leaflet layer when API results arrive in a new order.
 */
export function getFireKey(fire) {
  return [
    fire.latitude,
    fire.longitude,
    fire.acq_date,
    fire.acq_time,
    fire.satellite,
  ].join("-");
}
