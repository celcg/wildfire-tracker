[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][string]$Boundary,
    [Parameter(Mandatory)][ValidatePattern('^\d{4}-\d{2}-\d{2}$')][string]$Day,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [string[]]$ExtraPythonPath = @(),
    [switch]$LocalApi
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$pythonExecutable = (Resolve-Path -LiteralPath $Python).Path
$boundaryFile = (Resolve-Path -LiteralPath $Boundary).Path
$output = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $output) { throw 'Preview output directory must be new.' }

$artifactRoot = Join-Path $root 'ml/artifacts/historical-demo'
$weatherFile = Join-Path $artifactRoot "$Day.geojson"
$activityFile = Join-Path $artifactRoot 'activity.json'
$winterReport = Join-Path $root 'ml/artifacts/expanded-evaluation/winter-holdout.json'
$previousPythonPath = $env:PYTHONPATH
$previousOut = $env:VITE_OUT_DIR
$previousFlag = $env:VITE_GALICIA_WEATHER_PREVIEW
$previousApi = $env:VITE_API_URL

try {
    $paths = @((Join-Path $root 'ml/src'), (Join-Path $root 'backend')) +
        $ExtraPythonPath + @($previousPythonPath) | Where-Object { $_ }
    $env:PYTHONPATH = $paths -join [IO.Path]::PathSeparator
    $sourcesFile = Join-Path $root 'ml/config/sources.toml'
    $report = & $pythonExecutable -m wildfire_risk.release_check $weatherFile $boundaryFile $sourcesFile --day $Day --winter-report $winterReport
    if ($LASTEXITCODE -ne 0) { throw 'Weather artifact did not pass the release check.' }
    $manifest = ($report -join [Environment]::NewLine) | ConvertFrom-Json
    $activity = Get-Item -LiteralPath $activityFile
    if ($activity.Length -gt 2000000) { throw 'Activity data exceeds the preview size limit.' }
    $activityDocument = Get-Content -LiteralPath $activityFile -Raw | ConvertFrom-Json
    if (-not $activityDocument.periods -or -not $activityDocument.days) {
        throw 'Activity data does not match the Galicia preview contract.'
    }

    $env:VITE_GALICIA_WEATHER_PREVIEW = 'true'
    if ($LocalApi) { $env:VITE_API_URL = '/api' }
    $env:VITE_OUT_DIR = $output
    Push-Location -LiteralPath (Join-Path $root 'frontend')
    try {
        npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend preview build failed.' }
    } finally { Pop-Location }

    $dataDirectory = Join-Path $output 'galicia-data'
    New-Item -ItemType Directory -Path $dataDirectory | Out-Null
    $packagedWeather = Join-Path $dataDirectory "$Day.geojson"
    Copy-Item -LiteralPath $weatherFile -Destination $packagedWeather
    if ((Get-FileHash -LiteralPath $packagedWeather -Algorithm SHA256).Hash -ine $manifest.artifact_sha256) {
        throw 'The weather file changed during the preview build.'
    }
    Copy-Item -LiteralPath $activityFile -Destination (Join-Path $dataDirectory 'activity.json')
    $report | Set-Content -LiteralPath (Join-Path $dataDirectory 'release-check.json') -Encoding utf8
    Write-Output "Weather-only preview written to $output"
} finally {
    $env:PYTHONPATH = $previousPythonPath
    $env:VITE_OUT_DIR = $previousOut
    $env:VITE_GALICIA_WEATHER_PREVIEW = $previousFlag
    $env:VITE_API_URL = $previousApi
}
