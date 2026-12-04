import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GaliciaActivity } from "./GaliciaActivity";

const overall = {
  start: "2024-06-02", end: "2024-06-03",
  detections: 3, clusters: 2, detections_per_day: 1.5, mean_span_hours: 4, clusters_with_span: 1,
  provinces: [{ name: "Ourense", detections: 3 }, { name: "Lugo", detections: 0 }],
};

describe("Galicia activity", () => {
  it("uses a calendar to show one day, then restores the complete period", () => {
    render(<GaliciaActivity overall={overall} days={{
      "2024-06-02": {
        detections: 0, clusters: 0, mean_span_hours: null, clusters_with_span: 0,
        provinces: [{ name: "Ourense", detections: 0 }],
      },
    }} />);
    expect(screen.getByText("4 h")).toBeVisible();
    expect(screen.getByText("Mayor recuento: Ourense")).toBeVisible();
    const calendar = screen.getByLabelText("Buscar por fecha");
    expect(calendar).toHaveAttribute("min", "2024-06-02");
    expect(calendar).toHaveAttribute("max", "2024-06-03");
    fireEvent.change(calendar, { target: { value: "2024-06-02" } });
    fireEvent.click(screen.getByRole("button", { name: "Buscar", exact: true }));
    expect(screen.getByText("Sin datos")).toBeVisible();
    expect(screen.getByText("Sin detecciones asignadas")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Todo el histórico" }));
    expect(screen.getByText("4 h")).toBeVisible();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
