const ERROR_MESSAGES = {
  offline: "You appear to be offline. Check your connection and try again.",
  "rate-limit": "The request limit has been reached.",
  service: "The satellite data service is temporarily unavailable.",
  malformed: "The service returned data that could not be safely displayed.",
};

export function getErrorMessage(kind) {
  return ERROR_MESSAGES[kind] ?? ERROR_MESSAGES.service;
}

export function getMapStatusText({ layer, loading, observationWindow }) {
  const showClusters = layer === "clusters";
  if (loading) {
    return `Updating ${showClusters ? "possible clusters" : "detections"}…`;
  }
  return showClusters
    ? `No possible fire clusters were derived for ${observationWindow.toLowerCase()}.`
    : `No satellite detections were returned for ${observationWindow.toLowerCase()}.`;
}

/** The translator is a parameter so plural forms stay whole and testable. */
export function formatDataAge(sourceUpdatedAt, t = (text) => text) {
  if (!Number.isFinite(sourceUpdatedAt)) {
    return t("an earlier update");
  }

  const elapsedMinutes = Math.max(
    1,
    Math.round((Date.now() - sourceUpdatedAt) / 60_000),
  );
  if (elapsedMinutes < 60) {
    return elapsedMinutes === 1
      ? t("1 minute ago")
      : t("{count} minutes ago").replace("{count}", elapsedMinutes);
  }

  const elapsedHours = Math.round(elapsedMinutes / 60);
  return elapsedHours === 1
    ? t("1 hour ago")
    : t("{count} hours ago").replace("{count}", elapsedHours);
}
