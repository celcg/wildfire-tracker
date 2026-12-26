import { getLocale, t, useLanguage } from "../services/i18n";
import { useEffect, useMemo, useState } from "react";
import {
  formatConfidence,
  formatCoordinates,
  formatDetectionObservedAt,
  formatFrp,
  formatObservedAt,
  getFireKey,
  getIntensityTitle,
} from "../domain/firePresentation";
import {
  formatDuration,
  formatIncidentSatellites,
  formatTrend,
  getIncidentTitle,
} from "../domain/incidentPresentation";
import {
  getPageForIndex,
  paginate,
} from "../domain/explorerPagination";

function ResultFields({ fields }) {
  useLanguage();
  return (
    <dl className="result-fields">
      {fields.map(([label, value]) => (
        <div key={t(label)}>
          <dt>{t(label)}</dt>
          <dd>{t(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

function DetectionResult({ fire, index, isSelected, onShowOnMap, selectedRef }) {
  useLanguage();
  const resultKey = getFireKey(fire);

  return (
    <li className={isSelected ? "is-selected" : ""}>
      <article>
        <div className="result-heading">
          <span className="result-sequence" aria-hidden="true">
            {String(index + 1).padStart(2, "0")}
          </span>
          <div>
            <h3>{t(getIntensityTitle(fire.frp))}</h3>
            <p>
              {t("Coordinates (latitude, longitude)")}:{" "}
              {t(formatCoordinates(fire.latitude, fire.longitude))}
            </p>
          </div>
          <button
            aria-pressed={isSelected}
            onClick={() => onShowOnMap(resultKey)}
            ref={isSelected ? selectedRef : null}
            type="button"
          >
            {isSelected ? t("Show on map again") : t("Show on map")}
          </button>
        </div>
        <ResultFields
          fields={[
            [t("Observed"), formatDetectionObservedAt(fire, getLocale())],
            [t("Confidence"), formatConfidence(fire.confidence)],
            [t("Satellite"), fire.satellite || t("Unknown")],
            ["FRP", formatFrp(fire.frp, getLocale())],
          ]}
        />
      </article>
    </li>
  );
}

function IncidentResult({
  incident,
  index,
  isSelected,
  onShowOnMap,
  selectedRef,
}) {
  useLanguage();

  return (
    <li className={isSelected ? "is-selected" : ""}>
      <article>
        <div className="result-heading">
          <span className="result-sequence" aria-hidden="true">
            {String(index + 1).padStart(2, "0")}
          </span>
          <div>
            <h3>{t(getIncidentTitle(incident.total_frp_mw))}</h3>
            <p>
              {(incident.detection_count === 1
                ? t("1 detection near {location}")
                : t("{count} detections near {location}")
              )
                .replace("{count}", incident.detection_count)
                .replace("{location}", t(formatCoordinates(
                  incident.center?.latitude,
                  incident.center?.longitude,
                )))}
            </p>
          </div>
          <button
            aria-pressed={isSelected}
            onClick={() => onShowOnMap(incident.id)}
            ref={isSelected ? selectedRef : null}
            type="button"
          >
            {isSelected ? t("Show on map again") : t("Show on map")}
          </button>
        </div>
        <ResultFields
          fields={[
            [t("First observed"), formatObservedAt(incident.first_detected_at, getLocale())],
            [t("Last observed"), formatObservedAt(incident.last_detected_at, getLocale())],
            [t("Confidence"), formatConfidence(incident.confidence)],
            [t("Satellites"), formatIncidentSatellites(incident)],
            [t("Total FRP"), formatFrp(incident.total_frp_mw, getLocale())],
            [t("Peak FRP"), formatFrp(incident.maximum_frp_mw, getLocale())],
            [t("Persistence"), formatDuration(incident.duration_hours, getLocale())],
            [t("Trend"), formatTrend(incident.trend)],
            [
              t("Center"),
              formatCoordinates(
                incident.center?.latitude,
                incident.center?.longitude,
              ),
            ],
          ]}
        />
      </article>
    </li>
  );
}

export function DataExplorer({
  fires,
  focusRequest = 0,
  incidents,
  layer,
  onShowOnMap,
  selectedKey,
  selectedResultRef,
}) {
  useLanguage();
  const showClusters = layer === "clusters";
  const results = showClusters ? incidents : fires;
  const scopeKey = `${layer}:${results.length}`;
  const selectedIndex = selectedKey
    ? results.findIndex((result) =>
        showClusters
          ? result.id === selectedKey
          : getFireKey(result) === selectedKey,
      )
    : -1;
  const [pageState, setPageState] = useState({
    page: 1,
    focusRequest,
    scopeKey,
    selectedKey: null,
  });
  const requestedPage =
    pageState.scopeKey !== scopeKey
      ? 1
      : pageState.selectedKey !== selectedKey ||
          pageState.focusRequest !== focusRequest
        ? getPageForIndex(selectedIndex)
        : pageState.page;
  const pagination = useMemo(
    () => paginate(results, requestedPage),
    [requestedPage, results],
  );
  const changePage = (page) =>
    setPageState({ focusRequest, page, scopeKey, selectedKey });

  const handleExplorerKeyDown = (event) => {
    if (event.key === "Escape" && selectedKey) {
      event.preventDefault();
      onShowOnMap(selectedKey);
    }
  };

  useEffect(() => {
    selectedResultRef.current?.scrollIntoView?.({ block: "nearest" });
  }, [pagination.page, selectedKey, selectedResultRef]);

  useEffect(() => {
    if (focusRequest > 0) {
      selectedResultRef.current?.focus();
    }
  }, [focusRequest, selectedResultRef]);

  return (
    <section
      className="data-explorer"
      id="data-explorer"
      aria-labelledby="explorer-title"
      onKeyDown={handleExplorerKeyDown}
      tabIndex={-1}
    >
      <header className="explorer-heading">
        <div>
          <h2 id="explorer-title">
            {showClusters ? t("Possible cluster records") : t("Detection records")}
          </h2>
          <p>{t("Inspect the satellite observations behind the map without using map controls.")}</p>
        </div>
        <p className="result-count" aria-live="polite">
          {results.length} {results.length === 1 ? t("result") : t("results")}
        </p>
      </header>

      {results.length > 0 ? (
        <>
          <ol className="result-list" start={pagination.startIndex + 1}>
            {pagination.items.map((result, index) =>
              showClusters ? (
                <IncidentResult
                  incident={result}
                  index={pagination.startIndex + index}
                  isSelected={selectedKey === result.id}
                  key={result.id}
                  onShowOnMap={onShowOnMap}
                  selectedRef={selectedResultRef}
                />
              ) : (
                <DetectionResult
                  fire={result}
                  index={pagination.startIndex + index}
                  isSelected={selectedKey === getFireKey(result)}
                  key={getFireKey(result)}
                  onShowOnMap={onShowOnMap}
                  selectedRef={selectedResultRef}
                />
              ),
            )}
          </ol>

          {pagination.totalPages > 1 ? (
            <nav className="pagination" aria-label={t("Record pages")}>
              <button
                type="button"
                disabled={pagination.page === 1}
                onClick={() => changePage(pagination.page - 1)}
              >{t("Previous")}</button>
              <p aria-live="polite">{t("Page")}<strong>{pagination.page}</strong> {t("of")} {pagination.totalPages}
                <small>
                  {t("Showing")} {pagination.startIndex + 1}–
                  {pagination.startIndex + pagination.items.length} {t("of")}{" "}
                  {pagination.totalItems}
                </small>
              </p>
              <button
                type="button"
                disabled={pagination.page === pagination.totalPages}
                onClick={() => changePage(pagination.page + 1)}
              >{t("Next")}</button>
            </nav>
          ) : null}
        </>
      ) : (
        <p className="explorer-empty">{t("No records are available to explore.")}</p>
      )}
    </section>
  );
}
