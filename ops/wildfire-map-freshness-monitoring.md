# Production map freshness monitoring (prepared, not activated)

These are local configuration artifacts for the production Cloud Run Job
`wildfire-map-publisher` in `us-east1`. They create no cloud resources by
themselves. The alert policy is deliberately disabled and has no notification
channels. Confirm the production job's project, region, and structured success
log before activation; the event contract is
`jsonPayload.event="map.publication.created"` and must be emitted only after a
new snapshot pointer is committed successfully.

## What the alert means

The counter metric records only successful new publication events. The metric
absence policy opens an incident after 9,000 seconds (150 minutes) without an
event. A 150-minute absence window is supported by Cloud Monitoring: the
documented range is 120 seconds to 23.5 hours, in whole-minute increments.
With a two-hour cadence, this leaves about 30 minutes after the next expected
slot before the alert threshold. Metric delivery/evaluation can add delay.

This detects missing successful publications, not the age of `source_at`. A
publisher might successfully publish data already stale; use the read-only
freshness probe and inspect the manifest for that separate condition. Metric
absence also requires at least one datapoint after the policy is created or
modified. Short gaps in log-based metrics can occur, so validate the metric
series and alert behavior before relying on it.

## Offline validation

From the repository root:

```powershell
python -c "import json,pathlib; [json.loads(pathlib.Path(p).read_text()) for p in ['ops/wildfire-map-publication-metric.json','ops/wildfire-map-publication-alert.json']]; print('JSON valid')"
```

Before creating anything, verify the production target and that the event is
present exactly once after a successful new commit:

```powershell
$project = 'project-d66d4e5f-ee28-4c77-845'
gcloud run jobs describe wildfire-map-publisher --project $project --region us-east1
gcloud logging read 'resource.type="cloud_run_job" AND resource.labels.job_name="wildfire-map-publisher" AND resource.labels.location="us-east1" AND jsonPayload.event="map.publication.created"' --project $project --limit 5 --format='json'
```

If the project, region, or emitted log shape differs, stop and edit both JSON
filters before proceeding. Do not emit a fake success log to seed the metric.

## Explicit activation procedure

Only perform these steps after reviewing the target project, metric filter,
policy, and billing implications:

```powershell
gcloud logging metrics create wildfire_map_publication_success --config-from-file=ops/wildfire-map-publication-metric.json --project $project
gcloud monitoring policies create --policy-from-file=ops/wildfire-map-publication-alert.json --project $project
```

The policy starts disabled. Confirm the metric receives a datapoint from a
real successful publication and inspect its resource labels, then find the
created policy ID and enable it explicitly:

```powershell
gcloud monitoring policies list --project $project --filter='displayName="Wildfire map publication missing for 150 minutes"'
gcloud monitoring policies update POLICY_ID --project $project --enabled
```

No notification channel is configured. The policy can open an incident in
Cloud Monitoring, but it will not send email/SMS/webhook notifications until a
channel is deliberately attached. For rollback, disable the policy first;
delete the policy and metric only after reviewing their use and retention.

References: [log-based metrics](https://docs.cloud.google.com/logging/docs/logs-based-metrics),
[metric-absence policies](https://docs.cloud.google.com/monitoring/alerts/metric-absence),
and [Cloud Monitoring policy creation](https://docs.cloud.google.com/monitoring/alerts/policies-in-api).
