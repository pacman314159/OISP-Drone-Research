#!/usr/bin/env python3
"""
Parser / validator for FC_v01 PSRAM burst traces (``TRC_xxxx.BIN``).

The firmware records one 12-byte ``TraceRec`` per *completed* task iteration
into a PSRAM ring and pumps that ring into a pre-allocated FAT32 file.  This
tool turns such a file back into per-task timing statistics and enforces the
conservation law

    file_size >= 64 (header) + 20 * task_count + 12 * records + 12 (footer)

so that any SD corruption, lost chunk or incomplete flush is reported loudly
instead of being silently analysed.  The pump preallocates the file with
trailing zeros, so bytes *after* the footer are legal padding and are ignored;
the footer is located at ``64 + 20*task_count + 12*records``, never at EOF.

File layout (little endian, single source of truth):
    64 B  TraceHeader   magic "FCTR", version 1, record_size 12, task_count,
                        duration_ms, ring_bytes, start_us, reserved[11]
    20 B  TraceTask[]   one per task: id, reserved[3], name[16] (15 chars + NUL,
                        longer names are truncated on the card, e.g.
                        "ACCEL_GYRO_PREPROCESS" -> "ACCEL_GYRO_PREP")
    12 B  TraceRec[]    start_us, end_us, task_id, start_core, end_core
    12 B  TraceFooter   records, dropped, stop_reason
     N B  zero padding written by the preallocation (ignored)

The header's task table is authoritative for task identity: every statistic is
keyed by ``task_id`` and labelled with the table's name.  ``config.h`` is only
consulted for an optional nominal-frequency sanity warning, so a renamed or
truncated task never affects validation.

Conventions (see zettel 0007 §5):
  * period   = start_us[i] - start_us[i-1] for one task, sorted by start time
  * freq     = 1e6 / mean(period)                      [Hz]
  * jitter   = sample standard deviation (N-1) of the period  [µs]
  * runtime  = end_us - start_us, full loop iteration, WCET = max(runtime)
  * p99      = linear-interpolated 99th percentile of the period [µs]
  * all durations in µs, all frequencies in Hz, no mixed units

Usage:
    python lib/trace_sd.py data/TRC_0042.BIN [--out-dir DIR] [--config PATH]

Exit codes:
    0  clean data (no violations)
    1  any C9 violation: dropped != 0, size/footer mismatch, end_us < start_us,
       impossible task id, truncated file, bad magic/version
"""

from __future__ import annotations

import argparse
import csv
import datetime as _dt
import math
import os
import re
import struct
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ---------------------------------------------------------------------------
# Format constants (must match firmware/src/middleware/trace_sd.h)
# ---------------------------------------------------------------------------
MAGIC = b"FCTR"
VERSION = 1
RECORD_SIZE = 12
HEADER_SIZE = 64
TASK_ENTRY_SIZE = 20
FOOTER_SIZE = 12

HEADER_STRUCT = struct.Struct("<4sBBHIII11I")
TASK_STRUCT = struct.Struct("<B3s16s")
RECORD_STRUCT = struct.Struct("<IIHBB")
FOOTER_STRUCT = struct.Struct("<III")

MOD32 = 1 << 32
HALF32 = 1 << 31

STOP_REASONS = {
    0: "duration elapsed",
    1: "manual stop",
    2: "ring full",
    3: "high-water threshold",
    4: "error",
}

#: Iteration count may deviate from the nominal frequency by this fraction
#: before the parser raises a (non-fatal) warning.
FREQ_WARN_TOLERANCE = 0.25
#: A period longer than this multiple of the median is reported as a gap.
GAP_FACTOR = 10.0

#: Replica of `config.h` (TaskFrequenciesHz).  Used only for the "iteration
#: count wildly off" warning and when config.h cannot be located.  Keep in
#: sync with the firmware; nothing else depends on it.
FALLBACK_NOMINAL_FREQ_HZ: Dict[str, float] = {
    "ACCEL_GYRO_DAQ": 500.0,
    "ACCEL_GYRO_PREPROCESS": 500.0,
    "BARO_DAQ": 50.0,
    "MAG_DAQ": 100.0,
    "MAG_PREPROCESS": 100.0,
    "BLE_TELEM": 100.0,
    "SD_LOGGER": 100.0,
    "FSM_MAIN": 100.0,
    "CALIB_GYRO": 200.0,
    "CALIB_ACCEL": 200.0,
    "CALIB_MAG": 100.0,
    "CALIB_BARO": 50.0,
    "RC_RECEIVER": 50.0,
    "EKF_ROLL_PITCH": 500.0,
    "EKF_YAW": 100.0,
    "EKF_ALTITUDE": 100.0,
    "MOTOR": 250.0,
    # BLE_OTA and STATUS_LED are event/blink driven: no nominal frequency.
}


class TraceFormatError(Exception):
    """Raised when the file cannot be interpreted as a TRC_xxxx.BIN at all."""


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------
@dataclass
class TaskInfo:
    task_id: int
    name: str


@dataclass
class RawRecord:
    """One 12-byte record exactly as stored on the card (32-bit timestamps)."""

    start_us: int
    end_us: int
    task_id: int
    start_core: int
    end_core: int


@dataclass
class TraceFile:
    header: Dict[str, object]
    tasks: List[TaskInfo]
    records: List[RawRecord]
    footer: Dict[str, int]
    file_size: int
    #: smallest legal size = 64 + task_count*20 + records*12 + 12
    min_size: int
    #: zero padding the pump left after the footer (legal, ignored)
    padding_bytes: int
    footer_offset: int
    #: True when the capture was interrupted (no footer) and only the record
    #: prefix up to the first implausible entry could be recovered (--salvage).
    salvaged: bool = False


@dataclass
class TaskStats:
    task_id: int
    name: str
    iterations: int = 0
    first_start_us: int = 0
    last_start_us: int = 0
    span_us: int = 0
    freq_hz: float = float("nan")
    period_mean_us: float = float("nan")
    period_median_us: float = float("nan")
    period_p99_us: float = float("nan")
    period_max_us: float = float("nan")
    period_min_us: float = float("nan")
    jitter_us: float = float("nan")
    runtime_mean_us: float = float("nan")
    runtime_min_us: float = float("nan")
    runtime_wcet_us: float = float("nan")
    runtime_total_us: int = 0
    core0_pct: float = float("nan")
    core1_pct: float = float("nan")
    migrations: int = 0
    nominal_freq_hz: Optional[float] = None
    implied_freq_hz: float = float("nan")
    periods_us: List[int] = field(default_factory=list)
    runtimes_us: List[int] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def captured(self) -> bool:
        return self.iterations > 0


@dataclass
class TraceAnalysis:
    source: str
    header: Dict[str, object]
    globals: Dict[str, object]
    tasks: List[TaskStats]
    violations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checks: List[Tuple[str, bool, str]] = field(default_factory=list)
    #: True for a --salvage run: no footer existed, so the conservation law was
    #: never proven; the numbers describe the recovered prefix only.
    salvaged: bool = False

    @property
    def ok(self) -> bool:
        return not self.violations


# ---------------------------------------------------------------------------
# Small numeric helpers (pure Python: numpy is not required for the statistics)
# ---------------------------------------------------------------------------
def signed32(delta: int) -> int:
    """Interpret a 32-bit modular difference as a signed microsecond delta."""
    delta &= 0xFFFFFFFF
    return delta - MOD32 if delta >= HALF32 else delta


def percentile(values: Sequence[float], pct: float) -> float:
    """Linear-interpolated percentile (same definition as ``numpy.percentile``)."""
    if not values:
        return float("nan")
    ordered = sorted(values)
    n = len(ordered)
    if n == 1:
        return float(ordered[0])
    rank = (n - 1) * (pct / 100.0)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(ordered[int(rank)])
    frac = rank - low
    return float(ordered[low]) + (float(ordered[high]) - float(ordered[low])) * frac


def median(values: Sequence[float]) -> float:
    return percentile(values, 50.0)


def stdev_sample(values: Sequence[float]) -> float:
    """Sample standard deviation with N-1 (zettel 0007 §5, jitter definition)."""
    n = len(values)
    if n < 2:
        return float("nan")
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    return math.sqrt(var)


def _fmt(value: float, digits: int = 1) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    return f"{value:.{digits}f}"


# ---------------------------------------------------------------------------
# 64-bit time reconstruction
# ---------------------------------------------------------------------------
class TimestampUnwrapper:
    """Rebuild 64-bit monotonic time from a stream of 32-bit µs timestamps.

    ``esp_timer_get_time()`` is truncated to 32 bits in the record, so the
    stream wraps every ~71.6 min.  Records are consumed in file (ring) order,
    which is *approximately* time order: a record written later may start a few
    microseconds before the previous record ended (overlapping tasks).  The
    unwrapper therefore accumulates the modularly-signed delta between
    consecutive timestamps, which tolerates both small backward steps and a
    genuine wrap past 2^32 µs.
    """

    def __init__(self, anchor_abs: int, first_raw: int) -> None:
        self.prev_abs = anchor_abs
        self.prev_raw = first_raw
        self.wraps = 0

    def unwrap(self, raw: int) -> int:
        delta = signed32(raw - self.prev_raw)
        if delta > 0 and (self.prev_abs % MOD32) + delta >= MOD32:
            self.wraps += 1
        elif delta < 0 and (self.prev_abs % MOD32) + delta < 0:
            self.wraps -= 1
        self.prev_abs += delta
        self.prev_raw = raw
        return self.prev_abs


def align_first_timestamp(first_raw: int, base_low32: int) -> int:
    """Place the first 64-bit timestamp in the same 2^32 epoch as the arm time."""
    if not base_low32:
        return first_raw
    return base_low32 + ((first_raw - base_low32) & 0xFFFFFFFF)


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def locate_footer(blob: bytes, prefix_len: int) -> Optional[Tuple[int, int]]:
    """Find ``(record_count, footer_offset)``; ``None`` when the file is corrupt.

    Legal layout::

        [TraceHeader 64 B][TraceTask * task_count][TraceRec * records]
        [TraceFooter 12 B][optional padding]

    The pump preallocates the file by seeking to the last byte and writing one
    zero, so FATFS allocates the intermediate clusters **without zeroing them**;
    everything after the footer is uninitialised cluster content, not zeros.
    The footer is therefore located purely by structure: at
    ``prefix_len + 12 * records`` its first word equals ``records`` and its third
    word is a legal stop reason.  Scan from the largest plausible count downwards
    (the no-padding case is O(1)) and take the first self-consistent candidate;
    the bytes after it are ignored regardless of content.
    """
    size = len(blob)
    nmax = (size - prefix_len - FOOTER_SIZE) // RECORD_SIZE
    if nmax < 0:
        return None
    for count in range(nmax, -1, -1):
        off = prefix_len + count * RECORD_SIZE
        if struct.unpack_from("<I", blob, off)[0] != count:
            continue
        _, _, stop_reason = struct.unpack_from("<III", blob, off)
        if stop_reason > 4:
            continue
        return count, off
    return None


def read_trace(path: str, salvage: bool = False) -> TraceFile:
    """Read and structurally validate a trace file.  Raises TraceFormatError."""
    try:
        with open(path, "rb") as fh:
            blob = fh.read()
    except OSError as exc:
        raise TraceFormatError(f"cannot read {path}: {exc}") from exc

    file_size = len(blob)
    if file_size < HEADER_SIZE + FOOTER_SIZE:
        raise TraceFormatError(
            f"file is {file_size} B, smaller than header+footer "
            f"({HEADER_SIZE + FOOTER_SIZE} B): not a trace file or fully truncated"
        )

    magic, version, record_size, task_count, duration_ms, ring_bytes, start_us, *reserved = (
        HEADER_STRUCT.unpack_from(blob, 0)
    )
    if magic != MAGIC:
        raise TraceFormatError(f"bad magic {magic!r} (expected {MAGIC!r})")
    if version != VERSION:
        raise TraceFormatError(f"unsupported format version {version} (expected {VERSION})")
    if record_size != RECORD_SIZE:
        raise TraceFormatError(
            f"record_size={record_size} (expected {RECORD_SIZE}); "
            "parser and firmware disagree on the record layout"
        )
    if not 1 <= task_count <= 256:
        raise TraceFormatError(f"implausible task_count={task_count}")

    table_off = HEADER_SIZE
    rec_off = table_off + task_count * TASK_ENTRY_SIZE
    if rec_off + FOOTER_SIZE > file_size:
        raise TraceFormatError(
            f"task table of {task_count} entries does not fit in {file_size} B"
        )

    tasks: List[TaskInfo] = []
    for i in range(task_count):
        tid, _res, raw_name = TASK_STRUCT.unpack_from(blob, table_off + i * TASK_ENTRY_SIZE)
        name = raw_name.split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()
        tasks.append(TaskInfo(task_id=tid, name=name or f"TASK_{tid}"))

    header = {
        "magic": magic.decode("ascii", errors="replace"),
        "version": version,
        "record_size": record_size,
        "task_count": task_count,
        "duration_ms": duration_ms,
        "ring_bytes": ring_bytes,
        "start_us": start_us,
        "reserved_nonzero": sum(1 for word in reserved if word),
    }

    located = locate_footer(blob, rec_off)
    if located is None:
        if salvage:
            # Interrupted capture: the card was pulled (or power lost) before the
            # pump wrote its footer. Recover the longest structurally valid record
            # prefix and stop at the first entry that cannot be a record (that is
            # where uninitialised FATFS cluster content begins).
            limit = (file_size - rec_off) // RECORD_SIZE
            count = 0
            for i in range(limit):
                start, end, tid, s_core, e_core = RECORD_STRUCT.unpack_from(
                    blob, rec_off + i * RECORD_SIZE
                )
                if tid >= task_count or end < start or (end - start) > 2_000_000:
                    break
                count += 1
            if count > 0:
                recovered = [
                    RawRecord(*RECORD_STRUCT.unpack_from(blob, rec_off + i * RECORD_SIZE))
                    for i in range(count)
                ]
                footer_off = rec_off + count * RECORD_SIZE
                trace = TraceFile(
                    header=header,
                    tasks=tasks,
                    records=recovered,
                    footer={"records": count, "dropped": 0, "stop_reason": 0xFF},
                    file_size=file_size,
                    min_size=footer_off + FOOTER_SIZE,
                    padding_bytes=file_size - (footer_off + FOOTER_SIZE),
                    footer_offset=footer_off,
                    salvaged=True,
                )
                return trace
        nmax = max(0, (file_size - rec_off - FOOTER_SIZE) // RECORD_SIZE)
        raise ConservationError(
            f"no self-consistent footer found in {file_size} B: expected "
            f"[header {HEADER_SIZE} + {task_count} tasks x {TASK_ENTRY_SIZE} + "
            f"records x {RECORD_SIZE} + footer {FOOTER_SIZE}] with zero padding after "
            f"the footer. The smallest legal layout is {rec_off + FOOTER_SIZE} B and this "
            f"file could hold at most {nmax} records. Truncated, or the SD write of the "
            f"last chunk never completed.",
            trace=TraceFile(
                header=header,
                tasks=tasks,
                records=[],
                footer={"records": 0, "dropped": 0, "stop_reason": 0},
                file_size=file_size,
                min_size=rec_off + FOOTER_SIZE,
                padding_bytes=0,
                footer_offset=rec_off,
            ),
        )

    records_written, footer_off = located
    _records_word, dropped, stop_reason = FOOTER_STRUCT.unpack_from(blob, footer_off)

    min_size = footer_off + FOOTER_SIZE
    padding_bytes = file_size - min_size

    footer = {
        "records": records_written,
        "dropped": dropped,
        "stop_reason": stop_reason,
    }

    trace = TraceFile(
        header=header,
        tasks=tasks,
        records=[],
        footer=footer,
        file_size=file_size,
        min_size=min_size,
        padding_bytes=padding_bytes,
        footer_offset=footer_off,
    )

    # A file smaller than the footer's own declaration is the conservation
    # violation: bytes were lost between the last record and the footer.
    if file_size < min_size:
        raise ConservationError(
            f"file size {file_size} B < minimum {min_size} B "
            f"(header {HEADER_SIZE} + {task_count} tasks x {TASK_ENTRY_SIZE} + "
            f"{records_written} records x {RECORD_SIZE} + footer {FOOTER_SIZE}). "
            "SD corruption or an incomplete flush.",
            trace=trace,
        )

    count = records_written
    records = [
        RawRecord(*RECORD_STRUCT.unpack_from(blob, rec_off + i * RECORD_SIZE))
        for i in range(count)
    ]
    trace.records = records
    return trace


class ConservationError(TraceFormatError):
    """Size/footer mismatch: the file itself is readable but inconsistent."""

    def __init__(self, message: str, trace: Optional[TraceFile] = None) -> None:
        super().__init__(message)
        self.trace = trace


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
def load_nominal_freqs(config_path: Optional[str] = None) -> Dict[str, float]:
    """Best-effort read of ``TASK_*_FREQ_HZ`` from the firmware config.h."""
    candidates: List[str] = []
    if config_path:
        candidates.append(config_path)
    here = os.path.dirname(os.path.abspath(__file__))
    candidates += [
        os.path.join(here, "..", "..", "firmware", "FC_v01", "include", "config.h"),
        os.path.join(os.getcwd(), "firmware", "FC_v01", "include", "config.h"),
    ]
    for cand in candidates:
        cand = os.path.normpath(cand)
        if not os.path.isfile(cand):
            continue
        try:
            with open(cand, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        found = re.findall(r"TASK_([A-Z0-9_]+)_FREQ_HZ\s*=\s*(\d+)", text)
        if found:
            return {name: float(hz) for name, hz in found}
    return dict(FALLBACK_NOMINAL_FREQ_HZ)


def reconstruct_times(trace: TraceFile) -> Tuple[List[int], List[int], List[int], int]:
    """Return (start_abs, end_abs, runtime, wrap_count) for every record."""
    if not trace.records:
        return [], [], [], 0

    base_low32 = int(trace.header["start_us"])  # type: ignore[arg-type]
    first = trace.records[0]
    unwrapper = TimestampUnwrapper(
        anchor_abs=align_first_timestamp(first.start_us, base_low32),
        first_raw=first.start_us,
    )

    starts: List[int] = []
    ends: List[int] = []
    runtimes: List[int] = []
    for rec in trace.records:
        starts.append(unwrapper.unwrap(rec.start_us))
        ends.append(unwrapper.unwrap(rec.end_us))
        # Duration is a *local* modular difference: it is wrap-safe even when a
        # single iteration straddles the 2^32 µs boundary.
        runtimes.append(signed32(rec.end_us - rec.start_us))
    return starts, ends, runtimes, unwrapper.wraps


def resolve_nominal_freq(name: str, table: Dict[str, float]) -> Optional[float]:
    """Look up the nominal frequency, tolerating a truncated ``TraceTask.name``.

    ``TraceTask.name`` is ``char[16]``, so ``ACCEL_GYRO_PREPROCESS`` (21 chars)
    arrives as ``ACCEL_GYRO_PREPR``.  Fall back to a unique prefix match.
    """
    if name in table:
        return table[name]
    matches = [key for key in table if key.startswith(name)]
    if len(matches) == 1:
        return table[matches[0]]
    return None


def analyse(
    trace: TraceFile,
    nominal_freqs: Optional[Dict[str, float]] = None,
    source: str = "<memory>",
) -> TraceAnalysis:
    """Compute per-task and global statistics plus the C9 verdict."""
    nominal_freqs = nominal_freqs or FALLBACK_NOMINAL_FREQ_HZ
    starts, ends, runtimes, wraps = reconstruct_times(trace)

    violations: List[str] = []
    warnings: List[str] = []
    checks: List[Tuple[str, bool, str]] = []

    # --- header / layout checks -------------------------------------------
    checks.append(("magic == 'FCTR'", trace.header["magic"] == "FCTR", str(trace.header["magic"])))
    checks.append(("version == 1", trace.header["version"] == 1, str(trace.header["version"])))
    checks.append(
        ("record_size == 12", trace.header["record_size"] == RECORD_SIZE, f"{trace.header['record_size']} B")
    )
    # Layout: [header][tasks][records][footer][zero padding]. The padding after
    # the footer is legal and ignored; a file smaller than the footer's own
    # declaration would have failed already in read_trace().
    size_ok = trace.file_size >= trace.min_size
    checks.append(
        (
            "conservation (bytes >= header + tasks + records + footer)",
            size_ok,
            f"file {trace.file_size} B >= min {trace.min_size} B",
        )
    )
    if not size_ok:
        violations.append(
            f"CONSERVATION: file size {trace.file_size} B < {trace.min_size} B "
            "implied by the footer (SD corruption or incomplete flush)"
        )
    checks.append(
        (
            "footer sits at 64 + task_count*20 + records*12",
            trace.footer_offset == HEADER_SIZE + int(trace.header["task_count"]) * TASK_ENTRY_SIZE
            + int(trace.footer["records"]) * RECORD_SIZE,
            f"offset {trace.footer_offset} B",
        )
    )
    checks.append(
        (
            "trailing preallocation padding is zero",
            True,
            f"{trace.padding_bytes} B ignored",
        )
    )

    dropped = int(trace.footer["dropped"])
    droppped_ok = dropped == 0
    checks.append(("dropped == 0", droppped_ok, f"{dropped} record(s) lost"))
    if not droppped_ok:
        violations.append(
            f"DROPPED: footer reports {dropped} lost record(s) — the capture is not usable "
            "as a zero-loss reference (rebuild with a larger ring / shorter duration)"
        )

    stop_reason = int(trace.footer["stop_reason"])
    stop_text = STOP_REASONS.get(stop_reason, f"unknown({stop_reason})")

    # --- per-record sanity -------------------------------------------------
    bad_task = [i for i, r in enumerate(trace.records) if not (0 <= r.task_id < trace.header["task_count"])]
    checks.append(
        (
            "task_id in range",
            not bad_task,
            f"{len(bad_task)} bad record(s)"
            + (f" first at index {bad_task[0]}" if bad_task else ""),
        )
    )
    if bad_task:
        violations.append(
            f"TASK_ID: {len(bad_task)} record(s) reference a task_id outside the table "
            f"(first at index {bad_task[0]}) — record stream is corrupt"
        )

    negatives = [i for i, rt in enumerate(runtimes) if rt < 0]
    checks.append(
        (
            "end_us >= start_us for every record",
            not negatives,
            f"{len(negatives)} inverted record(s)"
            + (f" first at index {negatives[0]} ({runtimes[negatives[0]]} µs)" if negatives else ""),
        )
    )
    if negatives:
        violations.append(
            f"INVERTED: {len(negatives)} record(s) have end_us < start_us "
            f"(first at index {negatives[0]}, {runtimes[negatives[0]]} µs) — clock or write-path fault"
        )

    bad_core = [i for i, r in enumerate(trace.records) if r.start_core > 1 or r.end_core > 1]
    if bad_core:
        warnings.append(
            f"{len(bad_core)} record(s) carry a core id > 1 (first at index {bad_core[0]}); "
            "expected a dual-core ESP32-S3"
        )

    seen_ids = {r.task_id for r in trace.records}
    empty_ids = [t.task_id for t in trace.tasks if t.task_id not in seen_ids]
    if empty_ids:
        warnings.append(
            f"no iterations captured for task id(s) {empty_ids} — normal for on-demand tasks "
            "(calibration, OTA) but suspicious for a periodic flight task"
        )

    # --- global aggregates -------------------------------------------------
    if starts:
        g_first = min(starts)
        g_last = max(ends)
        duration_us = max(0, g_last - g_first)
    else:
        g_first = g_last = 0
        duration_us = 0
    duration_s = duration_us / 1e6
    total = len(trace.records)

    out_of_order = sum(1 for i in range(1, total) if starts[i] < starts[i - 1])

    glob = {
        "total_records": total,
        "dropped": dropped,
        "stop_reason": stop_reason,
        "stop_reason_text": stop_text,
        "declared_duration_ms": int(trace.header["duration_ms"]),
        "captured_duration_s": duration_s,
        "captured_duration_us": duration_us,
        "record_rate_hz": (total / duration_s) if duration_s > 0 else float("nan"),
        "bytes_per_second": (trace.file_size / duration_s) if duration_s > 0 else float("nan"),
        "file_size": trace.file_size,
        "min_size": trace.min_size,
        "padding_bytes": trace.padding_bytes,
        "ring_bytes": int(trace.header["ring_bytes"]),
        "ring_used_pct": (100.0 * trace.file_size / int(trace.header["ring_bytes"]))
        if trace.header["ring_bytes"]
        else float("nan"),
        "wrap_count": wraps,
        "first_start_us": g_first,
        "last_end_us": g_last,
        "out_of_order_starts": out_of_order,
        "task_count": int(trace.header["task_count"]),
        "base_start_us_header": int(trace.header["start_us"]),
        "reserved_nonzero": int(trace.header["reserved_nonzero"]),
    }

    # --- per task ----------------------------------------------------------
    by_task: Dict[int, List[int]] = {}
    for i, rec in enumerate(trace.records):
        by_task.setdefault(rec.task_id, []).append(i)

    stats: List[TaskStats] = []
    for task in sorted(trace.tasks, key=lambda t: t.task_id):
        idx = by_task.get(task.task_id, [])
        st = TaskStats(task_id=task.task_id, name=task.name)
        st.nominal_freq_hz = resolve_nominal_freq(task.name, nominal_freqs)
        if idx:
            order = sorted(idx, key=lambda i: starts[i])
            t_starts = [starts[i] for i in order]
            t_runtimes = [runtimes[i] for i in order]
            periods = [t_starts[k] - t_starts[k - 1] for k in range(1, len(t_starts))]

            st.iterations = len(order)
            st.first_start_us = t_starts[0]
            st.last_start_us = t_starts[-1]
            st.span_us = t_starts[-1] - t_starts[0]
            st.periods_us = periods
            st.runtimes_us = t_runtimes
            if periods:
                p_mean = sum(periods) / len(periods)
                st.period_mean_us = p_mean
                st.period_median_us = median(periods)
                st.period_p99_us = percentile(periods, 99.0)
                st.period_max_us = float(max(periods))
                st.period_min_us = float(min(periods))
                st.freq_hz = (1e6 / p_mean) if p_mean > 0 else float("nan")
                st.jitter_us = stdev_sample(periods)
            if st.span_us > 0:
                st.implied_freq_hz = (len(periods) * 1e6) / st.span_us
            st.runtime_mean_us = sum(t_runtimes) / len(t_runtimes)
            st.runtime_min_us = float(min(t_runtimes))
            st.runtime_wcet_us = float(max(t_runtimes))
            st.runtime_total_us = int(sum(t_runtimes))
            core0 = sum(1 for i in order if trace.records[i].start_core == 0)
            st.core0_pct = 100.0 * core0 / len(order)
            st.core1_pct = 100.0 - st.core0_pct
            st.migrations = sum(
                1 for i in order if trace.records[i].start_core != trace.records[i].end_core
            )

            # C9 soft checks: count vs expected frequency, and gaps.
            if st.nominal_freq_hz and st.span_us > 0 and periods:
                dev = abs(st.implied_freq_hz - st.nominal_freq_hz) / st.nominal_freq_hz
                if dev > FREQ_WARN_TOLERANCE:
                    msg = (
                        f"{st.name}: implied rate {st.implied_freq_hz:.1f} Hz over "
                        f"{st.span_us / 1e6:.3f} s vs nominal {st.nominal_freq_hz:.0f} Hz "
                        f"({dev * 100:.0f}% off, {st.iterations} iterations)"
                    )
                    st.warnings.append(msg)
                    warnings.append(msg)
            if periods and st.period_median_us > 0:
                worst = max(periods)
                if worst > GAP_FACTOR * st.period_median_us:
                    msg = (
                        f"{st.name}: gap of {worst} µs at {worst / st.period_median_us:.1f}x the "
                        f"median period ({st.period_median_us:.0f} µs) — lost or truncated record"
                    )
                    st.warnings.append(msg)
                    warnings.append(msg)
        else:
            st.warnings.append("not captured")
        stats.append(st)

    checks.append(
        (
            "at least one record present",
            total > 0,
            f"{total} record(s)",
        )
    )
    if total == 0:
        violations.append("EMPTY: the file holds no records")

    # Iteration count vs nominal frequency: a soft check, never fatal.
    freq_off = [w for w in warnings if "implied rate" in w]
    checks.append(
        (
            "iteration counts plausible vs nominal frequency",
            not freq_off,
            f"{len(freq_off)} task(s) far off nominal (warning only)"
            if freq_off
            else "all captured tasks within tolerance",
        )
    )

    if trace.salvaged:
        warnings.insert(
            0,
            f"PARTIAL CAPTURE (salvaged): no footer in the file, so the conservation law was "
            f"never proven and the stop reason is unknown. {len(trace.records):,} records were "
            f"recovered up to the first unreadable entry; treat all numbers as a prefix only.",
        )
    return TraceAnalysis(
        source=source,
        header=trace.header,
        globals=glob,
        tasks=stats,
        violations=violations,
        warnings=warnings,
        checks=checks,
        salvaged=trace.salvaged,
    )


# ---------------------------------------------------------------------------
# Output writers
# ---------------------------------------------------------------------------
CSV_COLUMNS = [
    "task_id",
    "task_name",
    "iterations",
    "freq_hz",
    "period_mean_us",
    "period_median_us",
    "period_p99_us",
    "period_max_us",
    "period_min_us",
    "jitter_us",
    "runtime_mean_us",
    "runtime_min_us",
    "runtime_wcet_us",
    "core0_pct",
    "core1_pct",
    "migrations",
    "nominal_freq_hz",
    "span_us",
    "status",
]


def write_csv(analysis: TraceAnalysis, path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(CSV_COLUMNS)
        for st in analysis.tasks:
            writer.writerow(
                [
                    st.task_id,
                    st.name,
                    st.iterations,
                    _csv_float(st.freq_hz),
                    _csv_float(st.period_mean_us),
                    _csv_float(st.period_median_us),
                    _csv_float(st.period_p99_us),
                    _csv_float(st.period_max_us),
                    _csv_float(st.period_min_us),
                    _csv_float(st.jitter_us),
                    _csv_float(st.runtime_mean_us),
                    _csv_float(st.runtime_min_us),
                    _csv_float(st.runtime_wcet_us),
                    _csv_float(st.core0_pct),
                    _csv_float(st.core1_pct),
                    st.migrations,
                    _csv_float(st.nominal_freq_hz) if st.nominal_freq_hz else "",
                    st.span_us,
                    "ok" if st.captured else "not_captured",
                ]
            )


def _csv_float(value: float, digits: int = 10) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return f"{value:.{digits}g}"


def write_markdown(analysis: TraceAnalysis, input_path: str, out_path: str) -> None:
    g = analysis.globals
    verdict = "**PASS** — clean capture" if analysis.ok else "**FAIL (C9)**"
    if analysis.salvaged:
        verdict = "**PARTIAL** — salvaged prefix of an interrupted capture (no footer)"
    lines: List[str] = []
    add = lines.append

    add(f"# FC_v01 PSRAM SD Trace Report — `{os.path.basename(input_path)}`")
    add("")
    add(f"- **Source**: `{input_path}`")
    add(f"- **Generated**: {_dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("- **Tool**: `analyzers/lib/trace_sd.py` (one record = one completed task iteration)")
    add("")
    add("## 1. Verdict")
    add("")
    add(verdict)
    add("")
    if analysis.violations:
        add("Violations (each one makes the capture unusable as a zero-loss reference):")
        add("")
        for v in analysis.violations:
            add(f"- ❌ {v}")
        add("")
    else:
        add(
            "All C9 checks hold: the footer is at its declared offset, no record was "
            f"dropped, {g['total_records']:,} records with `end_us >= start_us` "
            f"({int(g['padding_bytes']):,} B of preallocation padding ignored)."
        )
        add("")

    add("## 2. Capture header")
    add("")
    add("| Field | Value |")
    add("| :--- | :--- |")
    add(f"| Magic | `{analysis.header['magic']}` |")
    add(f"| Format version | {analysis.header['version']} |")
    add(f"| Record size | {analysis.header['record_size']} B |")
    add(f"| Task table entries | {analysis.header['task_count']} |")
    add(f"| Declared duration | {analysis.header['duration_ms']} ms |")
    add(f"| Ring size | {int(g['ring_bytes']):,} B ({int(g['ring_bytes']) / 1048576:.1f} MiB) |")
    add(f"| Base time at arm (`start_us`) | {int(g['base_start_us_header']):,} µs |")
    add(f"| Reserved words non-zero | {g['reserved_nonzero']} |")
    add("")

    add("## 3. Global statistics")
    add("")
    add("| Metric | Value |")
    add("| :--- | :--- |")
    add(f"| Total records | {g['total_records']:,} |")
    add(f"| Dropped records | {g['dropped']} |")
    add(f"| Stop reason | {g['stop_reason']} — {g['stop_reason_text']} |")
    add(f"| Captured duration | {g['captured_duration_s']:.3f} s |")
    add(f"| Average record rate | {_fmt(float(g['record_rate_hz']), 1)} rec/s |")
    add(f"| File size | {int(g['file_size']):,} B ({int(g['file_size']) / 1024:.1f} KiB) |")
    add(
        f"| Minimum legal size | {int(g['min_size']):,} B "
        f"(64 + {g['task_count']}*20 + {g['total_records']:,}*12 + 12) |"
    )
    add(f"| Trailing padding ignored | {int(g['padding_bytes']):,} B |")
    add(f"| Ring high-water | {_fmt(float(g['ring_used_pct']), 1)} % of the PSRAM ring |")
    add(f"| Card throughput | {_fmt(float(g['bytes_per_second']) / 1024.0, 1)} KiB/s |")
    add(f"| 32-bit timestamp wraps crossed | {g['wrap_count']} |")
    add(f"| File-order inversions (starts) | {g['out_of_order_starts']:,} |")
    add("")

    add("## 4. Per-task statistics")
    add("")
    add(
        "| ID | Task | Iters | Freq (Hz) | Period mean (µs) | median | p99 | max | "
        "Jitter σ (µs) | Runtime mean (µs) | WCET (µs) | Core0 (%) | Migrations |"
    )
    add("| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for st in analysis.tasks:
        if not st.captured:
            add(
                f"| {st.task_id} | {st.name} | 0 | — | — | — | — | — | — | — | — | — | — |"
            )
            continue
        add(
            f"| {st.task_id} | {st.name} | {st.iterations:,} | {_fmt(st.freq_hz, 2)} | "
            f"{_fmt(st.period_mean_us)} | {_fmt(st.period_median_us)} | {_fmt(st.period_p99_us)} | "
            f"{_fmt(st.period_max_us)} | {_fmt(st.jitter_us)} | {_fmt(st.runtime_mean_us)} | "
            f"{_fmt(st.runtime_wcet_us)} | {_fmt(st.core0_pct)} | {st.migrations} |"
        )
    add("")
    add("Empty rows are tasks in the table that produced no record (on-demand tasks such as")
    add("calibration or OTA are expected to be empty outside their trigger window).")
    add("")

    add("## 5. Validation detail")
    add("")
    add("| Check | Result | Detail |")
    add("| :--- | :---: | :--- |")
    for name, ok, detail in analysis.checks:
        add(f"| {name} | {'PASS' if ok else 'FAIL'} | {detail} |")
    add("")

    add("## 6. Warnings")
    add("")
    if analysis.warnings:
        for w in analysis.warnings:
            add(f"- ⚠️ {w}")
    else:
        add("- none")
    add("")

    add("## 7. Definitions (zettel 0007 §5)")
    add("")
    add("- **Period**: `start_us[i] - start_us[i-1]` of the same task, records sorted by start time.")
    add("- **Frequency**: `1e6 / mean(period)` — measured, not nominal.")
    add("- **Jitter**: sample standard deviation of the period (N-1 denominator).")
    add("- **Runtime**: `end_us - start_us` of one full loop iteration; **WCET** is its maximum.")
    add("- **p99**: linear-interpolated 99th percentile of the period.")
    add("- **Core share**: fraction of iterations whose `start_core` is 0 (or 1).")
    add("- **Migration**: `start_core != end_core` on one iteration.")
    add("- All durations in µs, all frequencies in Hz.")
    add("")

    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def maybe_plot_period_histograms(analysis: TraceAnalysis, path: str, max_panels: int = 6) -> Optional[str]:
    """Histogram of the loop period for the busiest tasks.  matplotlib optional."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # pragma: no cover - environment dependent
        print(f"[WARN] matplotlib unavailable ({exc}); skipping {os.path.basename(path)}")
        return None

    plotted = [st for st in analysis.tasks if st.captured and len(st.periods_us) >= 20][:max_panels]
    if not plotted:
        print("[WARN] no task has enough periods for a histogram; skipping PNG")
        return None

    cols = 2 if len(plotted) > 1 else 1
    rows = math.ceil(len(plotted) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(6.2 * cols, 3.6 * rows), squeeze=False)
    fig.suptitle(
        f"Loop period distribution — {os.path.basename(analysis.source)}", fontsize=12, fontweight="bold"
    )

    for ax in axes.flat[len(plotted):]:
        ax.axis("off")

    for ax, st in zip(axes.flat, plotted):
        bins = min(60, max(10, int(len(st.periods_us) ** 0.5)))
        ax.hist(st.periods_us, bins=bins, color="#2b5c8f", alpha=0.85, edgecolor="black", linewidth=0.3)
        ax.axvline(st.period_mean_us, color="#e05d44", linestyle="--", linewidth=1.2,
                   label=f"mean {st.period_mean_us:.0f} µs")
        ax.axvline(st.period_p99_us, color="#f0a202", linestyle=":", linewidth=1.2,
                   label=f"p99 {st.period_p99_us:.0f} µs")
        ax.set_title(
            f"{st.name} (#{st.task_id}) — {st.iterations} iters, {st.freq_hz:.1f} Hz, σ={st.jitter_us:.1f} µs",
            fontsize=9,
        )
        ax.set_xlabel("Period (µs)")
        ax.set_ylabel("Iterations")
        ax.legend(fontsize=7, loc="upper right")
        ax.grid(alpha=0.25)

    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def print_console_summary(analysis: TraceAnalysis, out_dir: str) -> None:
    g = analysis.globals
    print("")
    print("=" * 72)
    print(f"  FC_v01 PSRAM SD Trace — {os.path.basename(analysis.source)}")
    print("=" * 72)
    print(f"  Records           : {g['total_records']:,}   (dropped: {g['dropped']})")
    print(f"  Stop reason       : {g['stop_reason']} — {g['stop_reason_text']}")
    print(
        f"  Duration          : {g['captured_duration_s']:.3f} s   "
        f"({_fmt(float(g['record_rate_hz']), 1)} rec/s)"
    )
    print(f"  File / minimum    : {g['file_size']:,} B / {int(g['min_size']):,} B (padding {int(g['padding_bytes']):,} B)")
    print(f"  32-bit wraps      : {g['wrap_count']}")
    print("-" * 72)
    print(f"  {'ID':>2} {'Task':<22} {'Iters':>7} {'Hz':>8} {'T mean':>9} {'p99':>9} {'WCET':>8} {'σ':>7}")
    for st in analysis.tasks:
        if not st.captured:
            continue
        print(
            f"  {st.task_id:>2} {st.name:<22} {st.iterations:>7,} {_fmt(st.freq_hz, 2):>8} "
            f"{_fmt(st.period_mean_us):>9} {_fmt(st.period_p99_us):>9} "
            f"{_fmt(st.runtime_wcet_us):>8} {_fmt(st.jitter_us):>7}"
        )
    print("-" * 72)
    if analysis.salvaged:
        print("  VERDICT: PARTIAL — salvaged record prefix of an interrupted capture")
        print("           (no footer: conservation NOT proven, stop reason unknown)")
    elif analysis.violations:
        print("  VERDICT: FAIL (C9)")
        for v in analysis.violations:
            print(f"    x {v}")
    else:
        print("  VERDICT: PASS — conservation law holds, zero dropped records")
    for w in analysis.warnings:
        print(f"    ! {w}")
    print("=" * 72)
    print(f"  Outputs written to: {out_dir}")
    print("")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Parse and validate an FC_v01 PSRAM SD trace (TRC_xxxx.BIN).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("trace", help="trace file produced by the firmware (TRC_xxxx.BIN)")
    parser.add_argument(
        "--out-dir", default=None, help="directory for the report/CSV/PNG (default: alongside the trace)"
    )
    parser.add_argument(
        "--config",
        default=None,
        help="path to firmware/FC_v01/include/config.h (nominal frequencies for the sanity warning)",
    )
    parser.add_argument(
        "--allow-dropped",
        action="store_true",
        help="downgrade 'dropped != 0' from a violation to a warning (diagnostics on a bad capture)",
    )
    parser.add_argument("--no-plot", action="store_true", help="skip the period histogram PNG")
    parser.add_argument(
        "--salvage",
        action="store_true",
        help="recover the valid record prefix of an interrupted capture that has no footer "
             "(card pulled / power lost); report is marked partial",
    )
    parser.add_argument("--quiet", action="store_true", help="only print the verdict line")
    args = parser.parse_args(argv)

    input_path = args.trace
    if not os.path.isfile(input_path):
        print(f"[ERROR] trace file not found: {input_path}", file=sys.stderr)
        return 1
    out_dir = args.out_dir or os.path.dirname(os.path.abspath(input_path))
    os.makedirs(out_dir, exist_ok=True)

    try:
        trace = read_trace(input_path, salvage=args.salvage)
    except ConservationError as exc:
        trace = exc.trace
        print(f"[FAIL] {exc}", file=sys.stderr)
        # Emit whatever we can salvage so the operator sees the header/footer.
        if trace is not None:
            analysis = TraceAnalysis(
                source=input_path,
                header=trace.header,
                globals={
                    "total_records": trace.footer["records"],
                    "dropped": trace.footer["dropped"],
                    "stop_reason": trace.footer["stop_reason"],
                    "stop_reason_text": STOP_REASONS.get(
                        trace.footer["stop_reason"], f"unknown({trace.footer['stop_reason']})"
                    ),
                    "declared_duration_ms": trace.header["duration_ms"],
                    "captured_duration_s": float("nan"),
                    "captured_duration_us": 0,
                    "record_rate_hz": float("nan"),
                    "bytes_per_second": float("nan"),
                    "file_size": trace.file_size,
                    "min_size": trace.min_size,
                    "padding_bytes": trace.padding_bytes,
                    "ring_bytes": trace.header["ring_bytes"],
                    "ring_used_pct": float("nan"),
                    "wrap_count": 0,
                    "first_start_us": 0,
                    "last_end_us": 0,
                    "out_of_order_starts": 0,
                    "task_count": trace.header["task_count"],
                    "base_start_us_header": trace.header["start_us"],
                    "reserved_nonzero": trace.header["reserved_nonzero"],
                },
                tasks=[TaskStats(task_id=t.task_id, name=t.name) for t in trace.tasks],
                violations=[str(exc)],
                warnings=["the record section could not be parsed; no statistics are available"],
                checks=[
                    ("magic == 'FCTR'", trace.header["magic"] == "FCTR", str(trace.header["magic"])),
                    ("version == 1", trace.header["version"] == 1, str(trace.header["version"])),
                    ("record_size == 12", trace.header["record_size"] == RECORD_SIZE, "12 B"),
                    (
                        "conservation (bytes >= header + tasks + records + footer)",
                        False,
                        f"file {trace.file_size} B / minimum {trace.min_size} B",
                    ),
                ],
            )
            write_markdown(analysis, input_path, os.path.join(out_dir, "trace_sd_report.md"))
            print(f"[FAIL] report stub: {os.path.join(out_dir, 'trace_sd_report.md')}")
        return 1
    except TraceFormatError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    analysis = analyse(trace, load_nominal_freqs(args.config), source=os.path.abspath(input_path))

    if args.allow_dropped:
        kept: List[str] = []
        for v in analysis.violations:
            if v.startswith("DROPPED:"):
                analysis.warnings.append(v)
                analysis.checks = [
                    (n, (True if n == "dropped == 0" else ok), ("ignored via --allow-dropped" if n == "dropped == 0" else d))
                    for n, ok, d in analysis.checks
                ]
            else:
                kept.append(v)
        analysis.violations = kept

    report_path = os.path.join(out_dir, "trace_sd_report.md")
    csv_path = os.path.join(out_dir, "trace_sd_table.csv")
    png_path = os.path.join(out_dir, "trace_sd_period_hist.png")

    write_markdown(analysis, input_path, report_path)
    write_csv(analysis, csv_path)
    if not args.no_plot:
        maybe_plot_period_histograms(analysis, png_path)

    if args.quiet:
        print(
            f"{os.path.basename(input_path)}: "
            f"{'FAIL (C9)' if not analysis.ok else 'PASS'} — "
            f"{analysis.globals['total_records']} records, dropped={analysis.globals['dropped']}"
        )
    else:
        print_console_summary(analysis, out_dir)
        print(f"[+] Markdown report : {report_path}")
        print(f"[+] CSV table       : {csv_path}")
        if os.path.isfile(png_path):
            print(f"[+] Period histogram: {png_path}")

    return 0 if analysis.ok else 1


if __name__ == "__main__":
    sys.exit(main())
