import assert from "node:assert/strict";
import test from "node:test";
import {
  classifyNetworkError,
  fetchFires,
  fetchMapPreload,
  parseRetryAfter,
  sanitizeRequestId,
} from "./fireApi.js";

const originalDateNow = Date.now;
const originalFetch = globalThis.fetch;

test.afterEach(() => {
  Date.now = originalDateNow;
  globalThis.fetch = originalFetch;
});

test("returns stale-data metadata exposed by the API", async () => {
  Date.now = () => 20_000;
  globalThis.fetch = async () =>
    new Response(JSON.stringify([{ latitude: 42, longitude: -8 }]), {
      headers: {
        "Content-Type": "application/json",
        "X-Data-Stale": "true",
        "X-Data-Age-Seconds": "7200",
      },
    });

  const result = await fetchFires({ days: "1", forceRefresh: true });

  assert.equal(result.freshness.isStale, true);
  assert.equal(result.freshness.sourceUpdatedAt, 20_000 - 7_200_000);
  assert.equal(result.data.length, 1);
});

test("returns privacy-safe request stage timings", async () => {
  globalThis.fetch = async () =>
    new Response(JSON.stringify([]), {
      headers: { "Server-Timing": "data;dur=1.2, total;dur=2.4" },
    });

  const result = await fetchFires({ days: "1", forceRefresh: false });

  assert.equal(result.timings.serverTiming, "data;dur=1.2, total;dur=2.4");
  assert.equal(typeof result.timings.securityMs, "number");
  assert.equal(typeof result.timings.networkMs, "number");
  assert.equal(typeof result.timings.bodyMs, "number");
  assert.equal(typeof result.timings.totalMs, "number");
});

test("sends a unique request ID and keeps the ID returned by the API", async () => {
  const receivedIds = [];
  const receivedClientIds = [];
  globalThis.fetch = async (_url, options) => {
    receivedIds.push(options.headers["X-Request-ID"]);
    receivedClientIds.push(options.headers["X-Client-ID"]);
    return new Response(JSON.stringify([]), {
      headers: { "X-Request-ID": "419a80bf-3498-4e90-8b47-cf929c637caa" },
    });
  };

  const first = await fetchFires({ days: "1", forceRefresh: false });
  await fetchFires({ days: "3", forceRefresh: false });

  assert.match(receivedIds[0], /^[0-9a-f-]{36}$/);
  assert.notEqual(receivedIds[0], receivedIds[1]);
  assert.match(receivedClientIds[0], /^[0-9a-f-]{36}$/);
  assert.equal(receivedClientIds[0], receivedClientIds[1]);
  assert.equal(first.requestId, "419a80bf-3498-4e90-8b47-cf929c637caa");
});

test("attaches the correlated request ID to HTTP errors", async () => {
  globalThis.fetch = async () =>
    new Response(null, {
      status: 503,
      headers: { "X-Request-ID": "b856861c-c01c-40e7-8aca-3c4a6fe87e3f" },
    });

  await assert.rejects(
    fetchFires({ days: "1", forceRefresh: true }),
    (error) => {
      assert.equal(error.requestId, "b856861c-c01c-40e7-8aca-3c4a6fe87e3f");
      assert.equal(error.kind, "service");
      assert.equal(error.status, 503);
      return true;
    },
  );
});

test("sanitizes transport failures without exposing their details", async () => {
  globalThis.fetch = async () => {
    throw new TypeError("secret upstream URL");
  };

  await assert.rejects(
    fetchFires({ days: "1", forceRefresh: false }),
    (error) => {
      assert.equal(error.kind, "service");
      assert.doesNotMatch(error.message, /secret|URL/);
      assert.match(error.requestId, /^[0-9a-f-]{36}$/);
      return true;
    },
  );
});

test("uses browser connectivity to distinguish an offline failure", () => {
  assert.equal(classifyNetworkError(false), "offline");
  assert.equal(classifyNetworkError(true), "service");
});

test("classifies rate limits and parses Retry-After", async () => {
  globalThis.fetch = async () =>
    new Response(null, {
      status: 429,
      headers: {
        "Retry-After": "12",
        "X-Request-ID": "b856861c-c01c-40e7-8aca-3c4a6fe87e3f",
      },
    });

  await assert.rejects(
    fetchFires({ days: "1", forceRefresh: true }),
    (error) => {
      assert.equal(error.kind, "rate-limit");
      assert.equal(error.retryAfterSeconds, 12);
      return true;
    },
  );
});

test("classifies invalid JSON and invalid response shapes as malformed", async () => {
  globalThis.fetch = async () => new Response("not json");
  await assert.rejects(
    fetchFires({ days: "1", forceRefresh: false }),
    (error) => error.kind === "malformed",
  );

  globalThis.fetch = async () => new Response(JSON.stringify({ fires: [] }));
  await assert.rejects(
    fetchFires({ days: "1", forceRefresh: false }),
    (error) => error.kind === "malformed",
  );
});

test("parses HTTP-date retry values and rejects unsafe request IDs", () => {
  assert.equal(
    parseRetryAfter("Thu, 01 Jan 1970 00:00:20 GMT", 10_000),
    10,
  );
  assert.equal(sanitizeRequestId("upstream said: secret"), null);
});

test("validates a batch as all five other views of the requested publication", async () => {
  const collection = { incidents: [] };
  const views = [
    { layer: "detections", days: 3, data: [] },
    { layer: "detections", days: 5, data: [] },
    ...[1, 3, 5].map((days) => ({ layer: "clusters", days, data: collection })),
  ];
  let payload = { version: "sample", views };
  globalThis.fetch = async (url) => {
    assert.match(url, /map-preload[?]version=sample&layer=detections&days=1$/);
    return new Response(JSON.stringify(payload), {
      headers: { "X-Publication-Id": "sample" },
    });
  };
  const request = { version: "sample", layer: "detections", days: "1" };

  const result = await fetchMapPreload(request);
  assert.deepEqual(result.views, views);

  payload = { ...payload, views: [views[1], ...views.slice(1)] };
  await assert.rejects(fetchMapPreload(request), (error) => error.kind === "malformed");
});

test("paired preload reads the other windows and accepts the legacy five-view response", async () => {
  const view = (layer, days, data) => ({ layer, days, data });
  const expected = [view("detections", 3, []), view("detections", 5, []),
    view("clusters", 3, { incidents: [] }), view("clusters", 5, { incidents: [] })];
  const request = { version: "sample", layer: "detections", days: "1", paired: true };
  for (const views of [expected, [...expected, view("clusters", 1, { incidents: [] })]]) {
    globalThis.fetch = async (url) => {
      assert.match(url, /[&]paired=true$/);
      return new Response(JSON.stringify({ version: "sample", views }), {
        headers: { "X-Publication-Id": "sample" },
      });
    };
    assert.deepEqual((await fetchMapPreload(request)).views, expected);
  }
});
