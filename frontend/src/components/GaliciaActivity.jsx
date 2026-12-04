import { useState } from "react";

const count = new Intl.NumberFormat("es-ES");
const average = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1 });
const dateFormat = new Intl.DateTimeFormat("es-ES", {
  dateStyle: "long", timeZone: "UTC",
});
const utcDate = (day) => new Date(day + "T00:00:00Z");

export function GaliciaActivity({ overall, days }) {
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
          <h2 id="activity-title">Actividad observada</h2>
          <p>VIIRS S-NPP · {day ? "Consulta por fecha" :
            dateFormat.formatRange(utcDate(overall.start), utcDate(overall.end))}</p>
        </div>
        <form className="galicia-calendar" onSubmit={(event) => {
          event.preventDefault();
          setDay(new FormData(event.currentTarget).get("date"));
        }}>
          <label className="galicia-control">
            Buscar por fecha
            <input type="date" name="date" min={overall.start} max={overall.end} required />
          </label>
          <button type="submit">Buscar</button>
          {day && <button type="reset" onClick={() => setDay("")}>Todo el histórico</button>}
        </form>
      </header>

      {period ? <>
        <dl className="galicia-metrics">
          <div><dt>Detecciones térmicas</dt><dd>{count.format(period.detections)}</dd></div>
          <div><dt>Posibles focos</dt><dd>{count.format(period.clusters)}</dd></div>
          {!day && <div><dt>Detecciones por día</dt><dd>{average.format(period.detections_per_day)}</dd></div>}
          <div>
            <dt>Lapso medio observado</dt>
            <dd>{period.mean_span_hours == null ? "Sin datos" : average.format(period.mean_span_hours) + " h"}</dd>
            <small>{count.format(period.clusters_with_span)} focos vistos en más de un instante</small>
          </div>
        </dl>

        <div>
          <h3>Detecciones por provincia</h3>
          <p>{leading.length ? "Mayor recuento: " + leading.map(({ name }) => name).join(" y ") : "Sin detecciones asignadas"}</p>
          <ul className="galicia-ranking">
            {ranked.filter(({ name, detections }) => name !== "Sin asignar" || detections > 0).map(({ name, detections }) => (
              <li key={name}>
                <span>{name}</span><strong>{count.format(detections)}</strong>
                <span aria-hidden="true" className="galicia-ranking-track">
                  <i style={{ width: (detections / Math.max(1, ranked[0]?.detections ?? 0) * 100) + "%" }} />
                </span>
              </li>
            ))}
          </ul>
        </div>
      </> : <p role="status">La fecha elegida queda fuera del histórico disponible.</p>}

      <details className="galicia-details">
        <summary>Cómo se calculan los indicadores</summary>
        <p>Detecciones VIIRS de confianza nominal o alta tras el filtrado de recurrencias del piloto. Las detecciones a hasta 2 km y 24 horas se enlazan en posibles focos dentro del período.</p>
        <p>El lapso mide el tiempo entre la primera y la última detección del foco. La cobertura del satélite y los límites del período condicionan el valor. Las provincias usan los límites Eurostat/GISCO NUTS 2024.</p>
      </details>
    </section>
  );
}
