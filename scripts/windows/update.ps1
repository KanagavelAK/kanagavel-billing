# Apply a new version of the app (after a git pull) or a .env change. Backs up the database
# first; if anything fails, the backup is in the backup folder.

. "$PSScriptRoot\common.ps1"

if (-not (Test-Path (Join-Path $ProjectRoot '.env'))) {
    Stop-WithError 'No .env found. Double-click setup.bat first.'
}

Ensure-Database
Ensure-AppDatabase

Write-Step 'Backing up the database before updating'
Save-DatabaseDump 'before-update'

Write-Step 'Stopping the app...'
Stop-AppServer

Update-Python
Update-Screens

Assert-PortFree
Start-AppServer
Wait-ForApp
Ensure-Shortcuts  # picks up a new icon
$url = Get-AppUrl
Write-Step "Updated. Opening $url"
if (-not $env:KANAGAVEL_TEST_COPY) { Start-Process $url }
