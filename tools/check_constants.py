#!/usr/bin/env python3
"""Machine gate (m421 K3): duplicated shm/protocol copies must keep ABI constants.

Covers the 7 shm.rs copies (5 plugins + 2 SDK templates) and the 4 protocol.rs
SDK template copies. Exits 1 with a per-file diff message on drift.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EXPECTED_SHM = {
    "HEADER_BYTES": 32,
    "MAGIC": b"RPXIMG01",
    "MAX_PIXEL_BYTES": 1 << 30,
}
EXPECTED_MAX_FRAME = 16 * 1024 * 1024


def check() -> list[str]:
    errors: list[str] = []
    shm_files = sorted(
        [p for p in ROOT.glob("plugins/*/src/shm.rs")]
        + [p for p in ROOT.glob("sdk/templates/*/src/shm.rs")]
    )
    if len(shm_files) != 7:
        errors.append(f"expected 7 shm.rs copies, found {len(shm_files)}")
    for p in shm_files:
        text = p.read_text(encoding="utf-8")
        rel = p.relative_to(ROOT)
        m = re.search(r"const HEADER_BYTES:\s*usize\s*=\s*(\d+)", text)
        if not m or int(m.group(1)) != EXPECTED_SHM["HEADER_BYTES"]:
            errors.append(f"{rel}: HEADER_BYTES must be {EXPECTED_SHM['HEADER_BYTES']}")
        if b' MAGIC: &[u8; 8] = b"RPXIMG01"' not in text.encode("utf-8"):
            errors.append(f'{rel}: MAGIC must be b"RPXIMG01"')
        cap = re.search(r"const MAX_PIXEL_BYTES:\s*u64\s*=\s*1\s*<<\s*(\d+)", text)
        if cap:
            if 1 << int(cap.group(1)) != EXPECTED_SHM["MAX_PIXEL_BYTES"]:
                errors.append(f"{rel}: MAX_PIXEL_BYTES must be 1 << 30")
        elif "header.len > 1 << 30" not in text:
            errors.append(f"{rel}: missing 1 GiB MAX_PIXEL_BYTES guard")

    proto_files = sorted(ROOT.glob("sdk/templates/*/src/protocol.rs"))
    if len(proto_files) != 4:
        errors.append(f"expected 4 protocol.rs copies, found {len(proto_files)}")
    for p in proto_files:
        text = p.read_text(encoding="utf-8")
        m = re.search(r"const MAX_FRAME:\s*usize\s*=\s*([\d*\s]+);", text)
        value = eval(m.group(1), {"__builtins__": {}}) if m else None
        if value != EXPECTED_MAX_FRAME:
            errors.append(f"{p.relative_to(ROOT)}: MAX_FRAME must be 16 * 1024 * 1024")
    return errors


def main() -> int:
    errors = check()
    for e in errors:
        print(f"[FAIL] {e}", file=sys.stderr)
    if errors:
        return 1
    print("[OK] shm.rs (7) and protocol.rs (4) ABI constants match")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
