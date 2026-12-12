$ErrorActionPreference = 'Stop'
$root = 'D:\OneDrive_MSFT\Work\Drone_Research\analyzers'
$data = Join-Path $root 'data'
$art  = Join-Path $root 'artifacts'
$arch = Join-Path $root 'archive'
foreach ($d in $data, $art, (Join-Path $art 'legacy'), (Join-Path $art 'legacy\img'),
          (Join-Path $art 'legacy\log'), (Join-Path $art 'legacy\testdata'),
          (Join-Path $art 'legacy\sysview'), (Join-Path $art 'legacy\trace'), $arch) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}
$map = New-Object System.Collections.ArrayList
function Mv($src, $dst) {
    if (Test-Path -LiteralPath $src) {
        $p = Split-Path $dst -Parent
        if ($p) { New-Item -ItemType Directory -Force -Path $p | Out-Null }
        Move-Item -LiteralPath $src -Destination $dst -Force
        [void]$map.Add([pscustomobject]@{ from = $src.Substring($root.Length + 1); to = $dst.Substring($root.Length + 1) })
    }
}

# LOG flight logs (merge; duplicates already hash-verified identical)
foreach ($f in Get-ChildItem (Join-Path $root 'binary_black_box_data') -Filter 'LOG_*.BIN' -File) {
    Mv $f.FullName (Join-Path $data $f.Name)
}
$tr = Join-Path $root 'SysView data\2026-11-25-trace'
foreach ($f in Get-ChildItem $tr -Filter 'LOG_*.BIN' -File) {
    $dst = Join-Path $data $f.Name
    if (-not (Test-Path -LiteralPath $dst)) { Mv $f.FullName $dst }
    else { [void]$map.Add([pscustomobject]@{ from = $f.FullName.Substring($root.Length + 1); to = '(duplicate skipped)' }) }
}

# TRC traces (0-byte TRC_0009 goes to archive)
foreach ($f in Get-ChildItem $tr -Filter 'TRC_*.BIN' -File) {
    if ($f.Length -eq 0) { Mv $f.FullName (Join-Path $arch $f.Name) }
    else { Mv $f.FullName (Join-Path $data $f.Name) }
}

# SVDat -> SVD_NNNN
$i = 0
foreach ($f in Get-ChildItem (Join-Path $root 'SysView data') -Recurse -Filter '*.SVDat' -File) {
    $n = 'SVD_{0:D4}.SVDat' -f $i
    Mv $f.FullName (Join-Path $data $n)
    $i++
}

# CSV exports -> SVC_NNNN
$i = 0
$csvs = @((Join-Path $root 'SysView data\core0.csv'),
          (Join-Path $root 'SysView data\core1.csv'),
          (Join-Path $root 'SysView data\2026-11-22-fullsystem\snap_core0.csv'))
foreach ($c in $csvs) {
    if (Test-Path -LiteralPath $c) {
        $n = 'SVC_{0:D4}.csv' -f $i
        Mv $c (Join-Path $data $n)
        $i++
    }
}

# bench
Mv (Join-Path $root 'thrust_bench_data.csv') (Join-Path $data 'BNC_0000.csv')

# synthetic trace fixtures -> SIM / REF
$i = 0
foreach ($f in Get-ChildItem (Join-Path $root 'testdata') -Filter 'TRACE_TEST*.BIN' -File) {
    $n = 'SIM_{0:D4}.BIN' -f $i
    Mv $f.FullName (Join-Path $data $n)
    $i++
}
$i = 0
foreach ($f in Get-ChildItem (Join-Path $root 'testdata') -Filter '*truth.json' -File) {
    $n = 'REF_{0:D4}.json' -f $i
    Mv $f.FullName (Join-Path $data $n)
    $i++
}

# generated testdata/out_* -> artifacts/legacy/testdata
$td = Join-Path $root 'testdata'
foreach ($f in Get-ChildItem $td -Recurse -File -ErrorAction SilentlyContinue) {
    if ($f.DirectoryName -match '\\out_') {
        $rel = $f.FullName.Substring($td.Length + 1)
        Mv $f.FullName (Join-Path $art "legacy\testdata\$rel")
    }
}

# img/ log/ -> artifacts/legacy
foreach ($f in Get-ChildItem (Join-Path $root 'img') -File -ErrorAction SilentlyContinue) {
    Mv $f.FullName (Join-Path $art "legacy\img\$($f.Name)")
}
foreach ($f in Get-ChildItem (Join-Path $root 'log') -File -ErrorAction SilentlyContinue) {
    Mv $f.FullName (Join-Path $art "legacy\log\$($f.Name)")
}

# SysView generated reports/plots -> artifacts/legacy/sysview
foreach ($f in Get-ChildItem (Join-Path $root 'SysView data') -File -ErrorAction SilentlyContinue |
         Where-Object { $_.Extension -in '.png', '.md' }) {
    Mv $f.FullName (Join-Path $art "legacy\sysview\$($f.Name)")
}
# trace derived reports -> artifacts/legacy/trace
foreach ($f in Get-ChildItem $tr -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'trace_sd_*' }) {
    Mv $f.FullName (Join-Path $art "legacy\trace\$($f.Name)")
}

# stray files
Mv (Join-Path $root 'preview\fig5_ekf_output.png') (Join-Path $art 'legacy\fig5_ekf_output.png')
Mv (Join-Path $root '0016-LOG.txt') (Join-Path $arch '0016-LOG.txt')
if (Test-Path (Join-Path $root 'graphify-out')) {
    Move-Item (Join-Path $root 'graphify-out') (Join-Path $arch 'graphify-out') -Force
}

# remove now-empty duplicate trees
foreach ($d in @('binary_black_box_data', 'img', 'log', 'testdata', 'SysView data', 'preview')) {
    $p = Join-Path $root $d
    if (Test-Path $p) {
        $left = Get-ChildItem $p -Recurse -File -ErrorAction SilentlyContinue
        if (-not $left) { Remove-Item $p -Recurse -Force }
    }
}

$map | ConvertTo-Json -Depth 3 | Set-Content (Join-Path $arch 'migration-map.json') -Encoding UTF8
"moved entries: $($map.Count)"
"data files: $((Get-ChildItem $data -File).Count)"
"artifacts files: $((Get-ChildItem $art -Recurse -File).Count)"
