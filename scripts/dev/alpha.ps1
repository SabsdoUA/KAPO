[CmdletBinding()]
param([ValidateRange(1,65535)][int]$Port = 8080, [switch]$Check)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Push-Location $root
$oldPythonPath = $env:PYTHONPATH
try {
    if (!(Test-Path '.venv/pyvenv.cfg')) {
        & uv sync --locked --only-group dev
        if ($LASTEXITCODE) { throw 'Python dependency installation failed.' }
    }
    if (!$Check) {
        if (!(Test-Path 'frontend/node_modules/vite')) {
            & npm.cmd --prefix frontend ci
            if ($LASTEXITCODE) { throw 'Frontend dependency installation failed.' }
        }
        & npm.cmd --prefix frontend run build
        if ($LASTEXITCODE) { throw 'Frontend build failed.' }
    }
    $entry = Get-Content .venv/pyvenv.cfg | Where-Object { $_ -match '^home\s*=' } | Select-Object -First 1
    $python = Join-Path (($entry -split '=',2)[1].Trim()) 'python.exe'
    $env:PYTHONPATH = (Resolve-Path '.venv/Lib/site-packages').Path
    if ($Check) {
        & $python scripts/test/alpha_smoke.py --origin "http://127.0.0.1:$Port"
    } else {
        $imageDeps = Join-Path $root 'artifacts/alpha-image-deps'
        $env:PYTHONPATH = "$imageDeps;$env:PYTHONPATH"
        & $python -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('PIL') is None)"
        if ($LASTEXITCODE) {
            & uv --cache-dir (Join-Path $root 'artifacts/alpha-uv-cache') pip install --python $python --target $imageDeps -r scripts/dev/alpha-requirements.txt
            if ($LASTEXITCODE) { throw 'Alpha photo processing dependency installation failed.' }
        }
        & $python scripts/dev/alpha_server.py --port $Port
    }
    if ($LASTEXITCODE) { throw 'Alpha command failed.' }
} finally {
    $env:PYTHONPATH = $oldPythonPath
    Pop-Location
}

