import { act, render, screen } from "@testing-library/react";
import { MapContainer, Popup } from "react-leaflet";
import { setLanguage } from "../services/i18n";
import { MapControls } from "./MapControls";

test("Leaflet controls follow the selected language", async () => {
  setLanguage("es");
  render(
    <MapContainer center={[42, -8]} zoom={5} zoomControl={false}>
      <MapControls />
      <Popup position={[42, -8]}>Popup</Popup>
    </MapContainer>,
  );

  expect(await screen.findByLabelText("Cerrar ventana emergente")).toBeVisible();
  expect(screen.getByTitle("Acercar")).toBeVisible();
  expect(screen.getByTitle("Alejar")).toBeVisible();

  act(() => setLanguage("gl"));
  expect(screen.getByLabelText("Pechar a xanela emerxente")).toBeVisible();
  expect(screen.getByTitle("Achegar")).toBeVisible();
  expect(screen.getByTitle("Afastar")).toBeVisible();
  expect(screen.queryByTitle("Acercar")).toBeNull();
  expect(screen.getByTitle("Biblioteca de JavaScript para mapas interactivos")).toBeVisible();
});
