import { t, useLanguage } from "../services/i18n";
const PROVIDERS = [
  ["Firebase Hosting", "Delivers the web application."],
  ["Google Cloud Run", "Processes API requests."],
  ["Cloud Logging", "Keeps operational and security records."],
  ["OpenStreetMap", "Provides the map tiles requested by your browser."],
];

export function PrivacyNotice() {
  useLanguage();
  return (
    <details className="privacy-notice" id="privacy">
      <summary>
        <span>{t("Privacy notice")}</span>
        <small>{t("No advertising cookies or behavioural analytics")}</small>
      </summary>
      <div className="privacy-content">
        <p className="privacy-intro">
          {t("Wildfire Tracker is a portfolio project with no accounts, forms, advertising cookies, or behavioural profiling.")}
        </p>

        <section>
          <h3>{t("On this device")}</h3>
          <p>
            {t("Recent data is cached for up to two hours. An installation ID applies request limits without logging your IP address. Clearing this site's browser data removes it.")}
          </p>
        </section>

        <section>
          <h3>{t("External services")}</h3>
          <ul>
            {PROVIDERS.map(([name, purpose]) => (
              <li key={name}>
                <strong>{name}</strong> — {t(purpose)}
              </li>
            ))}
          </ul>
          <p>
            {t("Providers may receive technical metadata, including IP address, browser details and request time. Firebase App Check verifies requests from the published app.")}
          </p>
        </section>

        <section>
          <h3>{t("Purpose and retention")}</h3>
          <p>
            {t("Logs support delivery, protection and diagnostics. They omit request bodies, coordinates, credentials and full upstream URLs. Google Cloud retention settings apply.")}
          </p>
        </section>

        <p className="privacy-contact">
          {t("For privacy questions, contact the maintainer via")}{" "}
          <a
            href="https://github.com/celcg"
            target="_blank"
            rel="noreferrer"
          >
            GitHub
          </a>
          . {t("Do not post sensitive information in a public issue.")}
        </p>
      </div>
    </details>
  );
}
