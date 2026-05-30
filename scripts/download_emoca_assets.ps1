# Download EMOCA runtime assets (FLAME, DECA, FaceRecognition) into third_party/emoca/assets
param(
    [string]$AssetsDir = "",
    [switch]$SkipDeca,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
if ($AssetsDir) {
    $dest = $AssetsDir
} else {
    $dest = Join-Path $Root "third_party\emoca\assets"
}

New-Item -ItemType Directory -Force -Path $dest | Out-Null

$urls = @{
    "FLAME.zip" = "https://download.is.tue.mpg.de/emoca/assets/FLAME.zip"
}
if (-not $SkipDeca) {
    $urls["DECA.zip"] = "https://download.is.tue.mpg.de/emoca/assets/DECA.zip"
    $urls["FaceRecognition.zip"] = "https://download.is.tue.mpg.de/emoca/assets/FaceRecognition.zip"
}

function Download-File($url, $outPath) {
    Write-Host "Downloading $url ..."
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
        & curl.exe -L --retry 3 --connect-timeout 60 -o $outPath $url
        if ($LASTEXITCODE -ne 0) { throw "curl failed for $url" }
        return
    }
    Invoke-WebRequest -Uri $url -OutFile $outPath -UseBasicParsing
}

$flameMarker = Join-Path $dest "FLAME\geometry\generic_model.pkl"
if ((Test-Path $flameMarker) -and -not $Force) {
    Write-Host "EMOCA assets already present at $dest"
    exit 0
}

foreach ($entry in $urls.GetEnumerator()) {
    $zipName = $entry.Key
    $url = $entry.Value
    $zipPath = Join-Path $dest $zipName
    if ((Test-Path $zipPath) -and -not $Force) {
        Write-Host "Using cached $zipPath"
    } else {
        Download-File $url $zipPath
    }
    Write-Host "Extracting $zipName ..."
    Expand-Archive -Path $zipPath -DestinationPath $dest -Force
}

if (-not (Test-Path $flameMarker)) {
    Write-Error "FLAME still missing after extract. Check network/VPN and retry."
}

Write-Host "OK: EMOCA assets ready at $dest"
Write-Host "Verify: `$env:EMOCA_PYTHON worker\emoca_infer_cli.py --help"
