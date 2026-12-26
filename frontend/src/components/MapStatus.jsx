import { t, useLanguage } from "../services/i18n";
import { getMapStatusText } from "../domain/dataStatePresentation";

export function MapStatus({ isEmpty, layer, loading, observationWindow }) {
  useLanguage();
  if (loading) {
    return (
      <p className="map-loading" role="status">
        {t(getMapStatusText({ layer, loading, observationWindow }))}
      </p>
    );
  }

  if (!isEmpty) {
    return null;
  }

  return (
    <p className="empty-state" role="status">
      {t(layer === "clusters"
        ? "No possible fire clusters in this time window."
        : "No satellite detections in this time window.")}
    </p>
  );
}
