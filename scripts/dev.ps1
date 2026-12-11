[CmdletBinding()]
param(
    [switch]$Initialize,
    [switch]$Mock,
    [string]$Python
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$apiUrl = 'http://127.0.0.1:8000'
$webUrl = 'http://127.0.0.1:5173'

if (-not $Python) {
    $venvPython = Join-Path $root '.venv/Scripts/python.exe'
    $Python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { (Get-Command python -CommandType Application | Select-Object -First 1).Source }
}
$node = (Get-Command node -CommandType Application | Select-Object -First 1).Source
$ProgressPreference = 'SilentlyContinue'
if (-not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules/vite/bin/vite.js') -PathType Leaf)) {
    throw 'Vite is missing. Run npm ci in frontend first.'
}

function Assert-PortAvailable([int]$Port) {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
    try { $listener.Start() }
    catch { throw "Port $Port is occupied on 127.0.0.1." }
    finally { $listener.Stop() }
}

function Invoke-BackendScript([string]$Name) {
    Push-Location -LiteralPath $backend
    try {
        & $Python (Join-Path 'scripts' $Name)
        if ($LASTEXITCODE -ne 0) { throw "$Name exited with code $LASTEXITCODE." }
    } finally { Pop-Location }
}

function Start-ServiceProcess($Executable, $Directory, $Arguments, $Name) {
    $options = @{
        FilePath = $Executable
        WorkingDirectory = $Directory
        ArgumentList = $Arguments
        WindowStyle = 'Hidden'
        PassThru = $true
        RedirectStandardOutput = Join-Path $logDir "$Name.log"
        RedirectStandardError = Join-Path $logDir "$Name.err.log"
    }
    Start-Process @options
}

function Wait-Ready([string]$Url, [System.Diagnostics.Process]$Process, [string]$Label) {
    $deadline = [DateTime]::UtcNow.AddSeconds(35)
    while ([DateTime]::UtcNow -lt $deadline) {
        $Process.Refresh()
        if ($Process.HasExited) { throw "$Label exited with code $($Process.ExitCode)." }
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200) { return $response }
        } catch {
            Start-Sleep -Milliseconds 300
        }
    }
    throw "$Label did not respond at $Url."
}

Assert-PortAvailable 8000
Assert-PortAvailable 5173
$previousProvider = $env:PRIMARY_PROVIDER
$previousApiUrl = $env:VITE_API_URL
$children = @()
$logDir = Join-Path ([System.IO.Path]::GetTempPath()) ("techviet-dev-" + [Guid]::NewGuid().ToString('N'))

try {
    if ($Mock) { $env:PRIMARY_PROVIDER = 'mock' }
    $env:VITE_API_URL = $apiUrl
    if ($Initialize) {
        Invoke-BackendScript 'seed_db.py'
        Invoke-BackendScript 'ingest_knowledge.py'
    }
    New-Item -ItemType Directory -Path $logDir | Out-Null
    Write-Host "Server logs: $logDir"

    $api = Start-ServiceProcess $Python $backend @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000') 'api'
    $children += $api
    $health = (Wait-Ready "$apiUrl/api/health" $api 'FastAPI').Content | ConvertFrom-Json
    if ($health.status -ne 'ok') {
        throw "Backend health is degraded (SQLite: $($health.sqlite), Qdrant: $($health.qdrant)). Check configuration or use -Initialize."
    }

    $web = Start-ServiceProcess $node $frontend @('node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173','--strictPort') 'web'
    $children += $web
    $null = Wait-Ready $webUrl $web 'Vite'
    Write-Host "FastAPI: $apiUrl/docs"
    Write-Host "Frontend: $webUrl"
    Write-Host 'Press Ctrl+C to stop both services.'

    while ($true) {
        foreach ($child in $children) {
            $child.Refresh()
            if ($child.HasExited) { throw "Service PID $($child.Id) exited with code $($child.ExitCode)." }
        }
        Start-Sleep -Milliseconds 500
    }
} finally {
    foreach ($child in $children) {
        try {
            $child.Refresh()
            if (-not $child.HasExited) { Stop-Process -InputObject $child -ErrorAction SilentlyContinue }
            $null = $child.WaitForExit(4000)
        } finally { $child.Dispose() }
    }
    $env:PRIMARY_PROVIDER = $previousProvider
    $env:VITE_API_URL = $previousApiUrl
}
