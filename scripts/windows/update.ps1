# Rebuild and restart the app after copying in a new version or changing .env.
# Backs up the database first.

. "$PSScriptRoot\common.ps1"

if (-not (Test-Path (Join-Path $ProjectRoot '.env'))) {
    Stop-WithError 'No .env found. Run start.bat first.'
}

Ensure-Docker

Write-Step 'Backing up the database before updating'
Save-DatabaseDump 'before-update'

Update-BuildInputs

Write-Step 'Rebuilding and restarting the app...'
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { Stop-WithError ('The update failed; the app is still running the old version. ' + $DownloadHint) }

Wait-ForApp
Ensure-DesktopShortcut  # picks up a new icon
$url = Get-AppUrl
Write-Step "Updated. Opening $url"
Start-Process $url
