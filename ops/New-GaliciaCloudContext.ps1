[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Backend,
    [Parameter(Mandatory)][string]$Boundary,
    [Parameter(Mandatory)][string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$backendPath = (Resolve-Path -LiteralPath $Backend).Path
$boundaryFile = (Resolve-Path -LiteralPath $Boundary).Path
$output = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $output) { throw 'Cloud build context must be new.' }
if (-not (Test-Path -LiteralPath (Join-Path $backendPath 'galicia_weather.py'))) {
    throw 'Use the regional snapshot backend checkout with the Galicia reader.'
}
$package = Join-Path $output 'ml/wildfire_risk'
$resources = Join-Path $output 'galicia-resources'
New-Item -ItemType Directory -Path $package,$resources | Out-Null
Get-ChildItem -LiteralPath $backendPath -File -Filter '*.py' |
    Where-Object Name -NotMatch '^test_' | Copy-Item -Destination $output
Copy-Item -LiteralPath (Join-Path $backendPath 'requirements.txt') -Destination $output
Get-ChildItem -LiteralPath (Join-Path $root 'ml/src/wildfire_risk') -File -Filter '*.py' |
    Copy-Item -Destination $package
Copy-Item -LiteralPath (Join-Path $root 'ml/config/sources.toml') -Destination $resources
Copy-Item -LiteralPath $boundaryFile -Destination (Join-Path $resources 'ES11-region-01m-4326-2024.geojson')
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'GaliciaCloud.Dockerfile') -Destination (Join-Path $output 'Dockerfile')
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'requirements-galicia-cloud.txt') -Destination (Join-Path $output 'requirements-galicia.txt')
Write-Output $output
