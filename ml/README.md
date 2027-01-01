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

## Previous-day observations and winter gate

Capture before the target day's 00:00 Europe/Madrid cutoff using
`python -m wildfire_risk.weather_capture YYYY-MM-DD ml/data/weather-pilot/live`.
Then extract the immutable evidence:

```powershell
python -m wildfire_risk.observation_features ml/data/weather-pilot/live ml/artifacts/expanded-evaluation/observations-coverage.json
python -m wildfire_risk.winter_evaluation ml/artifacts/expanded-evaluation/panel.parquet ml/artifacts/expanded-evaluation/winter-holdout.json
```

The extractor verifies source checksums and acquisition time, rejects late
captures, and aggregates only original valid station readings. It retains
valid-hour counts and explicitly marks partial days. Its two station summaries
are not cell-level Galicia weather. Reading timestamps alone never prove
historical arrival. The available raw pilot capture covers 21/24 hours at two
stations for target 2026-11-23; failed later captures remain listed as rejected.
No historical D-1 observation archive with proven midnight arrival exists in
this dataset, so an observation-trained probability remains blocked.

The winter comparison fits on June–August 2024, reports September validation,
and evaluates December 2024–February 2025 without winter fitting or tuning.
It compares separate seasonal, forecast-only, and forecast-plus-calendar
baselines. The real winter has 90 matched dates and only five positive
cell-days. Historical IFS publication timing and retrospective recurrence
filtering remain limitations. The report is exploratory evidence, not a
validated winter operational model.

For safe prospective weather publication, append `--weather-only` to the
existing `wildfire_risk.prospective_demo` command. It ignores the model path,
never loads a model, omits probabilities, labels `forecast_scope=weather_only`,
and preserves previously published dates in `prospective-index.json`.
Publication still requires the existing qualifying IFS run availability check.

### Daily local weather workflow

Run `ops/Invoke-GaliciaDaily.ps1` from the repository with `-Python` and
`-Boundary` pointing to the ML environment and the pinned Galicia boundary.
Use `-Mode Preview` for tomorrow, `-Mode Capture` near 23:55 for the next
midnight cutoff, and `-Mode Publish` just after midnight for the calendar
day that begins in Galicia. Publish also rebuilds the observation coverage
report from the captured evidence. An optional `-ExtraPythonPath` accepts
local dependency directories outside the selected Python environment.

A running `ops/Watch-GaliciaDaily.ps1` process executes the three daily
slots while the machine is awake. Start it with the same Python and boundary
arguments as the runner. It must be restarted after a reboot or sign-out.
The Windows Task Scheduler entries were disabled after an access error. Logs are local under
`ml/artifacts/daily-logs`. The weather artifacts keep earlier dates and
require a qualifying dated IFS run. The tasks do not call the satellite
service, deploy to Cloud Run, or generate a detection probability.

### Network archive and source audit (7 December 2026)

Use the same capture command with `--all-stations` to request every in-service
station, restricted to the four pilot parameters and the last 30 hours. It also
archives the station catalogue for later geographic mapping. Each response has
its own acquisition time, source URL and SHA-256; the manifest records failures
and exits nonzero rather than manufacturing missing measurements. The original
two-station mode remains available. The feature extractor additionally rejects
an HTTP server Date later than the target midnight, when that header is present.

Official [MeteoGalicia live-hourly documentation](https://www.meteogalicia.gal/datosred/infoweb/meteo/docs/rss/JSON_EstacionHorarios_es.pdf)
supports all stations without an `idEst` filter and parameter filtering. The
[historical-hourly documentation](https://meteo-estaticos.xunta.gal/datosred/infoweb/meteo/docs/rss/JSON_EstacionHorariosHistoricos_es.pdf)
offers actual historical observations in requests of at most six stations and
12 hours. Its documented schema contains reading time and quality flags, not
first-publication time or revision history. Historical availability by midnight
therefore remains unverified; downloading these values now cannot resolve that
limitation. The [Xunta catalogue](https://abertos.xunta.gal/catalogo/medio-abiente/-/dataset/0689/datos-horarios-historicos-estaciones-meteorologicas)
labels the historical product CC BY-SA 4.0; retain that source/licence information
if historical values are acquired.

[AEMET's validated climatological data](https://datos.gob.es/ca/blog/los-conjuntos-de-datos-meteorologicos-de-alto-valor)
are described by the Spanish government open-data portal as normally arriving
with a four-day validation delay. They do not establish next-midnight D-1
availability. They were not substituted into the observation model.

The real all-station attempt at 2026-12-07 17:01 UTC timed out on both the
observation service and station catalogue. Its immutable failure evidence is in
`ml/data/weather-pilot/live/2026-12-08/20261207T170129527324Z/manifest.json`.
The earlier December pilot attempt also timed out. No additional station
coverage or trained probability is claimed. The forecast metadata request did
succeed and reported the 06 UTC run; the 12 UTC candidate was not yet current.

## Recent weather and forest cover backtest (8 December 2026)

Run after building the archived IFS/VIIRS panel and the MFE land-cover
intersection:

```powershell
python -m wildfire_risk.weather_context ml/artifacts/expanded-evaluation/panel.parquet ml/data/historical-demo/forest-galicia/cell-cover.parquet ml/data/galicia-provinces/ES11-region-01m-4326-2024.geojson ml/artifacts/weather-context
```

Open-Meteo's [ERA5-Seamless archive](https://open-meteo.com/en/docs/historical-weather-api)
provides the retrospective weather at the 12 pilot sampling points. The code
matches each H3 cell to the nearest point, aggregates the previous local day
in Europe/Madrid and sums the seven completed local days before the target.
A gap leaves the rolling total missing. The rain input represents total
precipitation including water-equivalent snowfall. Archived IFS curves still
provide the forecast features for the target day. MFE woodland and shrubland
fractions enter as separate model features.

The command writes `metrics.json`, `weather-context.parquet`, and the cached
monthly source responses. Models share the same rows within a scope. They
are fitted on June–August 2024, checked on September 2024 and evaluated on
separate winter, spring and summer periods. The main scope covers 143 of 148
cells with at least 95% mapped land. The forest scope covers 120 cells using
the pilot 50% woodland-or-shrubland cutoff.

The run matched 49,621 of 51,356 forecast rows. In the 143-cell scope,
adding previous-day reanalysis raised summer top-decile recall from 19.1%
to 24.0%. Adding seven-day precipitation reached 26.1%, with lower summer
average precision (0.0424 versus 0.0466 for forecast and calendar alone).
The combined model reached 16.8% summer recall. No variant consistently
improved across splits. The winter holdout has five positive cell-days.

These results measure a retrospective experiment. Reanalysis does not
establish which station measurements were available by midnight, and the
winter sample remains too small to validate an operational probability.

The calendar ablation uses the same matched rows and temporal splits.
With all weather and land-cover variables, removing the day-of-year
features changed summer average precision from 0.0382 to 0.0581 and
top-decile recall from 16.8% to 18.5%. Both variants recovered one of the
five winter positives. The alternative uses the same fitted model across
the year, with potential seasonal differences conveyed by the weather
inputs. The seasonal holdouts are evaluation subsets.

## Noon weather for the fire risk index (26 December 2026)

`wildfire_risk.noon_weather` collects what the Fire Weather Index needs: noon
(12:00 UTC) temperature, humidity and wind in km/h, plus rain over the previous
24 hours, for all 148 cells. It covers 120 past days, today and tomorrow, and
rejects the whole collection if any value is missing or implausible.

```powershell
python -m wildfire_risk.noon_weather $boundary ml/data/noon-weather.json
```

One run costs about 520 of the 600 calls per minute and 10,000 per day that
Open-Meteo allows free of charge, so leave a minute between runs. Past values are
archived forecasts, not station observations.

## Fire Weather Index (28 December 2026)

`wildfire_risk.fire_weather` implements the 1985 equations of Van Wagner and
Pickett and maps the result to the EFFIS danger levels. The tests reproduce all
294 values of the worked example printed in the
[official report](https://climatelibrary.ecc.gov.nt.ca/dataset/c36897fc-7ee0-44ea-9e8a-3b2147911139/resource/a4df620a-52bc-4a78-afed-2e6a8dd226d4/download/fwi_equation_19973.pdf),
page 17. The current Canadian `cffdrs` package uses a slightly refined constant;
on the same example its FWI differs by 0.25 at most.

Each run restarts from the standard dryness values (85, 6, 15) and works through
120 days. On 480 summer cases from 8 cells in 2025 and 2026, compared with a
history starting the previous October, the level differed in 16.9% of cases with
30 days, 3.1% with 60, 0.6% with 90 and none with 120.

## Risk level validation (1 January 2027)

`wildfire_risk.risk_level` holds the vegetation step that was tested, and
`wildfire_risk.risk_validation` compares levels with past VIIRS detections. The
rules, results and limits are in [GALICIA_RISK_PLAN.md](../GALICIA_RISK_PLAN.md),
phase R4. The step did not improve on the FWI, so published levels must use
`danger_level` alone. Rebuild the versioned cover file and the report with:

```powershell
python -m wildfire_risk.risk_level ml/data/historical-demo/forest-galicia/cell-cover.parquet ml/config/galicia-vegetation.json
python -m wildfire_risk.risk_validation $boundary ml/data/expanded-history/labels.parquet ml/config/galicia-vegetation.json ml/data/risk-validation-weather ml/artifacts/risk-validation.json
```

The first run takes about eight minutes, because it spaces requests to stay
within the free Open-Meteo quota (about 3,500 calls). Later runs reuse the files.
