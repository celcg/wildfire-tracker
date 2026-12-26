import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { setLanguage } from "../services/i18n";
import { GaliciaActivity } from "./GaliciaActivity";

const overall = {
  start: "2024-06-02", end: "2024-06-03",
  detections: 3, clusters: 2, detections_per_day: 1.5, mean_span_hours: 4, clusters_with_span: 1,
  provinces: [{ name: "Ourense", detections: 3 }, { name: "Lugo", detections: 0 }],
};

describe("Galicia activity", () => {
  afterEach(() => setLanguage("es"));

  it("uses a calendar to show one day, then restores the complete period", () => {
    render(<GaliciaActivity overall={overall} days={{
      "2024-06-02": {
        detections: 0, clusters: 0, mean_span_hours: null, clusters_with_span: 0,
        provinces: [{ name: "Ourense", detections: 0 }],
      },
    }} />);
    expect(screen.getByText("4 h")).toBeVisible();
    expect(screen.getByText("Mayor recuento: Ourense")).toBeVisible();
    expect(screen.getByText("1 foco visto en más de un instante")).toBeVisible();
    const calendar = screen.getByLabelText("Buscar por fecha");
    expect(calendar).toHaveAttribute("min", "2024-06-02");
    expect(calendar).toHaveAttribute("max", "2024-06-03");
    fireEvent.change(calendar, { target: { value: "2024-06-02" } });
    fireEvent.click(screen.getByRole("button", { name: "Buscar", exact: true }));
    expect(screen.getByText("Sin datos")).toBeVisible();
    expect(screen.getByText("0 focos vistos en más de un instante")).toBeVisible();
    expect(screen.getByText("Sin detecciones asignadas")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Todo el histórico" }));
    expect(screen.getByText("4 h")).toBeVisible();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("writes dates and lists in Galician without relying on browser data", () => {
    setLanguage("gl");
    const provinces = ["Lugo", "Ourense", "Pontevedra"].map((name) => ({ name, detections: 2 }));
    const { rerender } = render(<GaliciaActivity days={{ "2024-09-17": overall }}
      overall={{ ...overall, end: "2024-09-30", provinces }} />);
    expect(screen.getByText("VIIRS S-NPP · 2 de xuño – 30 de setembro de 2024")).toBeVisible();
    expect(screen.getByText("Maior reconto: Lugo, Ourense e Pontevedra")).toBeVisible();
    fireEvent.change(screen.getByLabelText("Buscar por data"), { target: { value: "2024-09-17" } });
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    expect(screen.getByText(/· 17 de setembro de 2024$/)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Todo o histórico" }));

    rerender(<GaliciaActivity days={{}} overall={{ ...overall, end: "2025-01-31" }} />);
    expect(screen.getByText("VIIRS S-NPP · 2 de xuño de 2024 – 31 de xaneiro de 2025")).toBeVisible();
    expect(screen.getByText("Maior reconto: Ourense")).toBeVisible();
  });
});
