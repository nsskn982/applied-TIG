<#
.SYNOPSIS
  Bring the whole demo back up, e.g. after a PC restart.

.DESCRIPTION
  1. Starts Docker Desktop if it isn't running and waits for the engine.
  2. Starts (or restarts) the stack. Includes the Grafana Cloud tunnel when cloud/.env.cloud exists.
  3. Waits until InfluxDB and PostgreSQL are healthy.
  4. Stops any running simulator and starts a fresh one in its own window.
  Safe to run at any time: containers that are already running are left as they are.

.EXAMPLE
  .\restart.ps1                          # everything, healthy sensors
  .\restart.ps1 -SimArgs "--dead S003"   # with a simulated fault
  .\restart.ps1 -NoCloud -NoSimulator    # only the local stack
#>
param(
  [switch]$NoCloud,       # skip the Grafana Cloud tunnel (pdc-agent)
  [switch]$NoSimulator,   # don't (re)start simulate_mqtt.py
  [string]$SimArgs = ""   # extra simulator flags, e.g. "--spike S001"
)
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

function Write-Step($text) { Write-Host "==> $text" -ForegroundColor Cyan }

function Test-DockerEngine {
  # Native stderr would become an error record under "Stop", so check the exit code instead.
  $ErrorActionPreference = "Continue"
  docker info --format "{{.ServerVersion}}" 2>$null | Out-Null
  return ($LASTEXITCODE -eq 0)
}

# --- 1. Docker engine ---------------------------------------------------------------------
Write-Step "Checking Docker"
if (-not (Test-DockerEngine)) {
  $desktop = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
  if (-not (Test-Path $desktop)) { throw "Docker isn't running and Docker Desktop wasn't found at $desktop." }
  Write-Host "    starting Docker Desktop..."
  Start-Process $desktop
  $deadline = (Get-Date).AddMinutes(3)
  while (-not (Test-DockerEngine)) {
    if ((Get-Date) -gt $deadline) { throw "Docker engine didn't start within 3 minutes. Open Docker Desktop and try again." }
    Start-Sleep -Seconds 3
  }
}
Write-Host "    Docker is running"

# --- 2. Stack ---------------------------------------------------------------------------------
$useCloud = (-not $NoCloud) -and (Test-Path "cloud\.env.cloud")
$composeArgs = @()
if ($useCloud) { $composeArgs += @("--profile", "cloud") }
Write-Step ("Starting the stack" + $(if ($useCloud) { " + Grafana Cloud tunnel" } else { "" }))
docker compose @composeArgs up -d
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed (see the output above)." }

# --- 3. Wait for the databases ----------------------------------------------------------------
Write-Step "Waiting for InfluxDB and PostgreSQL"
$deadline = (Get-Date).AddMinutes(2)
foreach ($svc in @("influxdb", "postgres")) {
  do {
    $id = docker compose ps -q $svc
    $health = if ($id) { docker inspect --format "{{.State.Health.Status}}" $id } else { "missing" }
    if ($health -eq "healthy") { break }
    if ((Get-Date) -gt $deadline) { throw "$svc is '$health' after 2 minutes. Check: docker compose logs $svc" }
    Start-Sleep -Seconds 2
  } while ($true)
  Write-Host "    $svc healthy"
}

# --- 4. Simulator -------------------------------------------------------------------------------
if (-not $NoSimulator) {
  Write-Step "Restarting the simulator"
  $old = Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" |
         Where-Object { $_.CommandLine -match "simulate_mqtt\.py" }
  foreach ($p in $old) {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    Write-Host "    stopped old simulator (PID $($p.ProcessId))"
  }
  $python = (Get-Command python -ErrorAction SilentlyContinue).Source
  if (-not $python) { throw "Python not found on PATH." }
  $argLine = "-u simulate_mqtt.py $SimArgs".Trim()
  $proc = Start-Process -FilePath $python -ArgumentList $argLine -WorkingDirectory $PSScriptRoot -PassThru
  Write-Host "    simulator running in its own window (PID $($proc.Id)); close that window to stop it"
}

# --- Summary -------------------------------------------------------------------------------------
Write-Step "Ready"
docker compose @composeArgs ps --format "table {{.Service}}`t{{.Status}}"
Write-Host ""
Write-Host "  Local Grafana : http://localhost:3000  (admin / admin)"
if ($useCloud) {
  Write-Host "  Public view   : the Grafana Cloud link in site/config.js (live while this PC is on)"
}
