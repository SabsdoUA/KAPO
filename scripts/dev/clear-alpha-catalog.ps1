#requires -Version 7.0
[CmdletBinding(DefaultParameterSetName='Check')]
param(
    [Parameter(Mandatory, ParameterSetName='Apply')][switch]$Apply,
    [Parameter(Mandatory, ParameterSetName='Resume')][string]$ResumeMediaBackup
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$origin = 'http://localhost:8080'
$backupDir = Join-Path $root 'artifacts/catalog-backups'
$compose = @('compose', '--env-file', '.env', '--env-file', 'artifacts/identity-keys.env',
    '--env-file', 'artifacts/identity-notifications-key.env', '--env-file', 'artifacts/supply-keys.env',
    '--profile', 'full', '-f', 'infrastructure/compose/compose.yml',
    '-f', 'infrastructure/compose/application.yml', '-f', 'infrastructure/compose/marketplace.yml',
    '-f', 'infrastructure/compose/identity.yml', '-f', 'infrastructure/compose/supply.yml')

function Invoke-Docker([string[]]$Arguments) {
    & docker @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Docker command failed with exit code $LASTEXITCODE." }
}

function Invoke-OwnerCommand([string]$Owner, [string[]]$Arguments, [switch]$WithBackup) {
    $code = Join-Path $root "backend/$Owner"
    $run = @('run', '--rm', '--no-deps', '-T', '--volume', "${code}:/cleanup-source:ro",
        '-e', 'PYTHONPATH=/cleanup-source', '-e', 'PYTHONDONTWRITEBYTECODE=1')
    if ($WithBackup) { $run += @('--volume', "${backupDir}:/catalog-backups") }
    Invoke-Docker ($compose + $run + @($Owner, 'python', '-m', 'django') + $Arguments)
}

function Get-ResponseCookie($Response, [string]$Name) {
    $pattern = '(?:^|,\s*)' + [regex]::Escape($Name) + '=([^;]+)'
    $cookie = [regex]::Match(($Response.Headers['Set-Cookie'] -join ', '), $pattern)
    if (-not $cookie.Success) { throw "Alpha did not issue the $Name cookie." }
    $cookie.Groups[1].Value
}

function Assert-EmptyCatalog([string]$Query) {
    $catalog = Invoke-RestMethod "$origin/api/v1/listings" -NoProxy -TimeoutSec 10
    $encoded = [uri]::EscapeDataString($Query)
    $classic = Invoke-RestMethod "$origin/api/v1/listings?q=$encoded" -NoProxy -TimeoutSec 10
    foreach ($result in @($catalog, $classic)) {
        if ($result.items.Count -ne 0 -or $null -ne $result.next_cursor) {
            throw 'The catalog or classic search still contains listings.'
        }
    }

    $frontPage = Invoke-WebRequest "$origin/" -NoProxy -TimeoutSec 10
    $csrf = Get-ResponseCookie $frontPage '__Host-kapo_csrf'
    $headers = @{ Origin = $origin; 'X-CSRF-Token' = $csrf; Cookie = "__Host-kapo_csrf=$csrf" }
    $session = Invoke-WebRequest "$origin/api/v1/search/sessions" -NoProxy -Method Post `
        -Headers $headers -ContentType 'application/json' -Body '{"locale":"en"}' -TimeoutSec 30
    $sessionData = $session.Content | ConvertFrom-Json
    $guest = Get-ResponseCookie $session '__Host-kapo_search_guest'
    $headers.Cookie += "; __Host-kapo_search_guest=$guest"
    $headers['If-Match'] = [string]$sessionData.version
    $turn = Invoke-RestMethod "$origin/api/v1/search/sessions/$($sessionData.session_id)/turns" `
        -NoProxy -Method Post -Headers $headers -SkipHeaderValidation -ContentType 'application/json' `
        -Body (@{ message = "Find $Query" } | ConvertTo-Json -Compress) -TimeoutSec 120
    if ($null -eq $turn.PSObject.Properties['exact_matches']) {
        throw 'AI search did not return a catalog result.'
    }
    $fields = @('exact_matches', 'alternatives', 'catalog_previews',
        'catalog_preview_alternatives', 'similar_matches', 'catalog_preview_similar')
    foreach ($field in $fields) {
        $resultField = $turn.PSObject.Properties[$field]
        if ($null -ne $resultField -and $null -ne $resultField.Value -and @($resultField.Value).Count -gt 0) {
            throw "AI search still returned listings in $field."
        }
    }
    Write-Host 'Verified: catalog, classic search and AI search returned zero listings.'
}

Push-Location $root
try {
    $endpoint = if ($env:DOCKER_HOST) { $env:DOCKER_HOST } else {
        Invoke-Docker @('context', 'inspect', '--format', '{{.Endpoints.docker.Host}}')
    }
    if ($endpoint -notmatch '^(npipe:/{4}\./pipe/|unix:///)') {
        throw 'Catalog cleanup requires a local Docker Engine.'
    }
    $running = @(Invoke-Docker ($compose + @('ps', '--status', 'running', '--services')))
    foreach ($required in @('gateway', 'marketplace', 'ai-search', 'postgres')) {
        if ($required -notin $running) { throw "The local Alpha Supply service $required is not running." }
    }
    if ((Invoke-Docker ($compose + @('port', 'gateway', '8000'))) -ne '127.0.0.1:8080') {
        throw 'The local Alpha Gateway does not own the expected loopback endpoint.'
    }
    $before = Invoke-RestMethod "$origin/api/v1/listings?limit=1" -NoProxy -TimeoutSec 10
    $query = if ($before.items.Count) { $before.items[0].title } else { 'wooden desk' }
    Invoke-OwnerCommand marketplace @('clear_alpha_catalog', '--check')
    Invoke-OwnerCommand ai-search @('clear_empty_catalog_index', '--check')
    if (-not ($Apply -or $ResumeMediaBackup)) { return }

    $null = New-Item -ItemType Directory -Force -Path $backupDir
    $marker = Join-Path $root 'artifacts/disable-listing-seeds'
    if (-not (Test-Path -LiteralPath $marker -PathType Leaf)) {
        $null = New-Item -ItemType File -Path $marker
    }
    $backup = if ($Apply) {
        "catalog-$([DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ'))-$([guid]::NewGuid().ToString('N').Substring(0,8)).zip"
    } else {
        if ($ResumeMediaBackup -notmatch '^catalog-\d{8}T\d{6}Z-[a-f0-9]{8}\.zip$' -or
            -not (Test-Path -LiteralPath (Join-Path $backupDir $ResumeMediaBackup) -PathType Leaf)) {
            throw 'Provide the catalog backup filename from artifacts/catalog-backups.'
        }
        $ResumeMediaBackup
    }
    Write-Host "Catalog backup path: $(Join-Path $backupDir $backup)"
    $paused = @('gateway', 'marketplace', 'marketplace-supply-worker',
        'moderation-supply-worker', 'ai-search-worker', 'notifications-search-worker') |
        Where-Object { $_ -in $running }
    try {
        Invoke-Docker ($compose + @('stop') + $paused)
        $action = if ($Apply) { '--backup' } else { '--resume-media' }
        Invoke-OwnerCommand marketplace @('clear_alpha_catalog', $action, "/catalog-backups/$backup") -WithBackup
        Invoke-Docker ($compose + @('start', '--wait', 'marketplace'))
        Invoke-OwnerCommand ai-search @('clear_empty_catalog_index')
    } finally {
        Invoke-Docker ($compose + @('start', '--wait') + $paused)
    }
    Assert-EmptyCatalog $query
} finally {
    Pop-Location
}
