# Shared helpers for the .bat scripts in the project folder (Windows PowerShell 5.1).

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $ProjectRoot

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

$DownloadHint = 'If the messages above mention ECONNREFUSED, ''connection refused'' or ''Network unreachable'', Docker could not download what it needs: connect to a different network (home Wi-Fi or a phone hotspot; college/office networks often block Docker), or restart Docker Desktop, then run this again.'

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

function Ensure-Folder([string]$Name, [string]$Path) {
    if (-not $Path) { Stop-WithError "$Name is empty in .env. Open .env and set a folder." }
    $drive = Split-Path -Qualifier $Path -ErrorAction SilentlyContinue
    if ($drive -and -not (Test-Path "$drive\")) {
        notepad (Join-Path $ProjectRoot '.env')
        Stop-WithError "$Name points to drive $drive, which doesn't exist on this computer. Change it in .env (opened in Notepad), save, and run start.bat again."
    }
    if (-not (Test-Path $Path)) { New-Item -ItemType Directory -Force -Path $Path | Out-Null }
}

function Find-DockerDesktop {
    $candidates = @(
        (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe')
    )
    foreach ($path in $candidates) { if (Test-Path $path) { return $path } }
    return $null
}

function Test-DockerRunning {
    # Redirected stderr from a native command becomes an error record in PowerShell 5.1;
    # don't let that stop the script.
    $ErrorActionPreference = 'Continue'
    docker info *> $null
    return ($LASTEXITCODE -eq 0)
}

function Ensure-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Stop-WithError 'Docker Desktop is not installed. Install it from https://www.docker.com/products/docker-desktop/ and run this again.'
    }
    if (Test-DockerRunning) { return }
    $exe = Find-DockerDesktop
    if (-not $exe) { Stop-WithError 'Docker Desktop was not found. Please start it manually and run this again.' }
    Write-Step 'Starting Docker Desktop (this can take a minute)...'
    Start-Process $exe
    for ($i = 0; $i -lt 90; $i++) {
        Start-Sleep -Seconds 2
        if (Test-DockerRunning) { return }
    }
    Stop-WithError 'Docker Desktop did not start. Open it from the Start menu, wait until it says "Engine running", then try again.'
}

function Get-AppPort {
    $port = (Read-EnvFile)['APP_PORT']
    if ($port) { return [int]$port }
    return 8765
}

function Get-AppUrl {
    return "http://localhost:$(Get-AppPort)"
}

function Assert-PortFree {
    # Skip when our app is already running (then it is the one using the port).
    if (docker compose ps --status running --quiet app) { return }
    $port = Get-AppPort
    $listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $listener) { return }
    $program = (Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    notepad (Join-Path $ProjectRoot '.env')
    Stop-WithError "Port $port is already used by another program ($program). In .env (opened in Notepad), change APP_PORT and the number in APP_BASE_URL to another port, for example 8766, save, and run start.bat again."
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

function Test-AppHealthyInDocker {
    $id = docker compose ps --quiet app
    if (-not $id) { return $false }
    return ((docker inspect --format '{{.State.Health.Status}}' $id) -eq 'healthy')
}

function Wait-ForApp([int]$Seconds = 180) {
    Write-Host -NoNewline 'Waiting for the app to be ready'
    $reconnected = $false
    for ($waited = 0; $waited -lt $Seconds; $waited += 2) {
        if (Test-AppResponding) {
            Write-Host ' ready.'
            return
        }
        # After the PC sleeps or changes network, Docker Desktop can lose the connection to
        # the app: healthy inside Docker but unreachable from Windows. Restarting fixes it.
        if (-not $reconnected -and $waited -ge 10 -and (Test-AppHealthyInDocker)) {
            Write-Host ''
            Write-Host 'Reconnecting to the app...'
            docker compose restart app
            $reconnected = $true
            Write-Host -NoNewline 'Waiting for the app to be ready'
        }
        Write-Host -NoNewline '.'
        Start-Sleep -Seconds 2
    }
    Write-Host ''
    docker compose logs --tail 40 app
    Stop-WithError 'The app did not start in time. The messages above may show why.'
}

function Ensure-DesktopShortcut {
    $desktop = [Environment]::GetFolderPath('Desktop')
    $link = Join-Path $desktop 'Kanagavel Enterpreses.lnk'
    $oldLink = Join-Path $desktop 'Kanagavel Billing.lnk'  # its earlier name
    if (Test-Path $oldLink) { Remove-Item $oldLink }
    $created = -not (Test-Path $link)
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = Join-Path $ProjectRoot 'start.bat'
    $shortcut.WorkingDirectory = $ProjectRoot
    $shortcut.WindowStyle = 1  # normal window, so progress and errors are visible
    $icon = Join-Path $PSScriptRoot 'kanagavel.ico'
    if (Test-Path $icon) { $shortcut.IconLocation = "$icon,0" }
    $shortcut.Description = 'Open Kanagavel Enterpreses'
    $shortcut.Save()
    if ($created) { Write-Host "Desktop shortcut created: $link" }
}

function Test-AppImage {
    $ErrorActionPreference = 'Continue'  # see Test-DockerRunning
    docker image inspect kanagavel-billing:latest *> $null
    return ($LASTEXITCODE -eq 0)
}

function Update-BuildInputs {
    # Prepares what the Docker build needs so it works without internet (see Dockerfile).
    # Skipped on PCs without Node.js / uv; Docker then downloads everything itself.
    $ErrorActionPreference = 'Continue'  # npm/uv print progress on stderr
    $frontend = Join-Path $ProjectRoot 'frontend'
    if ((Get-Command npm -ErrorAction SilentlyContinue) -and (Test-Path (Join-Path $frontend 'node_modules'))) {
        Write-Step 'Building the screens on this PC...'
        Push-Location $frontend
        npm run build
        $built = ($LASTEXITCODE -eq 0)
        Pop-Location
        if (-not $built) { Stop-WithError 'Building the screens failed. See the messages above.' }
    }
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        $backend = Join-Path $ProjectRoot 'backend'
        Push-Location $backend
        uv export --frozen --no-dev --no-emit-project --format requirements-txt -o requirements.txt -q
        $requirements = (Get-FileHash 'requirements.txt' -Algorithm SHA256).Hash.ToLower()
        $shaFile = Join-Path $ProjectRoot 'vendor\requirements.sha256'
        $saved = if (Test-Path $shaFile) { (Get-Content $shaFile -Raw).Trim() } else { '' }
        if ($requirements -ne $saved) {
            Write-Step 'Saving the Python packages on this PC (for building without internet)...'
            uv run --with pip python scripts/vendor_wheels.py
            if ($LASTEXITCODE -ne 0) {
                Write-Host 'Could not download them now; the Docker build will try instead.' -ForegroundColor Yellow
            }
        }
        Pop-Location
    }
}

function Save-DatabaseDump([string]$Label) {
    $running = docker compose ps --status running --quiet db
    if (-not $running) { return }
    $backupDir = (Read-EnvFile)['HOST_BACKUP_DIR']
    Ensure-Folder 'HOST_BACKUP_DIR' $backupDir
    $stamp = Get-Date -Format 'yyyy-MM-dd_HHmmss'
    $target = Join-Path $backupDir "$Label-$stamp.dump"
    docker compose exec -T db pg_dump -U kanagavel -d kanagavel -Fc -f /tmp/app.dump
    if ($LASTEXITCODE -ne 0) { Stop-WithError 'Could not back up the database. Nothing was changed.' }
    docker compose cp db:/tmp/app.dump $target
    if ($LASTEXITCODE -ne 0) { Stop-WithError 'Could not save the database backup. Nothing was changed.' }
    docker compose exec -T db rm -f /tmp/app.dump | Out-Null
    Write-Host "Database backed up to $target"
    # Keep the newest 10 of these; the app's own daily backups are kept separately.
    Get-ChildItem $backupDir -Filter "$Label-*.dump" | Sort-Object Name -Descending | Select-Object -Skip 10 | Remove-Item -ErrorAction SilentlyContinue
}
