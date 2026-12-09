$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
function ConvertTo-PSLiteral([string]$Value) { return "'" + $Value.Replace("'", "''") + "'" }

if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "Python Launcher not found. Install Python 3.12." }
& py -3.12 --version
if ($LASTEXITCODE -ne 0) { throw "Python 3.12 is required. Install it, then retry." }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "Node.js/npm was not found. Install Node.js 20 LTS." }

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating the local Python environment..." -ForegroundColor Cyan
    & py -3.12 -m venv (Join-Path $Root ".venv")
    if ($LASTEXITCODE -ne 0) { throw "Could not create the Python virtual environment." }
}
Write-Host "Installing/checking backend dependencies..." -ForegroundColor Cyan
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Could not upgrade pip." }
& $VenvPython -m pip install -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Backend dependency installation failed." }

$Frontend = Join-Path $Root "frontend"
if (-not (Test-Path (Join-Path $Frontend "node_modules"))) {
    Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
    Push-Location $Frontend
    try {
        if (Test-Path (Join-Path $Frontend "package-lock.json")) { & npm.cmd ci }
        else { & npm.cmd install }
        if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed." }
    } finally { Pop-Location }
}

# Force a local-only database and fail-closed uploads for this preview.
$env:APP_ENV = "development"
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
Remove-Item Env:OBJECT_STORAGE_BUCKET -ErrorAction SilentlyContinue
Remove-Item Env:CLAMAV_HOST -ErrorAction SilentlyContinue
$env:RATE_LIMIT_STORAGE_URI = "memory://"
$env:REQUIRE_MALWARE_SCAN = "true"
$env:FRONTEND_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"

Write-Host "Applying local SQLite migrations..." -ForegroundColor Cyan
& $VenvPython -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Database migration failed. The local preview was not started." }

$PythonLiteral = ConvertTo-PSLiteral $VenvPython
$RootLiteral = ConvertTo-PSLiteral $Root
$FrontendLiteral = ConvertTo-PSLiteral $Frontend
$BackendCommand = "Set-Location -LiteralPath $RootLiteral; \`$env:APP_ENV='development'; Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue; Remove-Item Env:OBJECT_STORAGE_BUCKET -ErrorAction SilentlyContinue; Remove-Item Env:CLAMAV_HOST -ErrorAction SilentlyContinue; \`$env:RATE_LIMIT_STORAGE_URI='memory://'; \`$env:REQUIRE_MALWARE_SCAN='true'; \`$env:FRONTEND_ORIGINS='http://localhost:5173,http://127.0.0.1:5173'; & $PythonLiteral -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
$FrontendCommand = "Set-Location -LiteralPath $FrontendLiteral; npm.cmd run dev -- --host 127.0.0.1"
Write-Host "Starting API and website in separate PowerShell windows..." -ForegroundColor Cyan
Start-Process -FilePath "powershell.exe" -WorkingDirectory $Root -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $BackendCommand)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $Frontend -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $FrontendCommand)
Start-Sleep -Seconds 3
Start-Process "http://localhost:5173"
Write-Host "Find-X preview: http://localhost:5173" -ForegroundColor Green
Write-Host "API docs: http://127.0.0.1:8000/docs"
Write-Host "Readiness: http://127.0.0.1:8000/health/ready"
Write-Host "Keep both windows open. Press Ctrl+C in each to stop."
Write-Host "Uploads remain blocked unless a healthy ClamAV scanner is configured."
