import { expect, test } from "@playwright/test";

test("a keyboard user can skip to and select a detection", async ({ page }) => {
  await page.route("**/api/fires?**", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      headers: { "X-Data-Stale": "false" },
      json: [
        {
          latitude: 42.1,
          longitude: -8.6,
          confidence: "h",
          acq_date: "2026-09-23",
          acq_time: "1015",
          satellite: "NOAA-20",
          frp: 18.4,
        },
      ],
    });
  });
  await page.route("https://*.tile.openstreetmap.org/**", (route) => route.abort());
  await page.addInitScript(() => localStorage.setItem("wildfire-language", "en"));
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Show on map" })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Map of satellite thermal detections" }),
  ).toHaveAttribute("aria-describedby", "map-instructions");

  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to data explorer" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#data-explorer")).toBeFocused();

  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Show on map" })).toBeFocused();
  await page.keyboard.press("Enter");

  const mapRegion = page.getByRole("region", {
    name: "Map of satellite thermal detections",
  });
  await expect(mapRegion).toBeFocused();
  await expect(
    page.getByRole("button", { name: "Return to selected record" }),
  ).toBeVisible();

  await page.keyboard.press("Escape");
  const selectedRecord = page.getByRole("button", {
    name: "Show on map again",
  });
  await expect(selectedRecord).toBeFocused();

  await page.keyboard.press("Escape");
  await expect(mapRegion).toBeFocused();
});

test("the Spanish guide and Galicia navigation work inside the current page", async ({ page }) => {
  await page.route("**/api/fires?**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/risk-demo**", (route) => route.fulfill({ status: 404 }));
  await page.route("https://*.tile.openstreetmap.org/**", (route) => route.abort());
  const documents = [];
  page.on("request", (request) => {
    if (request.resourceType() === "document") documents.push(request.url());
  });

  await page.goto("/");
  await page.getByText("Cómo leer los datos satelitales", { exact: true }).click();
  await expect(page.getByText("La potencia radiativa del fuego", { exact: false })).toBeVisible();
  await expect(page.getByText("La NASA asigna un nivel de confianza", { exact: false })).toBeVisible();
  await expect(page.getByText("La hora de adquisición indica", { exact: false })).toBeVisible();

  await page.getByRole("link", { name: "Galicia", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Galicia", exact: true })).toBeVisible();
  await expect(page.getByLabel("Capa del mapa")).toHaveCount(0);
  await page.getByRole("link", { name: "Wildfire Tracker", exact: true }).click();
  await expect(page.getByRole("link", { name: "Galicia", exact: true })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Galicia", exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Volver al mapa de la península" }).click();
  await expect(page.getByRole("link", { name: "Galicia", exact: true })).toBeVisible();
  expect(documents).toHaveLength(1);
});
