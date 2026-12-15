# Xiongmai IVG-G5SF IP-Camera Firmware — Reverse-Engineering Notes

*繁體中文版：[README.zh.md](README.zh.md)*

Reverse-engineering notes for a **Xiongmai IVG-G5SF** IP camera (GOKE **GK7205V500**, ARM32, Sony **SC401AI** sensor). Covers two firmwares on the same hardware:

- **Stock Xiongmai** — `firmware/General_IPC_GK7205V500_G5SF.Nat.dss.OnvifS.HIK_V1.10.T01.20260423_all.bin`, the XM "Sofia" application stack.
- **OpenIPC** — `firmware/000889S3_OpenIPC_IPC_GK7205V500_G5SF.bin`, the 2.6.12.x lite build actually flashed onto the device (Buildroot + squashfs + majestic).

The practical payoff is a **hardware-verified fix** for IR-cut / day-night switching, which breaks when this board is flashed with OpenIPC. See [docs/en/openipc-ir-control-analysis.md](docs/en/openipc-ir-control-analysis.md).

> For security research and educational use on the author's own device only.

## Highlights

- **IR-cut / day-night fix for OpenIPC (verified live).** OpenIPC ships no `/etc/majestic.yaml` and an empty overlay, so majestic falls back to built-in defaults that carry no G5SF GPIO pins — IR-cut, IR LED and day/night stop working. Fix: append `nightMode.lightMonitor: true` + `irCutPin1: 8` / `irCutPin2: 9` / `backlightPin: 16` / `irLightPwmChannel: pwm1` (the IR lamp is PWM-driven) to `/etc/majestic.yaml` and restart majestic. On this SC401AI the default auto trigger may not switch at nightfall even in full darkness — a gain-based `autoNightGain` fixes that. Full root-cause walkthrough (static + on-hardware, eyeball-confirmed 2026-12-15) in [openipc-ir-control-analysis.md](docs/en/openipc-ir-control-analysis.md).
- **Stock-firmware security findings.** Passwordless UART root, hardcoded root hash in `/etc/passwd`, a `system()` root RCE reachable via NetIPTelnet, the master/random-password derivation scheme, a **bypassable firmware signature check**, and a CRC-only low-level upgrader. See [firmware-analysis.md](docs/en/firmware-analysis.md).
- **DVRIP protocol map.** All 76 `OP*` commands of the DVRIP protocol (TCP 34567) classified to their handler functions/classes. See [dvrip-command-dispatch.md](docs/en/dvrip-command-dispatch.md).
- **Upstream-ready pin patch.** A GPIO-table row and regenerated `ircut-pads.js` to contribute the G5SF pins to `OpenIPC/wiki` and `OpenIPC/majestic-webui`. See [openipc-g5sf-webui-pinmap-patch.md](docs/en/openipc-g5sf-webui-pinmap-patch.md).

## Reports

Every report exists in English (`docs/en/`) and Traditional Chinese (`docs/zh/`).

| Topic | English | 繁體中文 |
|---|---|---|
| Stock firmware analysis (structure, passwords, RCE, signature, upgrader) | [firmware-analysis.md](docs/en/firmware-analysis.md) | [韌體解析報告.md](docs/zh/韌體解析報告.md) |
| DVRIP command dispatch (76 `OP*` → handlers) | [dvrip-command-dispatch.md](docs/en/dvrip-command-dispatch.md) | [DVRIP指令分派分析.md](docs/zh/DVRIP指令分派分析.md) |
| OpenIPC IR / day-night control — root cause & fix | [openipc-ir-control-analysis.md](docs/en/openipc-ir-control-analysis.md) | [OpenIPC_紅外線控制分析.md](docs/zh/OpenIPC_紅外線控制分析.md) |
| OpenIPC IR on-hardware verification checklist | [openipc-ir-verification-checklist.md](docs/en/openipc-ir-verification-checklist.md) | [OpenIPC_紅外線驗證清單.md](docs/zh/OpenIPC_紅外線驗證清單.md) |
| OpenIPC G5SF WebUI pinmap patch (upstream) | [openipc-g5sf-webui-pinmap-patch.md](docs/en/openipc-g5sf-webui-pinmap-patch.md) | [OpenIPC_G5SF_webui_pinmap_patch.md](docs/zh/OpenIPC_G5SF_webui_pinmap_patch.md) |
| OpenIPC fork / self-maintenance guide | [openipc-fork-maintenance-guide.md](docs/en/openipc-fork-maintenance-guide.md) | [OpenIPC_fork_自維護指南.md](docs/zh/OpenIPC_fork_自維護指南.md) |
| Dahua HFW2643M-A-IL2 (SigmaStar SSC378Q): OpenIPC feasibility | [dahua-hfw2643m-openipc-feasibility.md](docs/en/dahua-hfw2643m-openipc-feasibility.md) | [大華_HFW2643M_OpenIPC可行性.md](docs/zh/大華_HFW2643M_OpenIPC可行性.md) |

## Repository layout

```
.
├── docs/en/   analysis reports (English)
├── docs/zh/   analysis reports (Traditional Chinese)
├── tools/     extraction / decode scripts
└── stock/     dvrip_op_to_function.csv (DVRIP command → handler table)
```

### `tools/`

All take paths as `argv` arguments; no hardcoded paths.

| Script | Purpose |
|---|---|
| [uncramfs.py](tools/uncramfs.py) | Extract a cramfs image (for macOS, which lacks cramfs tools): `python3 tools/uncramfs.py <img> <outdir>` |
| [xmfv_decode.py](tools/xmfv_decode.py) | Decode XMFV1001-obfuscated JSON (`/usr/jsons/*.json`): `python3 tools/xmfv_decode.py <src_dir> <dst_dir>` |
| [dahua_fw_inspect.py](tools/dahua_fw_inspect.py) | Inspect Dahua V3 firmware: restore a `DH`-magic ZIP and extract it, or profile the `SS` encrypted container: `python3 tools/dahua_fw_inspect.py <fw.bin> [outdir]` |

### Not included in this repository

To keep the repo small and avoid redistributing proprietary code, these are `.gitignore`d. They live only on the author's machine and are **regenerable** — the reports explain how:

- **Firmware images** (`firmware/*.bin`) — available from the device / the OpenIPC/xmupdates mirror.
- **Dahua firmware and unpacked files** (`dahua/firmware/`, `dahua/extract/`) — re-downloadable from Dahua's own server; URLs are in the report.
- **Decompiled pseudocode** (`stock/decompiled/`, `openipc/decompiled_majestic/`) — regenerate with `rea decompile-all <bin> --provider ghidra` (Ghidra 12.2).
- **Extracted filesystems** (`stock/rootfs/`, `stock/images/`, `openipc/rootfs/`, `openipc/rootfs.sqfs`, `openipc/zip/`).
- **Reverse-engineered stock-`App` pseudocode and decoded config** (`stock/key_functions/*.c`, `stock/jsons_dec/*.json`) — derived from Xiongmai's proprietary binary; the reports already quote the relevant snippets inline, and `tools/xmfv_decode.py` reproduces the decoded JSON.
- **Upstream `OpenIPC/majestic-webui` source** (`openipc/majestic-webui-src/`) — clone it from upstream.

> Note: `majestic` itself is a **closed-source** binary (Prosperity license); its pinmux/pad logic was only analyzed, never redistributed here. The actionable, source-available levers are the MIT-licensed `firmware` / `majestic-webui` / `wiki` projects.

## Provenance

Target = Xiongmai IVG-G5SF, XM device ID **000889S3**, hardware string `IPC_GK7205V500_G5SF`. The stock `_all.bin` (SHA256 `e58a1b8a63c5b23b36ab0f1cd590cfd80a5240af74a6b16d59ab7d40b39bde73`) is **byte-identical** to the official XM stock image mirrored at OpenIPC/xmupdates — confirmed **genuine Xiongmai stock**, not OpenIPC firmware.
