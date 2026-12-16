param(
    [ValidateSet('fc-v01', 'fc-v01-ota')]
    [string]$Env = 'fc-v01',
    [int]$Jobs = 0,
    [switch]$SyncOnly,
    [switch]$NoSync,
    [switch]$NoWindow,
    [switch]$Inner
)

$ErrorActionPreference = 'Stop'

$sys32 = Join-Path $env:SystemRoot 'System32'
$openssh = Join-Path $sys32 'OpenSSH'
foreach ($d in @($sys32, $openssh)) { if ($env:PATH -notlike "*$d*") { $env:PATH = "$d;$env:PATH" } }
$tarExe = Join-Path $sys32 'tar.exe'
$scp = Join-Path $openssh 'scp.exe'
$ssh = Join-Path $openssh 'ssh.exe'

$projDir = Split-Path -Parent $PSScriptRoot

if (-not $Inner -and -not $NoWindow) {
    $logDir = Join-Path $projDir 'build-logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $log = Join-Path $logDir ("{0}-{1}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss'), $Env)
    $extra = @('-Inner')
    if ($SyncOnly) { $extra += '-SyncOnly' }
    if ($NoSync) { $extra += '-NoSync' }
    $cmd = "& '$PSCommandPath' -Env $Env -Jobs $Jobs $($extra -join ' ') *>&1 | Tee-Object -FilePath '$log'"
    Start-Process pwsh -ArgumentList @('-NoProfile', '-Command', ('"' + $cmd + '"'))
    Write-Host "Started visible build window. Log: $log"
    exit 0
}

$conf = @{}
Get-Content (Join-Path $projDir 'remote-build.conf') | ForEach-Object {
    if ($_ -match '^\s*([^#=]+)=(.*)$') { $conf[$Matches[1].Trim()] = $Matches[2].Trim() }
}
$remoteHost = $conf['Host']
$remoteRoot = $conf['RemoteRoot']
$remoteHome = $conf['RemoteHome']
$pioExe = $conf['PioExe']
if (-not $Jobs) { $Jobs = [int]$conf['Jobs'] }

function Invoke-RemotePs([string]$script) {
    $ProgressPreference = 'SilentlyContinue'
    $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($script))
    & $ssh -o BatchMode=yes $remoteHost "pwsh -NoProfile -EncodedCommand $enc" | ForEach-Object { Write-Host $_ }
    return $LASTEXITCODE
}

function Sync-Sources {
    $tar = Join-Path $env:TEMP 'fc_v01_sync.tar.gz'
    if (Test-Path $tar) { Remove-Item $tar -Force }
    $excl = @('.pio', '.cache', 'documents', 'graphify-out', '.vscode', '.commandcode', '.agents', '.zed', 'compile_commands.json', '.git', 'remote-build.conf', 'build-logs')
    $targs = @('-czf', $tar)
    foreach ($e in $excl) { $targs += '--exclude'; $targs += $e }
    $targs += @('-C', $projDir, '.')
    & $tarExe @targs
    if ($LASTEXITCODE -ne 0) { throw "tar create failed ($LASTEXITCODE)" }
    & $scp -o BatchMode=yes $tar "${remoteHost}:fc_v01_sync.tar.gz"
    if ($LASTEXITCODE -ne 0) { throw "scp upload failed ($LASTEXITCODE)" }
    $extract = "New-Item -ItemType Directory -Force '$remoteRoot' | Out-Null; tar -xzf '$remoteHome/fc_v01_sync.tar.gz' -C '$remoteRoot'; if (`$LASTEXITCODE -ne 0) { exit `$LASTEXITCODE }; Remove-Item '$remoteHome/fc_v01_sync.tar.gz' -Force"
    $rc = Invoke-RemotePs $extract
    if ($rc -ne 0) { throw "remote extract failed ($rc)" }
    Remove-Item $tar -Force
}

$sw = [Diagnostics.Stopwatch]::StartNew()

try {
    if (-not $NoSync) {
        Write-Host "[remote-build] syncing sources to ${remoteHost}:$remoteRoot ..."
        Sync-Sources
    }
    if ($SyncOnly) {
        Write-Host ("[remote-build] sync done in {0:n1}s" -f $sw.Elapsed.TotalSeconds)
        exit 0
    }

    Write-Host "[remote-build] building $Env (jobs=$Jobs) on $remoteHost ..."
    $build = "Set-Location '$remoteRoot'; `$ProgressPreference='SilentlyContinue'; & '$pioExe' run -e '$Env' -j $Jobs -v; exit `$LASTEXITCODE"
    $rc = Invoke-RemotePs $build
    if ($rc -ne 0) { throw "remote build failed (exit $rc)" }

    $localDir = Join-Path $projDir ".pio/build/$Env"
    New-Item -ItemType Directory -Force -Path $localDir | Out-Null
    foreach ($f in @('firmware.bin', 'firmware.elf')) {
        & $scp -o BatchMode=yes "${remoteHost}:$remoteRoot/.pio/build/$Env/$f" (Join-Path $localDir $f) 2>$null
        if ($LASTEXITCODE -ne 0) { Write-Host "[remote-build] (not copied: $f)" }
    }
    Write-Host ("[remote-build] SUCCESS {0} in {1:n1}s - artifacts in {2}" -f $Env, $sw.Elapsed.TotalSeconds, $localDir)
    exit 0
}
catch {
    Write-Host "[remote-build] FAILED: $_"
    exit 1
}
