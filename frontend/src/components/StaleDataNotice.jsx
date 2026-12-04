import { formatDataAge } from "../domain/dataStatePresentation";

export function StaleDataNotice({ sourceUpdatedAt }) {
  return (
    <p className="stale-data-notice" role="status">
      <span aria-hidden="true">!</span>
      <span>
        <strong>Source data age · {formatDataAge(sourceUpdatedAt)}</strong>
        Showing the last data available for this view.
      </span>
    </p>
  );
}
