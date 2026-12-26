import { setLanguage } from "../services/i18n";
import axe from "axe-core";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { getFireKey } from "../domain/firePresentation";
import { DataErrorNotice } from "./DataErrorNotice";
import { DataExplorer } from "./DataExplorer";
import { IncidentSummary } from "./IncidentSummary";
import { MapStatus } from "./MapStatus";

const fire = {
  latitude: 42.12345,
  longitude: -8.54321,
  confidence: "h",
  acq_date: "2026-09-23",
  acq_time: "0915",
  satellite: "NOAA-20",
  frp: 18.4,
};

const incident = {
  id: "incident-example",
  center: { latitude: 42.12, longitude: -8.54 },
  detections: [fire],
  detection_count: 1,
  total_frp_mw: 18.4,
  maximum_frp_mw: 18.4,
  first_detected_at: "2026-09-23T09:15:00Z",
  last_detected_at: "2026-09-23T09:15:00Z",
  duration_hours: 0,
  confidence: "high",
  trend: "stable",
};

function createFires(count) {
  return Array.from({ length: count }, (_, index) => ({
    ...fire,
    latitude: fire.latitude + index * 0.001,
    acq_time: String(1000 + index).padStart(4, "0"),
  }));
}

test("exposes every detection popup field and selects it by keyboard", async () => {
  const user = userEvent.setup();
  const onShowOnMap = vi.fn();
  render(
    <DataExplorer
      fires={[fire]}
      incidents={[]}
      layer="detections"
      onShowOnMap={onShowOnMap}
      selectedKey={null}
      selectedResultRef={createRef()}
    />,
  );

  expect(screen.getByText("23 September 2026 at 09:15 UTC")).toBeVisible();
  expect(screen.getByText("High")).toBeVisible();
  expect(screen.getByText("NOAA-20")).toBeVisible();
  expect(screen.getByText("18.40 MW")).toBeVisible();
  expect(screen.getByText("Coordinates (latitude, longitude): 42.1234, -8.5432")).toBeVisible();

  await user.tab();
  expect(screen.getByRole("button", { name: "Show on map" })).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(onShowOnMap).toHaveBeenCalledOnce();
});

test("exposes cluster persistence, trend, satellites, and location", () => {
  render(
    <DataExplorer
      fires={[]}
      incidents={[incident]}
      layer="clusters"
      onShowOnMap={() => {}}
      selectedKey="incident-example"
      selectedResultRef={createRef()}
    />,
  );

  expect(screen.getByText("Single observation")).toBeVisible();
  expect(screen.getByText("Stable")).toBeVisible();
  expect(screen.getByText("NOAA-20")).toBeVisible();
  expect(screen.getByRole("button", { name: "Show on map again" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});

test("renders at most 20 records and navigates to the remaining page", async () => {
  const user = userEvent.setup();
  render(
    <DataExplorer
      fires={createFires(30)}
      incidents={[]}
      layer="detections"
      onSelect={() => {}}
      selectedKey={null}
      selectedResultRef={createRef()}
    />,
  );

  expect(screen.getAllByRole("button", { name: "Show on map" })).toHaveLength(20);
  expect(screen.getByText("Showing 1–20 of 30")).toBeVisible();

  await user.click(screen.getByRole("button", { name: "Next" }));

  expect(screen.getAllByRole("button", { name: "Show on map" })).toHaveLength(10);
  expect(screen.getByText("Showing 21–30 of 30")).toBeVisible();
  expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
});

test("opens the page that contains a map-selected record", async () => {
  const user = userEvent.setup();
  const fires = createFires(30);
  const selectedFire = fires[27];
  const selectedResultRef = createRef();
  const props = {
    fires,
    incidents: [],
    layer: "detections",
    onSelect: () => {},
    selectedKey: `${selectedFire.latitude}-${selectedFire.longitude}-${selectedFire.acq_date}-${selectedFire.acq_time}-${selectedFire.satellite}`,
    selectedResultRef,
  };
  const { rerender } = render(
    <DataExplorer
      {...props}
      focusRequest={0}
    />,
  );

  expect(
    await screen.findByRole("button", { name: "Show on map again" }),
  ).toBeVisible();
  expect(screen.getByText("Showing 21–30 of 30")).toBeVisible();

  await user.click(screen.getByRole("button", { name: "Previous" }));
  expect(screen.queryByRole("button", { name: "Show on map again" })).toBeNull();

  rerender(<DataExplorer {...props} focusRequest={1} />);
  expect(
    await screen.findByRole("button", { name: "Show on map again" }),
  ).toHaveFocus();
});

function explorer(props) {
  return (
    <DataExplorer
      fires={[]}
      incidents={[]}
      layer="detections"
      onShowOnMap={() => {}}
      selectedKey={null}
      selectedResultRef={createRef()}
      {...props}
    />
  );
}
const goToNextPage = () => userEvent.click(screen.getByRole("button", { name: "Next" }));

test("a selection opens its page and then allows free paging", async () => {
  const fires = createFires(45);
  const { rerender } = render(explorer());
  rerender(explorer({ fires }));
  expect(screen.getByText("Showing 1–20 of 45")).toBeVisible();

  const selected = { fires, selectedKey: getFireKey(fires[27]) };
  rerender(explorer(selected));
  expect(screen.getByText("Showing 21–40 of 45")).toBeVisible();
  expect(screen.getByRole("button", { name: "Show on map again" })).toBeVisible();

  await goToNextPage();
  rerender(explorer(selected));
  expect(screen.getByText("Showing 41–45 of 45")).toBeVisible();
});

test("a new time window with as many results starts on page 1", async () => {
  const { rerender } = render(explorer());
  rerender(explorer({ fires: createFires(45) }));
  await goToNextPage();
  expect(screen.getByText("Showing 21–40 of 45")).toBeVisible();

  const otherDay = createFires(45).map((item) => ({ ...item, acq_date: "2026-09-22" }));
  rerender(explorer({ fires: otherDay }));
  expect(screen.getByText("Showing 1–20 of 45")).toBeVisible();
});

test("changing layer and coming back starts on page 1", async () => {
  const fires = createFires(45);
  const { rerender } = render(explorer());
  rerender(explorer({ fires }));
  await goToNextPage();

  rerender(explorer({ fires, incidents: [incident], layer: "clusters" }));
  expect(screen.getByText("1 result")).toBeVisible();
  rerender(explorer({ fires }));
  expect(screen.getByText("Showing 1–20 of 45")).toBeVisible();
});

test("new data with a different count keeps the selected record in view", () => {
  const fires = createFires(45);
  const selectedKey = getFireKey(fires[19]);
  const { rerender } = render(explorer());
  rerender(explorer({ fires, selectedKey }));
  expect(screen.getByText("Showing 1–20 of 45")).toBeVisible();

  const newest = { ...fire, latitude: 40, acq_time: "2300" };
  rerender(explorer({ fires: [newest, ...fires], selectedKey }));
  expect(screen.getByText("Showing 21–40 of 46")).toBeVisible();
  expect(screen.getByRole("button", { name: "Show on map again" })).toBeVisible();

  rerender(explorer({ fires: [newest], selectedKey }));
  expect(screen.getByText("1 result")).toBeVisible();
});

test("primary loading, error, and result states have no axe violations", async () => {
  const { container } = render(
    <main>
      <h1>Wildfire tracker</h1>
      <DataErrorNotice
        error={{ kind: "offline", requestId: null, retryAfterSeconds: null }}
      />
      <MapStatus
        isEmpty={false}
        layer="detections"
        loading
        observationWindow="Last 24 hours"
      />
      <DataExplorer
        fires={[fire]}
        incidents={[]}
        layer="detections"
        onShowOnMap={() => {}}
        selectedKey={null}
        selectedResultRef={createRef()}
      />
    </main>,
  );

  const results = await axe.run(container);
  expect(results.violations).toEqual([]);
});

test("cluster records follow the grammar and number format of each language", () => {
  const props = { fires: [], layer: "clusters", onShowOnMap: () => {}, selectedKey: null, selectedResultRef: createRef() };
  const long = { ...incident, id: "long", detection_count: 3, duration_hours: 1.5 };
  render(
    <>
      <IncidentSummary collection={{ incident_count: 2, incidents: [incident, long] }} />
      <DataExplorer {...props} incidents={[incident, long]} />
    </>,
  );
  const expected = {
    en: ["1 detection near 42.1200, -8.5400", "3 detections near 42.1200, -8.5400", "High", "18.40 MW", "1.5 h"],
    es: ["1 detección cerca de 42.1200, -8.5400", "3 detecciones cerca de 42.1200, -8.5400", "Alta", "18,40 MW", "1,5 h"],
    gl: ["1 detección preto de 42.1200, -8.5400", "3 deteccións preto de 42.1200, -8.5400", "Alta", "18,40 MW", "1,5 h"],
  };
  for (const [language, [one, many, confidence, frp, duration]] of Object.entries(expected)) {
    act(() => setLanguage(language));
    expect(screen.getByText(one)).toBeVisible();
    expect(screen.getByText(many)).toBeVisible();
    expect(screen.getAllByText(confidence)).toHaveLength(2);
    // Total and peak for both records, plus the summary.
    expect(screen.getAllByText(frp)).toHaveLength(5);
    expect(screen.getByText(duration)).toBeVisible();
  }
});

beforeEach(() => setLanguage("en"));
