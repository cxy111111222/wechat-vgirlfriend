# Avatar Studio one-click start (Windows)
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

& .\.venv\Scripts\python.exe -m api.services.studio_db migrate

$sample = Join-Path $Root "assets\head\sample_head.glb"
if (-not (Test-Path $sample)) {
    $bl = & .\.venv\Scripts\python.exe -c "from api.config import settings; print(settings.resolved_blender_bin)"
    & $bl -b -P "scripts\blender_create_sample_head.py"
}

$env:RUN_WORKER_SYNC = "true"
Start-Process -FilePath ".\.venv\Scripts\uvicorn.exe" -ArgumentList "api.main:app","--reload","--host","0.0.0.0","--port","8000" -WorkingDirectory $Root

Set-Location (Join-Path $Root "web")
npm run dev
