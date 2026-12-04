# Private 24-hour publisher pilot

This runbook configures a bounded set of 12 one-time Cloud Tasks, spaced two
hours apart at minute `:05` UTC. Each task makes one OAuth-authenticated HTTP
request to the Cloud Run Jobs `run` endpoint for
`wildfire-map-publisher-stage`. There is no Cloud Scheduler job and no recurring
trigger. The script is dry-run by default; it creates tasks only with `-Apply`.

## Fixed scope

- Project: `project-d66d4e5f-ee28-4c77-845`
- Region: `us-east1`
- Queue: `wildfire-map-pilot-24h`
- Job: `wildfire-map-publisher-stage`
- Tasks: 12, at the supplied start time and every 2 hours thereafter (last at
  start + 22 hours)
- Retries: disabled by queue configuration (`maxAttempts=1`)

The tasks will invoke the staging job and may write whatever outputs that job
is configured to publish. They do not change job configuration, IAM, queue
configuration, or deploy anything. Review the staging job's destination before
using `-Apply`.

## Preconditions

1. Install/authenticate the Google Cloud CLI and select an account allowed to
   create tasks in this project. Check `gcloud auth list` and
   `gcloud config get-value project`.
2. The staging Cloud Run Job must exist in `us-east1` and its output target must
   be the intended staging destination.
3. Create a dedicated task invoker service account in the project. Grant it
   `roles/run.invoker` on this Cloud Run Job. The operator creating tasks needs
   `iam.serviceAccounts.actAs` on this account and permission to create Cloud
   Tasks in the queue.
4. The Cloud Tasks service agent must be enabled and authorized by Google Cloud
   to mint OAuth tokens for the task service account.
5. Create the queue once with retries disabled:

   ```powershell
   $project = 'project-d66d4e5f-ee28-4c77-845'
   gcloud tasks queues create wildfire-map-pilot-24h `
     --location=us-east1 `
     --project=$project `
     --max-attempts=1
   ```

   If the queue already exists, inspect it instead of recreating it:

   ```powershell
   gcloud tasks queues describe wildfire-map-pilot-24h `
     --location=us-east1 `
     --project=project-d66d4e5f-ee28-4c77-845 `
     --format='yaml(name,retryConfig)'
   ```

   Do not apply the task script unless `retryConfig.maxAttempts` is `1`. The
   script checks this before creating tasks.

## Dry run and apply

Choose an explicit future UTC start that falls on minute `:05`, for example
`2026-12-01T00:05:00Z`. Supply the dedicated service account email:

```powershell
$start = '2026-12-01T00:05:00Z'
$invoker = 'wildfire-map-pilot-invoker@project-d66d4e5f-ee28-4c77-845.iam.gserviceaccount.com'
.\ops\New-WildfireMapPilotTasks.ps1 -StartUtc $start -InvokerServiceAccount $invoker
```

Review the printed 12 deterministic task IDs and timestamps. To create them,
run the same command with `-Apply`:

```powershell
.\ops\New-WildfireMapPilotTasks.ps1 -StartUtc $start -InvokerServiceAccount $invoker -Apply
```

The script refuses a non-UTC or non-`:05` start, any project other than the
fixed project, a service account outside that project, a missing or retrying
queue, a past schedule, or task ID collisions. IDs are derived from each UTC
slot, so the same start time is reproducible and cannot silently enqueue a
second copy.

## Observe and stop

List or inspect tasks without changing them:

```powershell
gcloud tasks list --queue=wildfire-map-pilot-24h --location=us-east1 --project=project-d66d4e5f-ee28-4c77-845
```

To stop remaining scheduled executions, pause the queue or delete its pending
tasks using `gcloud tasks` commands. Already dispatched Cloud Run Jobs continue
independently and must be stopped through Cloud Run Jobs if needed. Deleting
the queue is not part of normal cleanup because it is a separate cloud change.

The first pilot was queued from 2026-11-22T20:05:00Z through
2026-11-23T18:05:00Z. The queue reported all 12 tasks. The temporary Firestore
grants expire at 2026-11-24T01:27:54Z.

After the pilot, compare the task slots against the Cloud Run execution list:

~~~powershell
gcloud run jobs executions list --job=wildfire-map-publisher-stage --region=us-east1 --project=project-d66d4e5f-ee28-4c77-845
~~~

Check each execution status, application publication event and reservation
count. The successful manual check before the first slot establishes the
reader/publisher permissions but does not count as a scheduled execution.
