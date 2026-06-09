# Free C: drive space — project junction to D:\3d + caches to D:\UserCache
# Run from elevated shell if junction fails.
$ErrorActionPreference = "Stop"

$ProjectC = "C:\Users\1\Desktop\3d"
$ProjectD = "D:\3d"
$CacheRoot = "D:\UserCache"
$CacheC = "C:\Users\1\.cache"
$PipCacheC = "$env:LOCALAPPDATA\pip\Cache"

function Move-WithJunction {
    param([string]$Src, [string]$Dest)
    if (-not (Test-Path $Src)) { return }
    $item = Get-Item $Src -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        Write-Host "skip junction: $Src"
        return
    }
    $parent = Split-Path $Dest -Parent
    if ($parent -and $parent.Length -gt 3) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    if (Test-Path $Dest) {
        Write-Host "dest exists, skip move: $Dest"
        return
    }
    Write-Host "move $Src -> $Dest"
    Move-Item -LiteralPath $Src -Destination $Dest -Force
    Write-Host "junction $Src -> $Dest"
    New-Item -ItemType Junction -Path $Src -Target $Dest -Force | Out-Null
}

New-Item -ItemType Directory -Force -Path $CacheRoot | Out-Null

# Large user caches (kagglehub ~4GB, torch ~1.4GB)
foreach ($name in @("kagglehub", "torch", "huggingface")) {
    Move-WithJunction -Src (Join-Path $CacheC $name) -Dest (Join-Path $CacheRoot $name)
}

# pip cache
Move-WithJunction -Src $PipCacheC -Dest "D:\pip-cache"

# EMOCA zip duplicate (models already extracted)
$zip = Join-Path $ProjectD "EMOCA_v2_lr_mse_20.zip"
if (Test-Path $zip) {
    Write-Host "remove duplicate zip: $zip"
    Remove-Item $zip -Force
}

# Project: sync C -> D then replace C with junction
if ((Test-Path $ProjectC) -and (Test-Path $ProjectD)) {
    $cItem = Get-Item $ProjectC -Force
    if (-not ($cItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Write-Host "sync $ProjectC -> $ProjectD"
        robocopy $ProjectC $ProjectD /mir /xd node_modules .git /njh /njs /ndl /np /r:1 /w:1 | Out-Null
        Write-Host "remove C copy $ProjectC"
        Remove-Item -LiteralPath $ProjectC -Recurse -Force
        Write-Host "junction $ProjectC -> $ProjectD"
        New-Item -ItemType Junction -Path $ProjectC -Target $ProjectD -Force | Out-Null
    }
} elseif (Test-Path $ProjectC) {
    Move-WithJunction -Src $ProjectC -Dest $ProjectD
}

Write-Host "Done. C free space:"
Get-PSDrive C | Format-Table Name, @{N='FreeGB';E={[math]::Round($_.Free/1GB,1)}}
