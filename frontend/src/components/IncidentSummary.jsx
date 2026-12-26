import { getLocale, t, useLanguage } from "../services/i18n";
import { formatFrp } from "../domain/firePresentation";

export function IncidentSummary({ collection }) {
  useLanguage();
  if (!collection) {
    return null;
  }

  const incidents = collection.incidents;
  const strongest = incidents[0];
  const groupedDetections = incidents.reduce(
    (total, incident) => total + incident.detection_count,
    0,
  );
  const persistentCount = incidents.filter(
    (incident) => incident.duration_hours >= 6,
  ).length;

  return (
    <section className="incident-summary" aria-label={t("Cluster overview")}>
      <p>
        {t("Nearby observations are grouped into possible fire areas. The original points remain visible.")}
      </p>
      <dl>
        <div>
          <dt>{t("Possible clusters")}</dt>
          <dd>{collection.incident_count}</dd>
        </div>
        <div>
          <dt>{t("Grouped detections")}</dt>
          <dd>{groupedDetections}</dd>
        </div>
        <div>
          <dt>{t("Highest aggregate FRP")}</dt>
          <dd>{strongest ? t(formatFrp(strongest.total_frp_mw, getLocale())) : "—"}</dd>
        </div>
        <div>
          <dt>{t("Active for 6+ hours")}</dt>
          <dd>{persistentCount}</dd>
        </div>
      </dl>
    </section>
  );
}
