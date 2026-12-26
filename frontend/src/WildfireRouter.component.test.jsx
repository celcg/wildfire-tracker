import { act, fireEvent, render, screen } from "@testing-library/react";
import { setLanguage } from "./services/i18n";
import { WildfireRouter } from "./WildfireRouter";

vi.mock("./App.jsx", () => ({ default: ({ onNavigate }) => <a href="/risk-demo" onClick={onNavigate}>Galicia</a> }));
vi.mock("./components/RiskDemo.jsx", () => ({ RiskDemo: ({ onNavigate }) => <a href="/" onClick={onNavigate}>Volver</a> }));

test("the document title follows the selected language", () => {
  setLanguage("en");
  render(<WildfireRouter root={document.body} />);
  expect(document.title).toBe("Wildfire Tracker · Iberian Peninsula");
  act(() => setLanguage("gl"));
  expect(document.title).toBe("Wildfire Tracker · Península ibérica");
});

test("the document title names Galicia only on its page", async () => {
  setLanguage("es");
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  render(<WildfireRouter root={document.body} />);
  fireEvent.click(screen.getByText("Galicia"));
  expect(document.title).toBe("Wildfire Tracker · Galicia");
  fireEvent.click(await screen.findByText("Volver"));
  expect(document.title).toBe("Wildfire Tracker · Península ibérica");

  act(() => {
    window.history.replaceState(null, "", "/risk-demo");
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  expect(document.title).toBe("Wildfire Tracker · Galicia");
  window.history.replaceState(null, "", "/");
});
