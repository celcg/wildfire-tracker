import { act, render } from "@testing-library/react";
import { setLanguage } from "./services/i18n";
import { WildfireRouter } from "./WildfireRouter";

vi.mock("./App.jsx", () => ({ default: () => null }));

test("the document title follows the selected language", () => {
  setLanguage("en");
  render(<WildfireRouter root={document.body} />);
  expect(document.title).toBe("Wildfire Tracker · Iberian Peninsula");
  act(() => setLanguage("gl"));
  expect(document.title).toBe("Wildfire Tracker · Península ibérica");
});
