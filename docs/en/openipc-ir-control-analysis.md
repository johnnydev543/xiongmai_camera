# OpenIPC Firmware Infrared (IR-cut / IR LED / Photosensor) Failure Analysis

Board: Xiongmai IVG-G5SF (DevID 000889S3, GK7205V500, SC401AI)
Analyzed image: `firmware/000889S3_OpenIPC_IPC_GK7205V500_G5SF.bin`
Reference: stock `General_IPC_GK7205V500_G5SF...V1.10.T01.20260423_all.bin`

## 1. Conclusion

The OpenIPC image **ships without `/etc/majestic.yaml`**, and the overlay partition (`mtd-x.jffs2.img`) is completely empty. So on first boot majestic runs on its built-in defaults. The program itself notes this: `No %s yet: running on built-in defaults until a setting is saved`.

Those built-in defaults **contain none of Xiongmai's G5SF GPIO pins**. Nor does the rootfs carry any G5SF/000889S3-specific autodetection or pin preset (`grep G5SF|000889` returns nothing, and `/usr/share/openipc/muxes.sh` does not exist). As a result:

- majestic does not know which pin the photosensor signal is wired to, so it cannot read the "night / day" signal the IR LED board sends.
- majestic does not know which two pins the IR-cut coil is wired to, so it never drives the IR-cut filter.
- majestic does not know where the IR LED enable pin is, so it never switches the IR LED.

The stock firmware's pin definitions live in the encrypted `LIBXMVIDEO.json`, read by the stock `libXmVideo`. After flashing to OpenIPC these files are gone, so the pins have to be entered into majestic by hand.

## 2. Stock pin definitions (decrypted `LIBXMVIDEO.json`)

The stock `/usr/jsons/*.json` are obfuscated with the `XMFV1001` format. The decoding comes from `LibXmComm_Json_parseBuffer` in `libXmComm.so` (at address 0x21e98): skip the 8-byte header, then **rotate the k-th byte left by (k & 7) bits** (k counted from 1).
Decoder tool: `tools/xmfv_decode.py`; decoded output: `stock/jsons_dec/`.

```json
"ProductName": "IPC_G5SF",
"CtrlGpios": {
    "bIrCutReverseLevel": 1,
    "IRCutGpios": { "Default": { "0": [1, 0], "1": [1, 1] } },
    "IRCtrlGpio": [2, 0],
    "TestIRCtrlOneGpio": [2, 0],
    "TestWlPwm": [6, 5],
    "IRStatusGpio": [1, 7],
    "bIRStatusReversed": 0
},
"LedCtrl": {
    "LedTypeSupported": "IR_WL",
    "bIRDriveReversed": 0, "bWLDriveReversed": 0,
    "UsePWMNo": 1, "PWMPullDown": 1,
    "OffPWMByGpioOut": [0, 4]
}
```

Each GPIO group on the GK7205V500 has 8 pins, so Linux GPIO number = group × 8 + pin:

| Function | Stock | Linux GPIO | Matching majestic setting |
|---|---|---|---|
| IR-cut coil A | GPIO1_0 | **8** | `nightMode.irCutPin1` |
| IR-cut coil B | GPIO1_1 | **9** | `nightMode.irCutPin2` |
| IR LED board photosensor status input (IRStatus) | GPIO1_7 | **15** | `nightMode.lightSensorPin` |
| IR LED enable (IRCtrl) | GPIO2_0 | **16** | `nightMode.backlightPin` |
| White-light PWM | GPIO6_5 | 53 | `whiteLightPin` / PWM |
| White-light PWM off GPIO | GPIO0_4 | 4 | — |

What each flag means:

- `bIrCutReverseLevel: 1`: the stock IR-cut polarity is inverted. If OpenIPC drives the filter in the wrong direction, just swap `irCutPin1` and `irCutPin2`.
- `bIRStatusReversed: 0`: the stock firmware does not invert the photosensor input. However, majestic's default definition for `lightSensorPin` is "dark = HIGH", and the two conventions may not match, so decide `lightSensorInvert` only after measuring on the real device.
- `bIRDriveReversed: 0`: the IR LED lights on a HIGH level, so `backlightInvert: false`.

The stock `XmIrCut.ko` and `XmGpio.ko` are generic drivers only; they hardcode no pins, which are all passed in from userspace.

> 📋 Step-by-step verification checklist to run on a real device (with a record sheet): `docs/en/openipc-ir-verification-checklist.md`.

## 2.5 The stock firmware uses "software photosensing" to decide day/night; GPIO15 is not a photosensor (confirmed by disassembly)

Important correction: after disassembling the stock `App` (`stock/rootfs/user/bin/App` → `stock/decompiled/App/`) we confirmed that **the stock G5SF default decides day/night via "software photosensing" (looking at the ISP's picture brightness / gain), not via the GPIO15 hardware photosensor pin**. Evidence:

- **Default day/night initialization has only one `BY_SOFT_PHOTOSENSITIVE` path** (`dealInitCameraConfig` @`0xf8048`): it sets `DayNightColor` to 4 or 5 (software auto). It is gated only by the "software photosensing ability bit (ability 0x145)" and by `FUN_0001c780`, which **always returns 1**. Nowhere in the whole App is there any `BY_HARD` / hardware-photosensor day/night path.
- **The day/night decision loop reads AE / gain / brightness** (`camera_set_Photosensitive` @`0xf2afc`, `onTimerCheckDayPeriod`, `AutoGain`/`Brightness`/`AeMeansure`/`AeSensitivity`), not any GPIO.
- **GPIO15 (IRStatusGpio [1,7]) is used only by the IR-cut driver / IR LED self-check** (`IRStatusGet` @`0x337a3c` is called only along the `IspCtrl_testIRCut` / `IR_CTRL` @`0x3396b4` path). It is the feedback line for "whether the IR LED board reports status", corresponding to `bIrLedSelfCheckEnable: 1` in the config — **not a photosensor measuring ambient light**.
- The config file agrees: in `LedCtrl`, `bWithPhotoR: 0` and `bNoPhotoResistor: 0` (no analog photoresistor), with `bIrChangedByFac: 1`.
- `HardPhotosensitiveFlag` (`/mnt/mtd/Flags/`) **does not exist** in the factory overlay, so the default (software) path runs; and even if that flag were placed there it would only disable the software ability — the App has no corresponding hardware-photosensor day/night initialization.

**Conclusion**: to reproduce the stock behavior on OpenIPC, turn on **`nightMode.lightMonitor: true` (the master auto day/night switch)** together with the default **`switchBy: picture`** — majestic then decides day/night directly from the sensor's own exposure state (`night_mode_source=4`, no calibration needed), which is exactly what the stock software photosensing maps to. **Do not** bind `lightSensorPin: 15` (GPIO15 is the IR LED board's status feedback line, not an ambient photosensor). IR-cut (8/9) and the IR LED enable (16) are still correct.

> ✅ **Hardware-verified 2026-12-15 (192.168.3.12)**: after writing the settings below, `night_mode_source` became 4, the log showed "automatic day/night from the sensor's own exposure state (no calibration needed)", and the pinmux+drive for 8/9/16 succeeded with no "not a pad" error. See the "Hardware verification log" at the end of this file.

## 3. Verifying on the camera (SSH into OpenIPC)

First stop majestic so it does not hold these pins:

```sh
/etc/init.d/S95majestic stop
```

**Photosensor input (GPIO15)**: first export it as an input pin by hand, then read the value. Note: OpenIPC's `gpio set/clear/toggle` set the pin to output, so do not use them while reading the photosensor. (But per §2.5, this pin is really the IR LED board's IRStatus feedback line, not an ambient photosensor; the light/dark readings below will most likely not hold, and the stock firmware does not use it to decide day/night either — for the main day/night decision, prefer `autoNightGain`.)

```sh
echo 15 > /sys/class/gpio/export
echo in > /sys/class/gpio/gpio15/direction
cat /sys/class/gpio/gpio15/value   # read once in the light, then again covering the photoresistor by hand
```

- Reads 1 at night: `lightSensorInvert: false`
- Reads 0 at night: `lightSensorInvert: true`
- Value never changes: possibly the pad mux has not switched to GPIO (see section 5), or this LED board's signal is not wired to this pin.

**IR-cut (GPIO8/9)**: send short pulses only; do not keep the coil energized.

```sh
gpio set 8; gpio clear 9; sleep 0.2; gpio clear 8   # you should hear a "click"
gpio set 9; gpio clear 8; sleep 0.2; gpio clear 9   # the other direction
```

**IR LED (GPIO16)**:

```sh
gpio set 16   # check through a phone camera whether the IR LED lights up
gpio clear 16
```

## 4. majestic settings

`/etc/majestic.yaml` only needs the entries that differ from the defaults. You can also set them from the WebUI's Camera → Day / Night page (`camera.cgi?tab=nightMode`) or the Pins page.

**Hardware-verified settings (the correct schema for this majestic build)**:

```yaml
nightMode:
  lightMonitor: true   # master "auto day/night" switch. Without it the pins below are only exercised once at boot and never switch automatically
  irCutPin1: 8
  irCutPin2: 9         # if the filter direction is reversed, swap with irCutPin1
  backlightPin: 16     # IR LED enable; if the polarity is wrong add backlightInvert: true
  irLightPwmChannel: pwm1  # REQUIRED on this board: the IR lamp is PWM-driven (stock UsePWMNo:1). Without it /night/duty returns -1 and the lamp never lights even with GPIO16 high (hardware-verified 2026-12-15)
```

Key points (all confirmed on the real device):
- **`lightMonitor: true` is the crucial one**. It maps to the WebUI "Automatic day/night" switch (in the source, `ircut-check.js`'s `monitor = on(nm.lightMonitor)`). Setting only the pins without turning this on leaves `night_mode_source` at 0 (manual), exercising the pins just once at boot.
- **The default day/night trigger is `switchBy: picture` (`night_mode_source=4`)**: it decides from the sensor's exposure ("AE spent") state, with no calibration. ⚠️ But on this SC401AI that trigger did **not** engage even in genuine darkness (2026-12-15: gain peaked at 21.5×, yet night never switched on its own — see §6), so automatic mode alone can leave the camera stuck in day all night. majestic's binary **does** accept `nightMode.autoNightGain` (a gain-based trigger) and the legacy `minThreshold` / `maxThreshold` (raw sensor gain) to switch on gain instead; set `autoNightGain` to a value between your measured day and night gain. **Units confirmed live (2026-12-15): integer multiples of 1× (`8` means 8×), not thousandths; `autoDayGain` must be below `autoNightGain` to form a hysteresis band. On this camera `autoNightGain: 8` / `autoDayGain: 4` works (day ≈1.5×, night ≈18–21×). `night_mode_source` stays 4 — the gain band augments automatic mode rather than replacing it: night fires on AE-spent *or* gain ≥ `autoNightGain`, and day returns at gain ≤ `autoDayGain`.** *(An earlier draft of this report wrongly stated this build has no `autoNightGain` key.)*
- `irCut` defaults to `auto` and `backlight` defaults to `auto`, so neither needs to be written.

After editing, restart: `/etc/init.d/S95majestic restart`. Check:

```sh
curl -s http://127.0.0.1/metrics | grep -vE '^#' | grep -E 'night_mode_source|night_enabled|ircut_enabled|night_transitions|ircut_drives'
```

`night_mode_source` should be **4**. `night_enabled`/`ircut_enabled` are the live values for "is it night right now" (0 during the day is normal); when it actually gets dark they flip to 1 and `night_transitions_night_total` increments.

**Fallback (hardware photosensor, not recommended)**: only if you are certain this LED board really wires an ambient photosensor to GPIO15 should you add `lightSensorPin: 15` + `lightSensorInvert` (`night_mode_source` then becomes 1). But per §2.5 the stock firmware does not use this pin to decide day/night, and you will most likely not get a clean signal.

## 4.5 majestic switches the pinmux itself (confirmed statically)

The original worry was that "after flashing out the stock firmware, with `XmDemux.ko` gone, nothing switches the pad mux for GPIO8/9/15/16". Disassembling `usr/bin/majestic` confirmed **there is no need to worry**: majestic has its own built-in pad-mux mechanism and writes the pinmux registers directly when it is given a pin.

- The mux-switching function is at `0x71238` (log tags `higpio`/`set_mux_reg`): it uses `/dev/mem` to read the SoC's IOCFG pad-control registers (base **`0x100C0000`**), applies that pin's mask and mux value, and writes them back. In effect majestic does `XmDemux.ko`'s job itself.
- majestic carries a **per-chip pad table** (`.rodata`, 42 entries, ordered by the linear Linux GPIO number 0–41, each entry being `{IOCFG register address, mask, mux value}`). A miss prints `GPIO%d_%d is not a pad this SoC can mux`; if the whole table is absent it prints `no pad table for this SoC (%d); GPIO%d_%d left as it is`, and that pin is left untouched.
- I read this table straight out of the binary: **GPIO8 (GPIO1_0), 9 (GPIO1_1), 15 (GPIO1_7), and 16 (GPIO2_0) all have valid entries**. So once these four pins are entered in `majestic.yaml`, majestic will automatically switch them to GPIO function — no separate manual pinmux needed.
- **Exception: the white-light GPIO53 (GPIO6_5) is not in this 0–41 table**, so majestic cannot mux it and will print "not a pad this SoC can mux". To drive the white-light PWM, use `/api/v1/pinmux` (the Pins page) by hand, or confirm u-boot/boot already muxed the pin. The three IR functions (IR-cut, photosensor, IR LED) are all in the table and are unaffected.

## 4.6 An easier route: the WebUI's built-in IR-cut auto-scan

This OpenIPC WebUI build ships a set of tools that **automatically find the IR-cut pins** (`pin-hunt.js`, `ircut-scan.js`, `ircut-pads.js`, `mj-pins.js` under `/var/www/a/`), going through `/night/ircut` and `/api/v1/gpio`. It drives candidate pins in pairs and watches the change in sensitivity (gmin) to tell whether the filter moved.

Key point: `ircut-scan.js`'s built-in candidate list `KNOWN_PAIRS` **already includes `[8,9]`** (plus `[14,15]` and `[13,15]`), which is this unit's stock IR-cut pin pair. So running this scan straight from the WebUI will quite likely hit [8,9] on the first round, with no manual entry needed.

- However, `ircut-pads.js`'s per-chip table **has no `gk7205v500` key** (only `gk7205v510`, and this unit's `os-release` has `SOC_ALIASES=gk7205v510`). The `gk7205v510` default lists `9` as busy and gives coils only `[10,11]` — **these are exactly the OpenIPC community reference-board pins, which differ from the Xiongmai G5SF** — which again shows that the "IR failure" is simply because the OpenIPC defaults have no G5SF pins at all. Fortunately busy only pushes that pin pair back in the order, it does not exclude it, so `[8,9]` is still in `KNOWN_PAIRS` and will be tried.
- If a scan makes the camera unresponsive, the tool adds that pin to a do-not-drive list; and when driving the coils it only sends short pulses, consistent with the reminder in section 3.

## 5. Not yet verified / caveats

- **Pad mux**: majestic switches the pinmux itself (see 4.5; statically confirmed that GPIO8/9/15/16 are all in its pad table), so if a manual sysfs test gets no response, the likelier cause is "this LED board's signal is not actually wired to that pin" rather than "the mux was not switched". To really confirm whether the mux switched, after configuring `majestic.yaml` check majestic's log for `is not a pad this SoC can mux`, or use `devmem 0x100C00xx` to compare that IOCFG register's value before and after majestic takes over. The white-light GPIO53 is not in the table (see 4.5) and must be handled separately.
- I have not yet determined **which** of the 42-entry pad tables corresponds to `gk7205v500` (the binary contains several 42-entry tables, presumably one per chip; the one in use is selected from the chip id read at boot). But both candidate tables have entries for GPIO8/9/15/16, so the conclusion stands. The actual IOCFG register address for each pin can only be given once the right table is identified, so I recommend confirming with the on-device comparison method from the previous point.
- The pins above were all read from the stock config file and **have not been measured on the real device**; polarity in particular needs to be confirmed with the method in section 3.
- The stock App also has a software-photosensor mode (`BY_SOFT_PHOTOSENSITIVE`, deciding from ISP brightness) along with flags such as `/mnt/mtd/Flags/HardPhotosensitiveFlag`. This maps to OpenIPC's `lightMonitor: true` + `switchBy: picture` (auto-exposure decision) and has been confirmed working on the real device.

## 6. Hardware verification log (2026-12-15, 192.168.3.12)

- Camera: OpenIPC 2.6.12.13 lite, `ipcinfo --chip-name` = `gk7205v500`, sensor `sc401ai` (matching the analysis; not v510).
- After flashing, `/etc/majestic.yaml` had only the ONVIF credentials and no nightMode → `night_mode_source 0` (manual), `ircut_enabled 0` = IR does not switch automatically. The root cause is as described in §1 and §2.5.
- After writing `nightMode: {lightMonitor: true, irCutPin1: 8, irCutPin2: 9, backlightPin: 16}` and restarting:
  - `night_mode_source` → **4** (auto exposure), log: `automatic day/night from the sensor's own exposure state (no calibration needed)`.
  - At boot `ircut: exercising the filter once at start`, and `ircut_drives_*` incremented → **GPIO8/9 driven successfully**; the log showed **no** `not a pad this SoC can mux` → **pinmux for 8/9/16 succeeded** (confirming the static conclusion in §4.5).
- **Forced night switch test (`/night/toggle`, runtime, reversible)**: toggle to night → `night_enabled/ircut_enabled/picture_night` all flipped to 1, `night_transitions_night_total`+1, `ircut_drives_night_total`+1, log `Change mode to NIGHT` loading the night IQ; toggle back to day → all back to 0, `night_transitions_day_total`+1, log `Change mode to DAY`. **The IR-cut coil drove successfully in both directions, and after the manual toggle `night_mode_source` was still 4 (auto mode was not forced into manual).**
- **Confirmed by eye after nightfall (2026-12-15)**: forcing night (`/night/on`) lit the **IR LED's red glow (the eye-visible 850 nm)**, the picture went **black-and-white**, and during the auto half-transition it briefly showed a **red/magenta cast — direct proof the IR-cut filter physically pulled to the night position** (IR now reaching the sensor). So IR-cut direction is correct (no `irCutPin1/2` swap) and IR-LED polarity is correct (no `backlightInvert`). The LED only lights once `irLightPwmChannel: pwm1` is set — the lamp is PWM-driven (stock `UsePWMNo: 1`); with `backlightPin` alone `/night/duty` returns `-1` and it stays dark.
- **Automatic trigger did NOT engage at night — needs a gain threshold**: with only the default `switchBy: picture`, at real nightfall the sensor gain reached **21.5× (`night_auto_gain_milli` 21480)** vs ~1.5× (1492) by day, yet `night_auto_pending` stayed `0` and night never switched on its own (this SC401AI never raised the AE "spent" signal the automatic monitor waits for). A forced `/night/on` works end to end; for **unattended** day/night, add the gain-based `nightMode.autoNightGain`. **Verified live the same night**: `autoNightGain: 8` + `autoDayGain: 4` was accepted (`night_day_threshold_milli` → 4000 = 4×, confirming the value is an integer multiple of 1×, not thousandths) and the camera then held night correctly in darkness with a defined day-return band. `night_mode_source` stays `4` (the gain band augments automatic mode, it does not switch to `source 2`); `source 2` "gain thresholds" is the separate **legacy `minThreshold`/`maxThreshold`** pair, in raw sensor-gain units, which both have to be set (`only one of min/maxThreshold is set; set both for threshold mode`).
- Side observation: when majestic rewrote the managed yaml it added `video1: enabled: true` (a second stream), unrelated to IR; turn it off yourself if you do not need it.
