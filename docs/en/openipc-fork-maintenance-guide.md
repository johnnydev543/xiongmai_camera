# (3) How to Fork OpenIPC and Self-Maintain G5SF

Goal: make the Xiongmai IVG-G5SF (GK7205V500) **auto-configure IR on flash** (and not lose that config on a re-flash), instead of manually editing `/etc/majestic.yaml` after every flash.

> First, recognize one thing: **majestic is a closed-source binary (Prosperity license)**. Forking OpenIPC does not get you its source code, and you cannot change its internal pinmux/pad table. The good news is that **G5SF does not need majestic changed**—its pad table already covers GPIO 8/9/15/16; the problem is purely that "no config file is shipped". So all self-maintenance has to do is: **bake G5SF's `majestic.yaml` into your own firmware image**.

What you can fork and modify yourself (all MIT): `OpenIPC/firmware`, `OpenIPC/majestic-webui`, `OpenIPC/wiki`. What you cannot fork: `OpenIPC/majestic` (no source code).

---

## Key file locations (confirmed from the firmware repo source)

- Overlay baked into the rootfs: `general/overlay/` (for example, `general/overlay/etc/` becomes `/etc` in the image).
  - Current state: **there is no `majestic.yaml` here**, so majestic boots with its built-in defaults and no G5SF pins—this is exactly the root cause of IR failure (reconfirmed from the source side).
- Local SoC board-level settings: `br-ext-chip-goke/board/gk7205v500/` (only a kernel defconfig, no majestic settings).
- defconfig: `br-ext-chip-goke/configs/gk7205v500_lite_defconfig`, `..._ultimate_defconfig`.
- Boot script: `general/overlay/etc/rc.local` (by default only `exit 0`).

---

## Option A: Bake majestic.yaml straight into the overlay (simplest, recommended for a single board)

Suitable when you only produce builds for G5SF.

1. Fork and clone:
   ```sh
   git clone https://github.com/<your-account>/firmware.git
   cd firmware
   git remote add upstream https://github.com/OpenIPC/firmware.git
   git checkout -b g5sf-ircut
   ```
2. Add the config file `general/overlay/etc/majestic.yaml` (a schema verified on real hardware, with auto-exposure decision aligned to the stock software's light sensor; see `docs/en/openipc-ir-control-analysis.md` §2.5, §6):
   ```yaml
   nightMode:
     lightMonitor: true   # master switch for "auto day/night", required
     irCutPin1: 8
     irCutPin2: 9
     backlightPin: 16     # if polarity is wrong, add backlightInvert: true
     irLightPwmChannel: pwm1  # required: the IR lamp is PWM-driven; without it the lamp never lights
   ```
   > Default day/night is `switchBy: picture` (`night_mode_source=4`, exposure state, no calibration). On the SC401AI this did not trigger at night even in full darkness (see `docs/en/openipc-ir-control-analysis.md` §6); if so, add the gain-based `nightMode.autoNightGain` (this build does have that key) — integer × multiple, verified value `autoNightGain: 8` / `autoDayGain: 4` (§6).
   > Note: putting it here means it goes into **every** image you build. If you only build G5SF, that is fine; if you want to produce multiple boards from the same source, use Option B instead.
3. Build (use the official Docker build environment to skip installing a toolchain):
   ```sh
   make BOARD=gk7205v500_lite
   # Output goes to output/images/; flash it the same way you already flash OpenIPC
   ```
4. Flash it, and confirm `/etc/majestic.yaml` exists and that day/night switches.

---

## Option B: Plant it via a first-boot script per board (multi-board friendly)

When the same source has to support multiple boards, don't use a global overlay; instead, decide at boot by chip/hostname and then plant the config.

Edit `general/overlay/etc/rc.local` and insert, before `exit 0`:

```sh
# --- G5SF IR defaults (plant once, only if not already set) ---
SOC="$(ipcinfo --chip-name 2>/dev/null)"
if [ "$SOC" = "gk7205v500" ] && ! grep -q '^nightMode:' /etc/majestic.yaml 2>/dev/null; then
    cat >> /etc/majestic.yaml <<'YAML'
nightMode:
  lightMonitor: true
  irCutPin1: 8
  irCutPin2: 9
  backlightPin: 16
  irLightPwmChannel: pwm1
YAML
    /etc/init.d/S95majestic restart
fi
```

(The flag name for `ipcinfo --chip-name` depends on the actual version on your board; the local ipcinfo supports `--chip-name`. You can also decide by the hostname `openipc-gk7205v500` instead.)

---

## Option C (usually unnecessary): also build in the WebUI's pin table

Put the `ircut-pads.js` produced by `docs/en/openipc-g5sf-webui-pinmap-patch.md` into your forked `majestic-webui`, or wait for the upstream merge and then update the version that `general/package/majestic-webui` points to. In general, leave it to an upstream PR; you don't need to maintain this part yourself.

---

## Staying in sync with upstream (long-term maintenance)

```sh
git fetch upstream
git rebase upstream/master        # replay your g5sf-ircut on top of the latest upstream
# after resolving conflicts, rebuild
make distclean && make BOARD=gk7205v500_lite
```

Recommendation: keep the G5SF changes as **one or two small commits** (one that adds the overlay/rc.local, one that holds the webui config), to make rebasing as painless as possible. In the long run, it is best to also route the Option A/B settings through a wiki PR (see the other document for that approach); once upstream takes them, your fork can shrink to almost zero maintenance.

---

## License notes

- `firmware` / `majestic-webui` / `wiki`: MIT, free to fork, modify, and distribute (keep the license notice).
- `majestic`: Prosperity license, closed-source binary. Non-commercial personal use / distributing images is permissible under its terms; **you may not modify it, and you may not reverse-engineer it for distribution**. Commercial use requires a separate license.
- If someday you really need "even the streamer to be open-source and modifiable", the direction is to replace majestic (OpenIPC's own open-source streamer **divinus**, or switching to the **thingino** firmware); that is an engineering effort of another level, and it is not needed for this G5SF topic.
