# Set a new login password from this computer (when the password is forgotten and
# email isn't set up).

. "$PSScriptRoot\common.ps1"

if (-not (Test-Path (Join-Path $ProjectRoot '.env'))) {
    Stop-WithError 'No .env found. Run start.bat first.'
}

Ensure-Docker
docker compose up -d
Wait-ForApp
Write-Step 'Reset password'
docker compose exec app python -m app.cli reset-password
