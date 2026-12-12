#!/usr/bin/env python3
"""Inventory FC_v01 blackbox flight logs (data/LOG_*.BIN)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from blackbox_log import HEADER_STRUCT, load, packet_counts  # noqa: E402

NAME = {0x01: "IMU_RAW", 0x02: "IMU_FILT", 0x03: "MAG_RAW", 0x04: "MAG_FILT",
        0x05: "BARO_RAW", 0x06: "BARO_FILT", 0x07: "ATT_QUAT", 0x08: "ATT_EULER",
        0x09: "POWER", 0x0A: "RC", 0x0B: "ALT"}


def main() -> int:
    data = Path(__file__).resolve().parents[1] / "data"
    files = sorted(data.glob("LOG_*.BIN"))
    if not files:
        print(f"no LOG_*.BIN in {data}")
        return 1
    for f in files:
        blob = load(f)
        magic, sid, board, boot, mask, pol, maxsz, ch, _ = HEADER_STRUCT.unpack_from(blob, 0)
        counts = packet_counts(blob)
        bname = board.split(b"\x00", 1)[0].decode("ascii", "replace")
        print(f"{f.name}  session={sid}  board={bname}  mask=0x{mask:04X}  "
              f"size={len(blob) // 1024}KB  policy={'STOP' if pol == 0 else 'CIRC'}")
        print("    ", {NAME.get(k, hex(k)): v for k, v in sorted(counts.items())})
    return 0


if __name__ == "__main__":
    sys.exit(main())
