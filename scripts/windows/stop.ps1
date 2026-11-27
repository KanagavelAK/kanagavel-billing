# Stop the app (data is kept). start.bat starts it again.

. "$PSScriptRoot\common.ps1"

Write-Step 'Stopping the app...'
Stop-AppServer
Write-Host 'Stopped.'
