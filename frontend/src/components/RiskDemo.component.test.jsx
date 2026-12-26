import { act, fireEvent, render, screen } from "@testing-library/react";
import { setLanguage } from "../services/i18n";
import { RiskDemo } from "./RiskDemo";

vi.mock("../config/galiciaPreview.js", () => ({ GALICIA_WEATHER_PREVIEW: true }));

vi.mock("react-leaflet", async () => {
  const React = await import("react");
  const map = { fitBounds: () => {} };
  return {
    // Like Leaflet, build the cells only once per mounted layer.
    GeoJSON: ({ data, onEachFeature }) => {
      const [tooltips] = React.useState(() => data.features.map((feature) => {
        let text;
        onEachFeature(feature, { bindTooltip: (content) => { text = content; } });
        return text;
      }));
      return <div data-testid="forecast-layer">{tooltips.join()}</div>;
    },
    MapContainer: ({ children }) => <div>{children}</div>,
    TileLayer: () => null,
    useMap: () => map,
  };
});

const TODAY = "2026-07-10";
const TOMORROW = "2026-07-11";
const REFRESH = 900_000;
const RETAINED = "1 zonas del mapa (cuadrícula H3). No se pudo actualizar la previsión. Se mantiene la última cargada.";
const NOT_PUBLISHED = "La previsión de mañana todavía no está disponible";
const NOT_LOADED = "No se pudo cargar la previsión";

const forecastFor = (day, temperature = 30, run = "2026-07-10T00:00:00Z") => Response.json({
  type: "FeatureCollection", mode: "prospective_experimental", forecast_scope: "weather_only",
  target_date: day, forecast_run_utc: run,
  features: [{ properties: { temperature_max: temperature, humidity_min: 40, rain_sum: 0, wind_max: 5 } }],
});
const notFound = () => new Response(null, { status: 404 });
const serverError = () => new Response(null, { status: 503 });
const indexPage = () => new Response("<!doctype html>", { headers: { "content-type": "text/html; charset=utf-8" } });
const networkError = () => { throw new TypeError("Failed to fetch"); };

// Answers by requested day; the static fallback behaves like Firebase Hosting.
let weather;
let fallback;
const advance = (ms) => act(() => vi.advanceTimersByTimeAsync(ms));
const open = async () => { render(<RiskDemo />); await advance(0); };
const heading = () => screen.getByRole("heading", { level: 2, name: /previsión/i }).textContent;
const shownDate = () => document.querySelector(".galicia-outlook header time").dateTime;
const status = () => document.querySelector(".galicia-map-readout [role=status]").textContent;

beforeEach(() => {
  setLanguage("es");
  vi.useFakeTimers({ now: new Date("2026-07-10T10:00:00Z") });
  weather = notFound;
  fallback = indexPage;
  vi.stubGlobal("fetch", vi.fn(async (path) => {
    if (path === "/galicia-data/activity.json") return notFound();
    return path.startsWith("/galicia-weather?day=") ? weather(path.slice(-10)) : fallback(path.slice(14, 24));
  }));
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test.each([["network error", networkError], ["5xx", serverError]])(
  "a refresh with a %s keeps the forecast on screen with its date", async (_, failure) => {
    weather = forecastFor;
    await open();
    expect(status()).toBe("1 zonas del mapa (cuadrícula H3)");

    weather = failure;
    await advance(REFRESH);
    expect(screen.getByTestId("forecast-layer")).toHaveTextContent("30 °C");
    expect(heading()).toBe("Previsión de mañana");
    expect(shownDate()).toBe(TOMORROW);
    expect(status()).toBe(RETAINED);
  });

test("a refresh that finds nothing, or only an older day, keeps the forecast without an error", async () => {
  weather = forecastFor;
  await open();

  for (const answer of [notFound, (day) => day === TODAY ? forecastFor(day, 20) : notFound()]) {
    weather = answer;
    await advance(REFRESH);
    expect(screen.getByTestId("forecast-layer")).toHaveTextContent("30 °C");
    expect(shownDate()).toBe(TOMORROW);
    expect(status()).toBe("1 zonas del mapa (cuadrícula H3)");
  }
});

test("a later successful refresh replaces the retained forecast and clears the message", async () => {
  weather = forecastFor;
  await open();
  weather = networkError;
  await advance(REFRESH);
  expect(status()).toBe(RETAINED);

  weather = (day) => forecastFor(day, 35, "2026-07-10T12:00:00Z");
  await advance(REFRESH);
  expect(screen.getByTestId("forecast-layer")).toHaveTextContent("35 °C");
  expect(shownDate()).toBe(TOMORROW);
  expect(status()).toBe("1 zonas del mapa (cuadrícula H3)");
});

test.each([["404", notFound], ["the Hosting index page", indexPage]])(
  "a first load answered with 404 and %s says the forecast is not published yet", async (_, answer) => {
    fallback = answer;
    await open();
    expect(status()).toBe(NOT_PUBLISHED);
    expect(screen.queryByTestId("forecast-layer")).not.toBeInTheDocument();
  });

test.each([
  ["a network error", networkError],
  ["a 5xx", serverError],
  ["malformed data", () => new Response("{")],
  ["the wrong forecast scope", (day) => Response.json({ target_date: day, mode: "prospective_experimental", features: [{}] })],
])("a first load with %s says the forecast could not be loaded", async (_, failure) => {
  weather = failure;
  await open();
  expect(status()).toBe(NOT_LOADED);
  expect(screen.queryByTestId("forecast-layer")).not.toBeInTheDocument();
});

test("the heading follows the Madrid date while a retained forecast crosses midnight", async () => {
  vi.setSystemTime(new Date("2026-07-10T21:58:00Z")); // 23:58 in Madrid
  weather = forecastFor;
  await open();
  expect(heading()).toBe("Previsión de mañana");

  weather = networkError;
  await advance(3 * 60_000);
  expect(heading()).toBe("Previsión de hoy");
  expect(shownDate()).toBe(TOMORROW);

  await advance(24 * 3_600_000);
  expect(heading()).toBe("Última previsión disponible");
  expect(shownDate()).toBe(TOMORROW);
  expect(status()).toBe(RETAINED);
});

test("today's forecast is shown when tomorrow's is not published", async () => {
  weather = (day) => day === TODAY ? forecastFor(day) : notFound();
  await open();
  expect(heading()).toBe("Previsión de hoy");
  expect(shownDate()).toBe(TODAY);
  const days = fetch.mock.calls.map(([path]) => path).filter((path) => path.startsWith("/galicia-weather"));
  expect(days).toEqual(["/galicia-weather?day=" + TOMORROW, "/galicia-weather?day=" + TODAY]);
});

test("the map tooltip changes with the language", async () => {
  weather = forecastFor;
  await open();
  const layer = () => screen.getByTestId("forecast-layer").textContent;
  expect(layer()).toBe("30 °C · humedad mín. 40 % · lluvia 0 mm · viento máx. 5 m/s");
  const selector = screen.getByLabelText("Idioma / Lingua / Language");
  fireEvent.change(selector, { target: { value: "gl" } });
  expect(layer()).toBe("30 °C · humidade mín. 40 % · chuvia 0 mm · vento máx. 5 m/s");
  fireEvent.change(selector, { target: { value: "en" } });
  expect(layer()).toBe("30 °C · min. humidity 40 % · rain 0 mm · max. wind 5 m/s");
});
