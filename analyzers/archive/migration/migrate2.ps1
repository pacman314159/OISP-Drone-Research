$ErrorActionPreference = 'Stop'
$root = 'D:\OneDrive_MSFT\Work\Drone_Research\analyzers'
$art  = Join-Path $root 'artifacts'
$arch = Join-Path $root 'archive'
$legacy = Join-Path $art 'legacy'
foreach ($d in (Join-Path $legacy 'testdata'), (Join-Path $legacy 'img'),
                (Join-Path $legacy 'log'), (Join-Path $legacy 'sysview'),
                (Join-Path $legacy 'trace')) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}

# whole out_* dirs
$td = Join-Path $root 'testdata'
if (Test-Path $td) {
    foreach ($d in Get-ChildItem $td -Directory -ErrorAction SilentlyContinue) {
        $dst = Join-Path $legacy "testdata\$($d.Name)"
        if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
        Move-Item -LiteralPath $d.FullName -Destination $dst -Force
    }
}

# img / log
foreach ($f in Get-ChildItem (Join-Path $root 'img') -File -ErrorAction SilentlyContinue) {
    Move-Item -LiteralPath $f.FullName -Destination (Join-Path $legacy "img\$($f.Name)") -Force
}
foreach ($f in Get-ChildItem (Join-Path $root 'log') -File -ErrorAction SilentlyContinue) {
    Move-Item -LiteralPath $f.FullName -Destination (Join-Path $legacy "log\$($f.Name)") -Force
}

# SysView generated reports/plots
$sv = Join-Path $root 'SysView data'
if (Test-Path $sv) {
    foreach ($f in Get-ChildItem $sv -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -in '.png', '.md' }) {
        Move-Item -LiteralPath $f.FullName -Destination (Join-Path $legacy "sysview\$($f.Name)") -Force
    }
}
# trace derived reports
$tr = Join-Path $sv '2026-11-25-trace'
if (Test-Path $tr) {
    foreach ($f in Get-ChildItem $tr -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'trace_sd_*' }) {
        Move-Item -LiteralPath $f.FullName -Destination (Join-Path $legacy "trace\$($f.Name)") -Force
    }
}

# stray files
$p = Join-Path $root 'preview\fig5_ekf_output.png'
if (Test-Path $p) { Move-Item -LiteralPath $p -Destination (Join-Path $legacy 'fig5_ekf_output.png') -Force }
$p = Join-Path $root '0016-LOG.txt'
if (Test-Path $p) { Move-Item -LiteralPath $p -Destination (Join-Path $arch '0016-LOG.txt') -Force }
$p = Join-Path $root 'graphify-out'
if (Test-Path $p) { Move-Item -LiteralPath $p -Destination (Join-Path $arch 'graphify-out') -Force }

# remove empty trees
foreach ($d in @('binary_black_box_data', 'img', 'log', 'testdata', 'SysView data', 'preview',
                 '__pycache__')) {
    $p = Join-Path $root $d
    if (Test-Path $p) {
        $left = Get-ChildItem $p -Recurse -File -ErrorAction SilentlyContinue
        if (-not $left) { Remove-Item $p -Recurse -Force }
    }
}

"data files: $((Get-ChildItem (Join-Path $root 'data') -File).Count)"
"artifact files: $((Get-ChildItem $art -Recurse -File).Count)"
"top dirs: " + ((Get-ChildItem $root -Directory | Select-Object -ExpandProperty Name) -join ', ')
