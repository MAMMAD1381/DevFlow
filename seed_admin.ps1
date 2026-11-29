# seed_admin.ps1 — Run the DevFlow admin seeder locally
# Usage: .\seed_admin.ps1
# Prerequisites: .env.seeder exists with SEEDER_ADMIN_* values, Postgres is running

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$seederEnv = Join-Path $scriptDir ".env.seeder"

if (-not (Test-Path $seederEnv)) {
    Write-Host "Creating .env.seeder from .env.seeder.example..." -ForegroundColor Cyan
    Copy-Item -Path (Join-Path $scriptDir ".env.seeder.example") -Destination $seederEnv
    Write-Host "Please edit .env.seeder with your admin credentials, then re-run this script." -ForegroundColor Yellow
    exit 1
}

# Load .env.seeder variables
Get-Content $seederEnv | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') {
        $name = $matches[1]
        $value = $matches[2]
        # Only set if not already in environment
        if (-not [Environment]::GetEnvironmentVariable($name)) {
            [Environment]::SetEnvironmentVariable($name, $value, [EnvironmentVariableTarget]::Process)
        }
    }
}

$required = @("SEEDER_ADMIN_EMAIL", "SEEDER_ADMIN_USERNAME", "SEEDER_ADMIN_PASSWORD")
$missing = $required | Where-Object { -not [Environment]::GetEnvironmentVariable($_) }

if ($missing) {
    Write-Host "Missing required environment variables: $($missing -join ', ')" -ForegroundColor Red
    Write-Host "Please set them in .env.seeder and re-run." -ForegroundColor Yellow
    exit 1
}

Write-Host "Running admin seeder..." -ForegroundColor Cyan
uv run python -m app.cli