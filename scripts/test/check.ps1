#requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('static','unit','contract','integration','e2e','load','recovery','provider','release-gates')][string]$Suite,
    [string]$Profile = 'beta',
    [ValidateSet('local','sandbox','staging')][string]$Environment = 'local',
    [string]$Provider
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$artifactDir = Join-Path $root "artifacts/$Suite"
New-Item -ItemType Directory -Force -Path $artifactDir | Out-Null
Push-Location $root
$started = [DateTime]::UtcNow
$result = 'failed'
$failure = $null
$python = if ($IsWindows) { './.venv/Scripts/python.exe' } else { './.venv/bin/python' }
$npm = if ($IsWindows) { 'npm.cmd' } else { 'npm' }
function Run([string]$Command, [string[]]$Arguments) {
    $global:LASTEXITCODE = 0
    if ($IsWindows -and $Command -eq 'npm.cmd') {
        $npmCli = Join-Path (Split-Path (Get-Command npm.cmd).Source) 'node_modules/npm/bin/npm-cli.js'
        & node $npmCli @Arguments
    } else { & $Command @Arguments }
    if ($LASTEXITCODE -ne 0) { throw "$Command failed (exit $LASTEXITCODE)." }
}
try {
    if ($Suite -eq 'static') {
        if ((& node --version) -notmatch '^v24\.') { throw 'Static suite requires Node 24; select frontend/.node-version first.' }
        Run 'uv' @('--cache-dir','artifacts/cache/uv','sync','--only-group','dev','--locked')
        Run $python @('-m','ruff','check','packages','backend','scripts','tests')
        Run $python @('-m','ruff','format','--check','packages','backend','scripts','tests')
        Run $python @('-m','mypy','packages/service-support/kapo_support','scripts/dev/validate_environment.py')
        Run $python @('-m','pip_audit','-r','infrastructure/docker/requirements.lock','--require-hashes')
        Push-Location frontend
        try {
            foreach ($step in @('api:check','lint','format:check','typecheck','test','check:bundle')) { Run $npm @('run',$step) }
            Run $npm @('audit','--audit-level=moderate')
        } finally { Pop-Location }
    } elseif ($Suite -in @('unit','contract','integration','recovery')) {
        if ($Suite -eq 'recovery' -and $Environment -ne 'local') { throw 'Recovery requires a separately authorized staging workflow.' }
        $tests = @(Get-ChildItem "tests/$Suite" -Filter 'test_*.py' -Recurse -File -ErrorAction SilentlyContinue)
        if ($tests.Count -eq 0) { throw "Suite $Suite has no implemented tests." }
        Run 'uv' @('--cache-dir','artifacts/cache/uv','sync','--only-group','dev','--locked')
        $oldMailpit = [Environment]::GetEnvironmentVariable('KAPO_TEST_MAILPIT')
        $oldSupply = [Environment]::GetEnvironmentVariable('KAPO_TEST_SUPPLY')
        try {
            if ($Suite -eq 'integration') {
                $env:KAPO_TEST_SUPPLY = '1'
                if (Test-Path 'artifacts/test-stack/.env' -PathType Leaf) {
                    $env:KAPO_TEST_MAILPIT = '1'
                }
            }
            Run $python @('-m','pytest',"tests/$Suite",'--junitxml',"$artifactDir/junit.xml")
        } finally {
            [Environment]::SetEnvironmentVariable('KAPO_TEST_MAILPIT', $oldMailpit)
            [Environment]::SetEnvironmentVariable('KAPO_TEST_SUPPLY', $oldSupply)
        }
    } elseif ($Suite -eq 'e2e') {
        $tests = @(Get-ChildItem tests/e2e -Filter '*.spec.ts' -Recurse -File)
        if ($tests.Count -eq 0) { throw 'Suite e2e has no implemented tests.' }
        $runner = 'frontend/node_modules/@playwright/test/cli.js'
        if (-not (Test-Path $runner)) { throw 'Install the locked Playwright test dependency first.' }
        if (-not (Test-Path 'playwright.config.ts')) { throw 'Missing Playwright configuration.' }
        $env:PLAYWRIGHT_JUNIT_OUTPUT_FILE = "$artifactDir/junit.xml"
        Run 'node' @($runner,'test','--config','playwright.config.ts','--reporter=line,junit')
    } elseif ($Suite -eq 'load') {
        if ($Environment -ne 'local' -or $Profile -ne 'beta') { throw 'Load dispatcher permits only local beta fixtures.' }
        if (-not (Test-Path 'tests/load/beta.js')) { throw 'Suite load has no implemented beta fixture.' }
        if (-not (Get-Command k6 -ErrorAction SilentlyContinue)) { throw 'k6 is required for the load suite.' }
        Run 'k6' @('run','--summary-export',"$artifactDir/summary.json",'--env','KAPO_ENVIRONMENT=local','tests/load/beta.js')
    } elseif ($Suite -eq 'provider') {
        if ($Environment -ne 'sandbox' -or $Provider -ne 'stripe') { throw 'Only explicit Stripe sandbox validation is allowed; real carrier calls require a separate authorized workflow.' }
        if (-not (Test-Path 'tests/integration/test_provider_contracts.py')) { throw 'Provider contract tests are not implemented.' }
        $env:KAPO_TEST_PROVIDER = $Provider
        $env:KAPO_TEST_ENVIRONMENT = $Environment
        Run 'uv' @('--cache-dir','artifacts/cache/uv','sync','--only-group','dev','--locked')
        Run $python @('-m','pytest','tests/integration/test_provider_contracts.py','-m','provider','--junitxml',"$artifactDir/junit.xml")
    } elseif ($Suite -eq 'release-gates') {
        if ($Environment -ne 'staging') { throw 'Release gates require explicit staging selection.' }
        if (-not (Test-Path 'scripts/test/release-gates.ps1')) { throw 'Release evidence validator is not implemented.' }
        Run 'pwsh' @('-NoProfile','-File','scripts/test/release-gates.ps1','-Environment','staging')
    } else {
        throw "Suite $Suite is not implemented. No success or provider authorization is inferred."
    }
    $result = 'passed'
} catch {
    $failure = $_.Exception.Message
    Write-Error -Message $failure -ErrorAction Continue
    Write-Host $_.ScriptStackTrace
} finally {
    @{ suite=$Suite; status=$result; started=$started.ToString('o'); finished=[DateTime]::UtcNow.ToString('o'); error=$failure } |
        ConvertTo-Json | Set-Content (Join-Path $artifactDir 'result.json') -Encoding utf8
    Pop-Location
}
if ($result -ne 'passed') { exit 1 }
