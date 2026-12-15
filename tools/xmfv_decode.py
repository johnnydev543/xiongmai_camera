#!/usr/bin/env python3
"""Decode Xiongmai XMFV1001 obfuscated JSON (from libXmComm LibXmComm_Json_parseBuffer @0x21e98).
Byte k (k=1..n, after the 8-byte header) is rotated left by (k & 7)."""
import sys, os
def dec(b):
    assert b[:8] == b'XMFV1001', b[:8]
    out = bytearray(b[8:])
    for i in range(len(out)):
        k = (i + 1) & 7
        v = out[i]
        out[i] = ((v << k) | (v >> (8 - k))) & 0xff if k else v
    return bytes(out)
src, dst = sys.argv[1], sys.argv[2]
for f in sorted(os.listdir(src)):
    d = open(os.path.join(src, f), 'rb').read()
    if d[:8] == b'XMFV1001':
        open(os.path.join(dst, f), 'wb').write(dec(d))
