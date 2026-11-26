$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Output "Starting ClipGenius AI Backend (port 8010) and Frontend (port 3000)..."
$backend = Start-Process -FilePath "$root\backend\.venv\Scripts\python.exe" -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8010" -WorkingDirectory "$root\backend" -PassThru
$frontend = Start-Process -FilePath "npm.cmd" -ArgumentList "run dev" -WorkingDirectory "$root\frontend" -PassThru
Write-Output "Backend PID: $($backend.Id) | Frontend PID: $($frontend.Id)"
Write-Output "Open http://127.0.0.1:3000 in your browser. Press Ctrl+C to stop."
try {
    Wait-Process -Id $backend.Id, $frontend.Id
} finally {
    if (-not $backend.HasExited) { Stop-Process -Id $backend.Id -Force }
    if (-not $frontend.HasExited) { Stop-Process -Id $frontend.Id -Force }
}
