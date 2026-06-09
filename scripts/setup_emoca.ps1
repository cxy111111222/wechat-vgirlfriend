param(
  [string]$CondaEnv = "emoca"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent

Write-Host "Checking conda..."
try {
  $null = conda --version
} catch {
  Write-Error "conda not found. Install Miniconda/Anaconda first."
}

$pythonPath = (conda run -n $CondaEnv where python 2>$null | Select-Object -First 1)
if (-not $pythonPath) {
  Write-Error "Conda env '$CondaEnv' not found."
}

Write-Host "EMOCA_PYTHON=$pythonPath"
Write-Host ""
Write-Host "Verify torch + pytorch3d:"
Write-Host "  `"$pythonPath`" -c `"import torch; import pytorch3d; print(torch.__version__)`""
Write-Host ""

$flame = Join-Path $Root "third_party\emoca\assets\FLAME\geometry\generic_model.pkl"
if (-not (Test-Path $flame)) {
  Write-Host "FLAME assets missing. Downloading..."
  & (Join-Path $PSScriptRoot "download_emoca_assets.ps1")
} else {
  Write-Host "FLAME assets OK: $flame"
}

Write-Host ""
Write-Host "Add to .env:"
Write-Host "EMOCA_PYTHON=$pythonPath"
Write-Host "EMOCA_DIR=$Root\models\EMOCA\EMOCA_v2_lr_mse_20"
