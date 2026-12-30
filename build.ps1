# RuPix plugin repository build entry point.
# Contract: each plugin may provide plugins/<id>/build.ps1 and write dist/<id>/.
# Root builds each plugin into ../.temp/plugin-dist/<id>, then packages a local
# catalogue at ../.build/docs/plugins.json with ZIPs alongside. Installed plugins
# are copied by the host into <exe>/plugins/.
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$workspace = Split-Path $root -Parent
$plugins = Join-Path $root "plugins"
$distRoot = Join-Path $workspace ".temp\plugin-dist"

# Source-path fingerprint: keep the author disk out of shipped DLLs. rustc writes
# absolute paths into panic locations / debug info, and a portable product must not
# ship "<repo>\plugins\.." or "%USERPROFILE%\.rustup\..". --remap-path-prefix is a
# plain prefix replacement.
# NOTE: this repo pins NO rustflags (no .cargo\config.toml anywhere), so there is no
# +crt-static to carry over - and none is added here: the link mode is a product
# decision, not a side effect of a privacy fix. Only one thing travels: the remap.
# NOTE: only set when absent so a caller can override.
if (-not $env:USERPROFILE) { $env:USERPROFILE = "$env:SystemDrive\Users\$env:USERNAME" }
if (-not $env:RUSTFLAGS) {
    $env:RUSTFLAGS = ("--remap-path-prefix={0}=. --remap-path-prefix={1}=~" -f $root, $env:USERPROFILE)
}


if (-not (Test-Path $plugins)) {
    Write-Error "plugins/ not found: $plugins"
    exit 1
}

$check = Join-Path $root "tools\check_manifests.py"
& python $check
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

# Supply-chain gate: every resolved package of every plugin must carry a
# license we are willing to redistribute. Discovers manifests, so a new plugin
# cannot escape it by being forgotten in a list.
& python (Join-Path $root "tools\check_licenses.py")
if ($LASTEXITCODE -ne 0) {
    Write-Error "plugin license gate failed"
    exit $LASTEXITCODE
}

# No-secrets / no-privacy gate (this repo is published). Same criteria as the
# decoder repo's tool; each repo scans its own tree. Must run BEFORE a push,
# because deleting a leaked file later does not remove it from git history.
& python (Join-Path $root "tools\check_secrets.py")
if ($LASTEXITCODE -ne 0) {
    Write-Error "plugin secrets gate failed"
    exit $LASTEXITCODE
}

# Documentation gate: relative links resolve, every doc is registered in
# DOCS_MANIFEST.md, no local absolute paths leaked into prose.
& python (Join-Path $root "tools\check_docs.py")
if ($LASTEXITCODE -ne 0) {
    Write-Error "plugin docs gate failed"
    exit $LASTEXITCODE
}

# Duplicated shm/protocol ABI constants machine check (m421 K3).
& python (Join-Path $root "tools\check_constants.py")
if ($LASTEXITCODE -ne 0) {
    Write-Error "plugin ABI constants gate failed"
    exit $LASTEXITCODE
}

# Rust quality gate (F-13): fmt / clippy -D warnings / test for EVERY Rust package,
# including source-only plugin sources and SDK templates (authors copy them).
$crates = @()
Get-ChildItem -LiteralPath $plugins -Directory | ForEach-Object {
    $c = Join-Path $_.FullName "Cargo.toml"
    if (Test-Path -LiteralPath $c) { $crates += $c }
}
Get-ChildItem -LiteralPath (Join-Path $root "sdk\templates") -Directory | ForEach-Object {
    $c = Join-Path $_.FullName "Cargo.toml"
    if (Test-Path -LiteralPath $c) { $crates += $c }
}
if ($crates.Count -eq 0) {
    Write-Error "Rust gate found no Cargo.toml (gate is blind)"
    exit 1
}
foreach ($c in $crates) {
    $label = $c.Substring($root.Length + 1)
    Write-Host "== rust gate: $label =="
    & cargo fmt --manifest-path $c -- --check
    if ($LASTEXITCODE -ne 0) { Write-Error "cargo fmt failed: $label"; exit $LASTEXITCODE }
    & cargo clippy --manifest-path $c --all-targets --release -- -D warnings
    if ($LASTEXITCODE -ne 0) { Write-Error "cargo clippy failed: $label"; exit $LASTEXITCODE }
    & cargo test --manifest-path $c --release -- --test-threads=1
    if ($LASTEXITCODE -ne 0) { Write-Error "cargo test failed: $label"; exit $LASTEXITCODE }
}

New-Item -ItemType Directory -Force -Path $distRoot | Out-Null

$built = 0
# Source-only directories merged into analyze: keep sources, do not package standalone.
$source_only = @("checkup", "levels", "channels")
Get-ChildItem -LiteralPath $plugins -Directory | ForEach-Object {
    $id = $_.Name
    if ($source_only -contains $id) {
        Write-Host "skip $id (source-only; packaged by analyze)"
        $skipped++
        return
    }
    $build = Join-Path $_.FullName "build.ps1"
    if (Test-Path -LiteralPath $build) {
        Write-Host "== build $id =="
        & $build
        if ($LASTEXITCODE -ne 0) {
            Write-Error "plugin build failed: $id"
            exit $LASTEXITCODE
        }
    }

    $dist = Join-Path $distRoot $id
    if (-not (Test-Path -LiteralPath $dist)) {
        if (Test-Path -LiteralPath $build) {
            Write-Error "plugin build produced no output: $dist"
            exit 1
        }
        Write-Host "skip $id (no build.ps1 and no $dist)"
        $skipped++
        return
    }
    $manifest = Join-Path $dist "manifest.json"
    if (-not (Test-Path -LiteralPath $manifest)) {
        Write-Error "output without manifest: $dist"
        exit 1
    }

    $built++
}

& python (Join-Path $root "tools\make_catalog.py")
if ($LASTEXITCODE -ne 0) {
    Write-Error "plugin catalogue build failed"
    exit $LASTEXITCODE
}

Write-Host "plugin build done: $built built, $skipped skipped"
exit 0
