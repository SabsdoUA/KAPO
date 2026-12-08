#requires -Version 7.0
[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('kapo-mvp')][string]$Scenario = 'kapo-mvp',
    [switch]$ResetSyntheticData
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$manifest = Get-Content -LiteralPath (Join-Path $root 'tests/fixtures/seed_manifest.json') -Raw |
    ConvertFrom-Json -AsHashtable
$entries = @($manifest.scenarios[$Scenario].services | Where-Object { 'full' -in $_.profiles })
if ($entries.Count -eq 0) { throw 'No fixtures are registered for this profile.' }
$mode = if ($ResetSyntheticData) { 'Restore reserved synthetic rows' } else { 'Seed missing synthetic rows' }
if (-not $PSCmdlet.ShouldProcess("$Scenario on the isolated test stack", $mode)) { return }
$taskFlags = if ($ResetSyntheticData) { @('--reset-synthetic-data') } else { @() }

Push-Location $root
try {
    $endpoint = if ($env:DOCKER_HOST) { $env:DOCKER_HOST } else {
        & docker context inspect --format '{{.Endpoints.docker.Host}}'
        if ($LASTEXITCODE -ne 0) { throw 'Could not verify the Docker context.' }
    }
    if ($endpoint -notmatch '^(npipe:/{4}\.\/pipe\/|unix:///)') {
        throw 'Synthetic seeding requires a local Docker socket.'
    }
    $envFile = Join-Path $root 'artifacts/test-stack/.env'
    if (-not (Test-Path -LiteralPath $envFile)) { throw 'Run the isolated TestStack bootstrap first.' }
    if (-not (Select-String -LiteralPath $envFile -Pattern '^PROVIDER_MODE=fake$' -Quiet)) {
        throw 'Seeding requires the local fake provider profile.'
    }
    $active = (Get-Content infrastructure/compose/active-services.json -Raw | ConvertFrom-Json).services.name
    $compose = @('compose','-p','kapo-test','--env-file',$envFile,'--profile','full','-f','infrastructure/compose/compose.yml','-f','infrastructure/compose/application.yml')
    foreach ($name in $active) { $compose += @('-f',"infrastructure/compose/$name.yml") }
    foreach ($entry in $entries) {
        if ($entry.name -notin $active) { throw "Seed service is inactive: $($entry.name)" }
        & docker @compose run --rm --no-deps -T -e PROVIDER_MODE=fake $entry.name python -m django $entry.command @taskFlags
        if ($LASTEXITCODE -ne 0) { throw "Seed failed for $($entry.name)." }
    }
} finally {
    Pop-Location
}
