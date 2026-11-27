# Set a new login password from this computer (when the password is forgotten and
# email isn't set up).

. "$PSScriptRoot\common.ps1"

if (-not (Test-Path (Join-Path $ProjectRoot '.env'))) {
    Stop-WithError 'No .env found. Double-click setup.bat first.'
}

Ensure-Database
Ensure-Python
Set-AppEnvironment
Write-Step 'Reset password'
Push-Location $Backend
& $Python -m app.cli reset-password
Pop-Location
