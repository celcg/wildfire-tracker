import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { loadEnv } from "vite";
import { readGaliciaActivity } from "./galiciaActivity.js";

const content = readGaliciaActivity({
  ...loadEnv("production", process.cwd(), ""),
  ...process.env,
});

// ops/Build-GaliciaPreview.ps1 uses --check to validate before it builds.
if (!process.argv.includes("--check")) {
  // Same output directory rule as vite.config.js.
  const directory = join(process.env.VITE_OUT_DIR ?? "dist", "galicia-data");

  mkdirSync(directory, { recursive: true });
  writeFileSync(join(directory, "activity.json"), content);
  console.log(`Galicia activity data written to ${directory}`);
}
