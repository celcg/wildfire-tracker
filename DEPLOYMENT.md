# Deployment Guide

This guide records the current manual deployment contract. Automated production
delivery and infrastructure-as-code remain later roadmap work in
`IMPLEMENTATION_PLAN.md`.

The proposed Galicia risk extension has a separate local-first and future
deployment design in
[RISK_TECHNOLOGY_AND_DEPLOYMENT_PLAN.md](RISK_TECHNOLOGY_AND_DEPLOYMENT_PLAN.md).
Its new resources and configuration are not implemented by this document.
Publishing the historical demo or activating daily predictions requires direct
user authorization after the concrete release and costs are prepared.

## Required Validation

Pull requests and `main` pushes run the small Level 2 suite in
`.github/workflows/validate.yml` with two independent required jobs:

- `Backend smoke tests`
- `Frontend smoke tests and lint`

Configure branch protection for `main` to require both checks. A failure in one
application must not hide the result of the other. CI uses placeholder or local
configuration, mocks external services, and must not consume NASA quota or write
to Firestore or BigQuery. Very important changes receive the `full-validation` label
or a manual `.github/workflows/full-validation.yml` run. Releases require both
full application suites. `TESTING.md` defines the levels and triggers.

## Supported Runtimes

- Backend: Python 3.13.11 from `backend/.python-version`
- Frontend: Node.js 22.21.0 from `frontend/.nvmrc`, npm 10.9.4

Direct Python dependencies are declared in `backend/requirements.in`; the fully
resolved deployment set is pinned in `backend/requirements.txt`. Frontend
dependencies are installed from `frontend/package-lock.json` with `npm ci`.

### Dependency Updates

Update dependencies deliberately rather than removing version pins. For Python,
change one direct version in `requirements.in`, resolve it in a clean Python
3.13.11 environment, and replace `requirements.txt` with the complete output of
`python -m pip freeze`. Review every transitive change, reinstall that lock in a
second clean environment, and run the full backend suite before merging.

For the frontend, update one dependency with `npm install package@version`,
review both `package.json` and `package-lock.json`, then run tests, lint, and the
production build. Use `npm ci` once more to verify that the lockfile reproduces a
clean install. Runtime version changes must update `.python-version`, `.nvmrc`,
the `engines` field, CI, and this guide together.

## Backend Build Strategy

The backend uses a Cloud Run source deployment, not a repository Dockerfile.
Google Cloud Buildpacks build `backend/` using `.python-version` and
`requirements.txt`; the `Procfile` starts one Uvicorn process:

```text
web: uvicorn main:app --host 0.0.0.0 --port $PORT
```

Cloud Run provides process scaling. The NASA cache, refresh lock, and retry state
remain local to each instance, so adding Uvicorn workers would duplicate those
resources and upstream coordination. Keep one worker unless that architecture is
changed deliberately.

The production request timeout target is 60 seconds. NASA also has separate
5-second connect and 30-second socket-inactivity timeouts plus response byte and
row limits; these are not a strict end-to-end 35-second deadline. Keep
concurrency at or below 20 until load tests establish a different safe value.
Preserve the current runtime service account, Secret Manager bindings,
environment variables, ingress, and public access policy during source
deployments.

Deploy from the repository root after backend validation:

```bash
gcloud run deploy wildfire-api --source backend --region europe-west1 --timeout 60 --concurrency 20
```

Do not pass broad `--set-env-vars` or `--set-secrets` flags during routine code
deployments because they can replace existing production configuration. Verify
configuration separately with `gcloud run services describe` before deployment.

Smoke-test only the liveness endpoint, which consumes no NASA quota:

```bash
curl https://wildfire-api-440479996053.europe-west1.run.app/
```

If the new revision is unhealthy, direct traffic back to the previous healthy
Cloud Run revision. Do not delete the failed revision until its logs and build
metadata have been inspected.

## Frontend Build Strategy

Build with the production API and public Firebase/App Check values from the
deployment environment:

```bash
cd frontend
npm ci
npm test
npm run lint
npm run build:production
firebase deploy --only hosting
```

`build:production` fails before Vite runs unless `VITE_API_URL` and all four
Firebase/App Check variables are available in the shell or a production env
file. This prevents publishing a bundle that Cloud Run will reject for missing
App Check.

After deployment, open the canonical Hosting URL and verify that the page loads,
the API returns detections, App Check succeeds, and both map layers can be
selected. If the release is unhealthy, use Firebase Hosting release history to
roll back to the prior version.

## Opt-in map publication rollout

The map went live on 2026-12-02. Firebase Hosting version f55d729ff6574416
uses Cloud Run revision wildfire-map-api-00001-bgt in us-east1. The first
production snapshot was published by wildfire-map-publisher-jzmbp. Cloud
Scheduler job wildfire-map-bihourly in europe-west1 invokes the US publisher
at minute 5 every two hours UTC. A manual Scheduler dispatch returned HTTP
200 and its Cloud Run execution, wildfire-map-publisher-tdbrq, succeeded.
Cloud Monitoring freshness policy
10772754144245597856 is enabled without notification channels. The Hosting
rollback version is 4b5c58ecad742bbd. It uses the existing EU API.

Cloud Storage Always Free is a release requirement. Use the private regional
Standard bucket wildfire-map-snapshots-us-440479996053 in us-east1, already
validated in the pilot. Keep the public EU API and its historical ingestion
on their existing path. Use a separate production US map service and keep
staging private. Validate the billing account's available margin, including
the other linked projects, before enabling recurring work.

After direct approval, use the same validated image digest for the US reader
and publisher. Give the reader object read permissions on only the map bucket,
access to the existing client HMAC secret, and transactional Firestore access
to the existing database. Keep APP_CHECK_REQUIRED and CLIENT_ID_REQUIRED
enabled and RATE_LIMIT_BACKEND set to firestore. Give the writer object read,
create and overwrite access only on the map bucket, transactional access to
the same Firestore database, and access to the existing NASA secret. The
scheduler identity can invoke only the publisher job. The bucket uses uniform
access, public access prevention and the repository lifecycle rule.

Set MAP_SNAPSHOT_ONLY=true on the US reader. It serves the map views for
1/3/5 days and the pinned preload. It does not need the NASA secret, BigQuery
or historical Scheduler credentials. Both services need the map budget
guard enabled and MAP_SNAPSHOT_DIR unset. Keep the project-wide dependency
configuration such as Firestore and Firebase App Check pointed at the same
project as the deployed frontend.

~~~bash
gcloud run jobs deploy wildfire-map-publisher --project "$PROJECT" --region us-east1 \
  --image "$BACKEND_IMAGE_DIGEST" --command /cnb/process/publisher \
  --service-account "$PUBLISHER_SA" --tasks 1 --parallelism 1 --task-timeout 300s --max-retries 0 \
  --set-env-vars "MAP_SNAPSHOT_BUCKET=$BUCKET,MAP_STORAGE_BUDGET_ENABLED=true" \
  --set-secrets "NASA_KEY=$NASA_SECRET_VERSION"

gcloud run jobs execute wildfire-map-publisher --project "$PROJECT" --region us-east1 --wait

gcloud run deploy wildfire-map-api --project "$PROJECT" --region us-east1 \
  --image "$BACKEND_IMAGE_DIGEST" --command /cnb/process/web \
  --service-account "$READER_SA" --allow-unauthenticated --concurrency 20 --timeout 60 \
  --set-env-vars "MAP_SNAPSHOT_ONLY=true,MAP_SNAPSHOT_BUCKET=$BUCKET,MAP_STORAGE_BUDGET_ENABLED=true,APP_CHECK_REQUIRED=true,CLIENT_ID_REQUIRED=true,RATE_LIMIT_BACKEND=firestore,FIRESTORE_PROJECT_ID=$PROJECT" \
  --set-secrets "CLIENT_ID_HASH_SECRET=$CLIENT_SECRET_VERSION"
~~~

The reader is reachable from browsers at Cloud Run level. Firebase App Check
and client rate limiting protect its data endpoints. Verify the fresh snapshot,
liveness, rejected unauthenticated data requests, and a valid first view plus
preload. A failed gate stops the release. Publish the frontend only with the
US reader URL returned by Cloud Run and verify that the canonical Hosting
site refreshes with App Check. Watch for both latency and failures. Revert
Hosting if the new path cannot load live data.

Enable recurring publication only after the manual checks and direct approval.
Schedule one attempt every two hours at minute 5 UTC and confirm a successful
structured publication event before enabling the [freshness incident
policy](ops/wildfire-map-freshness-monitoring.md).

~~~bash
gcloud scheduler jobs create http wildfire-map-bihourly --project "$PROJECT" \
  --location "$SCHEDULER_REGION" --schedule '5 */2 * * *' --time-zone UTC \
  --uri "https://run.googleapis.com/v2/projects/$PROJECT/locations/us-east1/jobs/wildfire-map-publisher:run" \
  --http-method POST --oauth-service-account-email "$SCHEDULER_SA" --max-retry-attempts 0
~~~

The current format writes eight objects per publication. Hourly publication
would require up to 5,952 writes in a 31-day month and exceed the 5,000 Class A
allowance before other use. Two-hour publication would require up to 2,976
writes, plus retries and any other Class A operations on the billing account.
It also uses up to 36 NASA requests a day, plus independent legacy/history
traffic. A cold initial view and full preload reserve up to nine object
reads. The local parallel-refresh change reserves up to eleven reads on its
usual path, or twelve if the secondary view needs a pinned recovery. The
existing Firestore cap still applies: 800 reads per UTC day for the fire map
and a separate 200 for the Galicia forecast, 1,000 in total. Each instance
checks the forecast at most every 30 minutes per date and keeps the last one it
loaded when a check fails. Estimate reads from real traffic and
budget them alongside job reads, storage volume, soft delete, and transfers.
Check account-wide consumption, then define and test operating limits before
public activation. Budget notifications alone do not prevent overages.
See [Cloud Storage Always Free and transfer pricing](https://cloud.google.com/storage/pricing).
On rollback, pause the new scheduler, disable the publication alert, and
restore the previous Firebase Hosting version. The original EU API and its
history ingestion remain in service. Keep the bucket long enough for
investigation.

Google references: [scheduled executions](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule),
[object lifecycle](https://docs.cloud.google.com/storage/docs/lifecycle), and
[generation preconditions](https://docs.cloud.google.com/storage/docs/request-preconditions).

### Private 24-hour pilot

Use the [one-time task runbook](ops/wildfire-map-pilot-tasks.md) for the
private pilot. The staging API stays behind Cloud Run IAM. Enable
MAP_STORAGE_BUDGET_ENABLED on both the publisher and API, with time-limited
access to the existing Firestore database for both identities. The app
reserves attempted Storage calls transactionally, including failed calls.
The UI can keep usable cached data when the reader declines fresh reads.
Review the additional Firestore operations and their account usage as well.

One-shot tasks invoke the private publisher via an identity with only job
invocation access. The queue allows one attempt per task. Check execution
success, manifest age, Firestore budget counters and the two-view version
contract. If an issue occurs, pause the pilot queue before the next slot.

The public reference before this pilot is API revision
wildfire-api-00029-zrr and Firebase Hosting version 4b5c58ecad742bbd.
Confirm both pins again before an approved public rollout. If that rollout
needs reversal, direct Hosting back to its verified previous version and
pause the recurring trigger. Use the existing service revision for API
rollback if its traffic was changed.

### Read-only freshness check

From the repository root, use the operator's existing Cloud credentials:

~~~powershell
python ops/Test-WildfireMapFreshness.py --self-test
python ops/Test-WildfireMapFreshness.py
~~~

The live probe reads the active pointer and its manifest, at most two objects
from the private US staging bucket. Exit 0 means fresh. Exit 1 means stale
or expired. Exit 2 means absent, inconsistent, or unreadable. It does not
run the publisher, read fire payloads, change settings, or send alerts.
This manual check does not validate an automatic freshness alert.

## Schema Order

The checked-in DDL uses validated identifier placeholders. Render it from
`backend/` using the target `BIGQUERY_PROJECT_ID` and `BIGQUERY_DATASET`, inspect
the generated SQL, and only then submit it with `bq query --use_legacy_sql=false`:

```bash
python render_bigquery_sql.py create_bigquery_schema.sql > rendered-schema.sql
python render_bigquery_sql.py migrate_fire_detection_quality.sql > rendered-migration.sql
```

Use the schema resource when provisioning a new dataset. For an existing
deployment, run each applicable reviewed migration before deploying code that
writes new fields. In particular, `migrate_fire_detection_quality.sql` must run
before the quality-aware ingestion code is enabled. Generated `rendered-*.sql`
files are deployment artifacts and must not be committed.

Schema changes and application releases must remain separately reversible. Never
run schema SQL from tests or a public API request.
