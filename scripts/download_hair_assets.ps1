# Download hair GLTF packs (KurtKUT/MODEL3D) and export short_01.glb + long_01.glb
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$HairDir = Join-Path $Root "assets\head\hair"
$Work = Join-Path $Root ".work\hair_download"
$Base = "https://raw.githubusercontent.com/KurtKUT/MODEL3D/main"
New-Item -ItemType Directory -Force -Path $HairDir, $Work | Out-Null

$Blender = $env:BLENDER_BIN
if (-not $Blender) {
  $candidates = @(
    "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
    "C:\Program Files\Blender Foundation\Blender 4.0\blender.exe"
  )
  foreach ($c in $candidates) { if (Test-Path $c) { $Blender = $c; break } }
}
if (-not $Blender) { throw "Blender not found. Set BLENDER_BIN in .env" }

function Get-File($rel, $minBytes = 1000) {
  $url = "$Base/$rel"
  $leaf = ($rel -split "/")[-1]
  $dest = Join-Path $Work $leaf
  if ((Test-Path $dest) -and (Get-Item $dest).Length -ge $minBytes) {
    return $dest
  }
  Write-Host "  curl $leaf ..."
  curl.exe -L --retry 5 --retry-delay 2 --max-time 900 -C - -o $dest $url
  if (-not (Test-Path $dest) -or (Get-Item $dest).Length -lt $minBytes) {
    throw "download failed or too small: $leaf"
  }
  return $dest
}

Write-Host "Downloading KurtKUT hair packs ..."
# Short: pick shortest mesh from multi-style pack
Get-File "TestWebALL%20.gltf" 1000 | Out-Null
Get-File "TestWebALL%20.bin" 500000 | Out-Null
# glTF references decoded name "TestWebALL .bin" (space before .bin)
Copy-Item (Join-Path $Work "TestWebALL%20.gltf") (Join-Path $Work "TestWebALL .gltf") -Force
Copy-Item (Join-Path $Work "TestWebALL%20.bin") (Join-Path $Work "TestWebALL .bin") -Force
Get-File "ColorOforWEB.png" 100000 | Out-Null
Get-File "ColorXforWEB.png" 100000 | Out-Null
Get-File "ColorAforWEB.png" 100000 | Out-Null
# Long: single long-hair mesh
Get-File "ForWebNewA.gltf" 1000 | Out-Null
Get-File "ForWebNewA.bin" 500000 | Out-Null
Get-File "BakedColor.png" 100000 | Out-Null
Get-File "BakedNormal.001.png" 100000 | Out-Null

$extractScript = Join-Path $Root "scripts\extract_hair_from_vrm.py"

function Export-HairGlb($src, $outName, $pick) {
  $out = Join-Path $HairDir $outName
  $cfg = @{ src = $src; out = $out; pick = $pick } | ConvertTo-Json -Compress
  $cfgPath = Join-Path $Work "cfg_$outName.json"
  [System.IO.File]::WriteAllText($cfgPath, $cfg, [System.Text.UTF8Encoding]::new($false))
  Write-Host "Blender export $outName (pick=$pick) ..."
  & $Blender -b -P $extractScript -- $cfgPath
  if (-not (Test-Path $out)) { throw "export failed: $outName" }
  Write-Host "  -> $out ($((Get-Item $out).Length) bytes)"
}

Export-HairGlb (Join-Path $Work "TestWebALL .gltf") "short_01.glb" "shortest"
Export-HairGlb (Join-Path $Work "ForWebNewA.gltf") "long_01.glb" "all"

Write-Host "Done. Hair assets in $HairDir"
