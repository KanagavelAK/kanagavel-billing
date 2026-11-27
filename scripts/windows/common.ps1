# Shared helpers for the .bat scripts in the project folder (Windows PowerShell 5.1).
#
# The app runs straight on Windows, without Docker:
#   - PostgreSQL 17, installed as a Windows service (starts with the PC)
#   - the app itself: Python (backend\.venv, made by uv) serving the screens built in frontend\dist
#   - Excel for bill PDFs
# setup.bat installs these once; start.bat starts the app; update.bat applies a new version.

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $ProjectRoot
# Programs installed after this window opened (uv, Node.js) are found too.
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
    [Environment]::GetEnvironmentVariable('Path', 'User')

$Backend = Join-Path $ProjectRoot 'backend'
$Frontend = Join-Path $ProjectRoot 'frontend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
$Logs = Join-Path $ProjectRoot 'logs'
$PidFile = Join-Path $Logs 'app.pid'
$PgBin = Join-Path $env:ProgramFiles 'PostgreSQL\17\bin'
$PgService = 'postgresql-17'

function Disable-QuickEdit {
    # In a classic console window, a click starts "Select" mode, which pauses the script
    # until Esc is pressed. Turn that off for this window.
    try {
        Add-Type -Namespace KanagavelBilling -Name ConsoleMode -MemberDefinition @'
[DllImport("kernel32.dll")] public static extern IntPtr GetStdHandle(int handle);
[DllImport("kernel32.dll")] public static extern bool GetConsoleMode(IntPtr handle, out uint mode);
[DllImport("kernel32.dll")] public static extern bool SetConsoleMode(IntPtr handle, uint mode);
'@
        $stdin = [KanagavelBilling.ConsoleMode]::GetStdHandle(-10)
        $mode = [uint32]0
        if ([KanagavelBilling.ConsoleMode]::GetConsoleMode($stdin, [ref]$mode)) {
            $quickEdit = [uint32]0x40
            $extendedFlags = [uint32]0x80
            $newMode = [uint32](($mode -band (-bnot $quickEdit)) -bor $extendedFlags)
            [void][KanagavelBilling.ConsoleMode]::SetConsoleMode($stdin, $newMode)
        }
    } catch { }
}
Disable-QuickEdit

function Write-Step([string]$Message) {
    Write-Host ''
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Stop-WithError([string]$Message) {
    Write-Host ''
    Write-Host $Message -ForegroundColor Red
    exit 1
}

function New-RandomSecret([int]$Length = 32) {
    $chars = [char[]]'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'
    $bytes = New-Object byte[] $Length
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

function Write-Utf8NoBom([string]$Path, [string]$Content) {
    [IO.File]::WriteAllText($Path, $Content, (New-Object Text.UTF8Encoding $false))
}

function New-EnvFile {
    $content = Get-Content -Raw (Join-Path $ProjectRoot '.env.example')
    $content = $content -replace 'POSTGRES_PASSWORD=change-me', ('POSTGRES_PASSWORD=' + (New-RandomSecret))
    Write-Utf8NoBom (Join-Path $ProjectRoot '.env') $content
}

function Read-EnvFile {
    $values = @{}
    foreach ($line in Get-Content (Join-Path $ProjectRoot '.env')) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
            $values[$Matches[1]] = $Matches[2].Trim()
        }
    }
    return $values
}

function Set-EnvValue([string]$Name, [string]$Value) {
    $path = Join-Path $ProjectRoot '.env'
    $lines = @(Get-Content $path | Where-Object { $_ -notmatch "^\s*$Name\s*=" })
    $lines += "$Name=$Value"
    Write-Utf8NoBom $path (($lines -join "`n") + "`n")
}

function Ensure-Folder([string]$Name, [string]$Path) {
    if (-not $Path) { Stop-WithError "$Name is empty in .env. Open .env and set a folder." }
    $drive = Split-Path -Qualifier $Path -ErrorAction SilentlyContinue
    if ($drive -and -not (Test-Path "$drive\")) {
        notepad (Join-Path $ProjectRoot '.env')
        Stop-WithError "$Name points to drive $drive, which doesn't exist on this computer. Change it in .env (opened in Notepad), save, and run start.bat again."
    }
    if (-not (Test-Path $Path)) { New-Item -ItemType Directory -Force -Path $Path | Out-Null }
}

function Get-AppPort {
    $port = (Read-EnvFile)['APP_PORT']
    if ($port) { return [int]$port }
    return 8765
}

function Get-AppUrl {
    return "http://localhost:$(Get-AppPort)"
}

# --- The database ---------------------------------------------------------------------

function Test-DatabaseAnswering {
    $ErrorActionPreference = 'Continue'
    & (Join-Path $PgBin 'pg_isready.exe') -h 127.0.0.1 -p 5432 -t 5 *> $null
    return ($LASTEXITCODE -eq 0)
}

function Ensure-Database {
    # Ask the database itself rather than Windows: after the PC was switched off before the
    # database finished closing, it checks its files at the next start. On a slow disk that
    # takes minutes, and Windows then reports the service as stopped although it is running.
    if (-not (Get-Service $PgService -ErrorAction SilentlyContinue)) {
        Stop-WithError 'PostgreSQL is not installed. Double-click setup.bat first.'
    }
    if (Test-DatabaseAnswering) { return }
    Write-Step 'Waiting for the database (just after Windows starts, this can take a few minutes)...'
    $started = Get-Date
    while (((Get-Date) - $started).TotalMinutes -lt 15) {
        if (Test-DatabaseAnswering) {
            Write-Host 'The database is ready.'
            return
        }
        $stopped = (Get-Service $PgService).Status -eq 'Stopped'
        if ($stopped -and -not (Get-Process postgres -ErrorAction SilentlyContinue)) {
            try { Start-Service $PgService } catch { }
        }
        Start-Sleep -Seconds 5
    }
    Stop-WithError 'The database did not start. Restart the PC, then try again.'
}

function Invoke-Psql([string]$User, [string]$Password, [string]$Database, [string]$Sql) {
    # psql's messages go to stderr; in Windows PowerShell 5.1 that must not stop the script.
    $ErrorActionPreference = 'Continue'
    $env:PGPASSWORD = $Password
    try {
        $out = & (Join-Path $PgBin 'psql.exe') -h 127.0.0.1 -p 5432 -U $User -d $Database -tAc $Sql 2>&1
        return @{ Ok = ($LASTEXITCODE -eq 0); Output = ($out | Out-String).Trim() }
    } finally {
        Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }
}

function Get-DbNames {
    # The app's database login and database (both "kanagavel" unless .env says otherwise).
    $envs = Read-EnvFile
    $user = if ($envs['POSTGRES_USER']) { $envs['POSTGRES_USER'] } else { 'kanagavel' }
    $db = if ($envs['POSTGRES_DB']) { $envs['POSTGRES_DB'] } else { 'kanagavel' }
    return @{ User = $user; Db = $db }
}

function Ensure-AppDatabase {
    # The app's own login and database; created once with the admin password from setup.
    $envs = Read-EnvFile
    $names = Get-DbNames
    $user, $db = $names.User, $names.Db
    if ((Invoke-Psql $user $envs['POSTGRES_PASSWORD'] $db 'select 1').Ok) { return }
    $admin = $envs['PG_ADMIN_PASSWORD']
    if (-not $admin) { Stop-WithError 'The database is not set up yet. Double-click setup.bat first.' }
    Write-Step 'Creating the app database...'
    $password = $envs['POSTGRES_PASSWORD']
    $sql = "DO `$`$BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$user') THEN CREATE ROLE $user LOGIN PASSWORD '$password'; ELSE ALTER ROLE $user LOGIN PASSWORD '$password'; END IF; END`$`$"
    if (-not (Invoke-Psql 'postgres' $admin 'postgres' $sql).Ok) {
        Stop-WithError 'Could not create the database login. Check PG_ADMIN_PASSWORD in .env.'
    }
    $exists = (Invoke-Psql 'postgres' $admin 'postgres' "SELECT 1 FROM pg_database WHERE datname = '$db'").Output
    if ($exists -ne '1') {
        if (-not (Invoke-Psql 'postgres' $admin 'postgres' "CREATE DATABASE $db OWNER $user").Ok) {
            Stop-WithError 'Could not create the database.'
        }
    }
}

function Save-DatabaseDump([string]$Label) {
    $envs = Read-EnvFile
    $backupDir = $envs['HOST_BACKUP_DIR']
    Ensure-Folder 'HOST_BACKUP_DIR' $backupDir
    $stamp = Get-Date -Format 'yyyy-MM-dd_HHmmss'
    $target = Join-Path $backupDir "$Label-$stamp.dump"
    $names = Get-DbNames
    $ErrorActionPreference = 'Continue'  # see Invoke-Psql
    $env:PGPASSWORD = $envs['POSTGRES_PASSWORD']
    try {
        & (Join-Path $PgBin 'pg_dump.exe') -h 127.0.0.1 -p 5432 -U $names.User -d $names.Db -Fc -f $target
        if ($LASTEXITCODE -ne 0) { Stop-WithError 'Could not back up the database. Nothing was changed.' }
    } finally {
        Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }
    Write-Host "Database backed up to $target"
    # Keep the newest 10 of these; the app's own daily backups are kept separately.
    Get-ChildItem $backupDir -Filter "$Label-*.dump" | Sort-Object Name -Descending | Select-Object -Skip 10 | Remove-Item -ErrorAction SilentlyContinue
}

# --- The app ----------------------------------------------------------------------------

function Set-AppEnvironment {
    # What the app reads, from .env. Child processes (the app) inherit these.
    $envs = Read-EnvFile
    foreach ($name in $envs.Keys) {
        if ($name -notin 'POSTGRES_PASSWORD', 'PG_ADMIN_PASSWORD') {
            Set-Item "Env:$name" $envs[$name]
        }
    }
    $names = Get-DbNames
    $env:DATABASE_URL = "postgresql+psycopg://$($names.User):$($envs['POSTGRES_PASSWORD'])@127.0.0.1:5432/$($names.Db)"
    $env:DATA_DIR = $envs['HOST_DATA_DIR']
    $env:BACKUP_DIR = $envs['HOST_BACKUP_DIR']
    $env:FRONTEND_DIST = Join-Path $Frontend 'dist'
    $env:PYTHONUTF8 = '1'
}

function Ensure-Python {
    if (Test-Path $Python) { return }
    Update-Python
}

function Update-Python {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Stop-WithError 'uv is not installed. Double-click setup.bat first.'
    }
    Write-Step 'Getting the app''s Python packages ready...'
    Push-Location $Backend
    $ErrorActionPreference = 'Continue'  # uv prints progress on stderr
    uv sync --frozen --python 3.13
    $ok = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = 'Stop'
    Pop-Location
    if (-not $ok) { Stop-WithError 'Could not get the Python packages. Check the internet connection and try again.' }
}

function Update-Screens {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Stop-WithError 'Node.js is not installed. Double-click setup.bat first.'
    }
    Write-Step 'Building the screens (a few minutes)...'
    Push-Location $Frontend
    $ErrorActionPreference = 'Continue'  # npm prints progress on stderr
    npm ci --no-audit --no-fund
    $ok = ($LASTEXITCODE -eq 0)
    if ($ok) {
        npm run build
        $ok = ($LASTEXITCODE -eq 0)
    }
    $ErrorActionPreference = 'Stop'
    Pop-Location
    if (-not $ok) { Stop-WithError 'Building the screens failed. See the messages above.' }
}

function Ensure-Screens {
    if (Test-Path (Join-Path $Frontend 'dist\index.html')) { return }
    Update-Screens
}

function Test-AppResponding {
    # 127.0.0.1, not localhost: on some PCs "localhost" first tries IPv6 and stalls.
    try {
        $url = "http://127.0.0.1:$(Get-AppPort)/api/health"
        return ((Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Get-AppProcess {
    if (-not (Test-Path $PidFile)) { return $null }
    $process = Get-Process -Id ([int](Get-Content $PidFile)) -ErrorAction SilentlyContinue
    if ($process -and $process.Path -and ($process.Path -like "$Backend*")) { return $process }
    return $null
}

function Assert-PortFree {
    $port = Get-AppPort
    $listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $listener) { return }
    $program = (Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    if ($program -match 'docker|wslrelay|vpnkit') {
        Stop-WithError "The old Docker copy of the app is still running on port $port. Open Docker Desktop, stop the 'kanagavel' containers, and run this again."
    }
    notepad (Join-Path $ProjectRoot '.env')
    Stop-WithError "Port $port is already used by another program ($program). In .env (opened in Notepad), change APP_PORT and the number in APP_BASE_URL to another port, for example 8766, save, and run start.bat again."
}

function Test-DatabaseCurrent {
    # The database is at the newest layout (alembic\versions\0007_... is "0007"). Asking the
    # database takes a moment; starting Python to check would take minutes on a cold disk.
    $newest = Select-String -Path (Join-Path $Backend 'alembic\versions\*.py') -Pattern '^revision = "(\w+)"' |
        ForEach-Object { $_.Matches[0].Groups[1].Value } | Sort-Object | Select-Object -Last 1
    $names = Get-DbNames
    $result = Invoke-Psql $names.User (Read-EnvFile)['POSTGRES_PASSWORD'] $names.Db 'SELECT version_num FROM alembic_version'
    return ($result.Ok -and $result.Output -eq $newest)
}

function Update-Database {
    if (Test-DatabaseCurrent) { return }
    Set-AppEnvironment
    New-Item -ItemType Directory -Force -Path $Logs | Out-Null
    Write-Step 'Updating the database...'
    Push-Location $Backend
    $ErrorActionPreference = 'Continue'  # alembic logs on stderr
    & $Python -m alembic upgrade head 2>&1 | Out-File -Encoding utf8 (Join-Path $Logs 'database-upgrade.log')
    $ok = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = 'Stop'
    Pop-Location
    if (-not $ok) { Stop-WithError "Could not prepare the database. Details: $Logs\database-upgrade.log" }
}

function Start-AppServer {
    Update-Database
    Set-AppEnvironment
    New-Item -ItemType Directory -Force -Path $Logs | Out-Null
    Write-Step 'Starting the app...'
    $process = Start-Process -FilePath $Python -WorkingDirectory $Backend -WindowStyle Hidden -PassThru `
        -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', (Get-AppPort) `
        -RedirectStandardOutput (Join-Path $Logs 'app.log') -RedirectStandardError (Join-Path $Logs 'app-errors.log')
    Set-Content -Path $PidFile -Value $process.Id
}

function Stop-AppServer {
    $process = Get-AppProcess
    if ($process) {
        Stop-Process -Id $process.Id -Force
        $process.WaitForExit(15000) | Out-Null
    }
    Remove-Item $PidFile -ErrorAction SilentlyContinue
}

function Wait-ForApp([int]$Seconds = 900) {  # just after Windows starts, the slow disk can take minutes
    Write-Host -NoNewline 'Waiting for the app to be ready'
    $started = Get-Date
    while (((Get-Date) - $started).TotalSeconds -lt $Seconds) {
        if (Test-AppResponding) {
            Write-Host ' ready.'
            return
        }
        if (-not (Get-AppProcess)) { break }  # it stopped: no point waiting
        Write-Host -NoNewline '.'
        Start-Sleep -Seconds 1
    }
    Write-Host ''
    if (Test-Path (Join-Path $Logs 'app-errors.log')) {
        Get-Content (Join-Path $Logs 'app-errors.log') -Tail 30
    }
    Stop-WithError "The app did not start. The messages above may show why (all of them: $Logs)."
}

function New-Shortcut([string]$Link, [string]$Target, [string]$Arguments, [int]$WindowStyle) {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($Link)
    $shortcut.TargetPath = $Target
    $shortcut.Arguments = $Arguments
    $shortcut.WorkingDirectory = $ProjectRoot
    $shortcut.WindowStyle = $WindowStyle
    $icon = Join-Path $PSScriptRoot 'kanagavel.ico'
    if (Test-Path $icon) { $shortcut.IconLocation = "$icon,0" }
    $shortcut.Description = 'Open Kanagavel Enterpreses'
    $shortcut.Save()
}

function Ensure-Shortcuts {
    if ($env:KANAGAVEL_TEST_COPY) { return }  # a test copy of the app: leave the shortcuts alone
    $desktop = [Environment]::GetFolderPath('Desktop')
    $link = Join-Path $desktop 'Kanagavel Enterpreses.lnk'
    $oldLink = Join-Path $desktop 'Kanagavel Billing.lnk'  # its earlier name
    if (Test-Path $oldLink) { Remove-Item $oldLink }
    $created = -not (Test-Path $link)
    New-Shortcut $link (Join-Path $ProjectRoot 'start.bat') '' 7  # 7: the window starts minimised
    if ($created) { Write-Host "Desktop shortcut created: $link" }
    # Start the app quietly when Windows starts, so the shortcut opens it at once.
    $startup = Join-Path ([Environment]::GetFolderPath('Startup')) 'Kanagavel Enterpreses (background).lnk'
    $script = Join-Path $PSScriptRoot 'start.ps1'
    New-Shortcut $startup "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
        "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`" -Background" 7
}
