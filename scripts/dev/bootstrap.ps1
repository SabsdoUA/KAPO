#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('infra', 'full')][string]$Profile = 'infra',
    [ValidateSet('fake', 'sandbox')][string]$Providers = 'fake'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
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
        & docker build -f infrastructure/docker/gateway.Dockerfile -t kapo-gateway:local .
        if ($LASTEXITCODE -ne 0) { throw 'Gateway build failed.' }
        & docker @appCompose build
        if ($LASTEXITCODE -ne 0) { throw 'Active service build failed.' }
        foreach ($service in $active.services) {
            & docker @appCompose run --rm --no-deps $service.name python -m django migrate --noinput
            if ($LASTEXITCODE -ne 0) { throw "Owner migration failed: $($service.name)." }
            if ($service.name -eq 'marketplace') {
                & docker @appCompose run --rm --no-deps marketplace python -m django loaddata alpha_catalog
                if ($LASTEXITCODE -ne 0) { throw 'Marketplace demo fixture load failed.' }
            }
        }
        & docker @appCompose up -d --wait --wait-timeout 180
        if ($LASTEXITCODE -ne 0) { throw 'Application readiness failed.' }
        Write-Host 'Entry point ready at http://localhost:8080. Product capabilities follow activated slices.'
    }
} finally { Pop-Location }
