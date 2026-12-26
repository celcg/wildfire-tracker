# Detection Loading Performance Task Plan

## Goal

Reduce the time until useful detections are visible without weakening cache,
NASA protection, validation, stale-if-error behavior, or rate limiting.

## Implementation status

- Added privacy-safe backend `Server-Timing` stages for data access,
  transformation, clustering, and total request time.
- Added in-memory frontend timings for App Check/security headers, network,
  body download plus JSON parsing, and total API time; these values are not
  logged.
- Cached incident derivations by immutable process-local fire snapshot and
  coalesced concurrent derivations for the same observation window.
- Replaced the global NASA refresh lock with per-window single-flight locks, so
  a cold request for one observation window does not block a different window.
- Added a deterministic benchmark with median/p95 reporting. On the 2026-10-29
  local run with 400 synthetic detections, cached clustering fell from 190.062
  ms median to 0.004 ms; two simulated 50 ms window loads improved from 116.919
  ms sequential to 68.450 ms in parallel.
- Production baselines, rendering measurements, and numeric budgets remain
  open; no claim of end-to-end performance completion is made yet.

## Investigation first

Instrument the existing request path before selecting an optimization:

1. Measure browser-cache lookup, App Check token acquisition, HTTP time to first
   byte, download, JSON parsing, React transformation, and Leaflet rendering.
2. Add aggregate backend timings for rate limiting, backend-cache lookup, NASA
   fetch, validation, clustering, and serialization. Do not log coordinates,
   identifiers, payloads, secrets, or upstream URLs.
3. Capture cold and warm results for 1, 3, 5, and 10 days, including response
   bytes and detection counts.
4. Reproduce Cloud Run cold start, browser-cache hit, backend-cache hit, fresh
   NASA fetch, stale fallback, and NASA failure separately.

## Likely fixes, applied only when supported by measurements

1. Show a valid browser-cached snapshot immediately. Preload missing layers
   in one following request that only reads published data.
2. Prevent duplicate frontend work and requests during React development or
   rapid state changes using the existing request lifecycle boundary.
3. Cache incident derivations with the immutable backend fire snapshot so an
   unchanged `/incidents` request does not recluster the same data.
4. Use Leaflet canvas for raw detections if marker creation dominates rendering.
5. Add HTTP compression or ETag support only if transfer size is material.
6. Add server-side filters or bounding boxes only if bounded client responses
   still exceed the agreed payload and interaction budgets.

## Request policy and delivery phases (2026-11-21)

Optimize for the time from navigation to the first visible detections. For a
valid empty window, measure when the UI first reports that there are no
detections. A response arriving while Leaflet still renders does not stop the
clock. Track data age and load failures alongside speed.

| Trigger | Browser request | What the user sees |
| --- | --- | --- |
| Open the map with valid cached detections | Zero requests before first render. After rendering, at most one preload call for missing or expired combinations from that version | Render the cached layer immediately. |
| Open with no valid cache | Request 24-hour detections first. After the first useful render, make one batched request for the other five combinations | Show usable old detections with their age while checking, or show loading if none exist. |
| Change the time window or layer | Use the preloaded pair. If the batch is already in flight for that pair, reuse it. If the user changes before preload starts, start the batch immediately | A late response for another selection cannot overwrite the active view. If the batch fails, fetch the selected pair when needed. |
| Press Refresh | Start the two selected-window requests together. Once the active response arrives, preload the missing views from its publication | Keep the old map until the active layer responds, then render it immediately. Ignore a secondary response from another version and recover that view through the pinned batch. |
| Return to a hidden tab or reconnect | No automatic request in the first iteration | Measure actual need before adding triggers or speculative loading. |

The browser can reuse a view for up to two hours after retrieval. Source
freshness measures the age of the published data and never resets when the
browser fetches it again. Mark the source as stale at 150 minutes and use
the last good data for up to 24 hours. Validate these values against
publication lag and outage behavior.

### A. Measure the current first load

Use a normal browser on the published site to verify App Check and the real
flow. Count App Check failures separately. An attestation rejection is a failed
load, even when the backend liveness endpoint returns 200. Record navigation to
first map data, App Check time, API first byte, download/parse, render, bytes
and request counts. Compare browser-cache hits, an empty browser cache with
warm API, and an empty cache with a cold API. Use the same mobile network and
device profile before and after. Report p50/p95 with sample sizes. Use fixed
fixtures to repeat cold, empty, and outage cases without calling NASA for
performance tests.

### B. Implement the browser policy locally

Use `useMapData` and the existing request lifecycle. Reuse cached entries by
layer and window, deduplicate requests for the same pair, and keep last good
data visible while revalidating the same pair. Never display an older window
or layer as though it were the newly selected one. Verify the critical request
finishes and paints before background preload starts, with an exception when
the user explicitly selects another view. Verify switching needs zero new
requests after preload. Cover failure of the second request, repeat refresh,
late responses, stale data and cancellation. Measure first render and the
time until all combinations are ready, plus compressed bytes and browser
memory. Apply compression or adjust the payload only if measurements warrant it.

### C. Remove NASA from public request handling

Extend the existing local snapshot prototype before provisioning cloud
resources. Use one publication per two-hour UTC slot; keep the existing one-hour
upstream cache protection. Serve the 1/3/5-day windows visible in the
UI and preserve the API's existing 1–10-day contract. Test whether one widest
capture can produce the narrower windows without changing time boundaries or
detection counts. Derive clusters per window after slicing so detections
outside that window cannot affect grouping. Document any extra captures this
requires and measure bytes, runtime and expected cost.

Use an immutable publication ID, one manifest with source time and artifact
metadata, and an atomic pointer update. Each scheduled attempt is idempotent
for its slot. Keep the existing single-layer API response shape and return
the publication ID as a response header exposed by CORS. Pilot a single
batch endpoint for the missing combinations among detections and clusters
for 1, 3, and 5 days. The first response supplies the version that pins the
batch, so neither opening nor manual refresh needs a separate manifest call.
Validate the pair list, cap the response size and retain published versions
long enough for in-flight preloads. Key cached data by version, layer and
window. If a batch expires or fails, retain successful data, mark any older
fallback by its age and avoid background retries per layer.
When no usable publication exists, return a bounded 503 with
Retry-After. Use the last valid publication when the new one fails and never
start a NASA fetch in response to a public map request on the new read path.

### Local implementation tasks

1. Backend. Extend the file prototype with one atomic pointer to a publication
   of six prebuilt JSON artifacts. Initially reuse the existing acquisition
   separately for 1, 3 and 5 days. Evaluate widest-window slicing separately
   before changing its semantics. Isolate file storage behind the store.
2. API. Enable snapshot reads for the three UI windows when
   MAP_SNAPSHOT_DIR is set. Keep the existing detection and cluster response
   shapes, add X-Publication-Id, and serve the other five views via
   GET /map-preload?version=...&layer=...&days=... with the usual App Check
   and rate limiting. Return an object with version and views. Each view
   contains layer, days and data with the matching single-view shape.
   The first response reads only its artifact. Other API windows and
   the existing configuration without the flag keep their current behavior.
3. Frontend. Manage the active layer and window, the shared preload and
   the versioned cache together. Render the first view before starting the
   preload. Manual refresh starts the active and secondary requests in
   parallel and renders the active response first. Discard late or mismatched
   responses and recover the selected view when a batch fails.
4. Integration. Test an interrupted publish, a pinned batch after a version
   change, and HTTP reads without upstream access. In the browser, test first
   render before preload, switching without a new request, and visible data
   retained during refresh. Exercise the batch failure with a targeted test.
   Validate from synthetic fixtures and run frontend lint and build.

### Run the local pilot

Use a disposable directory outside the repository on the same machine as the
API. From the backend directory, set MAP_SNAPSHOT_DIR to that absolute path.
Run the backend test fixtures for a no-network publication. To publish with
real NASA data intentionally, run the backend virtual environment's Python
with -m published_map before starting Uvicorn with the same directory.
The command attempts one publication for the current two-hour UTC slot and uses one
upstream capture per window. The published view becomes stale at 150 minutes
and unusable after 24 hours. The six payloads and batch envelope are bounded
to 8 MiB. This pilot assumes one writer and leaves retention management to
the caller. A durable shared store and automatic retention are prerequisites
to scheduling it online.

### D. Decide whether to enable it online

Cloud Storage Always Free is a release requirement. The hourly local design
would exceed the production Class A allowance with its current object layout.
For cloud rollout, validate a two-hour pilot, a 150-minute stale threshold,
and an eligible US Standard bucket before enabling anything. Compare
same-region hosting latency and account-wide consumption first. See
[Storage budget and rollout](DEPLOYMENT.md#opt-in-map-publication-rollout).

Compare the local file pilot with durable Cloud Storage and a scheduled Cloud
Run execution. Reuse existing scheduled capture only if timing, window and
failure isolation fit. Record the current Cloud Run revision and Firebase
release, prepare rollback, and get direct deployment authorization before any
production change. Monitor last successful publication age independently of
visits. If latency is still dominated by App Check, Cloud Run startup or
rendering, act on the measured stage before adding infrastructure.

Proposed acceptance targets to revisit after baseline: p95 under 500 ms on
the valid browser-cache path and p95 under 2.5 seconds on a first visit with a
usable publication, including App Check, on the agreed mobile profile.
Require an improvement over the current cold baseline and no warm regression.
An empty valid snapshot counts as a success. Report errors separately and
include the p95 of successful loads alongside failure rate.

## Private US staging results (2026-11-22)

The loopback test browser used a Spanish connection, a locally served build,
and a private Cloud Run API in us-east1. Map tiles were excluded. Google IAM
protected the staging API and anonymous traffic received 403. Staging isolated
App Check from the measurements. The API read the private Standard bucket with
its read-only service identity. The initial view and all five preloaded views
shared version f7c9b33eef0a441693864d7e73f8cd37. Each of the five navigations used
exactly two API requests, and changing both controls after preload used zero.

| Stage | Median | Observed range |
| --- | ---: | ---: |
| First visible view | 500 ms | 457–1,236 ms |
| All views preloaded | 1,021 ms | 963–1,938 ms |
| Changing layer and range after preload | 163 ms | 138–178 ms |

The public website did not yield a detection response in the automated
browser, so this does not establish a before-and-after speedup. Five samples
also cannot establish p95. Firebase Hosting, App Check, tiles and production
traffic remain to be measured separately.

The three projects on the billing account had two eligible Standard buckets
with 164,939 live bytes in total at the time of inspection. The current
publication used 119,044 bytes including metadata. Cloud Monitoring showed
limited month-to-date operations and transfer telemetry at the time of the
check. The telemetry is delayed and these observations do not include full
billing attribution or soft-deleted bytes. Before exposing the reader or
scheduling the job, implement and test operating limits against the shared
allowances. The pilot ran once and has no scheduled trigger.

## Next rollout steps

1. **Measure the public baseline and classify App Check failures.** Use a
   normal browser from Spain to record navigation to visible map data, App
   Check, the first API response and initial tile rendering separately.
   Measure the current Firebase site first, then repeat on a restricted
   preview with the new build and production-equivalent attestation. Keep
   cold-cache and warm-cache runs separate. Aim for at least 30 comparable
   observations per path to start. Sample across sessions and report failure
   rates, sample size, median and p95. Fix attestation errors before
   interpreting latency. Record only aggregate measurements, never tokens.
2. **Give the pilot a hard Storage request budget.** Keep the reader and
   publisher together in us-east1. Start with a monthly project ceiling of
   3,400 Class A attempts, a reader ceiling of 1,000 Cloud Storage read
   attempts per UTC day (31,000 in a 31-day month), split since 2026-12-26
   into 800 for the fire map and 200 for Galicia, and a separate allowance
   for publisher reads. Treat these as internal caps and verify the buffer
   with the other linked projects, source buckets, retained objects, errors
   and any outbound transfers. Use the existing shared counters pattern for
   small reservations per instance only if necessary. In-memory read caching
   can reduce requests, but has no effect on the shared maximum. Count failed
   attempts conservatively. For an exhausted budget or unavailable counter,
   use already cached usable data or report temporary unavailability. The
   speculative batch can be skipped while the first view stays visible.
3. **Test the protections and publication recovery.** Test two readers
   competing for the last allowance, manual retries within a two-hour slot,
   budget exhaustion with and without cached data, and consistent versions
   across the initial and batch responses. In the private environment,
   verify that interrupted writes retain the last publication, a missing
   slot triggers a freshness alert, and a failed batch preserves the active
   map. Use synthetic data for these tests. Compare current live storage and
   delayed billing metrics before increasing activity.
4. **Run a bounded cloud pilot after direct approval.** Schedule every two
   hours for 24 hours while the current public site remains in service.
   Confirm publication age stays under 150 minutes in normal operation, the
   reader does not call NASA, and observed Cloud Storage consumption fits the
   account-wide budget. Confirm the preview meets the first-view targets and
   that switching after preload uses zero new requests. If the added benefit
   is unclear or App Check failures increase, keep the release in preview.
5. **Prepare a staged release and rollback.** Record the current EU API
   revision and Firebase release. Reuse the validated US map reader, leave
   historical ingestion on its existing path, and request direct approval to
   change the web's API target. After release, verify both map layers in a
   normal browser. On repeated failed publications, increased load failures
   or budget pressure, restore the preceding Firebase release and pause the
   two-hour trigger. The existing API remains available for this rollback.

Storage account estimates are based on the configured cadence and operation
counts. They do not establish the final bill. Review the [Storage pricing
and Always Free allowances](https://cloud.google.com/storage/pricing) before
activating the pilot. Cloud Run, Firebase and Firestore usage are tracked
separately.

### Follow-up checks

The hosted baseline attempt with Chrome and real App Check reached Firebase
Hosting (HTTP 200). App Check returned HTTP 403 before the first detection
request, so no cold-cache or warm-cache public latency comparison is valid.
Resolve or reproduce this in a normal browser before selecting a public
release. The private pilot isolates that dependency.

The quota guard uses Firestore transaction counters per snapshot bucket.
Reader and publisher reads have separate ceilings; publisher write
reservations count toward a separate monthly ceiling. If the guard is
unavailable or exhausted, it denies the next Storage call. Private stage
measurements must include the latency of that reservation. This caps this
app's traffic, while other linked projects and administrative operations
still need separate accounting.

On the staging API with the guard enabled, HTTP access verified that the
first view and preload share a version, and Firestore recorded nine read
reservations for the pair. The same five-run benchmark from Spain then
measured medians of 1.46 s to the visible view, 4.07 s to complete preload,
and 326 ms to change both controls. The first sample reached 2.53 s to the
visible view. This benchmark again used a local build and excluded App
Check and map tiles. The quota transactions add latency. The follow-up implementation reserves the worst-case read count once per
request: three for the initial view and six for preload. The request
consumes its reserved reads and refuses any overrun before issuing another
Storage call. The writer is unchanged. Local tests verify atomic debit,
shared cap contention, and failure before contacting the bucket. Benchmark
both reader revisions against the same private snapshot before deciding
whether to release.

### Private pilot results (2026-11-27)

All 12 scheduled Cloud Run executions from 2026-11-22 20:05 UTC to
2026-11-23 18:05 UTC completed successfully and logged distinct publication
IDs. From task creation to completion the jobs took about 21–56 seconds.
Cloud Tasks reports no pending tasks. The public API remained on revision
wildfire-api-00029-zrr.

Firestore recorded 96 Class A reservations (8 per slot), 39 publisher reads
(including 3 from the manual check), and 54 reader reservations from private
probes on November 22. There were no reader reservations on November 23.
These are application counters, not a complete billing report. Publication
timestamps show that no slot was missed. They do not establish continuous
browser availability or validate an automatic missed-publication alert.

### Reader reservation comparison (2026-11-27)

The first preparation run was refused by the budget guard. A later manual
run succeeded with the temporary reader and writer permissions and produced
version 4d307604e70f43f0b218523ac88549be. Both private revisions read that
same version. Five paired HTTP samples per revision gave these medians:

| API stage | One transaction per object | One transaction per request |
| --- | ---: | ---: |
| Initial detection response | 1,220 ms | 597 ms |
| Preload response | 2,462 ms | 843 ms |
| Initial server time | 1,097 ms | 424 ms |
| Preload server time | 2,133 ms | 524 ms |

These are HTTP timings from the same client and publication, not browser
first-paint or production traffic measurements. The sample size does not
establish a reliable p95. The new revision has a private test tag and 0% of
the normal staging traffic. Twenty-one focused backend tests passed.
The production release, normal-browser attestation measurement and monthly
billing reconciliation remain pending.

### Release checks (2026-11-28)

- The deployed bundle matches the expected app ID and reCAPTCHA Enterprise
  key. The key is score-based, has no test override, and allows both current
  Firebase Hosting domains. The operator credential could not read the
  private App Check configuration to verify the risk threshold.
- For the preceding seven days, production Cloud Run request logs show 191
  requests and none to /fires. The project-wide App Check consumed API
  metric reported two HTTP 403 responses and no recorded successes in the
  queried series. The headless baseline also failed before calling /fires.
  These results do not establish how a normal user session behaves. The
  desktop browser helper could not launch from the obsolete project cwd.
- Cloud Monitoring returned all nine eligible-region queries across the
  three linked projects. From November 1 to November 27 at 23:08 UTC, it
  recorded 400 Storage API operations, approximately 3.09 MB of sent data,
  and approximately 2.98 MB as the sum of peaks of the storage series.
  These counts cover visible telemetry and are not billed quantities or a
  Cloud Billing reconciliation. The transfer metric is not limited to
  chargeable external transfer. Storage measurements include reported
  soft-deleted objects.
- The read-only freshness probe found the private snapshot fresh at 8.4
  minutes of age. Synthetic verification covered the stale threshold at
  150 minutes, the 24-hour expiry boundary and malformed metadata. The
  probe has not been scheduled and does not send alerts.

Before public deployment, confirm that a normal visit obtains an App Check
token and loads detections, then measure the first useful map. Keep the
current public release active until that verification and billing review.

### Release candidate (2026-12-02)

- The user reported that the existing map showed a count in an ordinary
  browser. Separately, production request logs contained two 200 responses
  from /fires on November 27 UTC. No fresh request could be attributed to
  the user's latest opening. The normal-browser median/p95 remains
  unmeasured; verify actual App Check and the live first-view timing on the
  release, with immediate Hosting rollback if detections fail.
- November telemetry in the eligible regions across the three linked
  projects recorded 400 Storage API operations, approximately 3.09 MB sent
  and approximately 3.17 MB as the sum of peak storage series. December's
  initial query reported approximately 1.88 MB in summed storage-series
  peaks and no request or transfer series yet. All nine queries per period
  succeeded. These are telemetry measurements, not invoiced quantities.
  A definitive billing export was not visible in accessible datasets.
- The production reader can run in snapshot-only mode while preserving
  App Check and Firestore limits. The existing EU API is kept for the
  previous frontend and independent history ingestion. The US build origin
  is explicitly allowlisted alongside the existing EU origin.
- A new success log is emitted only after publishing a new pointer. The
  Cloud Monitoring configuration is prepared offline and disabled until
  an actual production metric point is observed. No delivery channels
  are configured.

On 2026-12-02, the approved rollout deployed Firebase Hosting version
f55d729ff6574416 and US reader revision wildfire-map-api-00001-bgt. The
canonical site displayed 23 detections and 14 possible clusters for the same
publication. Both refresh requests and their version-pinned preloads
returned HTTP 200. The map retained its count while refresh was in flight.
Requests without App Check to the data endpoints returned HTTP 403.

Cloud Scheduler was enabled for minute 5 every two hours in UTC. Cloud
Monitoring policy 10772754144245597856 was enabled after the first real
publication datapoint, with no notification channels. The browser check
covers functionality. A representative median/p95 and reconciled billed
usage are still pending. See [production rollout](DEPLOYMENT.md#opt-in-map-publication-rollout).

### Measurement update (2026-12-05)

Successful production first-view API logs for the 24-hour map view before and
after the switch had very few samples. The EU reader returned a median of
1,053 ms and p95 of 2,434 ms (n=3). The US reader returned a median of 3,223 ms
and p95 of 3,742 ms (n=2). These are server timings for matched, non-refresh
requests in the 30-day log query. They do not measure app rendering, browser
cache or a representative improvement. A 30-iteration synthetic benchmark
measured cold incident generation at 197 ms median and 253 ms p95, with
cached retrieval below 0.01 ms. In 30 simulated pairs of independent
window requests, parallel execution reduced the time to finish both from
109 to 59 ms at the median (46%) and from 123 to 74 ms at p95 (40%).
In the map implementation, the active view renders as soon as its request
returns. The parallel request starts warming the secondary view earlier.
The benchmark does not exercise public App Check or browser rendering.

December-to-date Cloud Monitoring returned 400 API operations, including 225
object writes and 101 object reads, across three linked projects and eligible
US locations. It returned 959,167 bytes sent and 2,878,753 summed peak storage
bytes. The nine time-series queries succeeded. These totals include
operational requests and do not classify billed SKUs or account credits. The
accessible BigQuery datasets contained no billing export. The published
operating caps reserve up to 3,400 Class A and 33,000 Class B attempts in a
31-day month for this application, including reader and publisher
reservations. Reconciliation against charges and credits remains open.

## Periodic publication

**Decision.** Build and locally validate a scheduled publisher and a public
reader. The publisher acquires and validates data, prepares detections and
possible clusters from the same input for each supported window, and publishes
a complete version atomically. Public reads use the latest usable publication.
Opening the map prioritizes the visible view. Manual refresh starts both
selected-window requests in parallel and paints the active response without
waiting for the secondary response. A pinned batch warms the missing views
so layer and window changes use browser cache. The refresh shows the age of
the displayed publication.

| Benefit | Cost or limit |
| --- | --- |
| With a usable snapshot, the first uncached map read no longer waits for NASA. | Cloud Run startup, App Check, storage reads and rendering still contribute to latency. |
| A NASA outage can leave the last usable map available. | Data can age silently unless the job is monitored and the UI distinguishes stale, unavailable and valid empty results. |
| Both layers derive from one input, and reads avoid repeated clustering. | A publish must version the pair together and preserve the previous valid pair if either artifact fails. |
| Public traffic no longer drives NASA calls on the snapshot read path. | Scheduled work runs even with no visitors. Cadence adds publication delay and incurs processing and storage costs. |

Where input windows coincide, a capture can also feed the analytical history.
That makes scheduled work useful independently of traffic. BigQuery writes
remain separate from serving the map and may fail independently. The file-based pilot is opt-in through
`MAP_SNAPSHOT_DIR`. See milestone 3.4 in
[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

## Files likely involved

- `frontend/src/hooks/useMapData.js`
- `backend/published_map.py`
- `frontend/src/services/fireApi.js`
- `frontend/src/services/requestLifecycle.js`
- `frontend/src/components/FireMap.jsx`
- `backend/main.py`
- `backend/fire_data.py`
- `backend/nasa_client.py`
- `backend/incident_clustering.py`
- focused frontend and backend tests for whichever bottleneck is confirmed

## Additional budgets to set from the baseline

Record the API time on a warm backend, the payload and memory limits per
window, and the longest acceptable interaction stall on the representative
mobile device. Review the proposed first-load targets with these measurements.

## Verification

- Use deterministic synthetic detections; benchmarks must not call NASA.
- Compare before/after medians and a slow-percentile sample for each state.
- Confirm data counts, cluster membership, freshness headers, and cache behavior
  are unchanged.
- Run the relevant subsystem tests, frontend lint, and build.

## Acceptance criteria

- The dominant delay is demonstrated with reproducible measurements.
- The selected change improves that stage without increasing NASA request rate.
- Loading, stale, empty, rate-limited, and error states remain explicit.
- No performance telemetry contains visitor or fire-location data.
