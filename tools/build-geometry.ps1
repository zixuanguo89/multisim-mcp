param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][string]$Destination,
    [string]$Target
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$bits = & $Python -I -c 'import struct; print(8 * struct.calcsize("P"))'
if ($bits -notin '32','64') { throw 'Cannot determine Python architecture.' }
if (!$Target) {
    $arch = if ($bits -eq '32') { 'i686' } else { 'x86_64' }
    $abi = if ((rustc -vV) -match 'host: .*windows-gnu') { 'gnu' } else { 'msvc' }
    $Target = "$arch-pc-windows-$abi"
}
$previous = $env:PYO3_PYTHON
try {
    $env:PYO3_PYTHON = $Python
    $out = Join-Path $root 'rust\target'
    cargo build --locked --release --manifest-path "$root\rust\Cargo.toml" --target-dir $out --target $Target
    if ($LASTEXITCODE) { throw "Rust build failed for $Target." }
    $dir = Join-Path $Destination "win$bits"
    New-Item -ItemType Directory -Force $dir | Out-Null
    Copy-Item "$out\$Target\release\_geometry.dll" "$dir\_geometry.pyd" -Force
    & $Python -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import _geometry; assert _geometry.score([(0,0),(3,4)]) == (0,7)' $dir
    if ($LASTEXITCODE) { throw "Failed to load win$bits extension." }
} finally {
    $env:PYO3_PYTHON = $previous
}
