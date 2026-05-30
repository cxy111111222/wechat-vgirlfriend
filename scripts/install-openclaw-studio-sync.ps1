# Install Avatar Studio sync plugin into local OpenClaw Gateway
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PluginDir = Join-Path $Root "openclaw\plugins\avatar-studio-sync"

Write-Host "Installing avatar-studio-sync from $PluginDir"

openclaw plugins install --link $PluginDir
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

openclaw config patch --file (Join-Path $PluginDir "openclaw.patch.json")

Write-Host "Ensuring gateway.http.endpoints.chatCompletions.enabled=true ..."
openclaw config set gateway.http.endpoints.chatCompletions.enabled true 2>$null

Write-Host "Restart OpenClaw Gateway (Windows: stop then start if restart fails)..."
openclaw gateway restart 2>$null
if ($LASTEXITCODE -ne 0) {
  openclaw gateway stop 2>$null
  Start-Sleep -Seconds 2
  Start-Process -WindowStyle Minimized openclaw -ArgumentList "gateway","start"
}

Write-Host ""
Write-Host "Done. WeChat messages should now sync to http://127.0.0.1:8000 (Studio ingest)."
Write-Host "Web chat uses OpenClaw POST /v1/chat/completions (same session as WeChat)."
Write-Host "Open Studio: http://localhost:5173/studio"
Write-Host "Verify: openclaw plugins list | findstr avatar-studio"
