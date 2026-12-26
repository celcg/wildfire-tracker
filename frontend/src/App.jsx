import { t, useLanguage } from "./services/i18n";
import { useRef, useState } from "react";
import "leaflet/dist/leaflet.css";
import "./App.css";
import { AppHeader } from "./components/AppHeader";
import { DataExplorer } from "./components/DataExplorer";
import { DataErrorNotice } from "./components/DataErrorNotice";
import { FireMap } from "./components/FireMap";
import { IncidentSummary } from "./components/IncidentSummary";
import { ObservationToolbar } from "./components/ObservationToolbar";
import { openPrivacyNotice } from "./services/privacyNavigation";
import { PrivacyNotice } from "./components/PrivacyNotice";
import { StaleDataNotice } from "./components/StaleDataNotice";
import {
  DEFAULT_OBSERVATION_DAYS,
  OBSERVATION_WINDOWS,
} from "./config/fireConfig";
import { useFireData } from "./hooks/useFireData";
import { useIncidentData } from "./hooks/useIncidentData";
import { refreshAllLayers } from "./services/refreshAllLayers";

const EMPTY_INCIDENTS = [];

function App({ onNavigate }) {
  useLanguage();
  const [days, setDays] = useState(DEFAULT_OBSERVATION_DAYS);
  const [layer, setLayer] = useState("detections");
  const [refreshingAll, setRefreshingAll] = useState(false);
  const [selectedKey, setSelectedKey] = useState(null);
  const [selectionFocusRequest, setSelectionFocusRequest] = useState(0);
  const [mapNavigationRequest, setMapNavigationRequest] = useState(0);
  const mapFocusRef = useRef(null);
  const selectedResultRef = useRef(null);

  // App composes feature sections; networking and browser APIs stay in hooks.
  const fireData = useFireData();
  const incidentData = useIncidentData();
  const showClusters = layer === "clusters";
  const activeCollection = incidentData.collection;
  const activeCount = showClusters
    ? (activeCollection?.incident_count ?? 0)
    : fireData.fires.length;
  const activeError = showClusters ? incidentData.error : fireData.error;
  const activeLoading = showClusters
    ? incidentData.loading
    : fireData.loading;
  const activeLastUpdated = showClusters
    ? incidentData.lastUpdated
    : fireData.lastUpdated;
  const activeFreshness = showClusters
    ? incidentData.freshness
    : fireData.freshness;
  const observationWindow =
    OBSERVATION_WINDOWS.find((window) => window.days === days)?.label ??
    `${days} days`;

  const handleDaysChange = (nextDays) => {
    setSelectedKey(null);
    setDays(nextDays);

    if (showClusters) {
      incidentData.loadIncidents(nextDays);
    } else {
      fireData.loadFires(nextDays);
    }
  };

  const handleLayerChange = (nextLayer) => {
    setSelectedKey(null);
    setLayer(nextLayer);

    if (nextLayer === "clusters") {
      incidentData.loadIncidents(days);
    } else {
      fireData.loadFires(days);
    }
  };

  const handleRefresh = async () => {
    setRefreshingAll(true);
    try {
      await refreshAllLayers({ days, fireData, incidentData });
    } finally {
      setRefreshingAll(false);
    }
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
      <a className="skip-link" href="#data-explorer">{t("Skip to data explorer")}</a>
      <AppHeader onNavigate={onNavigate} />

      <ObservationToolbar
        days={days}
        activeCount={activeCount}
        lastUpdated={activeLastUpdated}
        layer={layer}
        loading={refreshingAll || activeLoading}
        onDaysChange={handleDaysChange}
        onLayerChange={handleLayerChange}
        onRefresh={handleRefresh}
        readoutLabel={showClusters ? t("Possible clusters") : t("Active detections")}
      />

      {activeError ? (
        <DataErrorNotice
          error={activeError}
          key={`${activeError.requestId}:${activeError.kind}`}
        />
      ) : null}

      {activeFreshness.isStale ? (
        <StaleDataNotice sourceUpdatedAt={activeFreshness.sourceUpdatedAt} />
      ) : null}

      {showClusters ? (
        <IncidentSummary collection={activeCollection} />
      ) : null}

      <div className="map-workspace">
        <FireMap
          fires={fireData.fires}
          incidents={activeCollection?.incidents ?? EMPTY_INCIDENTS}
          hasError={Boolean(activeError)}
          layer={layer}
          loading={activeLoading}
          mapFocusRef={mapFocusRef}
          mapNavigationRequest={mapNavigationRequest}
          onReturnToResult={returnToSelectedResult}
          onSelect={setSelectedKey}
          observationWindow={observationWindow}
          selectedKey={selectedKey}
        />
      </div>

      <DataExplorer
        fires={fireData.fires}
        incidents={activeCollection?.incidents ?? EMPTY_INCIDENTS}
        layer={layer}
        focusRequest={selectionFocusRequest}
        onShowOnMap={showResultOnMap}
        selectedKey={selectedKey}
        selectedResultRef={selectedResultRef}
      />

      <PrivacyNotice />

      <footer className="site-footer">
        <span>{t("Satellite observations, not confirmed fire reports.")}</span>
        <span>{t("Data from NASA FIRMS / VIIRS ·")}<a href="#privacy" onClick={openPrivacyNotice}>{t("Privacy")}</a>
        </span>
      </footer>
    </main>
  );
}

export default App;
