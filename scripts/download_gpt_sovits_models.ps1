# Download GPT-SoVITS v2 pretrained weights (HF mirror via curl)
param(
    [string]$ModelDir = "D:\models\GPT-SoVITS"
)

$ErrorActionPreference = "Stop"
$BaseUrl = "https://hf-mirror.com/lj1995/GPT-SoVITS/resolve/main"

$Files = @(
    @{ Remote = "gsv-v2final-pretrained/s1bert25hz-5kh-longer-epoch=12-step=369668.ckpt"; Local = "GPT_SoVITS/pretrained_models/gsv-v2final-pretrained/s1bert25hz-5kh-longer-epoch=12-step=369668.ckpt" },
    @{ Remote = "gsv-v2final-pretrained/s2G2333k.pth"; Local = "GPT_SoVITS/pretrained_models/gsv-v2final-pretrained/s2G2333k.pth" },
    @{ Remote = "gsv-v2final-pretrained/s2D2333k.pth"; Local = "GPT_SoVITS/pretrained_models/gsv-v2final-pretrained/s2D2333k.pth" },
    @{ Remote = "chinese-roberta-wwm-ext-large/config.json"; Local = "GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large/config.json" },
    @{ Remote = "chinese-roberta-wwm-ext-large/pytorch_model.bin"; Local = "GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large/pytorch_model.bin" },
    @{ Remote = "chinese-roberta-wwm-ext-large/tokenizer.json"; Local = "GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large/tokenizer.json" },
    @{ Remote = "chinese-hubert-base/config.json"; Local = "GPT_SoVITS/pretrained_models/chinese-hubert-base/config.json" },
    @{ Remote = "chinese-hubert-base/preprocessor_config.json"; Local = "GPT_SoVITS/pretrained_models/chinese-hubert-base/preprocessor_config.json" },
    @{ Remote = "chinese-hubert-base/pytorch_model.bin"; Local = "GPT_SoVITS/pretrained_models/chinese-hubert-base/pytorch_model.bin" }
)

foreach ($item in $Files) {
    $out = Join-Path $ModelDir $item.Local
    $dir = Split-Path $out -Parent
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $minBytes = if ($item.Local -match "\.(json|yaml)$") { 100 } else { 10000 }
    if ((Test-Path $out) -and (Get-Item $out).Length -gt $minBytes) {
        Write-Host "skip $($item.Local)"
        continue
    }
    $url = "$BaseUrl/$($item.Remote)"
    Write-Host "download $($item.Remote) ..."
    curl.exe -L --connect-timeout 30 --retry 3 -o $out $url
    if (-not (Test-Path $out) -or (Get-Item $out).Length -lt $minBytes) {
        Write-Error "failed: $($item.Local)"
    }
    Write-Host "ok $((Get-Item $out).Length) bytes"
}
Write-Host "GPT-SoVITS models ready."
