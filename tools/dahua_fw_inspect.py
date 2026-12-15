#!/usr/bin/env python3
"""Inspect a Dahua IPC firmware .bin (V3.x era).

Usage: python3 tools/dahua_fw_inspect.py <firmware.bin> [outdir]

- A file starting with b"DH\\x03\\x04" is a ZIP whose local-header magic was
  changed from "PK" to "DH". It is patched back and extracted to outdir.
- A file starting with b"SS\\x01\\x01" is Dahua's encrypted image container:
  4-byte magic, 32-byte digest, zero padding to 0x40, then ciphertext.
  The script prints the header and the entropy profile. It cannot decrypt it.
"""
import collections
import io
import math
import sys
import zipfile
from pathlib import Path


def entropy(b: bytes) -> float:
    if not b:
        return 0.0
    n = len(b)
    return -sum(v / n * math.log2(v / n) for v in collections.Counter(b).values())


MAGICS = {
    "uImage": b"\x27\x05\x19\x56",
    "squashfs": b"hsqs",
    "dtb": b"\xd0\x0d\xfe\xed",
    "ubi": b"UBI#",
    "xz": b"\xfd7zXZ",
}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    d = src.read_bytes()
    print(f"{src.name}: {len(d)} bytes, magic {d[:4]!r}")

    if d[:4] == b"DH\x03\x04":
        z = zipfile.ZipFile(io.BytesIO(b"PK" + d[2:]))
        for i in z.infolist():
            print(f"  {i.filename:40s} {i.file_size:>10d}")
        if out:
            out.mkdir(parents=True, exist_ok=True)
            z.extractall(out)
            print(f"  extracted to {out}")
        return 0

    if d[:2] == b"SS":
        print(f"  SS container, version bytes {d[2:4].hex()}")
        print(f"  digest[32]  {d[4:36].hex()}")
        print(f"  padding zero: {d[36:64] == bytes(28)}")
        print(f"  body length mod 16: {(len(d) - 64) % 16} (non-zero: not plain AES-CBC/ECB blocks)")
        body = d[64:]
        step = max(len(body) // 8, 1)
        prof = [round(entropy(body[o:o + 65536]), 4)
                for o in range(0, len(body) - 65536 + 1, step)]
        print(f"  entropy profile (bits/byte, 64 KiB windows): {prof}")
        for k, m in MAGICS.items():
            print(f"  {k:9s} signatures in body: {body.count(m)}")
        print("  -> payload is encrypted; key is not in the package")
        return 0

    print("  unknown container")
    return 1


if __name__ == "__main__":
    sys.exit(main())
