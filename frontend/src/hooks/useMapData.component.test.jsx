import { act, renderHook, waitFor } from "@testing-library/react";
import { fetchFires, fetchIncidents, fetchMapPreload } from "../services/fireApi.js";
import { useMapData } from "./useMapData.js";

vi.mock("../services/fireApi.js", () => ({
  fetchFires: vi.fn(),
  fetchIncidents: vi.fn(),
  fetchMapPreload: vi.fn(),
}));

const detections = { layer: "detections", days: "1" };
const clusters = { layer: "clusters", days: "3" };
const fires = [{ latitude: 42, longitude: -8 }];
const olderClusters = { incident_count: 0, incidents: [] };
const latestClusters = { incident_count: 1, incidents: [{ id: "latest" }] };
const frames = new Map();
let nextFrame;

function response(data, publicationId = "a") {
  return {
    data,
    publicationId,
    freshness: { isStale: false, sourceUpdatedAt: Date.now() },
  };
}

function preload(data, version = "a") {
  return {
    ...response(null, version),
    views: [{ ...clusters, days: 3, data }],
  };
}

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((onResolve, onReject) => {
    resolve = onResolve;
    reject = onReject;
  });
  return { promise, resolve, reject };
}

async function paint() {
  await act(async () => {
    const callbacks = [...frames.values()];
    frames.clear();
    for (const callback of callbacks) callback();
  });
}

beforeEach(() => {
  vi.resetAllMocks();
  localStorage.clear();
  frames.clear();
  nextFrame = 0;
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback) => {
    frames.set(++nextFrame, callback);
    return nextFrame;
  });
  vi.spyOn(window, "cancelAnimationFrame").mockImplementation((id) => frames.delete(id));
});

afterEach(() => {
  vi.restoreAllMocks();
});

test("renders first detections before one preload and reuses it on switching", async () => {
  const batch = deferred();
  fetchFires.mockResolvedValue(response(fires));
  fetchMapPreload.mockReturnValue(batch.promise);
  const { result } = renderHook(useMapData);

  await waitFor(() => expect(result.current.data).toEqual(fires));
  expect(fetchFires).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({ days: "1", forceRefresh: false }),
  );
  expect(fetchMapPreload).not.toHaveBeenCalled();
  await paint();
  expect(fetchMapPreload).not.toHaveBeenCalled();
  await paint();
  expect(fetchMapPreload).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({ version: "a", ...detections }),
  );

  act(() => { void result.current.loadView(clusters); });
  expect(result.current.loading).toBe(true);
  expect(fetchIncidents).not.toHaveBeenCalled();
  await act(async () => batch.resolve(preload(latestClusters)));
  expect(result.current.data).toEqual(latestClusters);

  await act(() => result.current.loadView(detections));
  await act(() => result.current.loadView(clusters));
  expect(fetchFires).toHaveBeenCalledTimes(1);
  expect(fetchIncidents).not.toHaveBeenCalled();
  expect(fetchMapPreload).toHaveBeenCalledTimes(1);
});

test("refresh retains the visible map and ignores a late older publication", async () => {
  const oldBatch = deferred();
  const refresh = deferred();
  const otherLayer = deferred();
  const newFires = [{ latitude: 43, longitude: -8 }];
  fetchFires.mockResolvedValueOnce(response(fires)).mockReturnValueOnce(refresh.promise);
  fetchIncidents.mockReturnValueOnce(otherLayer.promise);
  fetchMapPreload
    .mockReturnValueOnce(oldBatch.promise)
    .mockResolvedValueOnce(preload(latestClusters, "b"));
  const { result } = renderHook(useMapData);
  await waitFor(() => expect(result.current.data).toEqual(fires));
  await paint();
  await paint();

  act(() => { void result.current.loadView(detections, true); });
  expect(result.current.data).toEqual(fires);
  expect(result.current.loading).toBe(true);
  expect(fetchMapPreload.mock.calls[0][0].signal.aborted).toBe(true);
  expect(fetchMapPreload).toHaveBeenCalledTimes(1);
  expect(fetchIncidents).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({ days: "1", forceRefresh: true }),
  );
  expect(fetchFires.mock.calls.at(-1)[0].signal).toBe(fetchIncidents.mock.calls[0][0].signal);
  await act(async () => refresh.resolve(response(newFires, "b")));
  expect(result.current.data).toEqual(newFires);
  await act(async () => otherLayer.resolve(response(olderClusters, "b")));
  expect(result.current.data).toEqual(newFires);
  await paint();
  await paint();
  expect(fetchMapPreload).toHaveBeenLastCalledWith(
    expect.objectContaining({ version: "b", paired: true, ...detections }),
  );

  await act(async () => oldBatch.resolve(preload(olderClusters)));
  await act(() => result.current.loadView(clusters));
  expect(result.current.data).toEqual(latestClusters);
  expect(fetchIncidents).toHaveBeenCalledTimes(1);
});

test("refresh uses the pinned layer when publication changes between both requests", async () => {
  const crossover = deferred();
  const sameDayClusters = { layer: "clusters", days: "1" };
  fetchFires.mockResolvedValueOnce(response(fires)).mockResolvedValueOnce(response([], "b"));
  fetchIncidents.mockResolvedValueOnce(response(olderClusters, "c"));
  fetchMapPreload.mockReturnValueOnce(crossover.promise);
  const { result } = renderHook(useMapData);
  await waitFor(() => expect(result.current.data).toEqual(fires));
  act(() => { void result.current.loadView(detections, true); });
  await waitFor(() => expect(fetchMapPreload).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({ version: "b", ...detections }),
  ));
  expect(result.current.data).toEqual([]);
  await act(async () => crossover.resolve({
    ...response(null, "b"),
    views: [{ ...sameDayClusters, days: 1, data: latestClusters }],
  }));
  expect(result.current.data).toEqual([]);
  await act(() => result.current.loadView(sameDayClusters));
  expect(result.current.data).toEqual(latestClusters);
  expect(fetchIncidents).toHaveBeenCalledTimes(1);
});

test("after a preload fails only the selected combination is fetched", async () => {
  const batch = deferred();
  fetchFires.mockResolvedValue(response(fires));
  fetchMapPreload.mockReturnValue(batch.promise);
  fetchIncidents.mockResolvedValue(response(latestClusters));
  const { result } = renderHook(useMapData);
  await waitFor(() => expect(result.current.data).toEqual(fires));

  act(() => { void result.current.loadView(clusters); });
  expect(fetchMapPreload).toHaveBeenCalledTimes(1);
  expect(fetchIncidents).not.toHaveBeenCalled();
  await act(async () => batch.reject(new Error("unavailable")));
  expect(fetchIncidents).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({ days: "3", forceRefresh: false }),
  );
  expect(result.current.data).toEqual(latestClusters);
  expect(fetchFires).toHaveBeenCalledTimes(1);
});

test("a complete persisted publication renders without any API request", async () => {
  fetchFires.mockResolvedValue(response(fires));
  fetchMapPreload.mockResolvedValue({
    ...response(null),
    views: [
      { layer: "detections", days: 3, data: fires },
      { layer: "detections", days: 5, data: fires },
      { layer: "clusters", days: 1, data: olderClusters },
      { ...clusters, days: 3, data: olderClusters },
      { layer: "clusters", days: 5, data: olderClusters },
    ],
  });
  const first = renderHook(useMapData);
  await waitFor(() => expect(first.result.current.data).toEqual(fires));
  await paint();
  await paint();
  first.unmount();
  vi.clearAllMocks();

  const after119Minutes = Date.now() + 119 * 60 * 1000;
  vi.spyOn(Date, "now").mockReturnValue(after119Minutes);
  const second = renderHook(useMapData);
  expect(second.result.current.data).toEqual(fires);
  await paint();
  await paint();
  await act(() => second.result.current.loadView(clusters));
  expect(second.result.current.data).toEqual(olderClusters);
  expect(fetchFires).not.toHaveBeenCalled();
  expect(fetchIncidents).not.toHaveBeenCalled();
  expect(fetchMapPreload).not.toHaveBeenCalled();
});

test.each([[149, false], [150, true]])("source age of %i minutes has stale state %s", async (minutes, isStale) => {
  fetchFires.mockResolvedValue({
    ...response(fires),
    freshness: { isStale: false, sourceUpdatedAt: Date.now() - minutes * 60 * 1000 },
  });
  const { result } = renderHook(useMapData);
  await waitFor(() => expect(result.current.data).toEqual(fires));
  expect(result.current.freshness.isStale).toBe(isStale);
});
