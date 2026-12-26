import { t, useLanguage } from "../services/i18n";
/**
 * Native details/summary provides keyboard and screen-reader behavior without
 * duplicating disclosure state in React.
 */
export function DataGuide({ showClusters }) {
  useLanguage();
  return (
    <details className="data-guide" id="methodology">
      <summary>
        <span>{t("How to read the satellite data")}</span>
        <i aria-hidden="true" />
      </summary>
      <div className="guide-content">
        {showClusters ? (
          <div>
            <h3>{t("Possible clusters")}</h3>
            <p>{t("Nearby detections can be grouped into a possible fire area. Every original point remains visible. Shaded envelopes add a 1 km margin around groups of at least two detections. Isolated observations remain points.")}</p>
          </div>
        ) : null}
        <div>
          <h3>FRP</h3>
          <p>{t("Fire Radiative Power estimates the rate at which a detection emits thermal energy. It is measured in megawatts (MW). Larger, warmer points indicate greater detected radiative power.")}</p>
        </div>
        <div>
          <h3>{t("Confidence")}</h3>
          <p>{t("NASA assigns a low, nominal, or high confidence category to indicate how likely the satellite signal is to be a real thermal anomaly rather than noise.")}</p>
        </div>
        <div>
          <h3>{t("Time")}</h3>
          <p>{t("Acquisition time is the moment the satellite observed the location, displayed in Coordinated Universal Time (UTC).")}</p>
        </div>
        <p className="guide-note">
          {showClusters
            ? t("Shaded envelopes, clusters, and trends are analytical indicators. They do not measure burned perimeters, confirm incidents, or forecast fires.")
            : t("This scale describes satellite-measured thermal intensity. It is not an official emergency or wildfire severity classification.")}
        </p>
      </div>
    </details>
  );
}
