# Build the analyze bundle (schema 2: levels + channels; checkup retired 2026-11-14).
# Each command keeps its own source project under plugins/<id>/; this script
# builds those projects and collects their exes into one package directory.
# Output: ../.temp/plugin-dist/analyze/
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$repo = Split-Path (Split-Path $here -Parent) -Parent
$workspace = Split-Path $repo -Parent
$out = Join-Path $workspace ".temp\plugin-dist\analyze"
$manifest = Join-Path $here "manifest.json"

if (-not (Test-Path -LiteralPath $manifest)) {
    Write-Error "manifest.json not found: $manifest"
    exit 1
}

$parts = @(
    @{ id = "levels";   exe = "levels.exe" },
    @{ id = "channels"; exe = "channels.exe" }
)

if (Test-Path -LiteralPath $out) {
    Remove-Item -LiteralPath $out -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $out | Out-Null

foreach ($p in $parts) {
    $build = Join-Path $repo "plugins\$($p.id)\build.ps1"
    if (-not (Test-Path -LiteralPath $build)) {
        Write-Error "missing source build script: $build"
        exit 1
    }
    & $build
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    $dist = Join-Path $workspace ".temp\plugin-dist\$($p.id)"
    $exe = Join-Path $dist $p.exe
    if (-not (Test-Path -LiteralPath $exe)) {
        Write-Error "missing built exe: $exe"
        exit 1
    }
    Copy-Item -LiteralPath $exe -Destination (Join-Path $out $p.exe) -Force
}

Copy-Item -LiteralPath $manifest -Destination (Join-Path $out "manifest.json") -Force
Copy-Item -LiteralPath (Join-Path $here "README.md") -Destination (Join-Path $out "README.md") -Force
Copy-Item -LiteralPath (Join-Path $here "LICENSE") -Destination (Join-Path $out "LICENSE") -Force
Write-Host "built analyze -> $out"
exit 0
