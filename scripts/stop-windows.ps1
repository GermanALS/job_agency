# Stops the FastAPI backend and Gradio UI started by start-windows.ps1.
#
# Identifies each service by the port it listens on rather than a PID
# recorded at launch time (see start-windows.ps1 for why that's unreliable
# on Windows), then kills its process tree in case it has children.
$ErrorActionPreference = "Stop"

function Stop-JobAgencyService {
    param([string]$Name, [int]$Port)

    $connections = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if (-not $connections) {
        Write-Host "$Name is not running"
        return
    }

    foreach ($ownerPid in ($connections.OwningProcess | Select-Object -Unique)) {
        Write-Host "Stopping $Name (PID $ownerPid, port $Port)..."
        taskkill /PID $ownerPid /T /F | Out-Null
    }
}

Stop-JobAgencyService -Name "backend" -Port 8000
Stop-JobAgencyService -Name "gradio" -Port 7860
