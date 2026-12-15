# OpenIPC Infrared Verification Checklist (run it on the camera)

Board: Xiongmai IVG-G5SF (GK7205V500, SC401AI). Pairs with `docs/en/openipc-ir-control-analysis.md`.
Goal: on the live device, confirm the pins and polarity for the IR-cut filter (GPIO8/9), light sensor (GPIO15), and IR LED (GPIO16), confirm that majestic really switches the pinmux, then write it into `majestic.yaml`.

> ⚠️ Mind this throughout:
> - The IR-cut filter is a **coil**; only send **short pulses** (<0.3s), do not leave it energized continuously.
> - Driving an unknown pin is risky (one of them might be wired to the network or power). Go step by step, record every step.
> - It is recommended to use a **serial console** throughout, not just SSH — in case you drive a network pin, SSH will drop while the console stays up.

---

## Step 0: Get into the system, stop majestic first

```sh
ssh root@<camera IP>
```

First confirm the version and SoC, and note them down:

```sh
cat /etc/os-release | grep -E 'OPENIPC_VERSION|BUILD_PLATFORM|SOC_ALIASES'
```

Stop majestic so it does not hold on to these pins:

```sh
/etc/init.d/S95majestic stop
```

---

## Step 1: GPIO15 diagnostics (optional; the stock firmware does not rely on it to decide day/night)

> ⚠️ Per analysis report §2.5, the stock G5SF uses a **software light sensor (ISP brightness / gain)** to decide day/night; GPIO15 (IRStatus) is actually the **status-feedback line** of the IR LED board, not an ambient-light sensor. So for the main day/night decision, use the **`autoNightGain`** from Step 5 directly. This step just conveniently verifies what signal GPIO15 really is; not being able to read light/dark off it is normal and does not mean anything is broken.

Export it as an **input** pin and then read the value (do not use `gpio set/clear`, that would set the pin as an output):

```sh
echo 15 > /sys/class/gpio/export
echo in > /sys/class/gpio/gpio15/direction
```

Read once under light, then cover the photoresistor with your hand (or turn off the lights) and read again:

```sh
cat /sys/class/gpio/gpio15/value   # light: ______    dark: ______
```

Interpretation:

| Reading when covered (dark) | Setting |
|---|---|
| `1` | `lightSensorInvert: false` |
| `0` | `lightSensorInvert: true` |
| Same both times (unchanged) | The signal may not be wired to this pin, or the mux was not switched → see Step 4, or switch to `autoNightGain` (the fallback in Step 5) |

When done, take it back:

```sh
echo 15 > /sys/class/gpio/unexport
```

---

## Step 2: IR-cut coil (GPIO8 / GPIO9, GPIO1_0 / 1_1)

**Send short pulses only.** One direction pushes the IR-cut filter in, the opposite direction pushes it out; you should hear a "click" each time:

```sh
gpio set 8;  gpio clear 9; sleep 0.2; gpio clear 8
```

```sh
gpio set 9;  gpio clear 8; sleep 0.2; gpio clear 9
```

Interpretation and recording:

- Heard a "click" each time, in opposite directions → pins are correct. Note which direction corresponds to "night (IR-cut filter moved away)."
- If day/night directions are reversed → just **swap** `irCutPin1` and `irCutPin2` in `majestic.yaml`.
- No sound at all → see Step 4 (rule out the mux first), or this pin pair is wrong.

---

## Step 3: IR LED enable (GPIO16 / GPIO2_0)

Use a **phone camera** to watch the IR LED (the human eye cannot see 850/940nm):

```sh
gpio set 16     # the phone camera should see the IR LED glow faintly
```

```sh
gpio clear 16   # it should go dark
```

Interpretation:

- `set` on, `clear` off → `backlightInvert: false`.
- Reversed → `backlightInvert: true`.

---

## Step 4: Confirm whether majestic is switching the pinmux

> Background: majestic itself writes IOCFG (base `0x100C0000`) via `/dev/mem` to switch the pad mux; static analysis has confirmed GPIO8/9/15/16 are all in its pad table (see analysis report §4.5). This step verifies on the live device that it really does switch it.

First read the "before takeover" values of the IOCFG registers for these four pins (you need `devmem`; most OpenIPC builds ship it, otherwise install busybox devmem). The actual register address for each pin has to be found by scanning `0x100C0000`–`0x100C00A4` on the camera:

```sh
for off in $(seq 0 4 164); do a=$((0x100C0000+off)); printf "0x%08X: " $a; devmem $a; done
```

Save this table (before takeover). After you finish Step 5 and start majestic, run the same command again to compare: the IOCFG values of the pins taken over by majestic should have changed (reconfigured to the GPIO function).

Another, simpler confirmation: after starting majestic, just look at the log for any complaint that a pin cannot be muxed:

```sh
logread 2>/dev/null | grep -iE 'higpio|set_mux_reg|not a pad|no pad table'
```

- Seeing a message like `GPIO1_0 is not a pad this SoC can mux` → majestic will not switch that pin for you; handle it manually via the WebUI Pins page (`/api/v1/pinmux`).
- No such message → the mux is fine. If Steps 1/2 got no response, it is more likely that "the signal is not wired to that pin" rather than a mux problem.
- White-light **GPIO53** is simply not in the table, so the line above will appear for it, which is expected (the three IR functions are unaffected).

---

## Step 5: Write the settings into majestic and restart

Fill the settings into `/etc/majestic.yaml` (write only the items that differ from the defaults). **The following is the correct schema verified on the live device on 2026-12-15** (aligned with the stock software light sensor, see report §2.5; not tied to GPIO15):

```sh
cat >> /etc/majestic.yaml <<'YAML'
nightMode:
  lightMonitor: true   # master switch for "automatic day/night", required; without it, it only exercises once at boot and will not switch automatically
  irCutPin1: 8
  irCutPin2: 9         # if the direction was reversed in Step 2, swap with irCutPin1
  backlightPin: 16     # IR LED enable; if the polarity was reversed in Step 3, add backlightInvert: true
  irLightPwmChannel: pwm1  # REQUIRED: the IR lamp is PWM-driven (stock UsePWMNo:1); without it /night/duty returns -1 and the lamp never lights (hardware-verified 2026-12-15)
YAML
```

> Note: the default day/night trigger is `switchBy: picture` (`night_mode_source=4`), deciding from the sensor's exposure state with no calibration. On this SC401AI that trigger did **not** fire even in full darkness (gain 21.5× at night, see Step 5 / the analysis report §6), so if the camera won't switch on its own, add the gain-based `nightMode.autoNightGain` — it **does** exist in this build (an earlier note here wrongly said it didn't). It is an integer × multiple and `autoDayGain` must be below it; `autoNightGain: 8` / `autoDayGain: 4` is verified on this camera (see analysis report §6).

Restart majestic:

```sh
/etc/init.d/S95majestic restart
```

Confirm:

```sh
curl -s http://127.0.0.1/metrics | grep -vE '^#' | grep -E 'night_mode_source|night_enabled|ircut_enabled|night_transitions|ircut_drives'
```

`night_mode_source` should be **4** (automatic exposure). `night_enabled`/`ircut_enabled` are the live "is it night right now" values; being 0 during the day is normal; at nightfall they flip to 1 and `night_transitions_night_total` increments. You can also check the log: `logread | grep -i ircut` should show `automatic day/night from the sensor's own exposure state`.

**Fallback (hardware light sensor, usually not applicable to this device)**: only when Step 1 confirmed that GPIO15 really changes with light/dark should you switch to binding the light-sensor pin (`night_mode_source` will become 1):

```yaml
nightMode:
  lightMonitor: true
  irCutPin1: 8
  irCutPin2: 9
  backlightPin: 16
  irLightPwmChannel: pwm1
  lightSensorPin: 15
  lightSensorInvert: false # fill in per the Step 1 result
```

---

## Step 6 (optional, least effort): use the WebUI built-in auto-scan to find the IR-cut pins

If you do not want to manually probe pins, use the WebUI's IR-cut auto-scan directly (`pin-hunt.js` / `ircut-scan.js`). Its built-in candidate list `KNOWN_PAIRS` already includes `[8,9]`, so it will very likely hit this device's stock pin pair in one pass.

- Entry point: WebUI → the IR-cut scan/pin-hunt inside the Camera / Night or Pins-related pages.
- The scan sends short pulses in pairs and watches the light-sensitivity change to judge whether the IR-cut filter moved; if it makes the camera unresponsive, it adds that pin to a do-not-drive list.
- Fill the scanned pin pair back into `irCutPin1/2` in Step 5.

---

## Record table (fill it in and report back, enough to decide)

| Item | Command/location | Measured result | Derived setting |
|---|---|---|---|
| SoC / version | Step 0 | | |
| Light sensor GPIO15 light/dark value | Step 1 | light=__ dark=__ | `lightSensorInvert: __` |
| IR-cut GPIO8/9 "click" | Step 2 | direction correct/reversed | whether to swap irCutPin1/2 |
| IR LED GPIO16 | Step 3 | set on/off | `backlightInvert: __` |
| majestic mux log | Step 4 | not-a-pad present or not | |
| metrics | Step 5 | night_mode_source=__ | |
