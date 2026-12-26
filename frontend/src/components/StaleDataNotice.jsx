import { t, useLanguage } from "../services/i18n";
import { formatDataAge } from "../domain/dataStatePresentation";

export function StaleDataNotice({ sourceUpdatedAt }) {
  useLanguage();
  return (
    <p className="stale-data-notice" role="status">
      <span aria-hidden="true">!</span>
      <span>
        <strong>{t("Source data age")} · {formatDataAge(sourceUpdatedAt, t)}</strong>
        {t("NASA FIRMS is temporarily unavailable. Showing the last successful source update.")}
      </span>
    </p>
  );
}
