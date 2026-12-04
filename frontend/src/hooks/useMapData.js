import { useCallback, useEffect, useRef, useState } from "react";
import {
  BROWSER_CACHE_TTL_MS,
  DEFAULT_OBSERVATION_DAYS,
  MAP_LAYERS,
  OBSERVATION_WINDOWS,
} from "../config/fireConfig.js";
import { fetchFires, fetchIncidents, fetchMapPreload } from "../services/fireApi.js";
import { readCachedFires, writeCachedFires } from "../services/fireCache.js";
import { readCachedIncidents, writeCachedIncidents } from "../services/incidentCache.js";
import { isCurrentRequest, supersedeRequest } from "../services/requestLifecycle.js";

const INITIAL_VIEW = { layer: "detections", days: DEFAULT_OBSERVATION_DAYS };
const VIEWS = MAP_LAYERS.flatMap(({ id: layer }) =>
  OBSERVATION_WINDOWS.map(({ days }) => ({ layer, days })),
);
const STALE_SOURCE_MS = 150 * 60 * 1000;
const USABLE_SOURCE_MS = 24 * 60 * 60 * 1000;
const EMPTY_FRESHNESS = { isStale: false, sourceUpdatedAt: null };

function viewKey({ layer, days }) {
  return layer + ":" + days;
}

function publicationId(entry) {
  return entry?.metadata?.publicationId ?? null;
}

function readEntry(entries, { layer, days }) {
  const key = viewKey({ layer, days });
  const persisted = layer === "clusters" ? readCachedIncidents : readCachedFires;
  const entry = entries?.get(key) ?? persisted(days, USABLE_SOURCE_MS);
  const cacheAge = Date.now() - entry?.cachedAt;
  const sourceAge = Date.now() - (entry?.metadata?.freshness?.sourceUpdatedAt ?? entry?.cachedAt);
  if (!entry || cacheAge < 0) return null;
  const usable = publicationId(entry)
    ? cacheAge < USABLE_SOURCE_MS && sourceAge < USABLE_SOURCE_MS
    : cacheAge < BROWSER_CACHE_TTL_MS;
  return usable ? entry : null;
}

function isFreshCache(entry) {
  return entry !== null && Date.now() - entry.cachedAt < BROWSER_CACHE_TTL_MS;
}

function saveEntry(entries, selection, data, result) {
  const write = selection.layer === "clusters" ? writeCachedIncidents : writeCachedFires;
  const { freshness, publicationId } = result;
  const cachedAt = write(selection.days, data, freshness, publicationId);
  const entry = { data, cachedAt, metadata: { freshness, publicationId } };
  entries.set(viewKey(selection), entry);
  return entry;
}

function openPublication(id, anchor) {
  return id ? { id, anchor, paired: false, controller: null, pending: null } : null;
}

function reportedFreshness(view, currentPublicationId) {
  const freshness = view.entry?.metadata?.freshness ?? EMPTY_FRESHNESS;
  const id = publicationId(view.entry);
  if (!id) return freshness;
  const sourceUpdatedAt = freshness.sourceUpdatedAt ?? view.entry.cachedAt;
  const isFallback = currentPublicationId && currentPublicationId !== id;
  return {
    sourceUpdatedAt,
    isStale: Boolean(
      freshness.isStale || isFallback || Date.now() - sourceUpdatedAt >= STALE_SOURCE_MS,
    ),
  };
}

export function useMapData() {
  const entries = useRef(new Map());
  const [initial] = useState(() => {
    const entry = readEntry(null, INITIAL_VIEW);
    return { entry, load: !isFreshCache(entry) };
  });
  const [view, setView] = useState({
    ...INITIAL_VIEW,
    entry: initial.entry,
    currentPublicationId: publicationId(initial.entry),
    loading: initial.load,
    error: null,
  });
  const publication = useRef(
    openPublication(publicationId(initial.entry), INITIAL_VIEW),
  );
  const activeRequest = useRef(null);
  const hasLoadedView = useRef(false);

  const commitView = useCallback((nextView) => {
    setView({ ...nextView, currentPublicationId: publication.current?.id });
  }, []);

  const startPreload = useCallback((current) => {
    if (!current || publication.current !== current) return null;
    if (current.pending) return current.pending;
    if (VIEWS.every((selection) => {
      const entry = readEntry(entries.current, selection);
      return publicationId(entry) === current.id && isFreshCache(entry);
    })) {
      return null;
    }

    const controller = new AbortController();
    current.controller = controller;
    current.pending = fetchMapPreload({
      version: current.id,
      ...current.anchor,
      paired: current.paired,
      signal: controller.signal,
    }).then((result) => {
      if (publication.current !== current || controller.signal.aborted) return;
      for (const { layer, days, data } of result.views) {
        saveEntry(entries.current, { layer, days: String(days) }, data, result);
      }
    }).catch(() => {
      // A failed speculative request only matters when that view is selected.
    });
    return current.pending;
  }, []);

  const loadView = useCallback(async (selection, forceRefresh = false) => {
    hasLoadedView.current = true;
    const entry = readEntry(entries.current, selection);
    const current = publication.current;
    const canUse = (cached) => isFreshCache(cached) &&
      (!current || publicationId(cached) === current.id);

    if (!forceRefresh && canUse(entry)) {
      supersedeRequest(activeRequest);
      if (!current) {
        publication.current = openPublication(publicationId(entry), selection);
      }
      commitView({ ...selection, entry, loading: false, error: null });
      return;
    }

    if (forceRefresh) {
      current?.controller?.abort();
      // Keep the last consistent publication available while both views load.
    }
    const controller = new AbortController();
    supersedeRequest(activeRequest, controller);
    commitView({ ...selection, entry, loading: true, error: null });

    try {
      if (!forceRefresh && current && viewKey(selection) !== viewKey(current.anchor)) {
        await startPreload(current);
        if (!isCurrentRequest(activeRequest, controller)) return;
        const preloaded = readEntry(entries.current, selection);
        if (canUse(preloaded)) {
          commitView({ ...selection, entry: preloaded, loading: false, error: null });
          return;
        }
      }

      const isClusters = selection.layer === "clusters";
      const fetchView = isClusters ? fetchIncidents : fetchFires;
      const fetchOther = isClusters ? fetchFires : fetchIncidents;
      const options = { days: selection.days, forceRefresh, signal: controller.signal };
      const active = fetchView(options);
      const parallel = forceRefresh ? fetchOther(options).catch(() => null) : null;
      const result = await active;
      if (!isCurrentRequest(activeRequest, controller)) return;

      if (forceRefresh || publication.current?.id !== result.publicationId) {
        publication.current?.controller?.abort();
        publication.current = openPublication(result.publicationId, selection);
      }
      const next = saveEntry(entries.current, selection, result.data, result);
      if (parallel) {
        const updated = publication.current;
        const otherSelection = { ...selection, layer: isClusters ? "detections" : "clusters" };
        const before = readEntry(entries.current, otherSelection);

        const settleOther = parallel.then((other) => {
          if (controller.signal.aborted || publication.current !== updated ||
              entries.current.get(viewKey(selection)) !== next) return;
          if (other && result.publicationId === other.publicationId &&
              readEntry(entries.current, otherSelection)?.cachedAt === before?.cachedAt) {
            saveEntry(entries.current, otherSelection, other.data, other);
            if (updated) updated.paired = true;
          }
          if (updated) {
            // Recover only from the displayed publication if the pointer changed.
            updated.pending = null;
            return startPreload(updated);
          }
        });
        if (updated) {
          updated.controller = controller;
          updated.pending = settleOther;
        }
      }
      commitView({ ...selection, entry: next, loading: false, error: null });
    } catch (error) {
      if (isCurrentRequest(activeRequest, controller)) {
        controller.abort();
        commitView({ ...selection, entry, loading: false, error });
      }
    } finally {
      if (activeRequest.current === controller) activeRequest.current = null;
    }
  }, [commitView, startPreload]);

  useEffect(() => {
    const initialRequest = initial.load
      ? window.setTimeout(() => {
          if (!hasLoadedView.current) loadView(INITIAL_VIEW);
        }, 0)
      : null;
    return () => {
      window.clearTimeout(initialRequest);
      supersedeRequest(activeRequest);
      publication.current?.controller?.abort();
    };
  }, [initial.load, loadView]);

  useEffect(() => {
    const current = publication.current;
    if (view.loading || view.error || !current || publicationId(view.entry) !== current.id) {
      return;
    }
    // Paint the useful map before the speculative request competes for work.
    let afterPaint;
    const beforePaint = window.requestAnimationFrame(() => {
      afterPaint = window.requestAnimationFrame(() => startPreload(current));
    });
    return () => {
      window.cancelAnimationFrame(beforePaint);
      if (afterPaint !== undefined) window.cancelAnimationFrame(afterPaint);
    };
  }, [view, startPreload]);

  return {
    layer: view.layer,
    days: view.days,
    data: view.entry?.data ?? null,
    error: view.error,
    lastUpdated: view.entry?.cachedAt ?? null,
    freshness: reportedFreshness(view, view.currentPublicationId),
    loading: view.loading,
    loadView,
  };
}
