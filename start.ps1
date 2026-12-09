$ErrorActionPreference = "Stop"

Write-Host "Starting FinAI Python Backend (http://127.0.0.1:8000)..." -ForegroundColor Cyan
$backend = Start-Process -FilePath "$PSScriptRoot\backend\.venv\Scripts\python.exe" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory "$PSScriptRoot\backend" `
    -PassThru

Write-Host "Starting FinAI React Frontend (http://localhost:5173)..." -ForegroundColor Green
$frontend = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev" `
    -WorkingDirectory "$PSScriptRoot\frontend" `
    -PassThru

Write-Host "Both servers are running. Press Ctrl+C or close windows to stop." -ForegroundColor Yellow
Write-Host "Backend PID: $($backend.Id) | Frontend PID: $($frontend.Id)"
