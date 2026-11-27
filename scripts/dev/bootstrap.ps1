#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('infra', 'full')][string]$Profile = 'infra',
    [ValidateSet('fake', 'sandbox')][string]$Providers = 'fake',
    [switch]$Identity,
    [switch]$Supply
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($Supply) {
    if ($Profile -ne 'full' -or $Providers -ne 'fake') { throw 'Supply requires the full local fake-provider profile.' }
    $Identity = $true
}
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$python = if ($IsWindows) { './.venv/Scripts/python.exe' } else { './.venv/bin/python' }
$npm = if ($IsWindows) { 'npm.cmd' } else { 'npm' }
function Invoke-Npm([string[]]$Arguments) {
    if ($IsWindows) {
        $npmCli = Join-Path (Split-Path (Get-Command npm.cmd).Source) 'node_modules/npm/bin/npm-cli.js'
        & node $npmCli @Arguments
    } else { & npm @Arguments }
    if ($LASTEXITCODE -ne 0) { throw 'npm command failed.' }
}
Push-Location $root
try {
    foreach ($command in @('docker', 'uv')) {
        if (-not (Get-Command $command -ErrorAction SilentlyContinue)) {
            throw "Required command missing: $command"
        }
    }
    & docker info --format '{{.ServerVersion}}'
    if ($LASTEXITCODE -ne 0) { throw 'Docker Linux Engine is not available.' }

    $envPath = Join-Path $root '.env'
    if (-not (Test-Path -LiteralPath $envPath)) {
        $lines = foreach ($line in Get-Content -LiteralPath (Join-Path $root '.env.example')) {
            if ($line -match '^([A-Z][A-Z0-9_]*)=GENERATE$') {
                $key = $Matches[1]
                $secret = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
                if ($key.EndsWith('_DATABASE_URL')) {
                    $owner = $key.Replace('_DATABASE_URL', '').ToLowerInvariant()
                    "${key}=postgresql://${owner}:${secret}@postgres/${owner}_db"
                } else { "${key}=${secret}" }
            } elseif ($line -eq 'PROVIDER_MODE=fake') { "PROVIDER_MODE=$Providers" }
            else { $line }
        }
        # CreateNew refuses to overwrite a file created concurrently.
        $stream = [IO.File]::Open($envPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
        $writer = [IO.StreamWriter]::new($stream, [Text.UTF8Encoding]::new($false))
        try { foreach ($line in $lines) { $writer.WriteLine($line) } }
        finally { $writer.Dispose() }
        Write-Host 'Generated .env with unique local credentials.'
    } else { Write-Host 'Preserving existing .env.' }

    & uv --cache-dir artifacts/cache/uv sync --only-group dev --locked
    if ($LASTEXITCODE -ne 0) { throw 'Developer dependency installation failed.' }
    & $python scripts/dev/validate_environment.py $envPath
    if ($LASTEXITCODE -ne 0) { throw 'Environment validation failed; no infrastructure started.' }
    $mode = Get-Content -LiteralPath $envPath | Where-Object { $_ -match '^PROVIDER_MODE=' }
    if ($mode -ne "PROVIDER_MODE=$Providers") { throw 'Existing provider mode differs; edit .env explicitly.' }

    $compose = @('compose', '--env-file', $envPath, '-f', 'infrastructure/compose/compose.yml', '--profile', 'infra')
    & docker @compose config --quiet
    if ($LASTEXITCODE -ne 0) { throw 'Compose validation failed.' }
    & docker @compose up -d --wait --wait-timeout 180
    if ($LASTEXITCODE -ne 0) { throw 'Infrastructure health check failed; inspect docker compose logs.' }

    $healthy = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            $response = Invoke-WebRequest 'http://localhost:8025/livez' -TimeoutSec 3
            if ($response.StatusCode -eq 200) { $healthy = $true; break }
        } catch { Start-Sleep -Seconds 1 }
    }
    if (-not $healthy) { throw 'Mailpit readiness failed.' }
    & docker build -f infrastructure/docker/backend.Dockerfile --build-arg SERVICE=gateway -t kapo-backend:local .
    if ($LASTEXITCODE -ne 0) { throw 'Backend tooling image build failed.' }
    & docker run --rm --network kapo-local_default --env-file $envPath --mount "type=bind,source=$root/scripts/dev,target=/bootstrap,readonly" kapo-backend:local python /bootstrap/bootstrap_resources.py
    if ($LASTEXITCODE -ne 0) { throw 'Owner database or bucket provisioning failed.' }
    Write-Host 'Infrastructure ready. Mailpit: http://localhost:8025. Local S3: http://localhost:8333.'
    if ($Profile -eq 'full') {
        if ((& node --version) -notmatch '^v24\.') { throw 'Frontend build requires Node 24 in PATH.' }
        Push-Location frontend
        try {
            Invoke-Npm @('ci','--ignore-scripts')
            Invoke-Npm @('run','build')
        } finally { Pop-Location }
        $active = Get-Content infrastructure/compose/active-services.json -Raw | ConvertFrom-Json
        $appCompose = @('compose','--env-file',$envPath,'-f','infrastructure/compose/compose.yml','-f','infrastructure/compose/application.yml','--profile','full')
        foreach ($service in $active.services) {
            if ($service.name -notin @('identity','marketplace','ai-search','messaging','commerce','moderation','notifications')) { throw 'Unknown owner in active service registry.' }
            $overlay = "infrastructure/compose/$($service.name).yml"
            if (-not (Test-Path $overlay)) { throw "Missing Compose overlay for $($service.name)." }
            $appCompose += @('-f',$overlay)
        }
        if ($Identity) {
            if ($Providers -ne 'fake') { throw 'Identity bootstrap currently uses the local fake provider profile.' }
            $identityEnv = Join-Path $root 'artifacts/identity-keys.env'
            if (-not (Test-Path -LiteralPath $identityEnv)) {
                New-Item -ItemType Directory -Force -Path (Split-Path $identityEnv) | Out-Null
                $names = @('IDENTITY_GATEWAY_KEY','IDENTITY_BROWSER_CSRF_KEY','IDENTITY_EVIDENCE_KEY','IDENTITY_MARKETPLACE_REPUTATION_KEY')
                $lines = foreach ($name in $names) {
                    $secret = [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
                    "$name=$secret"
                }
                [IO.File]::WriteAllLines($identityEnv, $lines)
            }
            $notificationEnv = Join-Path $root 'artifacts/identity-notifications-key.env'
            if (-not (Test-Path -LiteralPath $notificationEnv)) {
                $secret = [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
                $stream = [IO.File]::Open($notificationEnv, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
                try {
                    $writer = [IO.StreamWriter]::new($stream)
                    try { $writer.WriteLine("IDENTITY_NOTIFICATIONS_KEY=$secret") } finally { $writer.Dispose() }
                } finally { $stream.Dispose() }
            }
            $appCompose += @('--env-file',$identityEnv,'--env-file',$notificationEnv,'-f','infrastructure/compose/identity.yml')
            $active.services += @([pscustomobject]@{name='identity'}, [pscustomobject]@{name='notifications'})
            $supplyEnv = Join-Path $root 'artifacts/supply-keys.env'
            if (-not (Test-Path -LiteralPath $supplyEnv)) {
                $names = @('MARKETPLACE_GATEWAY_KEY','MARKETPLACE_MODERATION_KEY','MARKETPLACE_IDENTITY_KEY','MARKETPLACE_AI_KEY','MODERATION_GATEWAY_KEY','MODERATION_IDENTITY_KEY')
                $lines = foreach ($name in $names) {
                    $secret = [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
                    "$name=$secret"
                }
                [IO.File]::WriteAllLines($supplyEnv, $lines)
            }
            $appCompose += @('--env-file',$supplyEnv)
        }
        if ($Supply) {
            foreach ($name in @('AI_SEARCH_GATEWAY_KEY','AI_SEARCH_IDENTITY_KEY','NOTIFICATIONS_GATEWAY_KEY','AI_SEARCH_NOTIFICATIONS_KEY')) {
                if (-not (Select-String -Quiet -LiteralPath $supplyEnv -Pattern "^$name=")) {
                    $searchKey = [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
                    [IO.File]::AppendAllLines($supplyEnv, [string[]]@('',("$name=" + $searchKey)))
                }
            }
            $appCompose += @('-f','infrastructure/compose/supply.yml')
            $active.services += @([pscustomobject]@{name='moderation'}, [pscustomobject]@{name='ai-search'})
            foreach ($topic in @('kapo.supply.events', 'kapo.events.dlq')) {
                & docker @appCompose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists --topic $topic --partitions 1 --replication-factor 1
                if ($LASTEXITCODE -ne 0) { throw 'Supply topic provisioning failed.' }
            }
        }
        & docker build -f infrastructure/docker/gateway.Dockerfile -t kapo-gateway:local .
        if ($LASTEXITCODE -ne 0) { throw 'Gateway build failed.' }
        & docker @appCompose build
        if ($LASTEXITCODE -ne 0) { throw 'Active service build failed.' }
        foreach ($service in $active.services) {
            & docker @appCompose run --rm --no-deps $service.name python -m django migrate --noinput
            if ($LASTEXITCODE -ne 0) { throw "Owner migration failed: $($service.name)." }
            if ($service.name -eq 'marketplace' -and $Providers -eq 'fake') {
                & docker @appCompose run --rm --no-deps marketplace python -m django seed_catalog
                if ($LASTEXITCODE -ne 0) { throw 'Marketplace demo fixture provisioning failed.' }
            }
        }
        & docker @appCompose up -d --wait --wait-timeout 180
        if ($LASTEXITCODE -ne 0) { throw 'Application readiness failed.' }
        if ($Identity) {
            $seedOutput = & docker @appCompose run --rm --no-deps -T identity python -m django seed_identity
            if ($LASTEXITCODE -ne 0) { throw 'Local Identity fixture provisioning failed.' }
            $seedRows = @($seedOutput | ConvertFrom-Json)
            if ($seedRows.Count -gt 0) {
                $credentials = Join-Path $root 'artifacts/identity-fixture-credentials.json'
                $knownRows = @()
                if (Test-Path -LiteralPath $credentials) {
                    $knownRows = @(Get-Content -LiteralPath $credentials -Raw | ConvertFrom-Json)
                }
                $newRoles = @($seedRows | ForEach-Object { $_.role })
                $mergedRows = @($knownRows | Where-Object { $_.role -notin $newRoles }) + $seedRows
                [IO.File]::WriteAllText($credentials, (ConvertTo-Json -InputObject $mergedRows))
                Write-Host 'Synthetic identities were provisioned in artifacts/identity-fixture-credentials.json.'
            }
        }
        if ($Supply) {
            $configuredModel = $env:AI_MODEL
            if (-not $configuredModel) {
                $modelConfig = Get-Content -LiteralPath $envPath | Where-Object { $_ -match '^AI_MODEL=' }
                if ($modelConfig) { $configuredModel = $modelConfig -replace '^AI_MODEL=', '' }
            }
            if (-not $configuredModel -or $configuredModel -eq 'fake') {
                & docker @appCompose run --rm --no-deps -T ai-search python -m django seed_pricing_evidence
                if ($LASTEXITCODE -ne 0) { throw 'Local pricing fixture provisioning failed.' }
            }
            & docker @appCompose run --rm --no-deps -T marketplace python -m django seed_listings
            if ($LASTEXITCODE -ne 0) { throw 'Local supply fixture provisioning failed.' }
            & docker @appCompose run --rm --no-deps -T moderation python -m django seed_supply_reviews
            if ($LASTEXITCODE -ne 0) { throw 'Local review fixture provisioning failed.' }
        }
        Write-Host 'Entry point ready at http://localhost:8080. Product capabilities follow activated slices.'
    }
} finally { Pop-Location }
