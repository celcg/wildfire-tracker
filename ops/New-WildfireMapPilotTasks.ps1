[CmdletBinding()]
param(
    # First slot must be an explicit UTC timestamp on minute :05 (for example
    # 2026-12-01T00:05:00Z). The remaining 11 slots are every two hours.
    [Parameter(Mandatory = $true)]
    [string] $StartUtc,

    # Dedicated service account whose OAuth token invokes the Cloud Run Job.
    [Parameter(Mandatory = $true)]
    [string] $InvokerServiceAccount,

    # Creates tasks only when explicitly requested. No queue/job/IAM changes.
    [switch] $Apply
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectId = 'project-d66d4e5f-ee28-4c77-845'
$region = 'us-east1'
$queue = 'wildfire-map-pilot-24h'
$job = 'wildfire-map-publisher-stage'
$slotCount = 12
$intervalHours = 2
$runUrl = "https://run.googleapis.com/v2/projects/$projectId/locations/$region/jobs/${job}:run"
$oauthScope = 'https://www.googleapis.com/auth/cloud-platform'

if ($StartUtc -notmatch '^\d{4}-\d{2}-\d{2}T\d{2}:05:00Z$') {
    throw 'StartUtc must be an explicit UTC timestamp at minute :05, e.g. 2026-12-01T00:05:00Z.'
}

$start = [DateTimeOffset]::ParseExact(
    $StartUtc,
    "yyyy-MM-dd'T'HH:mm:ss'Z'",
    [Globalization.CultureInfo]::InvariantCulture,
    [Globalization.DateTimeStyles]::AssumeUniversal
).ToUniversalTime()

if ($InvokerServiceAccount -notmatch '^[a-z0-9][a-z0-9-]*@project-d66d4e5f-ee28-4c77-845\.iam\.gserviceaccount\.com$') {
    throw "InvokerServiceAccount must be a service account in project $projectId."
}

$tasks = for ($i = 0; $i -lt $slotCount; $i++) {
    $scheduled = $start.AddHours($i * $intervalHours)
    $taskId = 'wildfire-map-pilot-' + $scheduled.ToString('yyyyMMdd-HHmm', [Globalization.CultureInfo]::InvariantCulture)
    [pscustomobject]@{
        TaskId       = $taskId
        ScheduleTime = $scheduled.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", [Globalization.CultureInfo]::InvariantCulture)
        Url          = $runUrl
    }
}

if ($tasks.Count -ne $slotCount -or @($tasks | Where-Object { ([DateTimeOffset]::Parse($_.ScheduleTime)).Minute -ne 5 }).Count -gt 0) {
    throw 'Internal schedule validation failed.'
}

if (-not $Apply) {
    Write-Output "DRY RUN — no gcloud commands will be executed. Project=$projectId Region=$region Queue=$queue Job=$job"
    Write-Output "Invoker service account: $InvokerServiceAccount"
    $tasks | Format-Table TaskId, ScheduleTime, Url -AutoSize
    Write-Output 'To create these tasks, rerun with -Apply after completing ops/wildfire-map-pilot-tasks.md preconditions.'
    return
}

$now = [DateTimeOffset]::UtcNow
$pastSlots = @($tasks | Where-Object { [DateTimeOffset]::Parse($_.ScheduleTime).ToUniversalTime() -le $now })
if ($pastSlots.Count -gt 0) {
    throw "All 12 scheduled times must be in the future. First slot at or before now: $($pastSlots[0].ScheduleTime)."
}

if (-not (Get-Command gcloud -ErrorAction SilentlyContinue)) {
    throw 'gcloud was not found on PATH.'
}

# Fail closed unless the queue already exists and Cloud Tasks retries are off.
$queueJson = & gcloud tasks queues describe $queue --location=$region --project=$projectId --format=json 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Could not describe queue '$queue'. Create and configure it using ops/wildfire-map-pilot-tasks.md before applying. Details: $queueJson"
}
$queueConfig = ($queueJson -join "`n") | ConvertFrom-Json
$maxAttempts = $queueConfig.retryConfig.maxAttempts
if ($null -eq $maxAttempts -or [int]$maxAttempts -ne 1) {
    throw "Queue '$queue' must have retryConfig.maxAttempts=1; found '$maxAttempts'. No tasks were created."
}

# Preflight every deterministic ID before writing any tasks, avoiding a partial
# schedule caused by a collision from an earlier run.
foreach ($task in $tasks) {
    $existing = & gcloud tasks describe $task.TaskId --queue=$queue --location=$region --project=$projectId --format='value(name)' 2>$null
    if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace(($existing -join '').Trim())) {
        throw "Task '$($task.TaskId)' already exists. No tasks were created. Use a new explicit start time."
    }
}

foreach ($task in $tasks) {
    $gcloudArgs = @(
        'tasks', 'create-http-task', $task.TaskId,
        "--queue=$queue",
        "--location=$region",
        "--project=$projectId",
        "--url=$($task.Url)",
        '--method=POST',
        "--schedule-time=$($task.ScheduleTime)",
        "--oauth-service-account-email=$InvokerServiceAccount",
        "--oauth-token-scope=$oauthScope",
        '--header=Content-Type: application/json',
        '--body-content={}'
    )
    & gcloud @gcloudArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Task creation failed at '$($task.TaskId)'. Earlier tasks, if any, remain scheduled; inspect the queue before retrying."
    }
    Write-Output "Created $($task.TaskId) for $($task.ScheduleTime)"
}

Write-Output "Created all $slotCount one-time tasks. They stop after the final slot; no recurring trigger was configured."
