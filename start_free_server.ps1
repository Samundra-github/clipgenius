$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

$CloudflaredPaths = @(
    (Get-Command cloudflared -ErrorAction SilentlyContinue).Source,
    (Join-Path $Root "tools\cloudflared.exe"),
    "C:\Program Files (x86)\cloudflared\cloudflared.exe",
    "C:\Program Files\cloudflared\cloudflared.exe"
)
$Cloudflared = $CloudflaredPaths | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $Cloudflared) {
    New-Item -ItemType Directory -Force -Path (Join-Path $Root "tools") | Out-Null
    $Cloudflared = Join-Path $Root "tools\cloudflared.exe"
    Write-Host "Downloading cloudflared.exe..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile $Cloudflared -UseBasicParsing
}

$listening = Get-NetTCPConnection -LocalPort 8010 -State Listen -ErrorAction SilentlyContinue
if (-not $listening) {
    Write-Host "Starting ClipGenius AI FastAPI backend on 127.0.0.1:8010..." -ForegroundColor Cyan
    Start-Process -FilePath $PythonExe -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010" -WorkingDirectory $BackendDir -WindowStyle Minimized
    Start-Sleep -Seconds 3
} else {
    Write-Host "FastAPI backend already running on port 8010." -ForegroundColor Green
}

Write-Host "Starting Cloudflare Quick Tunnel (copy the https://....trycloudflare.com URL below)..." -ForegroundColor Cyan
& $Cloudflared tunnel --url http://127.0.0.1:8010 --no-autoupdate
