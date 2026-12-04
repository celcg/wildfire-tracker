import { useEffect, useState } from "react";
import { GeoJSON, MapContainer, TileLayer, useMap } from "react-leaflet";
import { GaliciaActivity } from "./GaliciaActivity";
import "leaflet/dist/leaflet.css";
import "./RiskDemo.css";

const VIEWS = {
  detection: {
    heading: "Probabilidad de detección",
    colors: ["#eed7ad", "#df9a52", "#aa512e", "#6e221c"],
    thresholds: [0.0005, 0.001, 0.002],
    legend: ["< 0,05 %", "0,05–0,1 %", "0,1–0,2 %", "≥ 0,2 %"],
  },
  temperature: {
    heading: "Temperatura máxima",
    colors: ["#d9e8e8", "#8db7bd", "#437780", "#224750"],
    thresholds: [11, 13, 15],
    legend: ["< 11 °C", "11–13 °C", "13–15 °C", "≥ 15 °C"],
  },
};
const PROSPECTIVE = "prospective_experimental";
const percent = new Intl.NumberFormat("es-ES", { style: "percent", maximumFractionDigits: 3 });
const formatProbability = (value) => value > 0 && value < 0.00001 ? "< 0,001 %" : percent.format(value);
const temperature = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1 });
const displayDate = new Intl.DateTimeFormat("es-ES", {
  dateStyle: "long", timeZone: "Europe/Madrid",
});
const localDate = new Intl.DateTimeFormat("en-CA", {
  year: "numeric", month: "2-digit", day: "2-digit", timeZone: "Europe/Madrid",
});
const bounds = [[41.81, -9.34], [43.84, -6.73]];

function tomorrowInGalicia() {
  const parts = Object.fromEntries(localDate.formatToParts(new Date()).map(({ type, value }) => [type, value]));
  return new Date(Date.UTC(+parts.year, +parts.month - 1, +parts.day + 1)).toISOString().slice(0, 10);
}

async function readJson(path, signal) {
  const response = await fetch(path, { signal, cache: "no-store" });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("No se pudo cargar el artefacto");
  return response.json();
}

function FitGalicia() {
  const map = useMap();
  useEffect(() => {
    map.fitBounds(bounds, { padding: [12, 12] });
  }, [map]);
  return null;
}

export function RiskDemo() {
  const [day] = useState(tomorrowInGalicia);
  const [view, setView] = useState("detection");
  const [forecast, setForecast] = useState(null);
  const [activity, setActivity] = useState(null);

  useEffect(() => {
    const request = new AbortController();
    const params = new URLSearchParams({ mode: PROSPECTIVE, day });
    readJson("/api/risk-demo?" + params, request.signal)
      .then((data) => {
        if (!request.signal.aborted) {
          setForecast(data?.target_date === day && data.mode === PROSPECTIVE ? data : false);
        }
      })
      .catch(() => { if (!request.signal.aborted) setForecast(false); });
    readJson("/api/risk-demo/activity", request.signal)
      .then((data) => { if (!request.signal.aborted) setActivity(data ?? false); })
      .catch(() => { if (!request.signal.aborted) setActivity(false); });
    return () => request.abort();
  }, [day]);

  const weather = view === "temperature";
  const layer = VIEWS[view];
  const highest = !weather && forecast?.features.length
    ? Math.max(...forecast.features.map(({ properties }) => properties.probability)) : null;
  const mapStatus = forecast
    ? forecast.features.length + " celdas H3"
    : forecast === false ? "La previsión de mañana todavía no está disponible" : "Cargando la previsión…";

  return (
    <main className="risk-demo" lang="es">
      <div className="galicia-shell">
        <nav className="galicia-nav" aria-label="Navegación">
          <a href="/">Wildfire Tracker</a>
          <a href="#forecast-title">Previsión de mañana</a>
        </nav>
        <header className="galicia-heading">
          <h1>Galicia</h1>
          <p>Actividad térmica observada y previsión por celda</p>
        </header>

        {activity?.periods?.length && activity.days ? <GaliciaActivity overall={activity.periods[0]} days={activity.days} /> :
          <section className="galicia-activity" aria-labelledby="activity-title">
            <h2 id="activity-title">Actividad observada</h2>
            <p role="status">{activity === null ? "Cargando el histórico…" : "Histórico de actividad no disponible en esta instalación local"}</p>
          </section>}

        <section className="galicia-outlook" aria-labelledby="forecast-title">
          <header className="galicia-section-head">
            <div>
              <h2 id="forecast-title">Previsión de mañana</h2>
              <p><time dateTime={day}>{displayDate.format(new Date(day + "T12:00:00Z"))}</time></p>
            </div>
          </header>
          <div className="galicia-forecast">
            <div className="galicia-map-panel">
              <MapContainer bounds={bounds} zoomSnap={0.25} className="risk-demo__map"
                aria-label={layer.heading + " por celda en Galicia"}>
                <FitGalicia />
                <TileLayer
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                />
                {forecast && <GeoJSON key={view + day} data={forecast} style={({ properties }) => {
                  const value = weather ? properties.temperature_max : properties.probability;
                  const band = layer.thresholds.filter((edge) => value >= edge).length;
                  return { color: "#fcf7ed", weight: 0.9, fillOpacity: 0.82, fillColor: layer.colors[band] };
                }} onEachFeature={({ properties }, cell) => {
                  cell.bindTooltip(weather
                    ? temperature.format(properties.temperature_max) + " °C · humedad mín. " +
                      temperature.format(properties.humidity_min) + " % · lluvia " +
                      temperature.format(properties.rain_sum) + " mm · viento máx. " +
                      temperature.format(properties.wind_max) + " m/s"
                    : formatProbability(properties.probability));
                }} />}
              </MapContainer>
              <ul className="risk-demo__legend" aria-label={"Escala de " + layer.heading.toLowerCase()}>
                {layer.legend.map((label, i) => <li key={label}>
                  <i aria-hidden="true" style={{ backgroundColor: layer.colors[i] }} />{label}
                </li>)}
              </ul>
            </div>
            <div className="galicia-map-info">
              <h3>{layer.heading}</h3>
              <p>{weather ? "Temperatura máxima prevista por celda." :
                "Probabilidad experimental de alguna detección VIIRS por celda. La estimación usa pronóstico y calendario. Falta validar el modelo en invierno."}</p>
              <label className="galicia-control">
                Capa del mapa
                <select value={view} onChange={(event) => setView(event.target.value)}>
                  {Object.entries(VIEWS).map(([key, { heading }]) => <option value={key} key={key}>{heading}</option>)}
                </select>
              </label>
              <div className="galicia-map-readout">
                {highest !== null && <p><strong>{formatProbability(highest)}</strong>Probabilidad máxima estimada</p>}
                {forecast?.forecast_run_utc && <p>ECMWF IFS · {forecast.forecast_run_utc.slice(0, 16).replace("T", " ")} UTC</p>}
                <p role="status">{mapStatus}</p>
              </div>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
