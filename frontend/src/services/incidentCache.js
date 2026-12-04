import {
  BROWSER_CACHE_TTL_MS,
  INCIDENT_CACHE_NAMESPACE,
} from "../config/fireConfig.js";
import { readCachedValue, writeCachedValue } from "./cacheStorage.js";

export function isIncidentCollection(data) {
  return Boolean(
    data &&
      Array.isArray(data.incidents) &&
      data.incidents.every(
        (incident) =>
          Array.isArray(incident?.boundary) &&
          incident.boundary.length >= 3 &&
          Array.isArray(incident.detections) &&
          incident.detections.length >= 1,
      ),
  );
}

export function readCachedIncidents(days, maxAgeMs = BROWSER_CACHE_TTL_MS) {
  return readCachedValue(
    INCIDENT_CACHE_NAMESPACE,
    days,
    isIncidentCollection,
    maxAgeMs,
  );
}

export function writeCachedIncidents(days, data, freshness, publicationId) {
  return writeCachedValue(INCIDENT_CACHE_NAMESPACE, days, data, { freshness, publicationId });
}
