# (2) Adding G5SF pins upstream: wiki row + regenerating ircut-pads.js

Goal: make a Xiongmai IVG-G5SF (GK7205V500) running OpenIPC land directly on the correct pins during the WebUI's IR-cut auto-scan, and contribute the result back to the community.

> ⚠️ Before submitting a PR, please confirm the pins on real hardware (especially polarity) per `docs/en/openipc-ir-verification-checklist.md`. The values below were derived from the stock `LIBXMVIDEO.json` + corroborated by disassembly, and are **not yet measured on hardware**.

---

## Background: data flow

`ircut-pads.js` is **auto-generated** — do not edit it by hand. The real data source is **`en/gpio-settings.md` in `OpenIPC/wiki`**:

```
OpenIPC/wiki  en/gpio-settings.md  (this is what you edit)
        │  node tools/harvest-gpio-table.js ../wiki
        ▼
majestic-webui  www/a/ircut-pads.js  (auto-generated, do not edit by hand)
```

Rules of the generator (`tools/harvest-gpio-table.js`), confirmed by reading the source:
- The **`Processor`** header column is used as the SoC key (normalized: lowercased, non-alphanumerics stripped).
- The **`IRCUT1` / `IRCUT2`** columns → `coils` pin pair (each takes its first number).
- Every other column, as long as it is numeric → goes into `busy` (scanned last, never excluded).
- Any pin that appears in a coil column is never placed into busy (coils take priority, to avoid mistakenly demoting a coil).
- Multiple boards with the same SoC are **merged**: coils are stacked, and busy is the union minus the coil pins. This is quite useful (see the compatibility note below).

The chip name reported by `ipcinfo` on this device is **`gk7205v500`** (it can distinguish V500/V510; the `SOC_ALIASES=gk7205v510` in `os-release` is only a build alias, not the runtime-reported value). So the WebUI's `forSoc('gk7205v500')` maps to the row whose Processor column is `GK7205V500`.

---

## Step A: add a row to the "XiongMai, XM boards" table in the wiki

File: `en/gpio-settings.md` in `OpenIPC/wiki`; find the table under `### XiongMai, XM boards`. The header is:

```
| Board | Processor | IRCUT1 | IRCUT2 | IRSTATUS | IRCTL | ALM_IN | ALM_OUT | ETH_ACT | ETH_STA | RESET | USB_ENA | AUDIO_POW | RS485_CTL | W_LED | NOTES |
```

Near the `GK7205V300` rows, add this row (columns already aligned; an empty column means not yet confirmed — **do not fill it in arbitrarily**):

```markdown
| IVG-G5SF (000889S3)                                                                                          | GK7205V500      | 8      | 9      | 15       | 16    |        |         |         |         |       |         |           |           | 53    | SC401AI; from stock LIBXMVIDEO.json, pins not yet HW-verified |
```

Comparing with the sister boards from the same manufacturer (already in the table) shows this pin set follows Xiongmai's usual convention and is self-consistent:

| Processor | IRCUT1 | IRCUT2 | IRSTATUS | IRCTL |
|---|---|---|---|---|
| GK7205V200 | 8 | 9 | 15 | 16 |
| GK7205V210 | 8 | 9 | 15 | 16 |
| **GK7205V500 (new)** | **8** | **9** | **15** | **16** |

Column provenance: IRCUT1/2 = `IRCutGpios.Default {0:[1,0]→8, 1:[1,1]→9}`; IRSTATUS = `IRStatusGpio [1,7]→15`; IRCTL = `IRCtrlGpio [2,0]→16`; W_LED = `TestWlPwm [6,5]→53`.

---

## Step B: regenerate ircut-pads.js

```sh
git clone https://github.com/OpenIPC/wiki.git
git clone https://github.com/OpenIPC/majestic-webui.git
cd majestic-webui
node tools/harvest-gpio-table.js ../wiki > www/a/ircut-pads.js
```

From the row added in Step A, the generator produces the following in `TABLE` (in alphabetical order, landing between `gk7205v300` and `gk7205v510`):

```js
gk7205v500: { coils: [[8,9]], busy: [15,16,53] },
```

Meaning: during the scan it **tries `[8,9]` first** (the stock IR-cut) → a hit on the first pass; `15/16/53` (the photosensor status line, the IR-LED enable, and the white-light PWM) are marked busy, touched only last when scanning for the IR-cut coil, to avoid driving them by mistake.

Submit the PR: one PR to wiki (editing `gpio-settings.md`), and one PR to majestic-webui (attaching the regenerated `ircut-pads.js`, with the PR description noting "regenerated via harvest-gpio-table.js").

---

## Compatibility note (important)

- If someday some G5SF turns out to report `gk7205v510` from `ipcinfo` (this device does not, but just to be safe), you can **add another row** with Processor `GK7205V510`, likewise 8/9/15/16. Because the generator merges coils for the same SoC, `gk7205v510` would become `coils:[[10,11],[8,9]]` — both pin pairs would be tried, serving both the original NC-IPTC2200 PTZ dome and the G5SF without breaking each other.
- The existing `gk7205v510:{coils:[[10,11]],busy:[9]}` comes from the `NC-IPTC2200_DL` 4G PTZ dome in the wiki (the `GK7205V510 — Function|GPIO/PWM` block is just documentation that the generator cannot read; its `[10,11]` comes from a different small table). That is a **different board**, unrelated to the G5SF.

## Verification

After flashing and restarting majestic, run the IR-cut auto-scan in the WebUI; it should hit `[8,9]` on the first pass; or confirm that `window.MajesticIrcutPads.forSoc('gk7205v500')` returns `{coils:[[8,9]],busy:[15,16,53],known:true}`.
