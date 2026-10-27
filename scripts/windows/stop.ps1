# Stop the app (data is kept). start.bat starts it again.

. "$PSScriptRoot\common.ps1"

Ensure-Docker
Write-Step 'Stopping the app...'
docker compose stop
Write-Host 'Stopped.'
