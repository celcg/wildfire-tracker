import {
  BROWSER_CACHE_TTL_MS,
  FIRE_CACHE_NAMESPACE,
} from "../config/fireConfig.js";
import { readCachedValue, writeCachedValue } from "./cacheStorage.js";

export function readCachedFires(days, maxAgeMs = BROWSER_CACHE_TTL_MS) {
  return readCachedValue(
    FIRE_CACHE_NAMESPACE,
    days,
    Array.isArray,
    maxAgeMs,
  );
}

export function writeCachedFires(days, data, freshness, publicationId) {
  return writeCachedValue(FIRE_CACHE_NAMESPACE, days, data, { freshness, publicationId });
}
