# Dahua DH-IPC-HFW2643M-A-IL2: OpenIPC feasibility

*繁體中文: [大華_HFW2643M_OpenIPC可行性.md](../zh/大華_HFW2643M_OpenIPC可行性.md)*

> Security research and education on the author's own device only. Analysis date: 2026-12-15.

## Summary

| Question | Answer | Basis |
|---|---|---|
| SoC | **SigmaStar SSC378Q** (Infinity6C family) | The camera's `getSystemInfo` returns `processor=SSC378Q` (on the device) |
| Firmware platform | **Kant**, the same `V3.120.0000000.21.R` (2026-05-14) as stock | `updateSerial=IPC-HFW2633M-A-IL` maps to the `IPC-HX2XXX-Kant` firmware |
| Sensor | **SC530AI** (inferred) | hwid field 4 is `C8`; randomcpu's hwid mapping |
| Is the firmware encrypted? | **No**, the whole package is plaintext uImages; only the outer OTA is signed | unpacked and verified here (see §6) |
| Secure Boot | **Likely not enforced:** the IPL only mentions Authenticate / CRC, with no visible mandatory RSA check | IPL strings `Verify CRC32`, `Authenticate image` — see §6 |
| Does OpenIPC support Infinity6C? | **Yes**, majestic streaming works | `br-ext-chip-sigmastar`: majestic is enabled in `ssc378qe`, `ssc377` and the other defconfigs |
| Does OpenIPC have an SC530AI driver? | **Not on Infinity6C** (it has one on GK7205V500 / Goke), but the stock firmware ships a portable module | `sigmastar-osdrv-infinity6c` has no SC530AI; stock ships `sc530ai_MIPI.ko` + IQ (see §6) |
| Flash it now? | **One step is missing:** port the SC530AI driver and IQ to OpenIPC; all the material for the port is in the stock firmware | see §4, §6 |

> The previous version of this report guessed Axera AX620E. That was wrong. The guess came from the international siblings of this model (Monet / Hugo platforms), and this China-market unit runs a different platform.

## 1. Device facts

From `http://<camera-ip>/cgi-bin/magicBox.cgi?action=getSystemInfo` (serial number omitted):

```
deviceType=DH-IPC-HFW2643M-A-IL2
hardwareVersion=1.00
processor=SSC378Q
updateSerial=IPC-HFW2633M-A-IL
updateSerialCloudUpgrade=IPC-HFW2633M-A-IL:01:02:13:C8:62:00:01:10:01:00:00:4B0:00:00:00:00:00:01:00:00:100
```

- **Model mapping:** `updateSerial` is the model that upgrades are matched against. To the firmware, this camera is an **IPC-HFW2633M-A-IL**.
- **hwid fields:**
  - Field 4, `C8`, is the sensor code. randomcpu maps it to SC530AI.
  - Field 12, `4B0` = 1200 MHz, is the CPU clock; other models show `3E8` = 1000 MHz.
  - The last field, `100`, is 256 MiB of RAM.
  - Field 5 is a board code, not a platform code. Both units run the Kant platform, but this one shows `62` and the 2443M-A-IL2 shows `66`. The previous report treated it as a platform code, which was wrong.

## 2. Matching stock firmware

**File:** `General_IPC-HX2XXX-Kant_MultiLang_PN_V3.120.0000000.21.R.260514.bin` ([firmware page](https://dahua.randomcpu.com/firmware/general-ipc-hx2xxx-kant-multilang-pn-v3.120.0000000.21.r.260514.bin/))

- 46.5 MB, SHA-256 `7cac2fca263ce9a84f771edb106a62be373dc80f827a7fc7c6afdc43e3bf3629`
- Same version and build date as the camera
- Accepted hwids (4): IPC-HFW2633M-A-IL, IPC-HFW3633M-AS-IL, IPC-HUM7233M-LED-GHYK, IPC-HUM8233MP-LED-GHYK
- randomcpu's parse: SigmaStar Infinity6C, arm, **Linux 5.10.61**, **Signed, not encrypted**
- The only public mirror is archive.org (uploaded by ENS Security); Dahua's official index does not carry it

Image layout inside the firmware (randomcpu's parse):

| Name | Start | End | Size | Image |
|---|---|---|---|---|
| ipl | 0x140000 | 0x1a0000 | 384 KB | `IPL.bin.img` |
| ipl_cust | 0x1a0000 | 0x200000 | 384 KB | `IPL_CUST.bin.img` |
| bootloader | 0x200000 | 0x300000 | 1 MB | `dhboot.bin.img` |
| dtb | 0x1c00000 | 0x1d00000 | 1 MB | `dhdtb.bin.img` |
| kernel | 0x1e00000 | 0x2100000 | 3 MB | `kernel.img` |
| web | 0x2100000 | 0x2b00000 | … | … |

The offsets go past 32 MB and the IPL starts at 0x140000, so this is **likely SPI NAND**. OpenIPC's `ssc378qe_lite` targets 8 MB NOR by default, so the flash partitioning needs separate work.

## 3. OpenIPC's Infinity6C support (2026-12-15)

- **defconfigs:** `ssc377`, `ssc377d`, `ssc377de`, `ssc377qe`, `ssc378de`, `ssc378qe` (lite, plus some ultimate). **There is no config named exactly `ssc378q`.** The closest is `ssc378qe`. The difference between Q and QE is not yet verified; `ipctool` can tell.
- **kernel:** 5.10.61, the same as stock, which makes the stock DTB and driver parameters easier to compare.
- **majestic:** included, so RTSP and web video work.
- **sensors:** no SC530AI. SigmaStar sensor support is a kernel module plus an IQ file (`/etc/sensors/<sensor>.bin`). Video needs an SC530AI driver and IQ file to be added.

## 4. What is missing

| Item | Status | How to resolve |
|---|---|---|
| SC530AI driver and IQ on Infinity6C | not in OpenIPC, **but present in the stock firmware** | Rewrite the register sequence bound in the stock `sc530ai_MIPI.ko` and its IQ parameters into OpenIPC's `sigmastar-osdrv-infinity6c` sensor-bin format; or contribute it upstream |
| Secure Boot | **likely not enforced** (pending a UART check) | See §6; a UART log finally shows whether the U-Boot console is blocked |
| GPIOs: IR LED, white light | **found** | See §6: IR = GPIO13, white = GPIO14, active high |
| IR-cut (ICR) pin | not in the DTB; driven by the app | Recover it from `sonia` and `icr_para.bin` when needed |
| Flash type and layout | **confirmed:** SPI NAND, partition table in §6 | — |
| U-Boot console / flashing path | unknown | UART; OpenIPC documents a SigmaStar TFTP flashing procedure |

## 6. Kant firmware teardown (confirmed)

After downloading `General_IPC-HX2XXX-Kant_…V3.120.0000000.21.R.260514.bin` (SHA-256 `7cac2fca…3629`, matching the database), it was unpacked with [`tools/dahua_fw_inspect.py`](../../tools/dahua_fw_inspect.py). All 12 members are **plaintext uImages**, with no encryption — unlike the international Monet (`SS`-encrypted).

### Partitions and images

- Flash is **SPI NAND** (IPL strings `SPINAND=1 CHIP=infinity6c`, `QFN128 ESMT 2Gb DDR3`), with 256 MB of DDR.
- Boot chain: `IPL → IPL_CUST → dhboot (U-Boot) → kernel`, all in SigmaStar's native format.
- The kernel is **Linux 5.10.61**; the rootfs is **squashfs + xz**.
- The bootargs mtd layout (nand0, ~128 MB total):

  ```
  mini-Boot 1280K / U-Boot 1792K / smc 1M / dgs 1M / hwid 768K / syslog 7M /
  config 7M / backup 7M / updateflag 1M / dtb 1M / backdtb 1M / Kernel 3M /
  web 10M / romfs 41M / backkernel 3M / backromfs 41M
  ```

  There is A/B redundancy (backdtb / backkernel / backromfs), so a flash can keep a fallback copy.

### Secure Boot (first read: not enforced)

- The IPL strings are only `-Authenticate image`, `Verify CRC32 Header failed!`, `Verify CRC32 failed!`, `Checksum OK/NG` — this looks like a **CRC integrity check**, not an enforced signature check.
- After the IPL image body (`size` field `0x9a90`) comes low-entropy padding (2.6 bits/byte) and `0xff`, with **no appended RSA signature block** (Monet's `sign.img` is 256 bytes; the Kant `sign.img` is only 128 bytes and belongs to the outer OTA, not the boot ROM).
- This resembles the "bypassable signature check" conclusion on the Xiongmai G5SF, but a **UART log is the final word** on whether the boot ROM enforces an eFuse public key. Until the boot log is seen, treat it as "probably flashable, not yet proven".

### Lamp GPIOs (from the DTB `lampinfo`)

`lamp<n> = <type, gpio, active_level>`. Comparison across models in the same DTB:

| Model (hwid) | lamp0 | lamp1 | Meaning |
|---|---|---|---|
| HUM7233M-LED / HUM8233MP-LED | `00 0d 01` | `01 0e 01` | Dual: IR=GPIO13, white=GPIO14 |
| **IPC-HFW2633M-A-IL (your mapped model)** | `01 0e 01` | — | The firmware binds a single lamp on **GPIO14**, active high |

- So the **IR LED = GPIO13 and the white LED = GPIO14, both active high.**
- Note: your physical unit is `-IL2` (smart dual light), but the firmware treats it as `-IL` (single lamp, GPIO14 only). How many LEDs the real unit lights and on which pins **must be confirmed by UART / bench test before flashing**; the DTB gives the candidate pins 13 and 14.
- IR-cut (day/night ICR) is not in the DTB `lampinfo`; it is driven by `/usr/bin/sonia` with `data/2Acfg/SSC37X_SC530AI_IPC-HFW2633M-A-IL/icr_para.bin`.

### SC530AI sensor (complete porting material)

The stock firmware carries the full sensor support for this exact camera, which is the most important and hardest part of an OpenIPC port:

- Core driver: `fs_user-x/lib/modules/sc530ai_MIPI.ko` (SigmaStar `mi_sensor` interface).
- ISP 2A tuning: `fs_user-x/data/2Acfg/SSC37X_SC530AI_IPC-HFW2633M-A-IL/`, with `isp_para.bin`, `ae_esAe_para.bin`, `awb_wgt_para.bin`, `icr_para.bin` (header `ssc37x`, dated 2026-01-28).
- There are also `.ko` modules for several sibling sensors (sc533hai, sc431hai, sc430ai, sc835hai, sc830ai, sc223AP, SC200ai…) that can serve as porting templates.

Rewriting this `.ko`'s register init sequence and the IQ parameters into OpenIPC's `sigmastar-osdrv-infinity6c` sensor-bin / ini format is what makes majestic produce an image.

## 5. Monet firmware analysis (kept for reference)

We first analysed the Monet firmware of the international 2643M-A-IL4, `DH_IPC-HX2XXX-HB-Chou-Monet_MultiLang_PN_V3.120.0000000.16.R.260921.zip` (from Dahua's server, SHA-256 `cfde6962…38ba3a`). It is a **different platform** from this camera; the results are kept here for comparison:

- **Main image:** an `SS\x01\x01` encrypted container.
  - The layout is a 4-byte magic and a 32-byte digest, padded to 0x40, then ciphertext.
  - Entropy is ≈ 7.997, and the body length mod 16 is 2.
  - There are no uImage, squashfs or DTB signatures.
- **`web-x.squashfs.bin`:** a ZIP with its magic changed from `PK` to `DH`. It holds `Install`, `check.img` (the hwid list), a 256-byte `sign.img`, and the web squashfs.
- **Tool:** [`tools/dahua_fw_inspect.py`](../../tools/dahua_fw_inspect.py) reproduces the above.

## Sources

- The camera's own `magicBox.cgi?action=getSystemInfo` (provided by the user)
- [IPC-HFW2633M-A-IL device page (randomcpu)](https://dahua.randomcpu.com/device/ipc-hfw2633m-a-il/)
- [Kant V3.120.0000000.21.R firmware page](https://dahua.randomcpu.com/firmware/general-ipc-hx2xxx-kant-multilang-pn-v3.120.0000000.21.r.260514.bin/)
- [Monet V3.120.0000000.16.R firmware page](https://dahua.randomcpu.com/firmware/dh-ipc-hx2xxx-hb-chou-monet-multilang-pn-v3.120.0000000.16.r.260921.zip/)
- [OpenIPC/firmware](https://github.com/OpenIPC/firmware) (`br-ext-chip-sigmastar/`, `general/package/sigmastar-osdrv-infinity6c/`)
- [OpenIPC/ipctool](https://github.com/OpenIPC/ipctool) (SC530AI chip ID `8e39`)
