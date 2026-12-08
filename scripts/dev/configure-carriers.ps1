<#
.SYNOPSIS
Store Packeta and GLS access for the local Alpha stack and check it without creating a parcel.

.DESCRIPTION
Asks for each value (Enter keeps the current one), writes them to the workspace .env,
which is never committed, restarts the stack with the ordering services and runs
`check_carriers`, which only reads from the carriers' APIs.

.EXAMPLE
pwsh -File scripts/dev/configure-carriers.ps1
pwsh -File scripts/dev/configure-carriers.ps1 -CheckOnly
#>
param([switch]$CheckOnly)

$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '../..')
$envPath = Join-Path $root '.env'
if (-not (Test-Path -LiteralPath $envPath)) {
    throw 'No .env yet. Start Alpha once: pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake -Supply'
}

function Get-EnvValue([string]$name) {
    $line = Get-Content -LiteralPath $envPath | Where-Object { $_ -like "$name=*" } | Select-Object -Last 1
    if ($line) { $line.Substring($name.Length + 1) } else { '' }
}

function Set-EnvValue([string]$name, [string]$value) {
    $lines = [Collections.Generic.List[string]](Get-Content -LiteralPath $envPath)
    $index = $lines.FindIndex({ param($line) $line -like "$name=*" })
    if ($index -ge 0) { $lines[$index] = "$name=$value" } else { $lines.Add("$name=$value") }
    [IO.File]::WriteAllLines($envPath, $lines, [Text.UTF8Encoding]::new($false))
}

function Read-Setting([string]$name, [string]$prompt, [switch]$Secret, [string]$Pattern = '') {
    $current = Get-EnvValue $name
    $shown = if (-not $current) { 'empty' } elseif ($Secret) { 'set' } else { $current }
    while ($true) {
        $answer = if ($Secret) { Read-Host "$prompt [$shown]" -MaskInput } else { Read-Host "$prompt [$shown]" }
        if (-not $answer) { return }
        $answer = $answer.Trim()
        if ($answer -eq '-') { Set-EnvValue $name ''; return }
        if ($Pattern -and $answer -notmatch $Pattern) { Write-Host "  Unexpected format, try again." -ForegroundColor Yellow; continue }
        Set-EnvValue $name $answer
        return
    }
}

if (-not $CheckOnly) {
    Write-Host 'Enter keeps the current value, "-" clears it.' -ForegroundColor Cyan
    Write-Host "`nPacketa (client.packeta.com > Client support / API)" -ForegroundColor Cyan
    Read-Setting 'PACKETA_API_KEY' 'API key (16 characters)' -Pattern '^[0-9A-Za-z]{16}$'
    Read-Setting 'PACKETA_API_PASSWORD' 'API password (32 characters)' -Secret -Pattern '^[0-9A-Za-z]{32}$'
    Read-Setting 'PACKETA_ESHOP' 'Sender label (Senders > Indication; empty if you have one sender)'
    Read-Setting 'PACKETA_SK_HOME_CARRIER_ID' 'Slovak home delivery carrier ID (check_carriers lists it)' -Pattern '^[0-9]+$'

    Write-Host "`nGLS Slovakia (MyGLS API access from your GLS contact)" -ForegroundColor Cyan
    $current = Get-EnvValue 'GLS_API_URL'
    $mode = Read-Host "Environment: test or production [$(if ($current -like '*api.mygls.sk*') { 'production' } else { 'test' })]"
    if ($mode -eq 'production') { Set-EnvValue 'GLS_API_URL' 'https://api.mygls.sk' }
    elseif ($mode -eq 'test' -or -not $current) { Set-EnvValue 'GLS_API_URL' 'https://api.test.mygls.sk' }
    Read-Setting 'GLS_USERNAME' 'MyGLS API username (email)'
    Read-Setting 'GLS_PASSWORD' 'MyGLS API password' -Secret
    Read-Setting 'GLS_CLIENT_NUMBER' 'GLS client number' -Pattern '^[0-9]+$'
    if (-not (Get-EnvValue 'GLS_POINT_SOURCE')) { Set-EnvValue 'GLS_POINT_SOURCE' 'public' }

    $providers = Get-EnvValue 'PROVIDER_MODE'
    if (-not $providers) { $providers = 'fake' }
    Write-Host "`nRestarting Alpha with the new settings..." -ForegroundColor Cyan
    & pwsh -NoProfile -File (Join-Path $PSScriptRoot 'bootstrap.ps1') -Profile full -Providers $providers -Supply
    if ($LASTEXITCODE -ne 0) { throw 'Alpha did not start; see the output above.' }
}

Write-Host "`nChecking carrier access (nothing is created)..." -ForegroundColor Cyan
& docker exec kapo-local-commerce-1 python -m django check_carriers
if ($LASTEXITCODE -ne 0) { throw 'A carrier refused the settings; see the line marked FAILED.' }
