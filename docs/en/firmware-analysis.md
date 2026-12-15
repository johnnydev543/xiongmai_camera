# Xiongmai IPC Firmware Reverse-Engineering Report

**Target firmware**: `General_IPC_GK7205V500_G5SF.Nat.dss.OnvifS.HIK_V1.10.T01.20260423_all.bin`
**Method**: firmware unpack → cramfs extraction → REA `rea` CLI commands + Ghidra 12.2 decompilation → analysis of C pseudocode
**Analysis date**: 2026-12-14

> Every conclusion in this report cites its pseudocode/string source. Decompilation was produced directly by the REA CLI (not the MCP):
> `rea decompile-all <bin> --provider ghidra --output <dir> --layout address`
> Artifacts are kept in the project's `stock/` (stock-firmware analysis) and `tools/` (scripts); see "Artifact inventory" at the end.

---

## 1. Firmware structure

The outer container is a ZIP archive holding 6 partitions, each wrapped as a **U-Boot legacy uImage** (64-byte header).
After the header is stripped, each payload is a **cramfs filesystem** (magic `0x28cd3d45`).
`InstallDesc` (JSON) defines the flashing order and compatibility information.

| File | Contents | Mount point |
|---|---|---|
| `u-boot.bin.img` | U-Boot bootloader | — |
| `u-boot.env.img` | U-Boot environment variables | — |
| `romfs-x.cramfs.img` | Root filesystem (busybox / lib / etc) | `/` |
| `user-x.cramfs.img` | **Main program `App` + driver .ko** | `/usr` |
| `web-x.cramfs.img` | Web UI (OCX plugin-based viewer) | `/mnt/web` |
| `custom-x.cramfs.img` | Product definitions / fonts / settings | `/mnt/custom` |

### Hardware / SDK (`custom/FirmwareInfo`)
- SoC: **GOKE GK7205V500** (ARM Cortex-A7, 32-bit), NOR Flash 16M / DDR2 64M
- Xiongmai SDK: V2.0.3.0, Sensor 83G40, ISP X45
- Network protocols: `NetIP` (= the DVRIP proprietary protocol), `HIK`, `SimpOnvif`
- AI: human-shape / face / vehicle detection + NPU (`user/res/gnn_*.bin`, `*.xmm` models)

### Unpacking commands (reproducible)
```bash
unzip <firmware>.bin -d fw_extract            # outer ZIP
dd if=X.cramfs.img of=X.payload bs=64 skip=1  # strip the 64-byte uImage header
python3 uncramfs.py X.payload <outdir>        # extract the cramfs (included in this folder)
```

---

## 2. The main program `App` (Xiongmai "Sofia")

- `/usr/bin/App`: 7.6 MB, **ELF 32-bit ARM, musl libc (`/lib/ld-musl-arm.so.1`), C++, stripped**
- Built by Jenkins: `XmBuilder_MANUAL_BUILD_IPC_GK7205V500/.../MainApplication/LINUX/MainApp.cpp`
- Startup chain: `rcS` → `XmServices_Mgr` (watchdog + MAC management) → `AppRun.sh` → `/usr/bin/App`
- Internal modules (recovered from source-path strings):
  - `srcv2/xmCmds_*.cpp`: DVRIP command handling (UserLogin, Config, DevManage, Upgrade, Monitor, AVTalk…)
  - `onvif/*.c`, `onvif/soap*.c`: ONVIF / gSOAP stack
  - RTSP server (`CRTSPServer`), FTP, HTTP (`http_srv.c`)
  - Cloud / P2P: `CXmCloud`, `CCloudUpgrade`, `CXmCloudShadowUpload` (XMEye)
  - TLS: mbedTLS/PolarSSL (`ssl_cli.c`/`ssl_srv.c`/`ssl_tls.c`), tinyxml

### Decompilation results
`rea decompile-all` (Ghidra 12.2) converted **all 13,189 functions of App** into C pseudocode
(0 failures / 548 external), in roughly 216 seconds. We also decompiled `upgrader` (318 functions) and
`XmServices_Mgr` (891 functions). Output is in `stock/decompiled/`.

---

## 3. Authentication and password mechanisms (with pseudocode sources)

### 3.1 Xiongmai password hash `FUN_0045ade4` (`stock/key_functions/App_0x45ade4.c`)
This is the well-known Xiongmai/DVRIP hashing scheme:
1. Compute the **MD5 (16 bytes)** of the input string (`FUN_0045abd0`)
2. Group the 16 bytes in pairs (8 groups), computing `(b[i] + b[i+1]) % 62` for each
3. Map each value to `0-9 / A-Z / a-z` → producing an **8-character** digest

```c
uVar4 = (abStack_2c[i+1] + abStack_2c[i]) % 0x3e;   // % 62
if (uVar4 < 10)        cVar5 = uVar4 + '0';          // 0-9
else if (uVar4-10<26)  cVar5 = uVar4 + '7';          // A-Z
else                   cVar5 = uVar4 + '=';          // a-z
```
→ The output is only 8 characters, each with 62 possible values, which is cryptographically weak (trivial to brute-force / collide), and the algorithm is public.

### 3.2 Master / random password derivation `FUN_000bf008` (`stock/key_functions/App_0xbf008.c`)
This is the account-maintenance / recovery routine that operates on the configuration tree `Users[i].{Name, Password, PasswordV2, Deraup}`.
It derives date/time-dependent recovery codes from **hardcoded constants + a device identifier** (the vendor's "master password" mechanism):

- **Sentinel value `tlJwpbo6`**: when the `Password` field equals this value, it indicates the "use a derived/random password" state;
  when the condition does not hold, this value is written back into `Password` to reset it.
- **Hardcoded constants (salts)**:
  - `"%02x%02X%c%02X%02X%x%sY2=d#9dK3"` → trailing salt **`Y2=d#9dK3`**
  - `"uH2%sDDk%s"` (wrapping `Name`/`Password`, then hashed and compared against the `Deraup` field)
  - A confusion-free character set **`abcdefhjkmnprstuwxy` + `2345678`** (excluding 0/1/l/o/i/q/v/z),
    used with device-related bytes (MAC/serial) to generate a short code
- Auto-expiry logic:
  - `"--new year, delete old password"`: delete the old password at year rollover
  - `"NVR no login for %d days, auto delete admin"`: auto-delete admin after N days without login
    (threshold of 1 day / 7 days, depending on the model flag 0x75/0x97)
  - `/mnt/mtd/Log/adpw`: backs up the admin password so it can be restored after a reset

→ **Anyone who knows these constants + the device identifier can reproduce the recovery code with a vendor tool — effectively a master-access channel**
(a known design shared across the Xiongmai product line).

---

## 4. Major security observations (all with sources)

### 4.1 [High] The NetIPTelnet debug command yields root arbitrary command execution `FUN_001bf0d0`
(`stock/key_functions/App_0x1bf0d0.c`)
This handles the `NetIPTelnet.Command` string, which is settable via DVRIP:
- A few known commands are special-cased (`cat /proc/kmsg`, `telnetd`, `sleep`, `upgrader`, `nct %s %d %d`,
  `cat /var/sofia.log`, `console`-type commands, etc.)
- **Everything else is simply handed to `system()`** (`App` runs as root):

```c
snprintf(&local_23c, 0x200, "%s", pcVar4);   // read NetIPTelnet.Command
...
else { system((char *)&local_23c); }         // execute arbitrary command as root
```
→ This includes starting `telnetd` (obtaining a root shell), effectively a remote command-execution channel;
   results are written to `/var/netiptelnetdebug.txt`. It does require passing DVRIP authentication, but the mechanism itself is extremely powerful.

### 4.2 [High] Password-free root auto-login on the serial console
`romfs/etc/inittab`:
```
::respawn:/sbin/getty -L ttyS000 115200 vt100 -n root -I "Auto login as root ..."
```
→ Physical UART access gives an unauthenticated root shell.

### 4.3 [High] A fixed root password hash is baked into the firmware
`romfs/etc/passwd` (`shadow` is empty):
```
root:$1$S3JiqYV5$l/h9MnwdISwWJxJszjx5E1:0:0:root:/:/bin/sh
```
→ Every device on the same firmware model shares this MD5-crypt hash; once cracked it affects the entire model.

### 4.4 [High] Firmware signature (Mx8Q) verification is conditional and bypassable `FUN_000c65c8` = `VerifyMx8QSign`
(`stock/key_functions/App_0xc65c8.c`)
- The RSA public key must be loaded from a file (the path is built from `/usr/bin/Squirrel/rs485/` + constants;
  the key-material decryption involves the string `"UpMx8Q"` / constants `0x9e39b5b2 0x69a0c8f2`)
- **If the public-key file does not exist** (`fopen` fails):
  - when ability `0x143` is 0 → it prints `"0v: VerifyMx8QSign, no pub, skip check Mx8Q"` and **returns 0 (success)**
  - otherwise it returns -1 (failure)
- Other error codes are -2v/-3v/-4 (length / key parsing / RSA verification failure)

And within `CUpgrader::onUpgrade` (`FUN_000c9f98`, `stock/key_functions/App_0xc9f98.c`):
- CRC can be skipped: `"CUpgrader::onUpgrade no need check CRC"` (flag +0x504)
- Mx8Q can be skipped: it reads InstallDesc's `Mx8QCheck` field, and when it is `"SkipCheck"` the check is skipped →
  `"CUpgrader::onUpgrade no need check Mx8Q"`
- `SupportFlashType` and `BuildTime` also support `"SkipCheck"` (`BuildTime` is the anti-downgrade check)

And the low-level flasher `upgrader` (`romfs/bin/upgrader`) **only performs a CRC32 integrity check**
(`LibXmComm_Crc_crc32`, `bad crc`), with **no RSA/signature verification strings whatsoever**.

→ **Conclusion: firmware integrity in practice relies only on an "optional" RSA signature + CRC32.**
   When no public key is configured, or the flag disables it, signature verification is silently skipped, creating a firmware-tampering risk.

### 4.5 [Medium] The weak home-grown password hash (see 3.1) and the vendor master-password mechanism (see 3.2)

---

## 5. Key-function reference table

| Function | Address / name | Evidence file |
|---|---|---|
| String equality comparison (std::string::compare) | `FUN_000171a4` | `App_0x171a4.c` |
| Xiongmai password hash (MD5→8char) | `FUN_0045ade4` | `App_0x45ade4.c` |
| Hash wrapper | `FUN_000b985c` | `App_0xb985c.c` |
| Master / random password derivation | `FUN_000bf008` | `App_0xbf008.c` |
| Login-result logging | `FUN_0008710c` | `App_0x8710c.c` |
| NetIPTelnet → system() RCE | `FUN_001bf0d0` | `App_0x1bf0d0.c` |
| TelnetDebugMode ability-flag handling | `FUN_0022c1b8` | `App_0x22c1b8.c` |
| Firmware signature verification VerifyMx8QSign | `FUN_000c65c8` | `App_0xc65c8.c` |
| Upgrade flow CUpgrader::onUpgrade | `FUN_000c9f98` | `App_0xc9f98.c` |

---

## 6. Artifact inventory (`stock/` and `tools/`)

| Path | Contents |
|---|---|
| `docs/en/firmware-analysis.md` | This report |
| `stock/rootfs/{romfs,user,web,custom}/` | The fully unpacked filesystem (19 MB) |
| `stock/images/*.payload`, `stock/images/InstallDesc` | Header-stripped cramfs images and the install descriptor |
| `stock/decompiled/App/functions/*.c` | C pseudocode for all 13,189 App functions (119 MB) + `decompile-index.json` |
| `stock/decompiled/upgrader/`, `stock/decompiled/XmServices_Mgr/` | Decompilation of the other two programs |
| `stock/key_functions/App_*.c` | Pseudocode for the key functions cited in this report |
| `tools/uncramfs.py` | cramfs extraction script (used when macOS has no cramfs tooling) |

---

## 7. Notes
- The REA **MCP server failed to start** this time, so all decompilation was instead run directly via **`rea` CLI commands**
  (Ghidra 12.2, `GHIDRA_INSTALL_DIR=/Users/johnny/Applications/ghidra_12.2_PUBLIC`).
  If interactive MCP tools are needed, restart the Claude app and run `rea doctor`.
- The pseudocode is Ghidra decompiler output, not original source; addresses use the default space's lowercase `0x` hexadecimal.
- This analysis is solely for security research and educational purposes on the user's own firmware.
