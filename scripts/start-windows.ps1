# Starts the FastAPI backend and the Gradio test UI as background processes.
#
# Windows note: `uv run <cmd>` launches <cmd> as a child of uv.exe, and
# uv.exe frequently exits almost immediately afterwards, leaving the real
# server as a re-parented orphan. That makes a PID captured at launch time
# unreliable for stopping it later, so these scripts identify services by
# the port they listen on instead (see stop-windows.ps1).
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $ScriptDir
$BackendDir = Join-Path $RootDir "backend"
$LogDir = Join-Path $ScriptDir ".logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Test-PortInUse {
    param([int]$Port)
    return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

function Start-JobAgencyService {
    param([string]$Name, [int]$Port, [string[]]$Arguments)

    if (Test-PortInUse -Port $Port) {
        Write-Host "$Name already running on port $Port"
        return
    }

    Write-Host "Starting $Name..."
    $logFile = Join-Path $LogDir "$Name.log"
    # Start-Process -ArgumentList joins array elements with a plain space and
    # does not quote them, so any argument containing a space (e.g. this
    # repo's path) must be quoted manually before joining into one string.
    $quotedArgs = $Arguments | ForEach-Object {
        if ($_ -match '\s') { '"' + $_ + '"' } else { $_ }
    }
    $argString = $quotedArgs -join ' '
    Start-Process -FilePath "uv" -ArgumentList $argString `
        -WorkingDirectory $BackendDir -RedirectStandardOutput $logFile `
        -RedirectStandardError "$logFile.err" -WindowStyle Hidden | Out-Null
}

Write-Host "Installing dependencies..."
uv sync --project $BackendDir

Start-JobAgencyService -Name "backend" -Port 8000 -Arguments @(
    "run", "--project", $BackendDir, "uvicorn", "job_agency.main:app", "--host", "0.0.0.0", "--port", "8000"
)
Start-Sleep -Seconds 2
Start-JobAgencyService -Name "gradio" -Port 7860 -Arguments @("run", "--project", $BackendDir, "job-agency-ui")

Write-Host "Backend:   http://localhost:8000"
Write-Host "Gradio UI: http://localhost:7860"
