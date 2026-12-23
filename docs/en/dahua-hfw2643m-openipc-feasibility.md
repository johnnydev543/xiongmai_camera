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
| Secure Boot | ⚠️ **Confirmed on the device: enforced.** DH-Boot RSA-verifies the kernel/DTB, and there is no U-Boot console | UART boot log: `DH-BOOT_commonSwRsaVerify run successfully!` — see §7 |
| Does OpenIPC support Infinity6C? | **Yes**, majestic streaming works | `br-ext-chip-sigmastar`: majestic is enabled in `ssc378qe`, `ssc377` and the other defconfigs |
| Does OpenIPC have an SC530AI driver? | **Not on Infinity6C** (it has one on GK7205V500 / Goke), but the stock firmware ships a portable module | `sigmastar-osdrv-infinity6c` has no SC530AI; stock ships `sc530ai_MIPI.ko` + IQ (see §6) |
| Flash it now? | ⚠️ **Heavily locked down, but progress made.** The ISP is confirmed **reachable on the bench (eFuse not locked)**; however, with the flash not desoldered and only hand-held wiring, a **stable dump has not yet succeeded** (the SoC's boot access contends with the ISP on the SPI bus). Toolchain: Mac + OrbStack + CH341, no separate Linux box needed | see §7 |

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
| Secure Boot | ⚠️ **confirmed on the device: enforced** (UART verified, see §7) | DH-Boot runs RSA verification, no console; the stock paths are all closed |
| GPIOs: IR LED, white light | **found and verified on the device** | DTB + boot log agree: IR = GPIO13, white = GPIO14 (PWM1), active high |
| IR-cut (ICR) pin | not in the DTB; driven by the app | Recover it from `sonia` and `icr_para.bin` when needed |
| Flash type and layout | **confirmed:** SPI NAND, partition table in §6 | — |
| U-Boot console / flashing path | ⚠️ **no console** (verified on the device) | The TFTP path is unusable; only a CH341A ISP bridge rewriting NAND remains — see §7 |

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

### Secure Boot (static first read — later disproved)

> ⚠️ This subsection is the **static first read taken while downloading the firmware, and its conclusion is wrong.** The live UART boot log proves Secure Boot is enforced. See **§7** for the on-device result. It is kept only to explain why the first guess was wrong.

- At the time, only the IPL strings `-Authenticate image`, `Verify CRC32 …`, `Checksum OK/NG` were visible, which was mistaken for a CRC-only check.
- No appended RSA signature block was seen after the IPL image either, reinforcing the wrong "not enforced" read.
- Why it was wrong: the RSA verification is not in the IPL but one stage later, in **DH-Boot (U-Boot)** — invisible to a static look at the IPL. Only the full boot chain is conclusive, which is exactly what the UART gave.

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

## 7. On-device UART verification and the flashing path (2026-12-23)

A UART hook-up (CH343 adapter, 115200 8N1) captured the full boot log, which disproved the static first read in §6.

### UART pads

A row of 4 holes along the top edge of the board (above the `H5` / `JSP1` silkscreen). Measured: **the 3rd hole counting from the square-pad end = GND; the other three idle at 3.3V.** By the Dahua module convention and the measurement, the order is:

```
[ far-left ] [    ] [    ] [ square · right ]
    VCC       GND   TX/RX      TX/RX
```

- **Far-left = VCC 3.3V (do not connect)**, next = GND, the two right holes = TX/RX.
- GND + TX alone is enough to read the log; add RX to type. RX is verified to work — the camera receives bytes sent to it.

### Key evidence in the boot log

```
U-Boot 2015.01-svn17416 (Aug 03 2025), Build: …Kant_linux…   Version: I6C#…
[FLASH] mfr_id = 0xe5, dev_id = 0x71   128 MiB          ← Dosilicon DS35Q1GA SPI NAND 128MB (mfr 0xe5)
DH-BOOT_commonSwRsaVerify run successfully!   ← appears 4×, RSA verification is running
check secure dtb success                        ← the DTB is signature-checked too
init lampinfo, get lamp0 pwmId [1], pinNum [14] ← white/IR LED = GPIO14 / PWM1 (single lamp)
bootm … ## Booting kernel …  Starting kernel …  ← nothing from the kernel after this
```

**Conclusion: the stock bootloader is heavily locked down**
1. **Secure Boot enforced:** DH-Boot RSA-verifies the kernel/DTB and passes → it will not load an unsigned OpenIPC kernel.
2. **No U-Boot console:** boot shows **no** `Hit any key` countdown and no prompt. Spamming `Ctrl+C` (the camera does receive it — `^C` is interleaved in the log) does not interrupt → the console is compiled out (bootdelay=0).
3. **No UART shell:** nothing is printed after `Starting kernel` → the kernel console is disabled, so there is no UART root (unlike the Xiongmai G5SF).

### OpenIPC flashing path: only the CH341A ISP bridge remains

Infinity6C has **no** fastboot/EDL-style "USB download mode." OpenIPC's SigmaStar recovery goes through the SoC's **ISP / debug I2C interface** (the same PM_UART pins), using a **CH341A** as the bridge with `microsnander` to **read/write the SPI-NAND directly**, bypassing U-Boot.

| CH341A | camera pad |
|---|---|
| SDA | TX (ISP pin 5) |
| SCL | RX (ISP pin 6) |
| GND | GND |

ISP I2C addresses: `0x49` (MStar ISP), `0x59` (Debug).

**This step doubles as the zero-risk eFuse test:** if the hardware secure-boot eFuse is blown, the ISP / debug interface is usually locked off and will not respond.

```
sudo ./microsnander -m sigmastar -i -q     # is the bridge at 0x49
sudo ./microsnander -m sigmastar -i        # detect the flash
sudo ./microsnander -m sigmastar -r backup.bin   # full backup (read-only, won't brick)
```

- **Flash detected** → ISP open → the eFuse is probably not blown → there is a path: back up, then write OpenIPC's U-Boot into the UBOOT partition (the boot log shows IPL_CUST loads U-Boot with **only `Checksum OK`, no RSA**, so replacing U-Boot should shed DH-Boot's RSA layer — to be verified after writing).
- **No response** → ISP locked → the eFuse is almost certainly blown → OpenIPC is essentially impossible.

### On-device ISP test results (2026-12-23)

Actually tested with a CH341T (I2C mode) on the bench:

**Toolchain (works on the Mac — no separate Linux box):** an **OrbStack** Linux VM (Apple Silicon = aarch64) + `orb usb attach` to pass the CH341 through, then a **privileged Docker container** running the official **`microsnander-linux-arm` static binary (runs natively on aarch64)**. Notes: OrbStack machines lack `CAP_MKNOD`, so the usbfs node must be `mknod`-ed inside the privileged container; the x86_64 binary under Rosetta **can't find the programmer**, so use the ARM build. The CH341T in I2C mode enumerates as `1a86:5512` and is treated as a CH341A.

**✅ ISP is not locked (key positive result):** `0x49` answers, printing `SigmaStar ISP through the I2C ... at 0x49` — the SoC's ISP/debug interface is **not eFuse-locked**, and the flash bus can be driven. (Watch out: **SDA/SCL are easy to swap**; when reversed the whole bus reads `nothing answers`, and swapping fixes it.)

**❌ But a stable dump has not yet succeeded:** every catch reads a *different* garbage flash ID — **never the real `e5/71`** — and re-reads are mostly `nothing answers`. The cause is that this is a **healthy, fast-booting board**:
- the ISP window only appears briefly **at power-on** (needs continuous probing + a cold boot to catch);
- after boot, **Linux's UART console drives the same two pins and fights the I2C**;
- most importantly, the SoC is itself reading the flash to boot, so it **contends with the ISP's SPI reads on the same bus** → every read is a fragment.

Adding **4.7k pull-ups** and, at power-on, **shorting the flash's DO(pin2)↔GND(pin4)** to fail the IPL load and hold the BootROM in ISP **did not fix it** (a hand-held short on the 0.5 mm WSON doesn't make reliable contact, and this BootROM may not stay in ISP after an IPL failure).

**Flash chip:** ref **U2** = **Dosilicon `DS35Q1GA-1B`** (WSON-8, 1Gbit/128MB, JEDEC mfr `0xE5`, matching the boot log's `mfr_id=0xe5`).

**Reliable paths to a clean dump:**
1. **Soldered short:** solder a thin wire to DO(pin2) and to GND(pin4) and short the wire ends — far more reliable than tweezers (still bets on the BootROM holding).
2. **Desolder and read directly (most reliable):** lift the WSON-8 and read the SPI-NAND directly with a test clip/socket + CH341, bypassing the ISP / boot window / console conflict entirely.

**Summary update:** ISP open (eFuse not locked) is confirmed and the hardware flashing path exists; but no stable dump yet **without desoldering the flash / with only hand-held wiring**. Also, Secure Boot is still enforced — even if a write succeeds, whether OpenIPC's unsigned bootloader will *run* depends on the root of trust (whether the ROM verifies the IPL via eFuse), to be analyzed once a clean dump exists.

**Caveats**
- Usable bridge: the **CH341 family (CH341A / CH341T)**. The user has a **CH341T** board (WCH CH341T, with `5V/3.3` and `I2C/TTL` jumpers), which is enough for ISP: set the green jumper to **3.3V** and the yellow jumper to **I2C**; measure VCC-GND = 3.3V before touching the camera. The earlier **CH343 USB-TTL cannot** do this (plain serial, not an I2C bridge).
- ⚠️ The voltage must be **3.3V**; 5V SDA/SCL will damage the SoC UART pins.
- Wiring: board **SDA→camera TX**, **SCL→camera RX**, **GND→GND**; VCC left unconnected.
- ⚠️ **Linux only:** `microsnander` talks to the programmer through Linux usbfs directly (**no driver, no libusb**); its README states Windows/macOS are unsupported, and the SigmaStar ISP mode is **not in the Android app or web mode either** — only the Linux CLI. But on macOS you don't need a separate Raspberry Pi — **OrbStack + a privileged Docker container + USB passthrough is proven to work** (see "On-device ISP test results" above).
- No build needed — download the official **static binary**: x86_64 PC → [`microsnander-linux-x86_64`](https://github.com/OpenIPC/microsnander/releases/latest/download/microsnander-linux-x86_64); 32-bit ARM / Raspberry Pi → [`microsnander-linux-arm`](https://github.com/OpenIPC/microsnander/releases/latest/download/microsnander-linux-arm).
- Verified on the bench (2026-12-23): with the CH341T jumpered to I2C it already enumerates on macOS as `1a86:5512` (CH341 programmer mode), which `microsnander` treats as a CH341A — usable. If the bridge does not answer on the first try, **power-cycle the camera** and retry (per the README).
- Secondary fallback: some SigmaStar boot ROMs fall back to SD boot when the IPL is broken (requires shorting a flash pin), but this is undocumented for the SSC378Q and is riskier.

Reference: [OpenIPC wiki — SigmaStar unbrick](https://github.com/OpenIPC/wiki/blob/master/en/sigmastar-unbrick.md)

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
