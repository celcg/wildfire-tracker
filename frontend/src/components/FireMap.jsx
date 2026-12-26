import { getLocale, t, useLanguage } from "../services/i18n";
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CircleMarker,
  MapContainer,
  Polygon,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from "react-leaflet";
import {
  INCIDENT_SEVERITY_LEVELS,
  INTENSITY_LEVELS,
  MAP_CONFIG,
} from "../config/fireConfig";
import {
  formatConfidence,
  formatDetectionObservedAt,
  formatFrp,
  formatObservedAt,
  getFireKey,
  getIntensity,
  getIntensityRange,
  getIntensityTitle,
} from "../domain/firePresentation";
import {
  formatDuration,
  formatIncidentRange,
  formatTrend,
  getIncidentSeverity,
  getIncidentTitle,
  hasClusterArea,
} from "../domain/incidentPresentation";
import { DataGuide } from "./DataGuide";
import { MapControls } from "./MapControls";
import { MapStatus } from "./MapStatus";

// Opening a popup pans the map until it clears the zoom buttons and the return
// button. The size limits in App.css (.popup-content) match these values.
const POPUP_PADDING = {
  autoPanPaddingTopLeft: [10, 78],
  autoPanPaddingBottomRight: [10, 76],
};

/** Keyboard users need to focus the content to scroll it when it does not fit. */
function PopupContent({ children, label }) {
  const contentRef = useRef(null);
  const [scrolls, setScrolls] = useState(false);

  useEffect(() => {
    const content = contentRef.current;
    const observer = new ResizeObserver(() =>
      setScrolls(content.scrollHeight > content.clientHeight),
    );
    observer.observe(content);
    return () => observer.disconnect();
  }, []);

  const scrollProps = scrolls
    ? { "aria-label": label, role: "region", tabIndex: 0 }
    : null;
  return (
    <div className="popup-content" ref={contentRef} {...scrollProps}>
      {children}
    </div>
  );
}

/**
 * Markers are the expensive part of this page. Memoization keeps them stable
 * while loading text, timestamps, or the explanatory disclosure changes.
 */
const FireMarkers = memo(function FireMarkers({
  fires,
  layerKeys,
  onSelect,
  registerLayer,
  selectionKeys,
  selectedKey,
}) {
  useLanguage();
  return fires.map((fire) => {
    const fireKey = getFireKey(fire);
    const selectionKey = selectionKeys?.get(fireKey) ?? fireKey;
    const layerKey = layerKeys?.get(fireKey) ?? fireKey;
    const intensity = getIntensity(fire.frp);
    const isSelected = selectedKey === selectionKey;
    const shouldRegister =
      registerLayer && (!selectionKeys || layerKeys?.has(fireKey));

    return (
      <CircleMarker
        key={fireKey}
        ref={
          shouldRegister
            ? (layerInstance) => registerLayer(layerKey, layerInstance)
            : null
        }
        center={[fire.latitude, fire.longitude]}
        eventHandlers={{ click: () => onSelect(selectionKey) }}
        radius={intensity.radius + (isSelected ? 3 : 0)}
        pathOptions={{
          color: intensity.color,
          fillColor: intensity.color,
          fillOpacity: 0.7,
          opacity: 0.92,
          weight: isSelected ? 4 : 1.5,
        }}
      >
        <Popup {...POPUP_PADDING}>
          <PopupContent label={t("Detection details")}>
            <strong>{t(getIntensityTitle(fire.frp))}</strong>
            <dl className="detection-data">
              <div>
                <dt>{t("Observed")}</dt>
                <dd>{t(formatDetectionObservedAt(fire, getLocale()))}</dd>
              </div>
              <div>
                <dt>{t("Satellite")}</dt>
                <dd>{fire.satellite}</dd>
              </div>
              <div>
                <dt>{t("Confidence (category)")}</dt>
                <dd>{t(formatConfidence(fire.confidence))}</dd>
              </div>
              <div>
                <dt>FRP (MW)</dt>
                <dd>{t(formatFrp(fire.frp, getLocale()))}</dd>
              </div>
            </dl>
          </PopupContent>
        </Popup>
      </CircleMarker>
    );
  });
});

const IncidentAreas = memo(function IncidentAreas({
  incidents,
  onSelect,
  registerLayer,
  selectedKey,
}) {
  useLanguage();
  return incidents
    .filter(hasClusterArea)
    .map((incident) => {
      const severity = getIncidentSeverity(incident.total_frp_mw);
      const boundary = incident.boundary.map((point) => [
        point.latitude,
        point.longitude,
      ]);
      const isSelected = selectedKey === incident.id;

      return (
        <Polygon
          key={incident.id}
          ref={(layerInstance) => registerLayer(incident.id, layerInstance)}
          positions={boundary}
          eventHandlers={{ click: () => onSelect(incident.id) }}
          pathOptions={{
            className: "possible-area",
            color: severity.color,
            dashArray: "7 6",
            fillColor: severity.color,
            fillOpacity: 0.12,
            opacity: 0.78,
            weight: isSelected ? 4 : 1.5,
          }}
        >
          {incident.detection_count > 1 ? (
            <Tooltip permanent direction="center" className="cluster-count">
              {incident.detection_count}
            </Tooltip>
          ) : null}
          <Popup {...POPUP_PADDING}>
            <PopupContent label={t("Possible cluster details")}>
              <strong>{t(getIncidentTitle(incident.total_frp_mw))}</strong>
              <p className="incident-id">{incident.id}</p>
              <dl className="detection-data">
                <div>
                  <dt>{t("Detections")}</dt>
                  <dd>{incident.detection_count}</dd>
                </div>
                <div>
                  <dt>{t("Total FRP")}</dt>
                  <dd>{t(formatFrp(incident.total_frp_mw, getLocale()))}</dd>
                </div>
                <div>
                  <dt>{t("Peak FRP")}</dt>
                  <dd>{t(formatFrp(incident.maximum_frp_mw, getLocale()))}</dd>
                </div>
                <div>
                  <dt>{t("First observed")}</dt>
                  <dd>{t(formatObservedAt(incident.first_detected_at, getLocale()))}</dd>
                </div>
                <div>
                  <dt>{t("Last observed")}</dt>
                  <dd>{t(formatObservedAt(incident.last_detected_at, getLocale()))}</dd>
                </div>
                <div>
                  <dt>{t("Observed span")}</dt>
                  <dd>{t(formatDuration(incident.duration_hours, getLocale()))}</dd>
                </div>
                <div>
                  <dt>{t("Trend")}</dt>
                  <dd>{t(formatTrend(incident.trend))}</dd>
                </div>
                <div>
                  <dt>{t("Confidence")}</dt>
                  <dd>{t(formatConfidence(incident.confidence))}</dd>
                </div>
              </dl>
              <p className="incident-note">
                {t("The shaded area helps interpret the detections. It does not show the measured perimeter of the burned area.")}
              </p>
            </PopupContent>
          </Popup>
        </Polygon>
      );
    });
});

function MapSelectionController({
  selectedResult,
  layerInstances,
  navigationRequest,
}) {
  useLanguage();
  const map = useMap();

  useEffect(() => {
    if (!selectedResult) {
      return undefined;
    }

    map.flyTo(
      [selectedResult.latitude, selectedResult.longitude],
      Math.max(map.getZoom(), 9),
      { duration: 0.55 },
    );

    // Leaflet pans to fit a popup, so that has to wait until the flight ends.
    // A clicked record already has its popup open and only needs the update.
    const getLayer = () => layerInstances.current.get(selectedResult.key);
    const stopWaiting = () => map.off(flightEvents);
    const flightEvents = {
      zoomend: () => {
        stopWaiting();
        getLayer()?.openPopup();
        getLayer()?.getPopup()?.update();
      },
      // An interrupted flight never ends. Not movestart: fitting a popup fires it.
      dragstart: stopWaiting,
      zoomstart: stopWaiting,
      popupclose: ({ popup }) => {
        if (popup === getLayer()?.getPopup()) stopWaiting();
      },
    };
    map.on(flightEvents);
    return stopWaiting;
  }, [layerInstances, map, navigationRequest, selectedResult]);

  return null;
}

function DetectionLegend() {
  useLanguage();
  return (
    <div className="intensity-key" aria-label={t("Thermal intensity scale")}>
      <span className="key-title">{t("FRP intensity")}</span>
      {INTENSITY_LEVELS.map((level, index) => (
        <span className="key-level" key={level.name}>
          <i
            aria-hidden="true"
            style={{
              "--marker-color": level.color,
              "--marker-size": level.radius * 1.25 + "px",
            }}
          />
          <b>{t(level.name)}</b>
          <small>{getIntensityRange(index)}</small>
        </span>
      ))}
    </div>
  );
}

function IncidentLegend() {
  useLanguage();
  return (
    <div className="intensity-key" aria-label={t("Cluster intensity scale")}>
      <span className="key-title">{t("Aggregate FRP")}</span>
      {INCIDENT_SEVERITY_LEVELS.map((level, index) => (
        <span className="key-level" key={level.name}>
          <i
            aria-hidden="true"
            style={{
              "--marker-color": level.color,
              "--marker-size": 13 + index * 2 + "px",
            }}
          />
          <b>{t(level.name)}</b>
          <small>{formatIncidentRange(index)}</small>
        </span>
      ))}
    </div>
  );
}

export function FireMap({
  fires,
  hasError,
  incidents,
  layer,
  loading,
  mapFocusRef,
  mapNavigationRequest,
  onReturnToResult,
  onSelect,
  observationWindow,
  selectedKey,
}) {
  useLanguage();
  const showClusters = layer === "clusters";
  const layerInstances = useRef(new Map());
  const isEmpty =
    !hasError && (showClusters ? incidents.length === 0 : fires.length === 0);
  const clusteredDetections = useMemo(
    () =>
      incidents.flatMap((incident) =>
        Array.isArray(incident.detections) ? incident.detections : [],
      ),
    [incidents],
  );
  const clusterKeysByDetection = useMemo(
    () =>
      new Map(
        incidents.flatMap((incident) =>
          incident.detections.map((fire) => [getFireKey(fire), incident.id]),
        ),
      ),
    [incidents],
  );
  const singletonLayerKeys = useMemo(
    () =>
      new Map(
        incidents
          .filter((incident) => !hasClusterArea(incident))
          .flatMap((incident) => {
            const firstDetection = incident.detections[0];
            return firstDetection
              ? [[getFireKey(firstDetection), incident.id]]
              : [];
          }),
      ),
    [incidents],
  );
  const selectedResult = useMemo(() => {
    if (!selectedKey) {
      return null;
    }
    if (showClusters) {
      const incident = incidents.find((item) => item.id === selectedKey);
      return incident?.center
        ? {
            key: incident.id,
            latitude: incident.center.latitude,
            longitude: incident.center.longitude,
          }
        : null;
    }
    const fire = fires.find((item) => getFireKey(item) === selectedKey);
    return fire
      ? {
          key: selectedKey,
          latitude: fire.latitude,
          longitude: fire.longitude,
        }
      : null;
  }, [fires, incidents, selectedKey, showClusters]);
  const registerLayer = useCallback((key, layerInstance) => {
    if (layerInstance) {
      layerInstances.current.set(key, layerInstance);
    } else {
      layerInstances.current.delete(key);
    }
  }, []);
  const handleMapKeyDown = (event) => {
    if (event.key === "Escape" && selectedResult) {
      event.preventDefault();
      onReturnToResult();
    }
  };

  return (
    <section
      className="map-section"
      aria-busy={loading}
      aria-labelledby="map-title"
    >
      <div className="map-heading">
        <div>
          <h2 id="map-title">
            {showClusters ? t("Possible fire areas") : t("Thermal detections")}
          </h2>
          <p>
            {showClusters
              ? t("Nearby observations linked into analytical groups.")
              : t("Recent satellite observations across the Iberian Peninsula.")}
          </p>
        </div>
        <div className="source-badge">
          <span aria-hidden="true" />
          NASA FIRMS / VIIRS
        </div>
      </div>

      <p className="map-instructions" id="map-instructions">{t("Use the zoom controls or arrow keys to explore. Select a record below to locate it here. Press Escape to switch between the map and the selected record.")}</p>

      <div
        className="map-frame"
        aria-describedby="map-instructions"
        aria-label={
          showClusters
            ? t("Map of possible fire cluster observation envelopes")
            : t("Map of satellite thermal detections")
        }
        onKeyDown={handleMapKeyDown}
        ref={mapFocusRef}
        role="region"
        tabIndex={-1}
      >
        {loading ? (
          <MapStatus
            isEmpty={isEmpty}
            layer={layer}
            loading
            observationWindow={observationWindow}
          />
        ) : null}
        {selectedResult ? (
          <button
            className="return-to-result"
            onClick={onReturnToResult}
            type="button"
          >{t("Return to selected record")}</button>
        ) : null}
        <MapContainer
          className="fire-map"
          bounds={MAP_CONFIG.initialBounds}
          minZoom={MAP_CONFIG.minZoom}
          scrollWheelZoom
          tabIndex={0}
          zoomControl={false}
        >
          <MapControls />
          <MapSelectionController
            layerInstances={layerInstances}
            navigationRequest={mapNavigationRequest}
            selectedResult={selectedResult}
          />
          <TileLayer
            attribution={t(MAP_CONFIG.attribution)}
            url={MAP_CONFIG.tileUrl}
          />
          {showClusters ? (
            <>
              <IncidentAreas
                incidents={incidents}
                onSelect={onSelect}
                registerLayer={registerLayer}
                selectedKey={selectedKey}
              />
              <FireMarkers
                fires={clusteredDetections}
                layerKeys={singletonLayerKeys}
                onSelect={onSelect}
                registerLayer={registerLayer}
                selectionKeys={clusterKeysByDetection}
                selectedKey={selectedKey}
              />
            </>
          ) : (
            <FireMarkers
              fires={fires}
              onSelect={onSelect}
              registerLayer={registerLayer}
              selectedKey={selectedKey}
            />
          )}
        </MapContainer>
      </div>

      {!loading ? (
        <MapStatus
          isEmpty={isEmpty}
          layer={layer}
          loading={false}
          observationWindow={observationWindow}
        />
      ) : null}

      {showClusters ? <IncidentLegend /> : <DetectionLegend />}
      <DataGuide showClusters={showClusters} />
    </section>
  );
}
