# Start GPT-SoVITS api_v2 on http://127.0.0.1:9880
param(
  [string]$ModelDir = "D:\models\GPT-SoVITS",
  [string]$Bind = "127.0.0.1",
  [int]$Port = 9880
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $ModelDir)) {
  Write-Error "GPT-SoVITS not found: $ModelDir"
}

$python = Join-Path $ModelDir ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
  $python = "python"
}

Set-Location $ModelDir

# api_v2 / fast-langdetect expects this cache folder
$fastLang = Join-Path $ModelDir "GPT_SoVITS\pretrained_models\fast_langdetect"
New-Item -ItemType Directory -Force -Path $fastLang | Out-Null

& $python -c "import numpy" 2>$null
if ($LASTEXITCODE -ne 0) {
  Write-Error "GPT-SoVITS python missing deps. In $ModelDir run: pip install -r requirements.txt"
}

Write-Host "Starting GPT-SoVITS api_v2 at http://${Bind}:${Port} ..."
Write-Host "First start may take 1-3 minutes to load models."
& $python api_v2.py -a $Bind -p $Port
