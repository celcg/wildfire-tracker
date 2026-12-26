import { setLanguage } from "../services/i18n";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRef, useState } from "react";
import { DataExplorer } from "./DataExplorer";
import { FireMap } from "./FireMap";

const mapMocks = vi.hoisted(() => ({
  flyTo: vi.fn(),
  getZoom: vi.fn(() => 5),
  map: null,
  openPopup: vi.fn(),
  updatePopup: vi.fn(),
}));

vi.mock("react-leaflet", async () => {
  const React = await import("react");
  const { Evented } = await import("leaflet");
  const Layer = React.forwardRef(function Layer(
    { center, children, eventHandlers, pathOptions },
    ref,
  ) {
    const [popup] = React.useState(() => ({ center, update: mapMocks.updatePopup }));
    React.useImperativeHandle(ref, () => ({
      getPopup: () => popup,
      openPopup: () => mapMocks.openPopup(popup),
    }));
    return (
      <button
        aria-label="map result"
        data-weight={pathOptions?.weight}
        onClick={eventHandlers?.click}
        type="button"
      >
        {children}
      </button>
    );
  });
  const { flyTo, getZoom } = mapMocks;
  const map = Object.assign(new Evented(), { flyTo, getZoom });
  mapMocks.map = map;
  return {
    CircleMarker: Layer,
    MapContainer: ({
      bounds,
      children,
      className,
      minZoom,
      tabIndex,
    }) => (
      <div
        className={className}
        data-bounds={JSON.stringify(bounds)}
        data-min-zoom={minZoom}
        data-testid="fire-map"
        tabIndex={tabIndex}
      >
        {children}
      </div>
    ),
    Polygon: Layer,
    Popup: ({ children }) => <div>{children}</div>,
    TileLayer: () => null,
    Tooltip: ({ children }) => <span>{children}</span>,
    useMap: () => map,
  };
});

vi.mock("./MapControls", () => ({ MapControls: () => null }));

const fire = {
  latitude: 42.1,
  longitude: -8.6,
  confidence: "n",
  acq_date: "2026-09-23",
  acq_time: "1015",
  satellite: "Suomi NPP",
  frp: 8,
};

const fires = [fire];
const otherFire = { ...fire, latitude: 40.3 };
const twoFires = [fire, otherFire];
const incidents = [];

function Harness({ fires: records = fires }) {
  const [selectedKey, setSelectedKey] = useState(null);
  const [focusRequest, setFocusRequest] = useState(0);
  const [mapNavigationRequest, setMapNavigationRequest] = useState(0);
  const mapFocusRef = useRef(null);
  const selectedResultRef = useRef(null);
  const showOnMap = (key) => {
    setSelectedKey(key);
    setMapNavigationRequest((request) => request + 1);
    mapFocusRef.current?.focus();
  };
  return (
    <>
      <FireMap
        fires={records}
        hasError={false}
        incidents={incidents}
        layer="detections"
        loading={false}
        mapFocusRef={mapFocusRef}
        mapNavigationRequest={mapNavigationRequest}
        onReturnToResult={() => setFocusRequest((request) => request + 1)}
        onSelect={setSelectedKey}
        observationWindow="Last 24 hours"
        selectedKey={selectedKey}
      />
      <DataExplorer
        fires={records}
        focusRequest={focusRequest}
        incidents={incidents}
        layer="detections"
        onShowOnMap={showOnMap}
        selectedKey={selectedKey}
        selectedResultRef={selectedResultRef}
      />
    </>
  );
}

test("show on map can navigate repeatedly without clearing the selection", async () => {
  const user = userEvent.setup();
  render(<Harness />);

  await user.click(screen.getByRole("button", { name: "Show on map" }));
  await waitFor(() =>
    expect(mapMocks.flyTo).toHaveBeenCalledWith([42.1, -8.6], 9, {
      duration: 0.55,
    }),
  );
  expect(mapMocks.openPopup).not.toHaveBeenCalled();
  mapMocks.map.fire("zoomend");
  expect(mapMocks.openPopup).toHaveBeenCalledOnce();
  expect(mapMocks.updatePopup).toHaveBeenCalledOnce();
  const mapRegion = screen.getByLabelText(
    "Map of satellite thermal detections",
  );
  expect(mapRegion).toHaveFocus();

  fireEvent.keyDown(mapRegion, { key: "Escape" });
  const selectedButton = screen.getByRole("button", {
    name: "Show on map again",
  });
  expect(selectedButton).toHaveFocus();

  await user.click(selectedButton);
  expect(mapRegion).toHaveFocus();
  expect(mapMocks.flyTo).toHaveBeenCalledTimes(2);
});

test.each(["button", "Escape"])("returning by %s reaches a record on page 2", async (method) => {
  const manyFires = Array.from({ length: 45 }, (_, index) => ({
    ...fire,
    latitude: 40 + index * 0.01,
  }));
  const { rerender } = render(<Harness fires={[]} />);
  rerender(<Harness fires={manyFires} />);

  await userEvent.click(screen.getAllByRole("button", { name: "map result" })[27]);
  if (method === "button") {
    await userEvent.click(screen.getByRole("button", { name: "Return to selected record" }));
  } else {
    fireEvent.keyDown(screen.getByTestId("fire-map"), { key: "Escape" });
  }
  expect(screen.getByRole("button", { name: "Show on map again" })).toHaveFocus();
  expect(screen.getByText(/40\.2700/)).toBeVisible();
});

const isWaiting = () =>
  ["zoomend", "dragstart", "zoomstart", "popupclose"].map((event) => mapMocks.map.listens(event));
const WAITING = [true, true, true, true];
const NOT_WAITING = [false, false, false, false];

async function showOnMap(index = 0) {
  await userEvent.click(screen.getAllByRole("button", { name: "Show on map" })[index]);
}

test.each(["dragstart", "zoomstart"])("a %s during the flight cancels the popup", async (event) => {
  render(<Harness />);
  await showOnMap();
  mapMocks.map.fire(event);
  mapMocks.map.fire("zoomend");
  expect(mapMocks.openPopup).not.toHaveBeenCalled();
});

test("a popup closed during the flight stays closed", async () => {
  render(<Harness />);
  await showOnMap();
  mapMocks.map.fire("zoomend");
  const [popup] = mapMocks.openPopup.mock.lastCall;

  await userEvent.click(screen.getByRole("button", { name: "Show on map again" }));
  mapMocks.map.fire("popupclose", { popup });
  mapMocks.map.fire("zoomend");
  expect(mapMocks.openPopup).toHaveBeenCalledOnce();
});

test("switching records during the flight opens only the new one", async () => {
  render(<Harness fires={twoFires} />);
  await showOnMap(0);
  mapMocks.map.fire("zoomend");
  const [firstPopup] = mapMocks.openPopup.mock.lastCall;
  await userEvent.click(screen.getByRole("button", { name: "Show on map again" }));

  await showOnMap(0);
  expect(isWaiting()).toEqual(WAITING);
  mapMocks.map.fire("popupclose", { popup: firstPopup });
  mapMocks.map.fire("zoomend");
  expect(mapMocks.openPopup).toHaveBeenCalledTimes(2);
  expect(mapMocks.openPopup.mock.lastCall[0].center).toEqual([40.3, -8.6]);
  expect(isWaiting()).toEqual(NOT_WAITING);
});

test("a new selection replaces the pending one", async () => {
  render(<Harness fires={twoFires} />);
  await showOnMap(0);
  // The first record now says "Show on map again", so index 0 is the second.
  await showOnMap(0);
  mapMocks.map.fire("zoomend");
  expect(mapMocks.openPopup).toHaveBeenCalledOnce();
  expect(mapMocks.openPopup.mock.lastCall[0].center).toEqual([40.3, -8.6]);
});

test("leaving the page during the flight removes its listeners", async () => {
  const { unmount } = render(<Harness />);
  await showOnMap();
  expect(isWaiting()).toEqual(WAITING);
  unmount();
  expect(isWaiting()).toEqual(NOT_WAITING);
});

test("map selection updates the list and Escape restores row focus", async () => {
  const user = userEvent.setup();
  render(<Harness />);

  await user.click(screen.getByRole("button", { name: "map result" }));
  const selectedButton = screen.getByRole("button", {
    name: "Show on map again",
  });
  expect(selectedButton).toHaveAttribute("aria-pressed", "true");

  fireEvent.keyDown(
    screen.getByLabelText("Map of satellite thermal detections"),
    { key: "Escape" },
  );
  expect(selectedButton).toHaveFocus();

  fireEvent.keyDown(selectedButton, { key: "Escape" });
  expect(
    screen.getByLabelText("Map of satellite thermal detections"),
  ).toHaveFocus();
});

test("map opens on the whole peninsula and allows a wider zoom", () => {
  render(<Harness />);

  const map = screen.getByTestId("fire-map");
  expect(map).toHaveAttribute("data-bounds", "[[36,-10],[44,4.5]]");
  expect(map).toHaveAttribute("data-min-zoom", "4");
});

// jsdom has no layout: each test decides whether the popup content overflows.
let contentHeight = 0;
beforeAll(() => {
  vi.stubGlobal("ResizeObserver", class {
    constructor(callback) { this.callback = callback; }
    observe(element) {
      Object.defineProperty(element, "scrollHeight", { value: contentHeight });
      this.callback();
    }
    disconnect() {}
  });
});
afterAll(() => vi.unstubAllGlobals());

beforeEach(() => {
  contentHeight = 0;
  vi.clearAllMocks();
  setLanguage("en");
});

const incident = {
  id: "incident-example",
  center: { latitude: 42.1, longitude: -8.6 },
  boundary: [
    { latitude: 42.1, longitude: -8.6 },
    { latitude: 42.11, longitude: -8.6 },
    { latitude: 42.1, longitude: -8.59 },
  ],
  detections: [],
  detection_count: 2,
  total_frp_mw: 60,
  maximum_frp_mw: null,
  first_detected_at: "2026-09-23T10:15:00Z",
  last_detected_at: "2026-09-23T10:15:00Z",
  duration_hours: 0,
  confidence: "low",
  trend: "increasing",
};

const mapProps = {
  hasError: false,
  loading: false,
  mapNavigationRequest: 0,
  observationWindow: "Last 24 hours",
  onReturnToResult: () => {},
  onSelect: () => {},
  selectedKey: null,
};

test("open detection popups follow the selected language", () => {
  render(<FireMap {...mapProps} fires={[{ ...fire, confidence: "l" }]} incidents={incidents} layer="detections" />);
  const popup = screen.getByRole("button", { name: "map result" });
  expect(popup).toHaveTextContent("Moderate thermal intensity");
  expect(popup).toHaveTextContent("23 September 2026 at 10:15 UTC");
  expect(popup).toHaveTextContent("Confidence (category)Low");
  expect(popup).toHaveTextContent("8.00 MW");

  act(() => setLanguage("es"));
  expect(popup).toHaveTextContent("Intensidad térmica moderada");
  expect(popup).toHaveTextContent("23 de septiembre de 2026, 10:15 UTC");
  expect(popup).toHaveTextContent("Confianza (categoría)Baja");
  expect(popup).toHaveTextContent("8,00 MW");

  act(() => setLanguage("gl"));
  expect(popup).toHaveTextContent("Intensidade térmica moderada");
  expect(popup).toHaveTextContent("23 de setembro de 2026, 10:15 UTC");
  expect(popup).toHaveTextContent("Confianza (categoría)Baixa");
  expect(popup).toHaveTextContent("8,00 MW");
});

test("a detection popup keeps its date when the time is malformed", () => {
  render(<FireMap {...mapProps} fires={[{ ...fire, acq_time: "9999" }]} incidents={incidents} layer="detections" />);
  act(() => setLanguage("es"));
  const popup = screen.getByRole("button", { name: "map result" });
  expect(popup).toHaveTextContent("Observado23 de septiembre de 2026Satélite");
});

test("open cluster popups follow the selected language", () => {
  render(<FireMap {...mapProps} fires={[]} incidents={[incident]} layer="clusters" />);
  const popup = screen.getByRole("button", { name: "map result" });
  expect(popup).toHaveTextContent("High aggregate intensity");

  act(() => setLanguage("es"));
  for (const text of [
    "Intensidad agregada alta", "FRP total60,00 MW", "FRP máximoNo disponible",
    "Lapso observadoObservación única", "TendenciaEn aumento", "ConfianzaBaja",
    "23 de septiembre de 2026, 10:15 UTC",
  ]) expect(popup).toHaveTextContent(text);

  act(() => setLanguage("gl"));
  for (const text of [
    "Intensidade agregada alta", "FRP total60,00 MW", "FRP máximoNon dispoñible",
    "Lapso observadoObservación única", "TendenciaEn aumento", "ConfianzaBaixa",
    "23 de setembro de 2026, 10:15 UTC",
  ]) expect(popup).toHaveTextContent(text);
});

test("popup content is a named keyboard stop only when it scrolls", () => {
  const cluster = <FireMap {...mapProps} fires={[]} incidents={[incident]} layer="clusters" />;
  const { unmount } = render(cluster);
  expect(screen.queryByRole("region", { name: "Possible cluster details" })).toBeNull();
  unmount();

  contentHeight = 500;
  render(cluster);
  expect(screen.getByRole("region", { name: "Possible cluster details" })).toHaveAttribute("tabindex", "0");
  act(() => setLanguage("es"));
  expect(screen.getByRole("region", { name: "Detalles del posible foco" })).toBeVisible();
  act(() => setLanguage("gl"));
  expect(screen.getByRole("region", { name: "Detalles do posible foco" })).toBeVisible();
});
