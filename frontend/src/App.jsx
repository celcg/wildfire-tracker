import { useRef, useState } from "react";
import "leaflet/dist/leaflet.css";
import "./App.css";
import { AppHeader } from "./components/AppHeader";
import { DataExplorer } from "./components/DataExplorer";
import { DataErrorNotice } from "./components/DataErrorNotice";
import { FireMap } from "./components/FireMap";
import { IncidentSummary } from "./components/IncidentSummary";
import { ObservationToolbar } from "./components/ObservationToolbar";
import { PrivacyNotice } from "./components/PrivacyNotice";
import { StaleDataNotice } from "./components/StaleDataNotice";
import { OBSERVATION_WINDOWS } from "./config/fireConfig";
import { useMapData } from "./hooks/useMapData";

const EMPTY_RECORDS = [];

function App() {
  const [selectedKey, setSelectedKey] = useState(null);
  const [selectionFocusRequest, setSelectionFocusRequest] = useState(0);
  const [mapNavigationRequest, setMapNavigationRequest] = useState(0);
  const mapFocusRef = useRef(null);
  const selectedResultRef = useRef(null);

  // App composes feature sections; networking and browser APIs stay in hooks.
  const { days, layer, data, error, loading, lastUpdated, freshness, loadView } = useMapData();
  const showClusters = layer === "clusters";
  const activeCollection = showClusters ? data : null;
  const fires = showClusters ? EMPTY_RECORDS : (data ?? EMPTY_RECORDS);
  const activeCount = showClusters
    ? (activeCollection?.incident_count ?? 0)
    : fires.length;
  const observationWindow =
    OBSERVATION_WINDOWS.find((window) => window.days === days)?.label ??
    `${days} days`;

  const changeView = (nextLayer, nextDays) => {
    if (nextLayer === layer && nextDays === days) return;
    setSelectedKey(null);
    loadView({ layer: nextLayer, days: nextDays });
  };

  const showResultOnMap = (resultKey) => {
    setSelectedKey(resultKey);
    // Navigation is a separate action from selection: selecting the same
    // record again must still reveal the map and reopen its popup.
    setMapNavigationRequest((request) => request + 1);
    mapFocusRef.current?.scrollIntoView?.({ behavior: "smooth", block: "center" });
    mapFocusRef.current?.focus?.({ preventScroll: true });
  };

  const returnToSelectedResult = () => {
    setSelectionFocusRequest((request) => request + 1);
    selectedResultRef.current?.scrollIntoView?.({
      behavior: "smooth",
      block: "nearest",
    });
    selectedResultRef.current?.focus?.({ preventScroll: true });
  };

  return (
    <main className="app-shell">
      <a className="skip-link" href="#data-explorer">
        Skip to data explorer
      </a>
      <AppHeader />

      <ObservationToolbar
        days={days}
        activeCount={activeCount}
        lastUpdated={lastUpdated}
        layer={layer}
        loading={loading}
        onDaysChange={(nextDays) => changeView(layer, nextDays)}
        onLayerChange={(nextLayer) => changeView(nextLayer, days)}
        onRefresh={() => loadView({ layer, days }, true)}
        readoutLabel={showClusters ? "Possible clusters" : "Active detections"}
      />

      {error ? (
        <DataErrorNotice
          error={error}
          key={`${error.requestId}:${error.kind}`}
        />
      ) : null}

      {freshness.isStale ? (
        <StaleDataNotice sourceUpdatedAt={freshness.sourceUpdatedAt} />
      ) : null}

      {showClusters ? (
        <IncidentSummary collection={activeCollection} />
      ) : null}

      <div className="map-workspace">
        <FireMap
          fires={fires}
          incidents={activeCollection?.incidents ?? EMPTY_RECORDS}
          hasError={Boolean(error)}
          layer={layer}
          loading={loading}
          mapFocusRef={mapFocusRef}
          mapNavigationRequest={mapNavigationRequest}
          onReturnToResult={returnToSelectedResult}
          onSelect={setSelectedKey}
          observationWindow={observationWindow}
          selectedKey={selectedKey}
        />
      </div>

      <DataExplorer
        fires={fires}
        incidents={activeCollection?.incidents ?? EMPTY_RECORDS}
        layer={layer}
        focusRequest={selectionFocusRequest}
        onShowOnMap={showResultOnMap}
        selectedKey={selectedKey}
        selectedResultRef={selectedResultRef}
      />

      <PrivacyNotice />

      <footer className="site-footer">
        <span>Satellite observations, not confirmed fire reports.</span>
        <span>
          Data from NASA FIRMS / VIIRS · <a href="#privacy">Privacy</a>
        </span>
      </footer>
    </main>
  );
}

export default App;
