[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Capture', 'Publish', 'Preview')]
    [string]$Mode,
    [Parameter(Mandatory)]
    [string]$Python,
    [Parameter(Mandatory)]
    [string]$Boundary,
    [string[]]$ExtraPythonPath = @()
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$pythonExecutable = (Resolve-Path -LiteralPath $Python).Path
$boundaryFile = (Resolve-Path -LiteralPath $Boundary).Path
$captureDirectory = Join-Path $root 'ml/data/weather-pilot/live'
$outputDirectory = Join-Path $root 'ml/artifacts/historical-demo'
$logDirectory = Join-Path $root 'ml/artifacts/daily-logs'
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
$log = Join-Path $logDirectory ("{0}-{1}.log" -f [DateTime]::UtcNow.ToString('yyyy-MM'), $Mode)
$previousPythonPath = $env:PYTHONPATH

Push-Location -LiteralPath $root
try {
    $paths = @((Join-Path $root 'ml/src'), (Join-Path $root 'backend')) +
        $ExtraPythonPath + @($previousPythonPath) | Where-Object { $_ }
    $env:PYTHONPATH = $paths -join [IO.Path]::PathSeparator
    $today = & $pythonExecutable -c 'from datetime import datetime; from zoneinfo import ZoneInfo; print(datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat())'
    if ($LASTEXITCODE -ne 0) { throw 'Could not determine today in Galicia' }
    $tomorrow = [DateTime]::ParseExact($today, 'yyyy-MM-dd', [cultureinfo]::InvariantCulture).AddDays(1).ToString('yyyy-MM-dd')
    $targetDay = if ($Mode -eq 'Publish') { $today } else { $tomorrow }
    $invocation = if ($Mode -eq 'Capture') {
        @('-m', 'wildfire_risk.weather_capture', $targetDay, $captureDirectory, '--all-stations')
    } else {
        $model = Join-Path $outputDirectory 'models.joblib'
        @('-m', 'wildfire_risk.prospective_demo', $boundaryFile, $model, $outputDirectory,
            '--day', $targetDay, '--weather-only')
    }

    $started = "{0} {1} {2}" -f [DateTime]::UtcNow.ToString('o'), $Mode, $targetDay
    Add-Content -LiteralPath $log -Value $started
    & $pythonExecutable @invocation 2>&1 | Tee-Object -FilePath $log -Append
    if ($LASTEXITCODE -ne 0) {
        Add-Content -LiteralPath $log -Value "Failed (exit $LASTEXITCODE)"
        throw "$Mode failed for $targetDay. See the local log."
    }
    if ($Mode -eq 'Publish' -and (Test-Path -LiteralPath $captureDirectory)) {
        $coverageReport = Join-Path $root 'ml/artifacts/expanded-evaluation/observations-coverage.json'
        & $pythonExecutable -m wildfire_risk.observation_features $captureDirectory $coverageReport 2>&1 |
            Tee-Object -FilePath $log -Append
        if ($LASTEXITCODE -ne 0) { throw 'Weather published, but observation evidence could not be updated' }
    }
    Add-Content -LiteralPath $log -Value 'Completed'
} finally {
    $env:PYTHONPATH = $previousPythonPath
    Pop-Location
}
