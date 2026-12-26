import { GALICIA_WEATHER_PREVIEW } from "../config/galiciaPreview.js";
import { LanguageSelector } from "./LanguageSelector";
import { getLocale, t, useLanguage } from "../services/i18n";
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
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("No se pudo cargar el artefacto");
  return response.json();
}

async function readPublishedForecast(signal) {
  for (const offset of [1, 0]) {
    const target = dateInGalicia(offset);
    for (const path of ["/galicia-weather?day=" + target, "/galicia-data/" + target + ".geojson"]) {
      const data = await readJson(path, signal).catch(() => null);
      if (signal.aborted) return false;
      if (data?.target_date === target && data.mode === PROSPECTIVE &&
          data.forecast_scope === "weather_only" && data.features?.length) return data;
    }
  }
  return false;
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
  const displayDate = new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "Europe/Madrid" });
  const [tomorrow, setTomorrow] = useState(() => dateInGalicia(1));
  const [view, setView] = useState("temperature");
  const [forecast, setForecast] = useState(null);
  const [activity, setActivity] = useState(null);

  useEffect(() => {
    const request = new AbortController();
    const refresh = async () => {
      const target = dateInGalicia(1);
      const params = new URLSearchParams({ mode: PROSPECTIVE, day: target });
      const data = GALICIA_WEATHER_PREVIEW
        ? await readPublishedForecast(request.signal)
        : await readJson("/api/risk-demo?" + params, request.signal).catch(() => null);
      if (request.signal.aborted) return;
      setTomorrow(target);
      setForecast(data && data.mode === PROSPECTIVE ? data : false);
    };
    void refresh();
    const timer = GALICIA_WEATHER_PREVIEW
      ? window.setInterval(() => { if (!document.hidden) void refresh(); }, 900_000)
      : undefined;
    const activityPath = GALICIA_WEATHER_PREVIEW
      ? "/galicia-data/activity.json" : "/api/risk-demo/activity";
    readJson(activityPath, request.signal)
      .then((data) => { if (!request.signal.aborted) setActivity(data ?? false); })
      .catch(() => { if (!request.signal.aborted) setActivity(false); });
    return () => {
      request.abort();
      window.clearInterval(timer);
    };
  }, []);

  const day = forecast?.target_date ?? tomorrow;
  const forecastTitle = day === tomorrow ? "Previsión de mañana" : "Previsión de hoy";

  const probabilityAvailable = Boolean(!GALICIA_WEATHER_PREVIEW && forecast && forecast.forecast_scope !== "weather_only" &&
    forecast.features.length && forecast.features.every(({ properties }) => Number.isFinite(properties.probability)));
  const activeView = probabilityAvailable ? view : "temperature";
  const weather = activeView === "temperature";
  const layer = VIEWS[activeView];
  const highest = !weather && forecast?.features.length
    ? Math.max(...forecast.features.map(({ properties }) => properties.probability)) : null;
  const mapStatus = forecast
    ? forecast.features.length + t(" zonas del mapa (cuadrícula H3)")
    : forecast === false ? t("La previsión de mañana todavía no está disponible") : t("Cargando la previsión…");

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
            <p role="status">{activity === null ? t("Cargando el histórico…") : t("Histórico de actividad no disponible en esta instalación local")}</p>
          </section>}

        <section className="galicia-outlook" aria-labelledby="forecast-title">
          <header className="galicia-section-head">
            <div>
              <h2 id="forecast-title">{t(forecastTitle)}</h2>
              <p><time dateTime={day}>{displayDate.format(new Date(day + "T12:00:00Z"))}</time></p>
            </div>
          </header>
          <div className="galicia-forecast">
            <div className="galicia-map-panel">
              <MapContainer bounds={bounds} zoomSnap={0.25} className="risk-demo__map"
                aria-label={t(layer.heading) + t(" por celda en Galicia")}>
                <FitGalicia />
                <TileLayer
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                />
                {forecast && <GeoJSON key={activeView + day} data={forecast} style={({ properties }) => {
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
