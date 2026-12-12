#!/usr/bin/env python3
"""
run_registry.py - allocate the next numbered ID for single-use analysis artifacts
and maintain the INDEX.md ledger.

Two independent sequences:
  * probes/ + artifacts/ + archive/ share ONE global 4-digit sequence (0000+).
  * data/ uses 3-character type prefixes, each with its own 4-digit sequence
    (LOG_0000, TRC_0000, BNC_0000, CAL_0000, SIM_0000, IMP_0000, REF_0000).

IDs are never reused and existing artifacts are never renumbered.

The ``SVD`` / ``SVC`` prefixes (SystemView ``.SVDat`` / CSV) are RETIRED as of
the 2026-12-12 SystemView teardown. They stay in ``DATA_PREFIXES`` only so a new
dataset can never take a retired JTAG capture's number; ``next_data_id`` still
works for them by design.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROBES = ROOT / "probes"
ARTIFACTS = ROOT / "artifacts"
ARCHIVE = ROOT / "archive"
DATA = ROOT / "data"
INDEX = ROOT / "INDEX.md"

DATA_PREFIXES = {
    "LOG": "blackbox flight log (firmware-assigned)",
    "TRC": "PSRAM trace capture (firmware-assigned)",
    "SVD": "RETIRED 2026-12-12 - SystemView binary capture (.SVDat), never reused",
    "SVC": "RETIRED 2026-12-12 - SystemView CSV export, never reused",
    "BNC": "thrust-bench run set",
    "CAL": "calibration dataset",
    "SIM": "synthetic/simulated dataset",
    "IMP": "imported external measurement",
    "REF": "reference / golden data",
}

_ART_RE = re.compile(r"^(\d{4})_")


def _max_id(dirs) -> int:
    best = -1
    for d in dirs:
        if not d.is_dir():
            continue
        for p in d.iterdir():
            m = _ART_RE.match(p.name)
            if m:
                best = max(best, int(m.group(1)))
    return best


def next_probe_or_artifact_id() -> str:
    """Next id in the shared probes/artifacts/archive sequence."""
    return f"{_max_id([PROBES, ARTIFACTS, ARCHIVE]) + 1:04d}"


def next_data_id(prefix: str) -> str:
    """Next id for one data prefix, e.g. next_data_id('BNC') -> 'BNC_0001'."""
    prefix = prefix.upper()
    if prefix not in DATA_PREFIXES:
        raise ValueError(f"unknown data prefix {prefix!r}; add it to DATA_PREFIXES")
    if not DATA.is_dir():
        return f"{prefix}_0000"
    pat = re.compile(rf"^{prefix}_(\d{{4}})")
    best = -1
    for p in DATA.iterdir():
        m = pat.match(p.name)
        if m:
            best = max(best, int(m.group(1)))
    return f"{prefix}_{best + 1:04d}"


def register(kind: str, path: str, description: str, related: str = "") -> None:
    """Append one row to INDEX.md (creating the table if needed)."""
    index = INDEX
    if not index.exists():
        index.write_text(
            "# analyzers INDEX\n\n| ID | Kind | Path | Date | Description | Related |\n"
            "|---:|---|---|---|---|---|\n",
            encoding="utf-8",
        )
    ident = Path(path).name.split("_", 1)[0]
    row = f"| {ident} | {kind} | {path} | {date.today():%Y-%m-%d} | {description} | {related} |\n"
    with index.open("a", encoding="utf-8") as fh:
        fh.write(row)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Allocate an analysis ID.")
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("next-artifact")
    d = sub.add_parser("next-data")
    d.add_argument("prefix")
    args = ap.parse_args()
    if args.what == "next-artifact":
        print(next_probe_or_artifact_id())
    else:
        print(next_data_id(args.prefix))
