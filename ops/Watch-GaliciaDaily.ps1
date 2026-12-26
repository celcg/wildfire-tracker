[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][string]$Boundary,
    [string[]]$ExtraPythonPath = @()
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$runnerPath = Join-Path $PSScriptRoot 'Invoke-GaliciaDaily.ps1'
$logDirectory = Join-Path $root 'ml/artifacts/daily-logs'
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
$watchLog = Join-Path $logDirectory 'watch.log'
$lastAttempt = @{}
$madrid = [TimeZoneInfo]::FindSystemTimeZoneById('Romance Standard Time')
$hours = [ordered]@{ Publish='00:01'; Preview='18:30'; Capture='23:55' }

Add-Content -LiteralPath $watchLog -Value ("{0:o} Watch started (PID {1})" -f [datetimeoffset]::UtcNow, $PID)
while ($true) {
    $observed = [TimeZoneInfo]::ConvertTime([datetimeoffset]::UtcNow, $madrid)
    foreach ($mode in $hours.Keys) {
        $at = [timespan]::Parse($hours[$mode])
        if ($observed.TimeOfDay -lt $at -or $observed.TimeOfDay -ge $at.Add([timespan]::FromMinutes(2)) -or
            $lastAttempt[$mode] -eq $observed.Date) { continue }

        $lastAttempt[$mode] = $observed.Date
        try {
            & $runnerPath -Mode $mode -Python $Python -Boundary $Boundary -ExtraPythonPath $ExtraPythonPath |
                Out-Null
        } catch {
            Add-Content -LiteralPath $watchLog -Value ("{0:o} {1}: {2}" -f [datetimeoffset]::UtcNow, $mode, $_.Exception.Message)
        }
    }
    Start-Sleep -Seconds 20
}
