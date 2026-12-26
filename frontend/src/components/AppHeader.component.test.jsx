import { setLanguage } from "../services/i18n";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AppHeader } from "./AppHeader";
import { openPrivacyNotice } from "../services/privacyNavigation";
import { PrivacyNotice } from "./PrivacyNotice";

test("privacy navigation opens and focuses the disclosure", async () => {
  const user = userEvent.setup();
  render(
    <>
      <AppHeader />
      <PrivacyNotice />
      <footer><a href="#privacy" onClick={openPrivacyNotice}>Privacy</a></footer>
    </>,
  );

  expect(screen.getByRole("link", { name: "Galicia" })).toHaveClass("galicia-nav-action");
  expect(screen.queryByRole("link", { name: "Methodology" })).toBeNull();

  await user.click(screen.getByRole("link", { name: "Privacy" }));

  const summary = screen.getByText("Privacy notice").closest("summary");
  expect(document.getElementById("privacy")).toHaveAttribute("open");
  expect(summary).toHaveFocus();
  expect(window.location.hash).toBe("#privacy");
});

beforeEach(() => setLanguage("en"));

test("changing language updates the header and stores the preference", async () => {
  const user = userEvent.setup();
  render(<AppHeader />);
  const selector = screen.getByRole("combobox", { name: /Idioma/ });
  await user.selectOptions(selector, "gl");
  expect(screen.getByText("Península ibérica")).toBeVisible();
  expect(screen.getByRole("link", { name: "Mapa de Wildfire Tracker" })).toBeVisible();
  expect(localStorage.getItem("wildfire-language")).toBe("gl");
  expect(document.documentElement.lang).toBe("gl");
});
