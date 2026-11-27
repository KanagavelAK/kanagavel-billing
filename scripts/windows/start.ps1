# Start Kanagavel Billing and open it in the browser (start.bat and the desktop shortcut).
# With -Background (when Windows starts) it only starts the app, without opening the browser.
param([switch]$Background)

. "$PSScriptRoot\common.ps1"

if (-not (Test-Path (Join-Path $ProjectRoot '.env'))) {
    Stop-WithError 'This PC is not set up yet. Double-click setup.bat first.'
}

# Only one start at a time: when Windows starts the app and the shortcut is clicked meanwhile,
# the shortcut waits for that start instead of beginning another.
$mutex = New-Object Threading.Mutex($false, 'KanagavelEnterpresesStart')
if (-not $mutex.WaitOne(0)) {
    Write-Step 'The app is already starting (Windows starts it by itself). Please wait...'
    [void]$mutex.WaitOne()
}
try {
    $envs = Read-EnvFile
    Ensure-Folder 'HOST_DATA_DIR' $envs['HOST_DATA_DIR']
    Ensure-Folder 'HOST_BACKUP_DIR' $envs['HOST_BACKUP_DIR']

    if (-not (Test-AppResponding)) {
        if (Get-AppProcess) {
            # Started, but not answering yet: give it time rather than starting it again.
            Wait-ForApp
        } else {
            Ensure-Database
            Ensure-AppDatabase
            Ensure-Python
            Ensure-Screens
            Assert-PortFree
            Start-AppServer
            Wait-ForApp
        }
    }
    Ensure-Shortcuts
} finally {
    $mutex.ReleaseMutex()
}

if (-not $Background -and -not $env:KANAGAVEL_TEST_COPY) {
    $url = Get-AppUrl
    Write-Step "Opening $url"
    Start-Process $url
}
