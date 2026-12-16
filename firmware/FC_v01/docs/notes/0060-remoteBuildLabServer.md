---
id: "0060"
title: "Remote Build on the Lab Server (Windows, metrology-lab-hp400g9)"
author: "Drone Research Team / OpenCode"
date: 2026-12-15
time: 19:20:00 +07:00
tags: ["#zettelkasten", "#firmware", "#build", "#platformio", "#remote-build", "#lab-server", "#windows", "#tooling"]
references:
  - "[[0033-platformioToolchainPackageMigrationAndArduinoDependencyAudit]]"
  - "[[0054-baselineCommitWorktreeRetirementAndOnedriveGitHazard]]"
---

# Zettel 0060: Remote Build on the Lab Server (Windows, metrology-lab-hp400g9)

## 1. Metadata & Scope
- **ID**: `0060`
- **Author**: Drone Research Team / OpenCode
- **Date**: 2026-12-15 — **Time**: 19:20:00 +07:00
- **Status**: Implemented. Remote build runs on the lab server over SSH; artifacts are scp'd back to the PC.
- **Scope**: build tooling only — server provisioning, source sync, the `tools/remote_build.ps1` wrapper, and the `platformio.ini` platform pin. Firmware source, architecture and the `fc-v01` / `fc-v01-ota` build options are unchanged.

---

## 2. Why

A cold `pio run -e fc-v01` takes ~30 min on the workstation: ~2 300 translation units
(1 208 ESP-IDF, 606 unused managed components, 272 Arduino core, 170 NimBLE, 41 project files)
and the workstation caps concurrency at `-j 4` for thermal reasons (`AGENTS.md` §6).

The lab server (HP 400 G9, hostname `DESKTOP-V55KVA2`, 16 logical cores, 31.7 GB RAM,
~125 GB free on C:) builds the same tree faster.

## 3. Server facts (checked)

- **OS**: Windows 11 (NT 10.0.26300) — PowerShell 7.7.1 is the SSH default shell.
- **SSH**: alias `metrology-lab-hp400g9`, user `pacman314159`, key `~/.ssh/id_ed25519_metrology`.
- **Pre-existing tools**: `ssh.exe`, `scp.exe`, `tar.exe` (bsdtar), `curl.exe`, `wsl.exe` (no distro installed).
  No Python, no git, no node, no winget/choco in PATH before provisioning.
- **Internet**: 7.6 MB/s from python.org; PlatformIO registry API reachable.

## 4. Provisioning (per-user for `pacman314159`, no admin)

- **Python 3.12.9** (per-user installer, silent `/quiet InstallAllUsers=0 PrependPath=1 Include_pip=1`)
  → `C:\Users\pacman314159\AppData\Local\Programs\Python\Python312`.
- **PlatformIO Core 6.2.0** via the official `get-platformio.py` installer
  → `C:\Users\pacman314159\.platformio\penv`; `pio.exe` at
  `C:\Users\pacman314159\.platformio\penv\Scripts\pio.exe`.
- **Platform**: `platform = espressif32@8.0.0` is now **pinned** in `platformio.ini`
  (was unpinned `espressif32`; 8.0.0 matches the workstation install).
- **Packages**: copied from the workstation's `E:\.platformio\packages` (~5.4 GB: toolchains,
  frameworks, tools — same versions as the workstation). PlatformIO's own download from the
  registry stalled at 0 bytes in this session, so the package directories were streamed once
  over SSH with `tar -czf - ... | ssh host "tar -xzf - -C C:\Users\pacman314159\.platformio\packages"`.
  **Gotcha**: piping `tar` over SSH works when run in the foreground; running the same pipeline
  via the shell's background task stalled at 0 bytes.

## 5. Source sync & wrapper

- **Project root on the server**: `C:/Users/pacman314159/projects/fc_v01`.
- **`tools/remote_build.ps1`** (new): opens a visible PowerShell window, then
  1. syncs `firmware/FC_v01/` excluding `.pio`, `.cache`, `documents`, `graphify-out`, `.vscode`,
     `.commandcode`, `.agents`, `.zed`, `compile_commands.json`, `.git`, `remote-build.conf`, `build-logs`
     (`tar -czf` locally → `scp` → extract remotely),
  2. runs `pio run -e <env> -j <Jobs> -v` on the server over SSH (`pwsh -EncodedCommand`),
     teeing the log to `build-logs/<timestamp>-<env>.log`,
  3. scp's back `firmware.bin` / `.elf` into local `.pio/build/<env>/` (ESP-IDF emits no `firmware.map`).
  - Params: `-Env fc-v01|fc-v01-ota`, `-Jobs N`, `-SyncOnly`, `-NoSync`, `-NoWindow`, `-Inner`.
  - Recursion guard: the spawned child gets the explicit `-Inner` switch on its command line
    (a shared env var leaked into the caller's session and made a second call skip the window/log).
- **`remote-build.conf`** (gitignored, machine-local):
  `Host`, `User`, `RemoteRoot`, `RemoteHome`, `PioExe`, `Jobs=14`.
- **`.gitignore`**: added `remote-build.conf`, `build-logs/`.

## 6. Measured results

| Build | Result | Notes |
|---|---|---|
| Cold build attempt 1 | FAILED at `00:05:13` | GCC internal compiler error (segmentation fault) at `esp_lcd_panel_rgb.c:722` — transient; retry compiled the same file |
| Cold build attempt 2 (incremental continuation) | SUCCESS `00:07:16` | `-j 14`; total cold ≈ 12.5 min vs ~30 min on the workstation |
| Incremental via wrapper (`-NoSync`) | SUCCESS `00:00:38.202` | wrapper total 52.7 s including scp-back |
| Flash usage | `793309 B / 3145728 B` (25.2 %) | `firmware.bin` = 793,712 B |

## 7. Usage

```powershell
pwsh -NoProfile -File firmware/FC_v01/tools/remote_build.ps1 -Env fc-v01
pwsh -NoProfile -File firmware/FC_v01/tools/remote_build.ps1 -Env fc-v01-ota
pwsh -NoProfile -File firmware/FC_v01/tools/remote_build.ps1 -SyncOnly
```

Then upload locally as before (`pio run -t upload -e fc-v01` on COM7 / BLE OTA) — the
scp'd-back `firmware.bin` lands in `.pio/build/fc-v01/`.
