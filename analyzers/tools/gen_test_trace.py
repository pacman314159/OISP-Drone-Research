#!/usr/bin/env python3
"""
Synthetic FC_v01 PSRAM trace generator + golden self-test.

Writes a ``TRC_xxxx.BIN`` that is byte-identical in layout to what
``firmware/FC_v01/src/middleware/trace_sd.cpp`` produces, but with a **known
ground truth**, so ``lib/trace_sd.py`` can be validated without hardware.

The capture always plants:

  * a 32-bit ``esp_timer`` wrap in the middle of the stream (time passes
    0xFFFFFFFF µs and continues at 0);
  * ``--dropped 3`` records missing from the footer's ``records`` count while
    the file size stays consistent (2 ring-full losses + 1 iteration that never
    reached its END marker — the firmware cannot distinguish the two, both are
    counted in ``dropped``);
  * planted period outliers so p99 and max differ from the mean;
  * planted runtime outliers so WCET is a known value;
  * core migrations (``start_core != end_core``);
  * with ``--pad N``: ``N`` zero bytes after the footer, exactly as the
    preallocating pump leaves them (the parser must ignore that tail).

Task names are written into the 16-byte ``TraceTask.name`` field and therefore
truncated to 15 characters, exactly like the firmware does
(``ACCEL_GYRO_PREPROCESS`` becomes ``ACCEL_GYRO_PREP``).

``--selftest`` additionally writes clean / lossy / slow variants, runs the real
parser through its CLI on every one of them and compares each statistic against
the planted truth, including the expected loud-failure paths.

Usage:
    python gen_test_trace.py                      # write ./TRACE_TEST.BIN + truth JSON
    python gen_test_trace.py --out-dir testdata   # write there instead
    python gen_test_trace.py --selftest           # full PASS/FAIL golden test

Exit codes: 0 = success / all checks PASS, 1 = a check FAILED.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
import re
import struct
import subprocess
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
PARSER = os.path.join(HERE, "..", "lib", "trace_sd.py")

# ---------------------------------------------------------------------------
# Format constants — MUST mirror firmware/src/middleware/trace_sd.h and
# analyzers/lib/trace_sd.py.
# ---------------------------------------------------------------------------
MAGIC = b"FCTR"
VERSION = 1
RECORD_SIZE = 12
TASK_ENTRY_SIZE = 20
HEADER_STRUCT = struct.Struct("<4sBBHIII11I")
TASK_STRUCT = struct.Struct("<B3s16s")
RECORD_STRUCT = struct.Struct("<IIHBB")
FOOTER_STRUCT = struct.Struct("<III")
MOD32 = 1 << 32

#: Arm time placed 1.5 s before the 32-bit boundary, so a ~4 s task crosses it.
DEFAULT_BASE_US = (MOD32 - 1) - 1_500_000
DEFAULT_RING_BYTES = 4 * 1024 * 1024
DEFAULT_DURATION_MS = 10_000

STOP_REASON_DURATION = 0
STOP_REASON_MANUAL = 1
STOP_REASON_RING_FULL = 2

#: Fallback task table (id order) if config.h cannot be read.
DEFAULT_TASK_NAMES = [
    "ACCEL_GYRO_DAQ",
    "ACCEL_GYRO_PREPROCESS",
    "BARO_DAQ",
    "MAG_DAQ",
    "MAG_PREPROCESS",
    "BLE_TELEM",
    "SD_LOGGER",
    "BLE_OTA",
    "FSM_MAIN",
    "STATUS_LED",
    "CALIB_GYRO",
    "CALIB_ACCEL",
    "CALIB_MAG",
    "CALIB_BARO",
    "RC_RECEIVER",
    "EKF_ROLL_PITCH",
    "EKF_YAW",
    "EKF_ALTITUDE",
    "MOTOR",
]


# ---------------------------------------------------------------------------
# Firmware task table
# ---------------------------------------------------------------------------
#: ``TraceTask.name`` is ``char[16]``: at most 15 visible characters + NUL.
TASK_NAME_PAYLOAD = 15


def wire_name(name: str) -> str:
    """Name as it appears on the card (the firmware field truncates at 15 chars)."""
    return name[:TASK_NAME_PAYLOAD]


def load_task_names(config_path: Optional[str] = None) -> Tuple[List[str], str]:
    """Return (names in TaskIDs order, source description)."""
    candidates = [config_path] if config_path else []
    candidates += [
        os.path.join(HERE, "..", "firmware", "FC_v01", "include", "config.h"),
        os.path.join(os.getcwd(), "firmware", "FC_v01", "include", "config.h"),
    ]
    for cand in candidates:
        if not cand:
            continue
        cand = os.path.normpath(cand)
        if not os.path.isfile(cand):
            continue
        try:
            with open(cand, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        names_by_macro = dict(re.findall(r'TASK_([A-Z0-9_]+)_NAME\s*=\s*"([^"]+)"', text))
        block = re.search(r"enum\s+TaskIDs\s*:[^{]*\{(.*?)\}", text, re.S)
        if not block:
            continue
        entries: Dict[int, str] = {}
        next_id = 0
        for match in re.finditer(r"TASK_([A-Z0-9_]+)_ID\s*(?:=\s*(\d+))?\s*,", block.group(1)):
            macro, explicit = match.group(1), match.group(2)
            tid = int(explicit) if explicit else next_id
            entries[tid] = names_by_macro.get(macro, macro)
            next_id = tid + 1
        if entries:
            count = max(entries) + 1
            names = [entries.get(i, f"TASK_{i}") for i in range(count)]
            return names, f"config.h ({cand})"
    return list(DEFAULT_TASK_NAMES), "built-in fallback list (config.h not found)"


# ---------------------------------------------------------------------------
# Simulation model
# ---------------------------------------------------------------------------
@dataclass
class SimTaskSpec:
    """One simulated periodic task, with a hand-planted timing profile."""

    name: str
    freq_hz: float
    iterations: int
    runtime_mean_us: float
    runtime_sigma_us: float
    runtime_min_us: float
    wcet_us: float
    core0_prob: float = 0.98
    migrations: int = 0
    hiccup_count: int = 0
    hiccup_lo_us: float = 0.0
    hiccup_hi_us: float = 0.0
    max_hiccup_us: float = 0.0
    phase_us: float = 0.0
    period_sigma_fraction: float = 0.015


DEFAULT_SIM: Tuple[SimTaskSpec, ...] = (
    SimTaskSpec(
        name="ACCEL_GYRO_DAQ", freq_hz=500.0, iterations=2000,
        runtime_mean_us=180.0, runtime_sigma_us=35.0, runtime_min_us=8.0, wcet_us=1500.0,
        core0_prob=0.99, migrations=3,
        hiccup_count=55, hiccup_lo_us=2400.0, hiccup_hi_us=8000.0, max_hiccup_us=12000.0,
    ),
    SimTaskSpec(
        name="MOTOR", freq_hz=250.0, iterations=500,
        runtime_mean_us=95.0, runtime_sigma_us=15.0, runtime_min_us=5.0, wcet_us=420.0,
        core0_prob=0.97, migrations=2, phase_us=1000.0,
        hiccup_count=8, hiccup_lo_us=4400.0, hiccup_hi_us=5200.0, max_hiccup_us=6000.0,
    ),
    SimTaskSpec(
        name="EKF_YAW", freq_hz=100.0, iterations=1000,
        runtime_mean_us=260.0, runtime_sigma_us=55.0, runtime_min_us=40.0, wcet_us=1800.0,
        core0_prob=0.90, migrations=5, phase_us=3000.0,
        hiccup_count=12, hiccup_lo_us=11000.0, hiccup_hi_us=16000.0, max_hiccup_us=21000.0,
    ),
    SimTaskSpec(
        name="BARO_DAQ", freq_hz=50.0, iterations=500,
        runtime_mean_us=900.0, runtime_sigma_us=140.0, runtime_min_us=300.0, wcet_us=3200.0,
        core0_prob=0.99, migrations=0, phase_us=7000.0,
        hiccup_count=4, hiccup_lo_us=21000.0, hiccup_hi_us=30000.0, max_hiccup_us=40000.0,
    ),
    SimTaskSpec(
        name="STATUS_LED", freq_hz=1.0, iterations=10,
        runtime_mean_us=40.0, runtime_sigma_us=8.0, runtime_min_us=10.0, wcet_us=90.0,
        core0_prob=1.0, migrations=0, phase_us=500_000.0, period_sigma_fraction=0.05,
    ),
)


def _spread_indices(count: int, size: int) -> np.ndarray:
    """``count`` deterministic, well-spread indices in ``[0, size)``."""
    if count <= 0 or size <= 0:
        return np.empty(0, dtype=int)
    return np.unique(np.linspace(0.08, 0.92, count) * (size - 1)).astype(int)


def simulate_task(spec: SimTaskSpec, task_id: int, t0_abs: int, rng: np.random.Generator) -> List[dict]:
    """Produce absolute-time records for one task (no 32-bit truncation yet)."""
    n = spec.iterations
    nominal_period = 1e6 / spec.freq_hz
    periods = nominal_period + rng.normal(0.0, nominal_period * spec.period_sigma_fraction, size=max(n, 1))
    periods = np.clip(periods, nominal_period * 0.3, None)

    if spec.hiccup_count and n > spec.hiccup_count + 2:
        idx = _spread_indices(spec.hiccup_count, n)
        periods[idx] = rng.uniform(spec.hiccup_lo_us, spec.hiccup_hi_us, size=len(idx))
        periods[idx[-1]] = spec.max_hiccup_us

    starts = t0_abs + spec.phase_us + np.concatenate(([0.0], np.cumsum(periods[: n - 1])))
    starts = np.round(starts).astype(np.int64)

    runtimes = rng.normal(spec.runtime_mean_us, spec.runtime_sigma_us, size=n)
    runtimes = np.clip(runtimes, spec.runtime_min_us, None)
    wcet_idx = _spread_indices(2, n)
    if len(wcet_idx) == 2:
        runtimes[wcet_idx[0]] = spec.runtime_mean_us * 2.3
        runtimes[wcet_idx[1]] = spec.wcet_us
    runtimes = np.round(runtimes).astype(np.int64)

    start_core = np.where(rng.random(n) < spec.core0_prob, 0, 1).astype(np.int64)
    end_core = start_core.copy()
    mig_idx = _spread_indices(spec.migrations, n)
    end_core[mig_idx] = 1 - start_core[mig_idx]

    return [
        {
            "task_id": task_id,
            "start_abs": int(starts[i]),
            "end_abs": int(starts[i] + runtimes[i]),
            "start_core": int(start_core[i]),
            "end_core": int(end_core[i]),
        }
        for i in range(n)
    ]


# ---------------------------------------------------------------------------
# Ground truth
# ---------------------------------------------------------------------------
def compute_truth(
    kept: Sequence[dict],
    names: Sequence[str],
    dropped: int,
    stop_reason: int,
    t0_abs: int,
) -> dict:
    """Statistics of the records actually written, computed independently."""
    truth_tasks: Dict[str, dict] = {}
    for tid, name in enumerate(names):
        mine = sorted((r for r in kept if r["task_id"] == tid), key=lambda r: r["start_abs"])
        entry: dict = {"task_id": tid, "name": name, "iterations": len(mine)}
        if len(mine) >= 2:
            starts = np.array([r["start_abs"] for r in mine], dtype=np.int64)
            ends = np.array([r["end_abs"] for r in mine], dtype=np.int64)
            periods = np.diff(starts).astype(np.float64)
            runtimes = (ends - starts).astype(np.float64)
            entry.update(
                freq_hz=1e6 / float(np.mean(periods)),
                period_mean_us=float(np.mean(periods)),
                period_median_us=float(np.median(periods)),
                period_p99_us=float(np.percentile(periods, 99.0)),
                period_max_us=float(np.max(periods)),
                period_min_us=float(np.min(periods)),
                jitter_us=float(np.std(periods, ddof=1)),
                runtime_mean_us=float(np.mean(runtimes)),
                runtime_min_us=float(np.min(runtimes)),
                runtime_wcet_us=float(np.max(runtimes)),
                core0_pct=100.0 * sum(1 for r in mine if r["start_core"] == 0) / len(mine),
                core1_pct=100.0 * sum(1 for r in mine if r["start_core"] == 1) / len(mine),
                migrations=sum(1 for r in mine if r["start_core"] != r["end_core"]),
                span_us=int(starts[-1] - starts[0]),
                first_start_us=int(starts[0]),
                last_start_us=int(starts[-1]),
            )
        truth_tasks[name] = entry

    if kept:
        g_first = min(r["start_abs"] for r in kept)
        g_last = max(r["end_abs"] for r in kept)
        duration_us = g_last - g_first
        wraps = int((g_last // MOD32) - (g_first // MOD32))
        out_of_order = sum(
            1 for a, b in zip(kept, kept[1:]) if b["start_abs"] < a["start_abs"]
        )
    else:
        g_first = g_last = duration_us = wraps = out_of_order = 0

    return {
        "tasks": truth_tasks,
        "global": {
            "total_records": len(kept),
            "dropped": dropped,
            "stop_reason": stop_reason,
            "duration_us": duration_us,
            "duration_s": duration_us / 1e6,
            "record_rate_hz": (len(kept) / (duration_us / 1e6)) if duration_us else float("nan"),
            "first_start_abs_us": g_first,
            "last_end_abs_us": g_last,
            "wrap_crossings": wraps,
            "out_of_order_starts": out_of_order,
            "base_abs_us": t0_abs,
        },
    }


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
def build_bytes(
    names: Sequence[str],
    kept: Sequence[dict],
    dropped: int,
    stop_reason: int,
    t0_abs: int,
    ring_bytes: int = DEFAULT_RING_BYTES,
    duration_ms: int = DEFAULT_DURATION_MS,
    pad_bytes: int = 0,
) -> bytes:
    """Serialise header + task table + records + footer exactly as the firmware."""
    header = HEADER_STRUCT.pack(
        MAGIC,
        VERSION,
        RECORD_SIZE,
        len(names),
        duration_ms,
        ring_bytes,
        t0_abs % MOD32,
        *([0] * 11),
    )
    table = b"".join(
        TASK_STRUCT.pack(tid, b"\x00\x00\x00", wire_name(name).encode("ascii").ljust(16, b"\x00"))
        for tid, name in enumerate(names)
    )
    records = b"".join(
        RECORD_STRUCT.pack(
            r["start_abs"] % MOD32,
            r["end_abs"] % MOD32,
            r["task_id"],
            r["start_core"],
            r["end_core"],
        )
        for r in kept
    )
    footer = FOOTER_STRUCT.pack(len(kept), dropped, stop_reason)
    # The on-board pump preallocates the file, so bytes after the footer are
    # legal zero padding of arbitrary length (deliberately not a multiple of 12
    # here, to prove the parser does not guess the count from the size).
    return header + table + records + footer + b"\x00" * pad_bytes


def generate(
    out_path: str,
    seed: int = 20261124,
    drop_spec: Sequence[Tuple[str, float]] = (),
    consecutive_gap: Optional[Tuple[str, int, float]] = None,
    freq_override: Optional[Dict[str, float]] = None,
    names: Optional[Sequence[str]] = None,
    t0_abs: int = DEFAULT_BASE_US,
    pad_bytes: int = 0,
    write_truth: bool = True,
) -> dict:
    """Generate one synthetic capture and return its planted truth.

    ``drop_spec``      : list of (task name, relative position 0..1) records to remove.
    ``consecutive_gap``: (task name, count, relative position) run of records to remove,
                         simulating one lost SD chunk.
    ``freq_override``  : {task name: period in Hz} to plant a wrong-rate task.
    ``pad_bytes``      : zero padding after the footer, as the pump's preallocation
                         leaves it (legal; the parser must ignore it).
    """
    names = list(names) if names else load_task_names()[0]
    # The on-card task table is char[16]; long names are truncated by the
    # firmware too, so the ground truth must use the truncated form.
    names = [wire_name(n) for n in names]
    if len(set(names)) != len(names):
        raise SystemExit(f"[gen] task names collide after truncation to {TASK_NAME_PAYLOAD} chars: {names}")
    name_to_id = {n: i for i, n in enumerate(names)}
    rng = np.random.default_rng(seed)

    specs = list(dataclasses.replace(s) for s in DEFAULT_SIM)
    if freq_override:
        for i, spec in enumerate(specs):
            if spec.name in freq_override:
                specs[i] = dataclasses.replace(spec, freq_hz=freq_override[spec.name])

    all_records: List[dict] = []
    for spec in specs:
        if spec.name not in name_to_id:
            raise SystemExit(f"[gen] task {spec.name!r} is not in the firmware TaskIDs table")
        all_records += simulate_task(spec, name_to_id[spec.name], t0_abs, rng)

    # Ring order = completion order (sorted by END), NOT start order: this is
    # what the firmware really writes and forces the parser to re-sort.
    all_records.sort(key=lambda r: (r["end_abs"], r["task_id"]))

    removed: List[dict] = []

    def _remove(task_name: str, position: float) -> None:
        tid = name_to_id[task_name]
        hits = [i for i, r in enumerate(all_records) if r["task_id"] == tid]
        if not hits:
            return
        del all_records[hits[min(len(hits) - 1, int(position * (len(hits) - 1)))]]

    for task_name, position in drop_spec:
        before = len(all_records)
        _remove(task_name, position)
        removed.append({"task": task_name, "position": position, "kind": "ring_full"}
                       if len(all_records) < before else {"kind": "missed"})

    if consecutive_gap:
        task_name, count, position = consecutive_gap
        tid = name_to_id[task_name]
        hits = [i for i, r in enumerate(all_records) if r["task_id"] == tid]
        start = min(len(hits) - 1, int(position * (len(hits) - 1)))
        for i in hits[start : start + count]:
            all_records[i]["_drop"] = True
        all_records = [r for r in all_records if not r.pop("_drop", False)]

    dropped = len(removed) + (consecutive_gap[1] if consecutive_gap else 0)
    stop_reason = STOP_REASON_RING_FULL if dropped else STOP_REASON_MANUAL

    truth = compute_truth(all_records, names, dropped, stop_reason, t0_abs)
    blob = build_bytes(names, all_records, dropped, stop_reason, t0_abs, pad_bytes=pad_bytes)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    with open(out_path, "wb") as fh:
        fh.write(blob)

    truth["file"] = os.path.abspath(out_path)
    truth["file_size"] = len(blob)
    truth["min_size"] = (
        64 + TASK_ENTRY_SIZE * len(names) + RECORD_SIZE * len(all_records) + 12
    )
    truth["padding_bytes"] = pad_bytes
    truth["removed"] = removed
    truth["base_us"] = t0_abs
    truth["seed"] = seed

    if write_truth:
        with open(os.path.splitext(out_path)[0] + "_truth.json", "w", encoding="utf-8") as fh:
            json.dump(truth, fh, indent=2, sort_keys=True, default=str)
    return truth


# ---------------------------------------------------------------------------
# Self-test harness
# ---------------------------------------------------------------------------
class CheckList:
    """Collects PASS/FAIL checks and prints them as they are evaluated."""

    def __init__(self) -> None:
        self.total = 0
        self.failed = 0
        self.rows: List[Tuple[str, bool, str]] = []

    def section(self, title: str) -> None:
        print("")
        print(f"--- {title} " + "-" * max(0, 66 - len(title)))

    def check(self, label: str, ok: bool, detail: str = "") -> bool:
        self.total += 1
        if not ok:
            self.failed += 1
        self.rows.append((label, ok, detail))
        print(f"[{self.total:>3}] {'PASS' if ok else 'FAIL'}  {label}" + (f"   ({detail})" if detail else ""))
        return ok

    def close(self, label: str, got: float, exp: float, rel: float = 1e-6, abs_: float = 1e-6) -> bool:
        if _isnan(got) and _isnan(exp):
            return self.check(label, True, "both undefined")
        ok = _close(got, exp, rel, abs_)
        return self.check(label, ok, f"parser={_num(got)} truth={_num(exp)}")


def _isnan(v: object) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def _close(got: float, exp: float, rel: float, abs_: float) -> bool:
    if _isnan(got) or _isnan(exp):
        return False
    return abs(got - exp) <= max(abs_, rel * abs(exp))


def _num(v: object) -> str:
    if _isnan(v):
        return "n/a"
    if isinstance(v, float):
        return f"{v:.6f}".rstrip("0").rstrip(".") or "0"
    return str(v)


def run_parser(bin_path: str, out_dir: str, extra: Sequence[str] = ()) -> subprocess.CompletedProcess:
    cmd = [sys.executable, PARSER, bin_path, "--out-dir", out_dir, *extra]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def read_csv_rows(path: str) -> Dict[str, dict]:
    import csv

    with open(path, newline="", encoding="utf-8") as fh:
        return {row["task_name"]: row for row in csv.DictReader(fh)}


def _csv_float(row: dict, key: str) -> float:
    raw = (row.get(key) or "").strip()
    return float("nan") if raw == "" else float(raw)


def _csv_int(row: dict, key: str) -> int:
    raw = (row.get(key) or "").strip()
    return int(raw) if raw else 0


TASK_METRICS = [
    ("iterations", "iterations", "int"),
    ("freq_hz", "freq_hz", "float"),
    ("period_mean_us", "period_mean_us", "float"),
    ("period_median_us", "period_median_us", "float"),
    ("period_p99_us", "period_p99_us", "float"),
    ("period_max_us", "period_max_us", "float"),
    ("period_min_us", "period_min_us", "float"),
    ("jitter_us", "jitter_us", "float"),
    ("runtime_mean_us", "runtime_mean_us", "float"),
    ("runtime_min_us", "runtime_min_us", "float"),
    ("runtime_wcet_us", "runtime_wcet_us", "float"),
    ("core0_pct", "core0_pct", "float"),
    ("migrations", "migrations", "int"),
    ("span_us", "span_us", "int"),
]


UNCAPTURED_FLOAT_KEYS = [key for _csv, key, kind in TASK_METRICS if kind == "float"]


def compare_tasks(chk: CheckList, rows: Dict[str, dict], truth: dict, label: str) -> None:
    """Compare every parser CSV row against the planted truth."""
    names = [t["name"] for t in truth["tasks"].values()]
    missing = [n for n in names if n not in rows]
    chk.check(f"{label}: CSV has a row for all {len(names)} tasks", not missing, f"missing={missing or 'none'}")

    for name in names:
        exp = truth["tasks"][name]
        row = rows.get(name)
        if row is None:
            continue
        if exp["iterations"] == 0:
            floats_empty = all((row.get(k) or "").strip() == "" for k in UNCAPTURED_FLOAT_KEYS)
            chk.check(
                f"{label} · {name}: not captured → 0 iterations, no statistics",
                _csv_int(row, "iterations") == 0 and floats_empty and row.get("status") == "not_captured",
                f"parser={_csv_int(row, 'iterations')} iters, status={row.get('status')}",
            )
            continue
        for csv_key, truth_key, kind in TASK_METRICS:
            exp_val = exp.get(truth_key, 0 if kind == "int" else float("nan"))
            if kind == "int":
                got = _csv_int(row, csv_key)
                ok = got == int(exp_val)
                chk.check(f"{label} · {name}.{csv_key}", ok, f"parser={got} truth={exp_val}")
            else:
                got = _csv_float(row, csv_key)
                exp_f = float(exp_val)
                got_nan, exp_nan = _isnan(got), _isnan(exp_f)
                if got_nan and exp_nan:
                    chk.check(f"{label} · {name}.{csv_key}", True, "both undefined")
                elif got_nan != exp_nan:
                    chk.check(f"{label} · {name}.{csv_key}", False,
                              f"parser={_num(got)} truth={_num(exp_f)}")
                else:
                    chk.close(f"{label} · {name}.{csv_key}", got, exp_f)


def selftest(out_dir: str, seed: int, keep_files: bool = True) -> int:
    os.makedirs(out_dir, exist_ok=True)
    names, source = load_task_names()
    chk = CheckList()

    print("=" * 78)
    print("  FC_v01 PSRAM trace generator — golden self-test")
    print("=" * 78)
    print(f"  Task table : {len(names)} tasks from {source}")
    print(f"  Parser     : {PARSER}")
    print(f"  Output dir : {out_dir}")
    long_names = [n for n in names if len(n) > TASK_NAME_PAYLOAD]
    if long_names:
        print(
            f"  Note       : TraceTask.name holds {TASK_NAME_PAYLOAD} chars, so "
            + ", ".join(f"{n} -> {wire_name(n)}" for n in long_names)
            + " on the card"
        )

    # ---- 1. dirty capture: wrap + dropped + truncated iteration -----------
    chk.section("1. TRACE_TEST.BIN — wrap + 3 dropped records (1 truncated END)")
    dirty_path = os.path.join(out_dir, "TRACE_TEST.BIN")
    dirty = generate(
        dirty_path,
        seed=seed,
        drop_spec=(("EKF_YAW", 0.25), ("EKF_YAW", 0.50), ("EKF_YAW", 0.75)),
    )
    g = dirty["global"]
    chk.check(
        "planted 32-bit wrap in the middle of the stream",
        g["wrap_crossings"] == 1,
        f"last_end_us={g['last_end_abs_us']:,} crosses 2^32={MOD32:,} once",
    )
    chk.check("planted dropped = 3", g["dropped"] == 3, f"footer.dropped={g['dropped']}")
    chk.check(
        "planted file size is self-consistent (conservation by construction)",
        dirty["file_size"] == dirty["min_size"],
        f"{dirty['file_size']} B == {dirty['min_size']} B",
    )

    dirty_out = os.path.join(out_dir, "out_dirty")
    proc = run_parser(dirty_path, dirty_out)
    combined = (proc.stdout or "") + (proc.stderr or "")
    chk.check("parser exits 1 on a capture with dropped records", proc.returncode == 1, f"rc={proc.returncode}")
    chk.check("parser message names the dropped records", "dropped" in combined.lower(), _first_match(combined, "DROPPED"))
    chk.check(
        "parser does not crash on the missing (truncated) iteration",
        "Traceback" not in combined,
        _first_match(combined, "Traceback") or "no traceback",
    )
    chk.check(
        "parser still writes its report next to the failure",
        os.path.isfile(os.path.join(dirty_out, "trace_sd_report.md")),
        "trace_sd_report.md",
    )
    dag = read_csv_rows(os.path.join(dirty_out, "trace_sd_table.csv"))
    compare_tasks(chk, dag, dirty, "dirty")
    dur_got = _duration_from_report(dirty_out)
    dur_exp = dirty["global"]["duration_s"]
    chk.check("dirty · capture duration (s)", abs(dur_got - dur_exp) <= 0.0015,
              f"report={dur_got:.3f} truth={dur_exp:.3f}")

    # ---- 2. clean capture -------------------------------------------------
    chk.section("2. TRACE_TEST_CLEAN.BIN — zero losses, wrap included")
    clean_path = os.path.join(out_dir, "TRACE_TEST_CLEAN.BIN")
    clean = generate(clean_path, seed=seed + 1)
    clean_out = os.path.join(out_dir, "out_clean")
    proc_clean = run_parser(clean_path, clean_out)
    combined_clean = (proc_clean.stdout or "") + (proc_clean.stderr or "")
    chk.check("parser exits 0 on clean data", proc_clean.returncode == 0,
              f"rc={proc_clean.returncode} {_first_match(combined_clean, 'x ')}")
    chk.check("clean run reports PASS", "PASS" in combined_clean, _first_match(combined_clean, "VERDICT"))
    chk.check(
        "clean capture crosses the 32-bit boundary exactly once",
        clean["global"]["wrap_crossings"] == 1,
        f"wrap_crossings={clean['global']['wrap_crossings']}",
    )
    clean_rows = read_csv_rows(os.path.join(clean_out, "trace_sd_table.csv"))
    compare_tasks(chk, clean_rows, clean, "clean")

    # Reconstructed absolute time must match the planted absolute time exactly.
    got_first = float(clean_rows["ACCEL_GYRO_DAQ"]["span_us"])
    exp_first = float(clean["tasks"]["ACCEL_GYRO_DAQ"]["span_us"])
    chk.check("clean · unwrapped span exact after the wrap", got_first == exp_first,
              f"parser={got_first:.0f} truth={exp_first:.0f}")
    chk.check(
        "clean · period histogram PNG written",
        os.path.isfile(os.path.join(clean_out, "trace_sd_period_hist.png")),
        "trace_sd_period_hist.png (matplotlib optional)",
    )
    chk.check(
        "clean · report states the conservation law holds",
        "conservation" in open(os.path.join(clean_out, "trace_sd_report.md"), encoding="utf-8").read().lower(),
        "trace_sd_report.md",
    )

    # ---- 3. a lost SD chunk (gap warning) --------------------------------
    chk.section("3. TRACE_TEST_GAP.BIN — 60 consecutive EKF_YAW records lost")
    gap_path = os.path.join(out_dir, "TRACE_TEST_GAP.BIN")
    gap = generate(gap_path, seed=seed + 2, consecutive_gap=("EKF_YAW", 60, 0.4))
    gap_out = os.path.join(out_dir, "out_gap")
    proc_gap = run_parser(gap_path, gap_out)
    combined_gap = (proc_gap.stdout or "") + (proc_gap.stderr or "")
    chk.check("gap capture: parser exits 1 (footer.dropped=60)", proc_gap.returncode == 1,
              f"rc={proc_gap.returncode}")
    chk.check("gap capture: parser warns about the multi-period hole",
              "gap of" in combined_gap.lower(), _first_match(combined_gap, "gap of"))
    gap_rows = read_csv_rows(os.path.join(gap_out, "trace_sd_table.csv"))
    compare_tasks(chk, gap_rows, gap, "gap")

    # ---- 4. a task running at the wrong rate -----------------------------
    chk.section("4. TRACE_TEST_SLOW.BIN — EKF_YAW at 50 Hz while config says 100 Hz")
    slow_path = os.path.join(out_dir, "TRACE_TEST_SLOW.BIN")
    slow = generate(slow_path, seed=seed + 3, freq_override={"EKF_YAW": 50.0})
    slow_out = os.path.join(out_dir, "out_slow")
    proc_slow = run_parser(slow_path, slow_out)
    combined_slow = (proc_slow.stdout or "") + (proc_slow.stderr or "")
    chk.check("slow task: parser warns about the iteration count",
              "implied rate" in combined_slow.lower(), _first_match(combined_slow, "implied rate"))
    chk.check("slow task: warning only, exit code stays 0", proc_slow.returncode == 0,
              f"rc={proc_slow.returncode}")

    # ---- 5. preallocation padding after the footer ------------------------
    chk.section("5. TRACE_TEST_PADDED.BIN — 5000 B of zero padding after the footer")
    padded_path = os.path.join(out_dir, "TRACE_TEST_PADDED.BIN")
    padded = generate(padded_path, seed=seed + 4, pad_bytes=5000)
    padded_out = os.path.join(out_dir, "out_padded")
    proc_pad = run_parser(padded_path, padded_out)
    combined_pad = (proc_pad.stdout or "") + (proc_pad.stderr or "")
    chk.check("padded file: parser exits 0 (padding is legal)", proc_pad.returncode == 0,
              f"rc={proc_pad.returncode}")
    chk.check(
        "padded file: footer found at its declared offset, not at EOF",
        f"padding {5000:,} B" in combined_pad,
        _first_match(combined_pad, "padding"),
    )
    chk.check(
        "padded file: all records still parsed",
        f"{padded['global']['total_records']:,}" in combined_pad,
        f"records={padded['global']['total_records']:,}",
    )
    padded_rows = read_csv_rows(os.path.join(padded_out, "trace_sd_table.csv"))
    compare_tasks(chk, padded_rows, padded, "padded")
    chk.check(
        "padded file: report records the ignored padding",
        f"{5000:,} B" in open(os.path.join(padded_out, "trace_sd_report.md"), encoding="utf-8").read(),
        "trace_sd_report.md",
    )

    # ---- 6. task-name truncation -----------------------------------------
    chk.section("6. TraceTask.name truncation (16-byte field, 15 chars)")
    if "ACCEL_GYRO_PREPROCESS" in names:
        chk.check(
            "generator truncates ACCEL_GYRO_PREPROCESS like the firmware does",
            "ACCEL_GYRO_PREP" in padded_rows,
            "ACCEL_GYRO_PREP",
        )
        row = padded_rows.get("ACCEL_GYRO_PREP", {})
        chk.check(
            "parser labels a truncated task with the table name (ids are the key)",
            _csv_int(row, "task_id") == names.index("ACCEL_GYRO_PREPROCESS"),
            f"task_id={row.get('task_id')}",
        )
        chk.check(
            "parser still resolves the nominal frequency from the truncated name",
            _close(_csv_float(row, "nominal_freq_hz"), 500.0, 1e-9, 1e-9),
            f"nominal={row.get('nominal_freq_hz')} Hz (config.h says 500)",
        )
    # ---- 7. an iteration that straddles the 32-bit boundary ---------------
    chk.section("7. TRACE_TEST_STRADDLE.BIN — one iteration crosses 2^32 µs")
    straddle_path = os.path.join(out_dir, "TRACE_TEST_STRADDLE.BIN")
    straddle_records = [
        {"task_id": 0, "start_abs": MOD32 - 200, "end_abs": MOD32 + 112,
         "start_core": 0, "end_core": 0},
        {"task_id": 0, "start_abs": MOD32 + 500, "end_abs": MOD32 + 600,
         "start_core": 0, "end_core": 0},
    ]
    with open(straddle_path, "wb") as fh:
        fh.write(build_bytes(names, straddle_records, 0, 1, MOD32 - 10_000))
    straddle_out = os.path.join(out_dir, "out_straddle")
    proc_str = run_parser(straddle_path, straddle_out)
    str_rows = read_csv_rows(os.path.join(straddle_out, "trace_sd_table.csv"))
    accel = str_rows.get("ACCEL_GYRO_DAQ", {})
    chk.check("straddling capture parses cleanly", proc_str.returncode == 0, f"rc={proc_str.returncode}")
    chk.check(
        "runtime of the straddling iteration = 312 µs (not -0.4 s, not 71 min)",
        _csv_int(accel, "runtime_wcet_us") == 312,
        f"wcet={accel.get('runtime_wcet_us')} µs",
    )
    chk.check(
        "period across the wrap = 700 µs",
        _csv_int(accel, "period_max_us") == 700 and _csv_int(accel, "span_us") == 700,
        f"period={accel.get('period_max_us')} µs, span={accel.get('span_us')} µs",
    )
    chk.close("frequency across the wrap = 1428.57 Hz",
              _csv_float(accel, "freq_hz"), 1e6 / 700.0, rel=1e-6)

    # ---- 8. loud-failure paths -------------------------------------------
    chk.section("8. Corrupted files — every violation must fail loudly")
    with open(clean_path, "rb") as fh:
        clean_blob = fh.read()

    bad_size = os.path.join(out_dir, "TRACE_TEST_BADSIZE.BIN")
    with open(bad_size, "wb") as fh:
        fh.write(clean_blob[:-12])  # one record short: footer no longer matches
    proc_bs = run_parser(bad_size, os.path.join(out_dir, "out_badsize"))
    msg_bs = (proc_bs.stdout or "") + (proc_bs.stderr or "")
    chk.check("truncated file → exit 1", proc_bs.returncode == 1, f"rc={proc_bs.returncode}")
    chk.check(
        "truncated file → footer/conservation message",
        "footer" in msg_bs.lower() and ("file size" in msg_bs.lower() or "legal layout" in msg_bs.lower()),
        _first_match(msg_bs, "no self-consistent footer") or _first_match(msg_bs, "file size"),
    )

    inverted = os.path.join(out_dir, "TRACE_TEST_INVERTED.BIN")
    blob = bytearray(clean_blob)
    rec_off = 64 + TASK_ENTRY_SIZE * len(names)
    idx = 10
    start_us = struct.unpack_from("<I", blob, rec_off + idx * RECORD_SIZE)[0]
    struct.pack_into("<I", blob, rec_off + idx * RECORD_SIZE + 4, (start_us - 5) % MOD32)
    with open(inverted, "wb") as fh:
        fh.write(blob)
    proc_inv = run_parser(inverted, os.path.join(out_dir, "out_inverted"))
    msg_inv = (proc_inv.stdout or "") + (proc_inv.stderr or "")
    chk.check("end_us < start_us → exit 1", proc_inv.returncode == 1, f"rc={proc_inv.returncode}")
    chk.check("end_us < start_us → named in the message",
              "end_us" in msg_inv and "start_us" in msg_inv,
              _first_match(msg_inv, "INVERTED:") or _first_match(msg_inv, "end_us < start_us"))

    broken_magic = os.path.join(out_dir, "TRACE_TEST_BADMAGIC.BIN")
    with open(broken_magic, "wb") as fh:
        fh.write(b"XXXX" + clean_blob[4:])
    proc_magic = run_parser(broken_magic, os.path.join(out_dir, "out_badmagic"))
    chk.check("bad magic → exit 1", proc_magic.returncode == 1, f"rc={proc_magic.returncode}")
    chk.check("bad magic → named in the message", "magic" in ((proc_magic.stderr or "") + (proc_magic.stdout or "")).lower(),
              "magic")

    if not keep_files:
        for path in (dirty_path, clean_path, gap_path, slow_path, padded_path, straddle_path,
                     bad_size, inverted, broken_magic):
            try:
                os.remove(path)
            except OSError:
                pass

    # ---- summary ---------------------------------------------------------
    print("")
    print("=" * 78)
    passed = chk.total - chk.failed
    if chk.failed == 0:
        print(f"  RESULT: PASS — {passed}/{chk.total} checks")
    else:
        print(f"  RESULT: FAIL — {passed}/{chk.total} checks, {chk.failed} failing:")
        for label, ok, detail in chk.rows:
            if not ok:
                print(f"    x {label}   ({detail})")
    print("=" * 78)
    return 0 if chk.failed == 0 else 1


def _first_match(text: str, needle: str) -> str:
    for line in text.splitlines():
        if needle.lower() in line.lower():
            return line.strip()[:150]
    return ""


def _duration_from_report(out_dir: str) -> float:
    """Read the captured duration out of the generated markdown report."""
    path = os.path.join(out_dir, "trace_sd_report.md")
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return float("nan")
    match = re.search(r"Captured duration \| ([\d.]+) s", text)
    return float(match.group(1)) if match else float("nan")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Generate a synthetic FC_v01 PSRAM trace and (optionally) run the golden self-test.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("--out-dir", default=None,
                    help="output directory (default: cwd for a normal run, ./testdata for --selftest)")
    ap.add_argument("--out", default=None, help="output file name for a normal (non-selftest) run")
    ap.add_argument("--seed", type=int, default=20261124, help="RNG seed (deterministic captures)")
    ap.add_argument("--selftest", action="store_true", help="run the full PASS/FAIL golden test")
    ap.add_argument("--config", default=None, help="path to firmware/FC_v01/include/config.h")
    ap.add_argument("--names", default=None,
                    help="comma-separated task names in TaskIDs order (overrides config.h parsing)")
    ap.add_argument("--dropped", type=int, default=3,
                    help="number of records to plant as dropped in a normal run")
    ap.add_argument("--pad", type=int, default=0,
                    help="normal run: zero padding after the footer, as the preallocating pump leaves it")
    ap.add_argument("--cleanup", action="store_true",
                    help="with --selftest: delete the generated captures once the test has run")
    args = ap.parse_args(argv)

    names = [n.strip() for n in args.names.split(",")] if args.names else None
    if names is None:
        names, source = load_task_names(args.config)
        print(f"[gen] task table: {len(names)} tasks from {source}")
    long_names = [n for n in names if len(n) > TASK_NAME_PAYLOAD]
    if long_names:
        print(
            f"[gen] note: names longer than {TASK_NAME_PAYLOAD} chars are truncated on the card: "
            + ", ".join(f"{n} -> {wire_name(n)}" for n in long_names)
        )

    if args.selftest:
        out_dir = args.out_dir or os.path.join(HERE, "..", "artifacts", "legacy", "testdata")
        return selftest(out_dir, args.seed, keep_files=not args.cleanup)

    out_dir = args.out_dir or os.getcwd()
    out_name = args.out or "TRACE_TEST.BIN"
    out_path = out_name if os.path.isabs(out_name) else os.path.join(out_dir, out_name)
    # Two ring-full losses plus one iteration that never reached its END marker.
    drop_spec = (("EKF_YAW", 0.25), ("EKF_YAW", 0.50), ("EKF_YAW", 0.75))[: max(0, args.dropped)]
    truth = generate(out_path, seed=args.seed, drop_spec=drop_spec, names=names, pad_bytes=args.pad)
    g = truth["global"]
    print(f"[gen] wrote {out_path}  ({truth['file_size']:,} B)")
    print(f"[gen]   records={g['total_records']:,}  dropped={g['dropped']}  "
          f"duration={g['duration_s']:.3f} s  wraps={g['wrap_crossings']}  "
          f"padding={truth['padding_bytes']:,} B")
    print(f"[gen]   ground truth: {os.path.splitext(out_path)[0]}_truth.json")
    print(f"[gen]   arm time = {truth['base_us']:,} µs (32-bit boundary at {MOD32:,} µs)")
    print(f"[gen] analyse with: python lib/trace_sd.py {out_path} --out-dir {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
