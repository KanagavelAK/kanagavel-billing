# Start Kanagavel Billing and open it in the browser (used by start.bat and the desktop shortcut).

. "$PSScriptRoot\common.ps1"

if (-not (Test-Path (Join-Path $ProjectRoot '.env'))) {
    Write-Step 'First start: creating the settings file (.env)'
    New-EnvFile
}

$envs = Read-EnvFile
Ensure-Folder 'HOST_DATA_DIR' $envs['HOST_DATA_DIR']
Ensure-Folder 'HOST_BACKUP_DIR' $envs['HOST_BACKUP_DIR']

Ensure-Docker
Assert-PortFree

if (-not (Test-AppImage)) { Update-BuildInputs }  # first start: the image gets built

Write-Step 'Starting the app (the very first start builds it and takes a few minutes)...'
docker compose up -d
if ($LASTEXITCODE -ne 0) { Stop-WithError ('The app could not be started. ' + $DownloadHint) }

Wait-ForApp
Ensure-DesktopShortcut

$url = Get-AppUrl
Write-Step "Opening $url"
Start-Process $url
