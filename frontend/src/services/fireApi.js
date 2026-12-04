import { API_URL, MAP_LAYERS, OBSERVATION_WINDOWS } from "../config/fireConfig.js";
import { isIncidentCollection } from "./incidentCache.js";
import { buildRequestSecurityHeaders } from "./requestSecurity.js";

const REQUEST_ID_HEADER = "X-Request-ID";
const REQUEST_ID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export class FireApiError extends Error {
  constructor(kind, options = {}) {
    super(kind);
    this.name = "FireApiError";
    this.kind = kind;
    this.requestId = sanitizeRequestId(options.requestId);
    this.retryAfterSeconds = options.retryAfterSeconds ?? null;
    this.status = options.status ?? null;
  }
}

export function sanitizeRequestId(requestId) {
  return typeof requestId === "string" && REQUEST_ID_PATTERN.test(requestId)
    ? requestId
    : null;
}

export function parseRetryAfter(value, now = Date.now()) {
  if (typeof value !== "string" || value.trim() === "") {
    return null;
  }

  const seconds = Number(value);
  if (Number.isFinite(seconds) && seconds >= 0) {
    return Math.ceil(seconds);
  }

  const retryAt = Date.parse(value);
  return Number.isFinite(retryAt)
    ? Math.max(0, Math.ceil((retryAt - now) / 1000))
    : null;
}

export function classifyNetworkError(online = globalThis.navigator?.onLine) {
  return online === false ? "offline" : "service";
}

function readFreshness(response) {
  const isStale = response.headers.get("X-Data-Stale") === "true";
  const publishedAge = response.headers.get("X-Data-Age-Seconds");
  const parsedAge = Number(publishedAge);
  const ageSeconds = Number.isFinite(parsedAge) ? Math.max(0, parsedAge) : 0;

  return {
    isStale,
    sourceUpdatedAt: isStale || (publishedAge !== null && response.headers.has("X-Publication-Id"))
      ? Date.now() - ageSeconds * 1000
      : null,
  };
}

function clockNow() {
  return globalThis.performance?.now?.() ?? Date.now();
}

function elapsedSince(startedAt) {
  return Math.round((clockNow() - startedAt) * 100) / 100;
}

async function requestJson({ path, signal, method = "GET", body }) {
  // A per-request identifier lets Cloud Logging connect a UI failure with the
  // exact API and NASA/cache events that produced it.
  const clientRequestId = globalThis.crypto.randomUUID();
  const requestStartedAt = clockNow();
  let response;
  let securityMs;
  let networkMs;

  try {
    const securityStartedAt = clockNow();
    const securityHeaders = await buildRequestSecurityHeaders();
    securityMs = elapsedSince(securityStartedAt);
    const networkStartedAt = clockNow();
    const headers = {
        Accept: "application/json",
        [REQUEST_ID_HEADER]: clientRequestId,
        ...securityHeaders,
    };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    response = await fetch(API_URL + path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
    networkMs = elapsedSince(networkStartedAt);
  } catch (error) {
    if (error?.name === "AbortError") {
      throw error;
    }
    throw new FireApiError(classifyNetworkError(), {
      requestId: clientRequestId,
    });
  }

  const requestId = response.headers.get(REQUEST_ID_HEADER) ?? clientRequestId;
  if (!response.ok) {
    throw new FireApiError(response.status === 429 ? "rate-limit" : "service", {
      requestId,
      retryAfterSeconds: parseRetryAfter(response.headers.get("Retry-After")),
      status: response.status,
    });
  }

  try {
    const parsingStartedAt = clockNow();
    const data = await response.json();
    return {
      data,
      freshness: readFreshness(response),
      publicationId: response.headers.get("X-Publication-Id"),
      requestId,
      // Kept in memory for profiling and tests; timings are not logged and do
      // not contain client IDs, questions, coordinates, or response payloads.
      timings: {
        securityMs,
        networkMs,
        // response.json() includes downloading the body and parsing it; keeping
        // one honest metric avoids duplicating the payload just to split both.
        bodyMs: elapsedSince(parsingStartedAt),
        totalMs: elapsedSince(requestStartedAt),
        serverTiming: response.headers.get("Server-Timing"),
      },
    };
  } catch {
    throw new FireApiError("malformed", { requestId });
  }
}

/**
 * Owns the HTTP contract so UI code does not know URL construction or response
 * validation details.
 */
export async function fetchFires({ days, forceRefresh, signal }) {
  const searchParams = new URLSearchParams({ days });

  if (forceRefresh) {
    searchParams.set("refresh", "true");
  }

  const result = await requestJson({
    path: "/fires?" + searchParams.toString(),
    signal,
  });

  // Fail at the service boundary rather than letting invalid data break Leaflet.
  if (!Array.isArray(result.data)) {
    throw new FireApiError("malformed", { requestId: result.requestId });
  }

  return result;
}

export async function fetchIncidents({ days, forceRefresh, signal }) {
  const searchParams = new URLSearchParams({ days });

  if (forceRefresh) {
    searchParams.set("refresh", "true");
  }

  const result = await requestJson({
    path: "/incidents?" + searchParams.toString(),
    signal,
  });
  if (!isIncidentCollection(result.data)) {
    throw new FireApiError("malformed", { requestId: result.requestId });
  }

  return result;
}

export async function fetchMapPreload({ version, layer, days, signal, paired = false }) {
  const query = new URLSearchParams({ version, layer, days });
  if (paired) query.set("paired", "true");
  const result = await requestJson({ path: "/map-preload?" + query, signal });
  const expected = new Set(
    MAP_LAYERS.flatMap(({ id }) =>
      OBSERVATION_WINDOWS.map((window) => id + ":" + window.days),
    ),
  );
  const { version: responseVersion, views } = result.data ?? {};
  expected.delete(layer + ":" + days);
  // An older reader may still return the opposite layer for this window.
  if (paired && views?.length === expected.size - 1) {
    for (const { id } of MAP_LAYERS) expected.delete(id + ":" + days);
  }
  if (
    responseVersion !== version ||
    result.publicationId !== version ||
    !Array.isArray(views) ||
    views.length !== expected.size ||
    !views.every((view) =>
      Number.isInteger(view?.days) &&
      expected.delete(view.layer + ":" + view.days) &&
      (view.layer === "detections"
        ? Array.isArray(view.data)
        : isIncidentCollection(view.data)),
    )
  ) {
    throw new FireApiError("malformed", { requestId: result.requestId });
  }
  return {
    views: paired ? views.filter((view) => String(view.days) !== String(days)) : views,
    freshness: result.freshness,
    publicationId: version,
  };
}
