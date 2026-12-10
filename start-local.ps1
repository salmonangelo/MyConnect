$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting MY CONNECT locally (Zero-Docker SQLite + In-Memory WS)..." -ForegroundColor Cyan

$apiProc = Start-Process -FilePath "$root\apps\api\.venv\Scripts\uvicorn.exe" `
  -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "8010", "--reload" `
  -WorkingDirectory "$root\apps\api" `
  -PassThru

$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8010/api/v1"
$env:NEXT_PUBLIC_WS_URL = "ws://127.0.0.1:8010/api/v1/ws/events"

Write-Host "Backend API:  http://127.0.0.1:8010/api/v1/health" -ForegroundColor Green
Write-Host "Frontend App: http://127.0.0.1:3010/login" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop." -ForegroundColor Yellow

try {
  Set-Location "$root\apps\web"
  npx next dev -p 3010 -H 127.0.0.1
} finally {
  if ($apiProc -and !$apiProc.HasExited) {
    Stop-Process -Id $apiProc.Id -Force
  }
}
