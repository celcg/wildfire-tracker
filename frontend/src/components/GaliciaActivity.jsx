import { getLocale, t, useLanguage } from "../services/i18n";
import { useState } from "react";
import { formatLongDate } from "../domain/firePresentation";

const utcDate = (day) => new Date(day + "T00:00:00Z");

// Some browsers lack Galician data and would write these two in Spanish.
function formatRange(start, end, locale) {
  if (locale !== "gl-ES") {
    return new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).formatRange(start, end);
  }
  const from = formatLongDate(start, locale);
  const to = formatLongDate(end, locale);
  if (from === to) return to;
  const sameYear = start.getUTCFullYear() === end.getUTCFullYear();
  return (sameYear ? from.replace(/ de \d+$/, "") : from) + " – " + to;
}

function formatList(names, locale) {
  if (locale !== "gl-ES") return new Intl.ListFormat(locale).format(names);
  return [names.slice(0, -1).join(", "), names.at(-1)].filter(Boolean).join(" e ");
}

export function GaliciaActivity({ overall, days }) {
  useLanguage();
  const locale = getLocale();
  const count = new Intl.NumberFormat(locale);
  const average = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
  const [day, setDay] = useState("");
  const period = day ? days[day] : overall;
  const ranked = [...(period?.provinces ?? [])].sort((a, b) => b.detections - a.detections);
  const highest = ranked.find(({ name }) => name !== "Sin asignar")?.detections;
  const leading = ranked.filter(({ name, detections }) =>
    name !== "Sin asignar" && detections > 0 && detections === highest);

  return (
    <section className="galicia-activity" aria-labelledby="activity-title">
      <header className="galicia-section-head">
        <div>
          <h2 id="activity-title">{t("Actividad observada")}</h2>
          <p>VIIRS S-NPP · {day ? t("Consulta por fecha") + " · " + formatLongDate(utcDate(day), locale) :
            formatRange(utcDate(overall.start), utcDate(overall.end), locale)}</p>
        </div>
        <form className="galicia-calendar" onSubmit={(event) => {
          event.preventDefault();
          setDay(new FormData(event.currentTarget).get("date"));
        }}>
          <label className="galicia-control">{t("Buscar por fecha")}<input type="date" name="date" min={overall.start} max={overall.end} required />
          </label>
          <button type="submit">{t("Buscar")}</button>
          {day && <button type="reset" onClick={() => setDay("")}>{t("Todo el histórico")}</button>}
        </form>
      </header>

      {period ? <>
        <dl className="galicia-metrics">
          <div><dt>{t("Detecciones térmicas")}</dt><dd>{count.format(period.detections)}</dd></div>
          <div><dt>{t("Posibles focos")}</dt><dd>{count.format(period.clusters)}</dd></div>
          {!day && <div><dt>{t("Detecciones por día")}</dt><dd>{average.format(period.detections_per_day)}</dd></div>}
          <div>
            <dt>{t("Lapso medio observado")}</dt>
            <dd>{period.mean_span_hours == null ? t("Sin datos") : average.format(period.mean_span_hours) + " h"}</dd>
            <small>{count.format(period.clusters_with_span)} {period.clusters_with_span === 1
              ? t("foco visto en más de un instante") : t("focos vistos en más de un instante")}</small>
          </div>
        </dl>

        <div>
          <h3>{t("Detecciones por provincia")}</h3>
          <p>{leading.length ? t("Mayor recuento: ") + formatList(leading.map(({ name }) => name), locale) : t("Sin detecciones asignadas")}</p>
          <ul className="galicia-ranking">
            {ranked.filter(({ name, detections }) => name !== "Sin asignar" || detections > 0).map(({ name, detections }) => (
              <li key={name}>
                <span>{t(name)}</span><strong>{count.format(detections)}</strong>
                <span aria-hidden="true" className="galicia-ranking-track">
                  <i style={{ width: (detections / Math.max(1, ranked[0]?.detections ?? 0) * 100) + "%" }} />
                </span>
              </li>
            ))}
          </ul>
        </div>
      </> : <p role="status">{t("La fecha elegida queda fuera del histórico disponible.")}</p>}

      <details className="galicia-details">
        <summary>{t("Cómo se calculan los indicadores")}</summary>
        <p>{t("Detecciones VIIRS de confianza nominal o alta tras el filtrado de recurrencias del piloto. Las detecciones a hasta 2 km y 24 horas se enlazan en posibles focos dentro del período.")}</p>
        <p>{t("El lapso mide el tiempo entre la primera y la última detección del foco. La cobertura del satélite y los límites del período condicionan el valor. Las provincias usan los límites Eurostat/GISCO NUTS 2024.")}</p>
      </details>
    </section>
  );
}
