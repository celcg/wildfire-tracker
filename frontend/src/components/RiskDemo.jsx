import { GALICIA_WEATHER_PREVIEW } from "../config/galiciaPreview.js";
import { LanguageSelector } from "./LanguageSelector";
import { getLocale, t, useLanguage } from "../services/i18n";
import { useEffect, useState } from "react";
import { GeoJSON, MapContainer, TileLayer, useMap } from "react-leaflet";
import { formatLongDate } from "../domain/firePresentation";
import { GaliciaActivity } from "./GaliciaActivity";
import { MapControls } from "./MapControls";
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
const localDate = new Intl.DateTimeFormat("en-CA", {
  year: "numeric", month: "2-digit", day: "2-digit", timeZone: "Europe/Madrid",
});
const bounds = [[41.81, -9.34], [43.84, -6.73]];

function dateInGalicia(offset) {
  const parts = Object.fromEntries(localDate.formatToParts(new Date()).map(({ type, value }) => [type, value]));
  return new Date(Date.UTC(+parts.year, +parts.month - 1, +parts.day + offset)).toISOString().slice(0, 10);
}

async function readJson(path, signal) {
  const response = await fetch(path, { signal });
  // Hosting answers unknown static paths with index.html and status 200.
  const missingFile = path.startsWith("/galicia-data/") && response.headers.get("content-type")?.includes("text/html");
  if (response.status === 404 || missingFile) return null;
  if (!response.ok) throw new Error("No se pudo cargar el artefacto");
  return response.json();
}

async function readPublishedForecast(signal) {
  let failed = false;
  let tomorrowFailed = false;
  for (const offset of [1, 0]) {
    const target = dateInGalicia(offset);
    for (const path of ["/galicia-weather?day=" + target, "/galicia-data/" + target + ".geojson"]) {
      const data = await readJson(path, signal).catch(() => false);
      if (signal.aborted) return {};
      if (data?.target_date === target && data.mode === PROSPECTIVE &&
          data.forecast_scope === "weather_only" && data.features?.length) return { data, failed, tomorrowFailed };
      if (data !== null) failed = true;
    }
    if (offset) tomorrowFailed = failed;
  }
  return { data: null, failed };
}

async function readLocalForecast(signal) {
  const params = new URLSearchParams({ mode: PROSPECTIVE, day: dateInGalicia(1) });
  const data = await readJson("/api/risk-demo?" + params, signal).catch(() => false);
  return data?.mode === PROSPECTIVE ? { data, failed: false } : { data: null, failed: data !== null };
}

// ISO dates sort as text; the run time separates two forecasts for the same day.
const forecastVersion = (forecast) => forecast.target_date + (forecast.forecast_run_utc ?? "");

function moveInsideMap(tooltip) {
  const element = tooltip.getElement();
  element.style.translate = "";
  const map = element.closest(".leaflet-container");
  const box = element.getBoundingClientRect();
  const frame = map.getBoundingClientRect();
  const zoom = map.querySelector(".leaflet-control-zoom").getBoundingClientRect();
  const bottom = map.querySelector(".leaflet-control-attribution").getBoundingClientRect().top;
  const top = Math.max(frame.top, Math.min(box.top, bottom - box.height));
  let left = Math.max(frame.left, Math.min(box.left, frame.right - box.width));
  if (top < zoom.bottom && left < zoom.right) left = zoom.right;
  const moved = left !== box.left || top !== box.top;
  if (moved) element.style.translate = `${left - box.left}px ${top - box.top}px`;
  element.classList.toggle("is-moved", moved);
}

/** Leaflet does not keep a tooltip inside the map, which cuts it on small screens. */
function KeepTooltipVisible() {
  const map = useMap();
  useEffect(() => {
    let current;
    const onOpen = ({ tooltip }) => {
      // After a drag Leaflet can leave the tooltips of other cells open.
      if (current !== tooltip) current?.close();
      current = tooltip;
      moveInsideMap(current);
    };
    const onMove = () => { if (current?.isOpen()) moveInsideMap(current); };
    map.on("tooltipopen", onOpen);
    map.on("moveend", onMove);
    return () => {
      map.off("tooltipopen", onOpen);
      map.off("moveend", onMove);
    };
  }, [map]);
  return null;
}

function FitGalicia() {
  const map = useMap();
  useEffect(() => {
    map.fitBounds(bounds, { padding: [12, 12] });
  }, [map]);
  return null;
}

export function RiskDemo({ onNavigate }) {
  const language = useLanguage();
  const locale = getLocale();
  const percent = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 3 });
  const formatProbability = (value) => value > 0 && value < 0.00001 ? "< " + percent.format(0.00001) : percent.format(value);
  const temperature = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
  const [, setToday] = useState(() => dateInGalicia(0));
  const [view, setView] = useState("temperature");
  const [forecast, setForecast] = useState(null);
  const [problem, setProblem] = useState(null);
  const [activity, setActivity] = useState(null);

  useEffect(() => {
    const page = new AbortController();
    let shown = null;
    let request = null;
    let requestedAt;
    let requestedOn;
    const refresh = async () => {
      // A newer refresh cancels the older one, so a late answer changes nothing.
      request?.abort();
      const current = request = new AbortController();
      requestedAt = Date.now();
      requestedOn = dateInGalicia(0);
      const { data, failed, tomorrowFailed } =
        await (GALICIA_WEATHER_PREVIEW ? readPublishedForecast : readLocalForecast)(current.signal);
      if (current.signal.aborted) return;
      request = null;
      const replace = data && (!shown || forecastVersion(data) >= forecastVersion(shown));
      if (replace) shown = data;
      setForecast(shown ?? false);
      if (replace) setProblem(tomorrowFailed ? "No se pudo cargar la previsión de mañana" : null);
      else if (!failed) setProblem(null);
      else setProblem(shown ? "No se pudo actualizar la previsión. Se mantiene la última cargada." : "No se pudo cargar la previsión");
    };
    const update = (returning) => {
      const today = dateInGalicia(0);
      setToday(today);
      if (!GALICIA_WEATHER_PREVIEW || document.hidden) return;
      const due = today !== requestedOn || Date.now() - requestedAt >= 900_000;
      if (due || (returning && !request)) void refresh();
    };
    const onReturn = () => update(true);
    void refresh();
    // Comparing the date every second stays right across DST changes and after sleep.
    const clock = window.setInterval(() => update(false), 1000);
    document.addEventListener("visibilitychange", onReturn);
    window.addEventListener("pageshow", onReturn);
    const activityPath = GALICIA_WEATHER_PREVIEW
      ? "/galicia-data/activity.json" : "/api/risk-demo/activity";
    readJson(activityPath, page.signal)
      .then((data) => { if (!page.signal.aborted) setActivity(data ?? false); })
      .catch(() => { if (!page.signal.aborted) setActivity(false); });
    return () => {
      page.abort();
      request?.abort();
      window.clearInterval(clock);
      document.removeEventListener("visibilitychange", onReturn);
      window.removeEventListener("pageshow", onReturn);
    };
  }, []);

  const tomorrow = dateInGalicia(1);
  const day = forecast?.target_date ?? tomorrow;
  const forecastTitle = day === tomorrow ? "Previsión de mañana"
    : day === dateInGalicia(0) ? "Previsión de hoy" : "Última previsión disponible";

  const probabilityAvailable = Boolean(!GALICIA_WEATHER_PREVIEW && forecast && forecast.forecast_scope !== "weather_only" &&
    forecast.features.length && forecast.features.every(({ properties }) => Number.isFinite(properties.probability)));
  const activeView = probabilityAvailable ? view : "temperature";
  const weather = activeView === "temperature";
  const layer = VIEWS[activeView];
  const highest = !weather && forecast?.features.length
    ? Math.max(...forecast.features.map(({ properties }) => properties.probability)) : null;
  const mapStatus = forecast
    ? forecast.features.length + t(" zonas del mapa (cuadrícula H3)") +
      (problem ? ". " + t(problem) : "")
    : forecast === null ? t("Cargando la previsión…")
      : t(problem ?? "La previsión de mañana todavía no está disponible");

  return (
    <main className="risk-demo" lang={language}>
      <div className="galicia-shell">
        <nav className="galicia-nav" aria-label={t("Navigation")}>
          <a className="galicia-brand" href="/" onClick={onNavigate}><svg viewBox="0 0 24 28" aria-hidden="true"><path d="M14 1c2 6-4 8-2 12 2 3 4 1 4-2 5 5 7 9 4 13-4 6-15 4-16-2C3 15 11 11 14 1Z" /></svg>Wildfire Tracker</a>
          <div className="galicia-nav-actions">
            <a href="#forecast-title">{t(forecastTitle)}</a>
            <LanguageSelector />
          </div>
        </nav>
        <header className="galicia-heading">
          <h1>{t("Galicia")}<span aria-hidden="true">.</span></h1>
          <p>{t("Actividad térmica observada")}<br />{t("y previsión por celda")}</p>
          <small>{t("© EuroGeographics para los límites administrativos")}</small>
        </header>

        {activity?.periods?.length && activity.days ? <GaliciaActivity overall={activity.periods[0]} days={activity.days} /> :
          <section className="galicia-activity" aria-labelledby="activity-title">
            <h2 id="activity-title">{t("Actividad observada")}</h2>
            <p role="status">{activity === null ? t("Cargando el histórico…") : t("Histórico de actividad no disponible")}</p>
          </section>}

        <section className="galicia-outlook" aria-labelledby="forecast-title">
          <header className="galicia-section-head">
            <div>
              <h2 id="forecast-title">{t(forecastTitle)}</h2>
              <p><time dateTime={day}>{formatLongDate(new Date(day + "T00:00:00Z"), locale)}</time></p>
            </div>
          </header>
          <div className="galicia-forecast">
            <div className="galicia-map-panel">
              <MapContainer bounds={bounds} zoomControl={false} zoomSnap={0.25} className="risk-demo__map"
                aria-label={t(layer.heading) + t(" por celda en Galicia")}>
                <FitGalicia />
                <MapControls />
                <KeepTooltipVisible />
                <TileLayer
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                />
                {forecast && <GeoJSON key={activeView + forecastVersion(forecast) + language} data={forecast} style={({ properties }) => {
                  const value = weather ? properties.temperature_max : properties.probability;
                  const band = layer.thresholds.filter((edge) => value >= edge).length;
                  return { color: "#fcf7ed", weight: 0.9, fillOpacity: 0.82, fillColor: layer.colors[band] };
                }} onEachFeature={({ properties }, cell) => {
                  cell.bindTooltip(weather
                    ? [
                        temperature.format(properties.temperature_max) + " °C",
                        t("humedad mín.") + " " + temperature.format(properties.humidity_min) + " %",
                        t("lluvia") + " " + temperature.format(properties.rain_sum) + " mm",
                        t("viento máx.") + " " + temperature.format(properties.wind_max) + " m/s",
                      ].join("<br>")
                    : formatProbability(properties.probability));
                }} />}
              </MapContainer>
              <ul className="risk-demo__legend" aria-label={t("Escala de ") + t(layer.heading).toLowerCase()}>
                {layer.legend.map((label, i) => <li key={label}>
                  <i aria-hidden="true" style={{ backgroundColor: layer.colors[i] }} />{label}
                </li>)}
              </ul>
              <small>{t("© EuroGeographics para los límites administrativos")} · <a href="https://open-meteo.com/">Open-Meteo</a> (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>)</small>
            </div>
            <div className="galicia-map-info">
              <h3>{t(layer.heading)}</h3>
              <p>{weather ? t("Temperatura máxima prevista por celda.") :
                t("Probabilidad experimental de alguna detección VIIRS por zona durante el día indicado.")}</p>
              {probabilityAvailable && <label className="galicia-control">{t("Capa del mapa")}<select value={activeView} onChange={(event) => setView(event.target.value)}>
                  {Object.entries(VIEWS).map(([key, { heading }]) => <option value={key} key={key}>{t(heading)}</option>)}
                </select>
              </label>}
              {forecast && !probabilityAvailable && <p className="galicia-probability-note">{t("La estimación de detecciones sigue en fase experimental.")}</p>}
              <div className="galicia-map-readout">
                {highest !== null && <p><strong>{formatProbability(highest)}</strong>{t("Probabilidad máxima estimada")}</p>}
                {forecast?.forecast_run_utc && <p>{t("Modelo meteorológico ECMWF IFS")}<br />
                  {t("Hora de inicio del cálculo")} · <time dateTime={forecast.forecast_run_utc}>
                    {forecast.forecast_run_utc.slice(0, 16).replace("T", " ")} UTC
                  </time>
                </p>}
                <p role="status">{mapStatus}</p>
              </div>
            </div>
          </div>
        </section>
        <footer className="galicia-footer"><a href="/" onClick={onNavigate}>{t("Volver al mapa de la península")}</a><p>{t("Observaciones por satélite. No son partes de incendios confirmados.")}</p></footer>
      </div>
    </main>
  );
}
