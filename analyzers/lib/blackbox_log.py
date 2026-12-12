#!/usr/bin/env python3
"""
blackbox_log.py - single source of truth for the FC_v01 blackbox (LOG_xxxx.BIN) format.

Every analyzer that reads a flight log must import this module instead of
re-declaring the header struct or the packet-size table. The packet map covers
ALL packet types (0x01-0x0B); unknown types are skipped by their true size so a
payload byte can never be mistaken for a type id and desynchronise the stream.

Layout (little endian):
  512 B  file header  : magic "FCLG", version, board name, stream mask, ...
  1 B    packet type
  N B    payload (per PACKET_SIZES)
  0x00 padding       : skip to the next 512-byte sector
"""
from __future__ import annotations

import struct
from pathlib import Path

HEADER_STRUCT = struct.Struct("<4sH24sIHBII467s")
HEADER_SIZE = 512

# One entry per packet type. 0x0A/0x0B (RC / ALT) MUST be present; omitting
# them shifts every following packet by one byte.
PACKET_SIZES = {
    0x01: 31,  # IMU raw    (ts, gyro xyz, accel xyz)
    0x02: 31,  # IMU filtered
    0x03: 19,  # MAG raw
    0x04: 19,  # MAG filtered
    0x05: 8,   # BARO raw
    0x06: 8,   # BARO filtered
    0x07: 23,  # ATT_QUAT
    0x08: 19,  # ATT_EULER
    0x09: 23,  # POWER
    0x0A: 31,  # RC
    0x0B: 19,  # ALT
}

IMU_RAW = 0x01
IMU_FILT = 0x02


def load(path) -> bytes:
    return Path(path).read_bytes()


def header(blob: bytes) -> dict:
    magic, ver, board, mask, *rest = HEADER_STRUCT.unpack_from(blob, 0)
    return {
        "magic": magic.decode("ascii", "replace"),
        "version": ver,
        "board": board.split(b"\x00", 1)[0].decode("ascii", "replace"),
        "mask": mask,
    }


def iter_packets(blob: bytes):
    """Yield (type, payload) for every valid packet; skip 0x00 sector padding."""
    i, n = HEADER_SIZE, len(blob)
    while i < n:
        t = blob[i]
        if t == 0:
            i = ((i + 511) // 512) * 512
            continue
        size = PACKET_SIZES.get(t)
        if size is None:
            i += 1
            continue
        yield t, blob[i + 1:i + 1 + size]
        i += 1 + size


def packet_counts(blob: bytes) -> dict:
    counts = {}
    for t, _ in iter_packets(blob):
        counts[t] = counts.get(t, 0) + 1
    return counts


def parse_imu(path):
    """Return {0x01: (N,7) float64, 0x02: (N,7) float64} for the IMU streams."""
    import numpy as np

    streams = {}
    for t, payload in iter_packets(load(path)):
        if t in (IMU_RAW, IMU_FILT):
            streams.setdefault(t, []).append(struct.unpack("<I3xffffff", payload))
    return {k: np.asarray(v, dtype=np.float64) for k, v in streams.items()}
