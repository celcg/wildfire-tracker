# Galicia VIIRS data pipeline

This package builds the local, reproducible dataset described in
[`DATA_ENGINEERING_SUBPLAN.md`](../DATA_ENGINEERING_SUBPLAN.md).

Implemented local stages validate the experiment configuration, normalize FIRMS
archive rows, build the H3 grid from a supplied Galicia boundary, and create the
complete cell/day label panel. They perform no cloud operation.

Create the isolated environment and run tests from the repository root:

```powershell
python -m venv ml/.venv
ml/.venv/Scripts/python.exe -m pip install -r ml/requirements.txt
$env:PYTHONPATH = "ml/src"
ml/.venv/Scripts/python.exe -m unittest discover -s ml/tests -v
```

The Galicia boundary is the pinned Eurostat/GISCO NUTS 2024 ES11 dataset
declared in `config/sources.toml`. This portfolio use is non-commercial and
must retain the attribution: © EuroGeographics for the administrative
boundaries. Review the source terms before any commercial publication.

FIRMS retrieval uses the standard-processing `VIIRS_SNPP_SP` Area API in
validated slices of at most five days. Set `FIRMS_MAP_KEY` only in the local
environment; source metadata uses a redacted `[MAP_KEY]` URL.

Historical weather uses Open-Meteo `era5_seamless` in GMT: ERA5-Land
temperature and humidity combined with ERA5 forcing for wind and precipitation.
Weather data is CC BY 4.0 and requires attribution to Open-Meteo and
Copernicus/ECMWF; the exact source metadata is in `config/sources.toml`.

The dataset builder preserves the full cell/day panel, marks missing weather,
adds D-1 and D-7…D-1 features, assigns temporal splits, and writes validated
Zstandard Parquet files atomically.

## Industrial review candidates

Use normalized, deduplicated nominal/high S-NPP detections clipped to Galicia.
In addition to the observation timestamp, supply one timezone-aware
`available_at` timestamp per detection. If an archive lacks historical
availability, use the time you acquired it and treat the results as
retrospective review material.

```powershell
$env:PYTHONPATH = "ml/src"
ml/.venv/Scripts/python.exe -m wildfire_risk.thermal_sources ml/data/detections.parquet ml/data/thermal-candidates.parquet --as-of 2026-11-21T20:00:00+00:00
```

The report includes candidate centres, radius, cutoff, evidence and detection
IDs. Pass `--exclusions ml/data/thermal-exclusions.parquet` to also generate
a catalogue of IDs present among candidates at both radii. Use it as the
label panel's exclusion catalogue with an explicit cutoff.

## Weather availability sample

Run the command before the target day's midnight in Galicia to preserve
MeteoGalicia's observed response and the latest IFS publication metadata.
Repeating it saves separate timestamped samples. A sample taken after the
cutoff is marked as such. The manifest counts station timestamps and shows
original, interpolated, provisional, unusable and missing hours for each
pilot variable. These counts do not substitute for daily aggregates.

```powershell
$env:PYTHONPATH = "ml/src"
ml/.venv/Scripts/python.exe -m wildfire_risk.weather_capture 2026-11-23 ml/data/weather-pilot/live
```

`wildfire_risk.weather_forecasts.select_ifs_run` accepts availability
timestamps and a caller-supplied Single Runs loader. It prefers 12:00,
then 06:00, then 00:00 UTC on the previous day. It returns the chosen
run or a missing-forecast result, with the reasons earlier runs were skipped.

## Local historical risk demo

Install `ml/requirements-demo.txt` in the ML environment. From the repository
root, with `PYTHONPATH=ml/src`, use the pinned ES11 GeoJSON as `$boundary`:

```powershell
python -m wildfire_risk.demo_forecast_inputs $boundary 2024-06-01 2024-09-30 ml/data/historical-demo
python -m wildfire_risk.historical_demo $boundary ml/data/industrial-pilot/detections-filtered.parquet ml/data/historical-demo/forecasts.parquet ml/artifacts/historical-demo --end 2024-09-30 --validation-start 2024-08-01 --test-start 2024-09-01
```

In the backend shell, set `WILDFIRE_LOCAL_RISK_DEMO_DIR` to the absolute path
of `ml/artifacts/historical-demo` and start Uvicorn on localhost. In the
frontend shell, start Vite and open `/risk-demo`. If Uvicorn does not listen
on port 8000, set `WILDFIRE_LOCAL_API_PROXY` to its local origin before
starting Vite. Treat this map as an exploratory integration demo.

To generate the tomorrow map shown below the activity panel, run
from the repository root with the same trusted model and ML environment:

```powershell
python -m wildfire_risk.prospective_demo $boundary ml/artifacts/historical-demo/models.joblib ml/artifacts/historical-demo
```

The command selects a qualifying IFS run using publication evidence, then
publishes tomorrow's local date. The map shows experimental model scores
and can switch to IFS maximum temperature. The regression uses forecast and
calendar inputs and has limited winter evidence. Historical predictions
remain available for offline evaluation. Run the command again for a new
date. There is no scheduled job.

### Galicia activity panel

The local Galicia page also reads a precomputed activity report. Prepare it
with the same normalized S-NPP Parquet used by the historical demo. Use an
environment with both the backend dependencies and the ML requirements.

```powershell
$env:PYTHONPATH = 'ml/src;backend'
$provinces = 'ml/data/galicia-provinces'
New-Item -ItemType Directory -Force $provinces | Out-Null
foreach ($code in 'ES111','ES112','ES113','ES114') {
    $file = "$code-region-01m-4326-2024.geojson"
    Invoke-WebRequest "https://gisco-services.ec.europa.eu/distribution/v2/nuts/distribution/$file" -OutFile (Join-Path $provinces $file)
}
python -m wildfire_risk.galicia_activity ml/data/industrial-pilot/detections-filtered.parquet $provinces ml/artifacts/historical-demo/activity.json --start 2024-06-02 --end 2024-09-30
```

The coverage starts on the first complete Galicia calendar day in the pilot.
The report includes the full period and daily summaries used by the calendar.
A date within coverage may have zero detections. Summaries include province
rankings and time from first to last satellite detection for groups observed
at distinct times. Groups are rebuilt inside each period
with the existing 2 km and 24-hour linkage thresholds. Activity and weather
preview readings are independent of historical model probabilities.

For the forest pilot, `wildfire_risk.land_cover` accepts a complete WFS
FeatureCollection and its query bounds. It intersects the polygons with
the Galicia portion of each H3 cell and reports mapped and unknown fractions.

To expand the calculation across Galicia, then compare the same
retrospective rows with and without forest features:

```powershell
python -m wildfire_risk.forest_wfs $boundary ml/data/historical-demo/forest-galicia --reuse ml/data/historical-demo/forest-pilot/full-cells.parquet
python -m wildfire_risk.forest_comparison ml/artifacts/historical-demo/panel.parquet ml/data/historical-demo/forest-galicia/cell-cover.parquet ml/artifacts/historical-demo/forest-comparison.json
```

The WFS command caches pages and verifies the feature count and IDs.
Failed cells remain unknown. The comparison includes only cells with at
least 95% mapped area and reports a separate example scope with at least
50% woodland or shrubland. These are exploratory thresholds. This
comparison does not alter the next-date preview or select an operational
model. © Ministerio para la Transición Ecológica y el Reto Demográfico.

## Expanded retrospective evaluation

From the repository root, with the demo requirements installed and
`PYTHONPATH=ml/src`, set `$boundary` to the pinned ES11 GeoJSON. Set
`FIRMS_MAP_KEY` in the local environment. Capture the official Standard Data
outage table, then build labels for the full local calendar:

```powershell
$history = "ml/data/expanded-history"
New-Item -ItemType Directory -Force $history | Out-Null
Invoke-WebRequest -Uri "https://firms.modaps.eosdis.nasa.gov/api/missing_data/?action=fetch_data" -Headers @{"X-Requested-With" = "XMLHttpRequest"} -OutFile "$history/nasa-missing-days.json"
python -m wildfire_risk.firms_history $boundary 2024-03-31 2025-12-31 $history --missing-days-report "$history/nasa-missing-days.json"
```

The report only describes completeness of the downloaded archive relative
to the known outages. Zero means no accepted detection in the available
data. It does not measure satellite-pass or cloud coverage. Recurrence
exclusions require detection-level agreement at 500 m and 1,000 m, computed
with the archive in hindsight. The source detections remain available for
review, and recurrence does not establish industrial attribution.

Generate the archived IFS inputs and run the offline evaluation:

```powershell
python -m wildfire_risk.demo_forecast_inputs $boundary 2024-06-01 2024-09-30 ml/data/historical-demo
python -m wildfire_risk.demo_forecast_inputs $boundary 2024-12-01 2025-02-28 "$history/ifs-winter"
python -m wildfire_risk.demo_forecast_inputs $boundary 2025-03-01 2025-04-30 "$history/ifs-validation"
python -m wildfire_risk.demo_forecast_inputs $boundary 2025-07-01 2025-09-30 "$history/ifs-test"
python -m wildfire_risk.expanded_evaluation "$history/labels.parquet" ml/data/historical-demo/forest-galicia/cell-cover.parquet ml/artifacts/expanded-evaluation ml/data/historical-demo/forecasts.parquet "$history/ifs-winter/forecasts.parquet" "$history/ifs-validation/forecasts.parquet" "$history/ifs-test/forecasts.parquet" --validation-start 2025-03-01 --test-start 2025-07-01
```

If IFS throttles the requests, rerun the affected window after the quota
recovers. The command keeps validated cached responses and identifies
dates missing at least one weather point. Check each manifest before
interpreting the split metrics. `metrics.json` includes input checksums,
month-by-month overlap and the forest comparison. The evaluation uses
archived forecast values. It cannot verify midnight publication for the
historical runs or include observations known at issuance. It does not
publish predictions to the local viewer.
