# First-time setup of a PC (setup.bat): installs what the app needs, then starts it.
# Safe to run again: whatever is already there is left as it is.
#   - PostgreSQL 17 (the database), as a Windows service that starts with the PC
#   - uv (gets Python and the app's packages) and Node.js (builds the screens)
#   - LibreOffice (makes bill PDFs: Excel on a US-region PC makes them Letter-size, not A4)
# Windows asks "Do you want to allow this app to make changes?" for each of these.

. "$PSScriptRoot\common.ps1"

function Install-WithWinget([string]$Id, [string]$Name, [string]$Override = '') {
    Write-Step "Installing $Name (Windows may ask you to allow it: click Yes)..."
    $arguments = @('install', '--id', $Id, '-e', '--accept-source-agreements', '--accept-package-agreements', '--disable-interactivity')
    if ($Override) { $arguments += @('--override', $Override) }
    $ErrorActionPreference = 'Continue'
    & winget @arguments | Where-Object { $_ -notmatch 'superpassword' }
    $ErrorActionPreference = 'Stop'
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
        [Environment]::GetEnvironmentVariable('Path', 'User')
}

if (-not (Test-Path (Join-Path $ProjectRoot '.env'))) {
    Write-Step 'Creating the settings file (.env)'
    New-EnvFile
    notepad (Join-Path $ProjectRoot '.env')
    Write-Host 'Check the two folders in .env (bills and backups), save, and close Notepad.'
    Read-Host 'Then press Enter to continue'
}

if (-not (Get-Service $PgService -ErrorAction SilentlyContinue)) {
    $admin = New-RandomSecret 28
    Set-EnvValue 'PG_ADMIN_PASSWORD' $admin
    Install-WithWinget 'PostgreSQL.PostgreSQL.17' 'PostgreSQL (the database)' `
        "--mode unattended --unattendedmodeui minimal --superpassword $admin --serverport 5432 --servicename $PgService --enable-components server,commandlinetools --disable-components pgAdmin,stackbuilder"
    if (-not (Get-Service $PgService -ErrorAction SilentlyContinue)) {
        Stop-WithError 'PostgreSQL did not install. Run setup.bat again, and click Yes when Windows asks.'
    }
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Install-WithWinget 'astral-sh.uv' 'uv (Python)'
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Install-WithWinget 'OpenJS.NodeJS.LTS' 'Node.js'
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Stop-WithError 'Node.js did not install. Run setup.bat again, and click Yes when Windows asks.'
    }
}
if (-not (Test-Path (Join-Path $env:ProgramFiles 'LibreOffice\program\soffice.com'))) {
    Install-WithWinget 'TheDocumentFoundation.LibreOffice' 'LibreOffice (makes bill PDFs)'
    if (-not (Test-Path (Join-Path $env:ProgramFiles 'LibreOffice\program\soffice.com'))) {
        Stop-WithError 'LibreOffice did not install. Run setup.bat again, and click Yes when Windows asks.'
    }
}

Ensure-Database
Ensure-AppDatabase
# Only this PC may connect to the database (applies from the next start of the PC).
$admin = (Read-EnvFile)['PG_ADMIN_PASSWORD']
if ($admin) { [void](Invoke-Psql 'postgres' $admin 'postgres' "ALTER SYSTEM SET listen_addresses = 'localhost'") }

Update-Python
Update-Screens
Write-Step 'Setup done. Starting the app...'
& "$PSScriptRoot\start.ps1"
