# analyzers — Agent Rules

These rules govern everything under `analyzers/`. Read this file before adding,
moving, or renaming any script, data file, or output. The rationale and history
live in `firmware/FC_v01/documents/notes/0057-*.md` and `plans/`; this file is
the operational contract.

## 0. Two number series

Every artifact in this folder belongs to exactly one of two series.

### 0.1 Single-use artifacts — global sequence from `0000`

A **single-use** probe script or output (report, figure, table, log) gets the
next number in one global sequence:

```
0000, 0001, 0002, ...  (4 digits, zero-padded)
```

- Applies to: one-off probe/analysis scripts (`probes/NNNN_slug.py`) and their
  outputs (`artifacts/NNNN_slug.<ext>`).
- **Never reused.** Never renumber an existing artifact. New work takes
  `max(existing) + 1`.
- One analysis that emits md + csv + png consumes **three consecutive IDs**.
- Allocate with `python lib/run_registry.py next-artifact` (or
  `run_registry.next_probe_or_artifact_id()`), then record the item in
  `INDEX.md`.

### 0.2 Measurement data — per-prefix sequence from `0000`

All measurement data lives in `data/` as `PREFIX_NNNN.<ext>`. Each 3-character
prefix has its own counter starting at `0000`.

| Prefix | Covers | Assigned by |
|---|---|---|
| `LOG` | blackbox flight log | firmware (imported as-is) |
| `TRC` | PSRAM trace capture | firmware (imported as-is) |
| `BNC` | thrust-bench run set | registry |
| `CAL` | calibration dataset | registry |
| `SIM` | synthetic/simulated dataset | registry |
| `IMP` | imported external measurement | registry |
| `REF` | reference / golden data | registry |

- `SVD` / `SVC` (SystemView `.SVDat` / CSV) are **retired** as of the
  2026-12-12 SystemView teardown: the data files are deleted and the prefixes
  are never reused. They stay reserved in `DATA_PREFIXES` so no new dataset can
  collide with a retired JTAG capture's number.

- Allocate with `python lib/run_registry.py next-data PREFIX`.
- `LOG` / `TRC` keep the firmware's number; never renumber them.
- New data type = add a new 3-character prefix to `DATA_PREFIXES` in
  `lib/run_registry.py` and to this table. This file is the single source of
  truth for the workspace.

## 1. Directory contract

```
analyzers/
  lib/            reusable shared modules; no CLI output
  tools/          reusable CLIs and report generators
  probes/         single-use probe scripts            NNNN_slug.py
  data/           ALL measurement data                PREFIX_NNNN.ext
  artifacts/      single-use outputs                  NNNN_slug.ext
    legacy/       pre-ledger outputs, kept verbatim
  archive/        superseded items (number kept, never reused)
  INDEX.md        the ledger
  README.md       tool table
```

Placement rule:

- Reused more than once or by another script → `lib/` or `tools/`, **unnumbered**.
- Used once for one question → `probes/` (script) or `artifacts/` (output), **numbered**.
- Raw or derived measurement input → `data/`, **prefix-numbered**.
- Superseded but historically relevant → `archive/`, keep its original name/number.

Never create top-level data or output folders (`img/`, `log/`, `testdata/`,
`SysView data/`, `binary_black_box_data/` are retired). The SystemView tooling,
its `data/SVD_*`/`data/SVC_*` files and `artifacts/legacy/sysview/` were deleted
in the 2026-12-12 teardown; `archive/sysview_core0_analyzer.py` is kept only as
a record and must not be revived as a live tool.

## 2. Ledger rules (`INDEX.md`)

- Every new probe, artifact, and data file gets one row.
- Row format:

  ```
  | ID | Kind | Path | YYYY-MM-DD | one-line description | related IDs |
  ```

  `Kind` ∈ `probe | report | figure | table | data | legacy`.
- Append via `lib/run_registry.py register(...)` or by hand; never rewrite
  existing rows.
- IDs must be unique. Before finishing a task, verify
  `INDEX.md` has no duplicate IDs and that referenced files exist.

## 3. Naming rules

- Single-use: `NNNN_<slug>.<ext>`, slug = lowercase `snake_case`.
- Data: `PREFIX_NNNN.<ext>`, extension preserves the real format
  (`.BIN`, `.SVDat`, `.csv`, `.json`).
- Tools/libs: stable `snake_case` names, no number prefix.
- No spaces in new filenames.

## 4. Code rules

- One blackbox parser only: `lib/blackbox_log.py`. Do not re-declare the
  512-byte header struct or a packet-size table in another script.
- The packet map must cover **all** types `0x01–0x0B`; omitted types
  (`0x0A` RC, `0x0B` ALT) desynchronise the stream.
- One trace parser only: `lib/trace_sd.py` (`read_trace`, `analyse`,
  `reconstruct_times`). It is the only timing parser: SystemView CSV/JTAG
  captures no longer exist, so do not add a second timing parser.
- Scripts in `tools/` and `probes/` that import `lib/` must add it to
  `sys.path`:

  ```python
  import sys
  from pathlib import Path
  sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
  ```

- Inputs resolve from `analyzers/data/`. Only publication generators in
  `tools/` may write to fixed `competition_documents/` targets, and they must
  declare the target in their docstring.
- No hardcoded `F:\` or other machine/volume paths.
- No side effects on inputs (no copying a log into an archive during analysis).
- Reusable scripts must accept `--in`/`--out` (or equivalent) and run headless.

## 5. Adding a new analysis (checklist)

1. Decide: reusable tool (`tools/`) or single-use (`probes/`).
2. If single-use, allocate the next ID: `python lib/run_registry.py next-artifact`.
3. Create `probes/NNNN_slug.py`; import shared parsers from `lib/`.
4. Write outputs to `artifacts/` with the following consecutive IDs.
5. Add rows to `INDEX.md` (probe + each output; include related data IDs).
6. Run the verification gates in §6.
7. Do not commit data/outputs that duplicate an existing file.

## 6. Verification gates (must pass before "done")

- `python -m py_compile` on every changed `.py` file.
- `python lib/trace_sd.py data/TRC_0008.BIN --out-dir <tmp> --no-plot --quiet`
  → `PASS`, 47,216 records, `dropped=0`.
- `python tools/gen_test_trace.py --selftest --cleanup` → `375/375 checks PASS`.
- `python tools/log_inventory.py` parses every `data/LOG_*.BIN` without desync.
- `INDEX.md` IDs unique; every referenced path exists.

## 7. Git & data safety

- Moves are `git mv` wherever possible; a rename must not change an ID.
- Before deleting a duplicate data file, compare SHA-256 of both copies; the
  migration record is in `archive/migration-map.json`.
- Never run broad recursive scans over the home directory, `node_modules`,
  `.git`, caches, or `*.db`/`*.sqlite` (see root `AGENTS.md`, Defender rule).
- Archiving keeps the old ID; archived IDs are never reissued.

## 8. Tool table (reusable, unnumbered)

| Tool | Input | Output |
|---|---|---|
| `lib/trace_sd.py` (CLI) | `data/TRC_*.BIN` | `report.md`, `table.csv`, `period_hist.png` |
| `tools/flight_analyzer.py` | `data/LOG_*.BIN` | figures in `artifacts/flight_img/`, log in `artifacts/flight_log/` |
| `tools/log_inventory.py` | `data/LOG_*.BIN` | stdout inventory |
| `tools/fig5_fft_baro.py` | `data/LOG_0032.BIN` | `competition_documents/report_oisp/imgs/fig5_*.png` |
| `tools/fig5_ekf.py` | `data/LOG_0035.BIN` | `competition_documents/report_oisp/imgs/fig5_ekf_output.png` |
| `tools/poster_ekf.py` | `data/LOG_0037.BIN` | `competition_documents/poster_oisp/img/poster_ekf_output.png` |
| `tools/poster_fft.py` | `data/LOG_0032.BIN` | `competition_documents/poster_oisp/img/poster_fft_accel_gyro.png` |
| `tools/poster_trace.py` | `artifacts/legacy/trace/trace_sd_table.csv` | `competition_documents/poster_oisp/img/poster_trace_period_hist_wide.png` |
| `tools/minipaper_timing.py` | `data/TRC_0008.BIN` | `competition_documents/minipaper_pknu/imgs/fig1_task_timing.png` |
| `tools/gen_test_trace.py` | `--selftest` | `artifacts/legacy/testdata/` |
| `tools/bench_*.py` | `data/BNC_0000.csv` | stdout |

## 9. What not to do

- Do not renumber historical artifacts or data.
- Do not add a second copy of a parser or a packet-size table.
- Do not write outputs next to inputs, or revive retired top-level dirs.
- Do not delete an artifact because it looks unused; move it to `archive/`.
- Do not leave the ledger out of date after adding files.
