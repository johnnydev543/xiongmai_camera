# OpenIPC 紅外線驗證清單（在相機上照跑）

板子：雄邁 IVG-G5SF（GK7205V500，SC401AI）。搭配 `docs/zh/OpenIPC_紅外線控制分析.md`。
目標：在實機確認 IR-cut（GPIO8/9）、光敏（GPIO15）、紅外燈（GPIO16）的腳位與極性，確認 majestic 真的有切 pinmux，然後寫進 `majestic.yaml`。

> ⚠️ 全程注意：
> - IR-cut 是**線圈**，只送**短脈衝**（<0.3s），不要讓它持續通電。
> - 驅動不明腳位有風險（某支可能接著網路或電源）。逐步做、每步記錄。
> - 建議全程用**序列埠 console**，不要只靠 SSH——萬一驅動到網路腳，SSH 會斷，console 還在。

---

## 步驟 0：進系統、先停 majestic

```sh
ssh root@<相機IP>
```

先確認版本與 SoC，記下來：

```sh
cat /etc/os-release | grep -E 'OPENIPC_VERSION|BUILD_PLATFORM|SOC_ALIASES'
```

停掉 majestic，免得它佔用這些腳：

```sh
/etc/init.d/S95majestic stop
```

---

## 步驟 1：GPIO15 診斷（可選；原廠並非靠它判斷日夜）

> ⚠️ 依分析報告 §2.5，原廠 G5SF 是用**軟體光敏（ISP 亮度／增益）**判斷日夜，GPIO15（IRStatus）其實是紅外燈板的**狀態回授線**、不是環境光敏。所以主要日夜判斷請直接用步驟 5 的 **`autoNightGain`**。這一步只是順手驗證 GPIO15 到底是什麼訊號，讀不出明暗屬正常，不代表哪裡壞了。

匯出成**輸入**腳再讀值（不要用 `gpio set/clear`，那會把腳設成輸出）：

```sh
echo 15 > /sys/class/gpio/export
echo in > /sys/class/gpio/gpio15/direction
```

照光讀一次、用手遮住光敏電阻（或關燈）再讀一次：

```sh
cat /sys/class/gpio/gpio15/value   # 亮：______    暗：______
```

判讀：

| 遮光（天黑）讀到 | 設定 |
|---|---|
| `1` | `lightSensorInvert: false` |
| `0` | `lightSensorInvert: true` |
| 兩次都一樣（不變） | 訊號可能沒接在這支腳，或 mux 沒切 → 見步驟 4，或改用 `autoNightGain`（步驟 5 的備案） |

測完收回：

```sh
echo 15 > /sys/class/gpio/unexport
```

---

## 步驟 2：IR-cut 線圈（GPIO8 / GPIO9，GPIO1_0 / 1_1）

**只送短脈衝**。一個方向推濾光片進、反方向推出，應各聽到一聲「喀」：

```sh
gpio set 8;  gpio clear 9; sleep 0.2; gpio clear 8
```

```sh
gpio set 9;  gpio clear 8; sleep 0.2; gpio clear 9
```

判讀與記錄：

- 兩次各聽到一聲「喀」、方向相反 → 腳位正確。哪個方向對應「夜間（濾光片移開）」記下來。
- 若日/夜方向相反 → 在 `majestic.yaml` 把 `irCutPin1` 和 `irCutPin2` **對調**即可。
- 完全沒聲音 → 見步驟 4（先排除 mux），或這對腳不對。

---

## 步驟 3：紅外燈致能（GPIO16 / GPIO2_0）

用**手機鏡頭**看紅外燈（肉眼看不到 850/940nm）：

```sh
gpio set 16     # 手機鏡頭應看到紅外燈發微光
```

```sh
gpio clear 16   # 應熄滅
```

判讀：

- `set` 亮、`clear` 滅 → `backlightInvert: false`。
- 相反 → `backlightInvert: true`。

---

## 步驟 4：確認 majestic 有沒有在切 pinmux

> 背景：majestic 自己會透過 `/dev/mem` 寫 IOCFG（基底 `0x100C0000`）切 pad mux，靜態已確認 GPIO8/9/15/16 都在它的 pad 表內（見分析報告 §4.5）。這步是在實機驗證它真的有切。

先讀下這四支腳對應的 IOCFG 暫存器「接手前」的值（需要 `devmem`；多數 OpenIPC 有附，沒有就裝 busybox devmem）。各腳的實際暫存器位址要到相機上掃一遍 `0x100C0000`～`0x100C00A4`：

```sh
for off in $(seq 0 4 164); do a=$((0x100C0000+off)); printf "0x%08X: " $a; devmem $a; done
```

把這張表存起來（接手前）。之後做完步驟 5 啟動 majestic，再跑一次同樣的指令比對：被 majestic 接手的那幾支腳，其 IOCFG 值應該有變化（被改成 GPIO 功能）。

另一個更簡單的確認：啟動 majestic 後直接看 log 有沒有抱怨某支腳不能 mux：

```sh
logread 2>/dev/null | grep -iE 'higpio|set_mux_reg|not a pad|no pad table'
```

- 看到 `GPIO1_0 is not a pad this SoC can mux` 這類訊息 → 那支腳 majestic 不幫你切，要用 WebUI Pins 頁（`/api/v1/pinmux`）手動處理。
- 沒有這類訊息 → mux 正常。若步驟 1/2 沒反應，比較可能是「訊號沒接在該腳」而非 mux 問題。
- 白光 **GPIO53** 本來就不在表內，會出現上面那行，屬預期（IR 三件事不受影響）。

---

## 步驟 5：寫進 majestic 設定並重啟

把設定填進 `/etc/majestic.yaml`（只寫和預設不同的項目）。**以下為 2026-12-15 實機驗證過的正確 schema**（對齊原廠軟體光敏，見報告 §2.5；不綁 GPIO15）：

```sh
cat >> /etc/majestic.yaml <<'YAML'
nightMode:
  lightMonitor: true   # 「自動日夜」總開關，必填；少了它只會開機 exercise 一次、不會自動切
  irCutPin1: 8
  irCutPin2: 9         # 步驟 2 若方向反了就和 irCutPin1 對調
  backlightPin: 16     # 紅外燈致能；步驟 3 若極性反了加 backlightInvert: true
  irLightPwmChannel: pwm1  # 必填：IR 燈是 PWM 驅動（原廠 UsePWMNo:1）；不加則 /night/duty 回 -1、燈不亮（2026-12-15 實機驗證）
YAML
```

> 註：預設日夜觸發是 `switchBy: picture`（`night_mode_source=4`），用感測器曝光狀態判斷、免校正。但這顆 SC401AI 即使全黑也**沒**觸發(夜間增益 21.5×,見步驟 5／分析報告 §6),所以相機若不自己切,請加增益門檻 `nightMode.autoNightGain`——這版**確實有**此鍵(先前此註誤稱沒有)。它是整數倍率、且 `autoDayGain` 須小於它;本機已驗證 `autoNightGain: 8` / `autoDayGain: 4`(見分析報告 §6)。

重啟 majestic：

```sh
/etc/init.d/S95majestic restart
```

確認：

```sh
curl -s http://127.0.0.1/metrics | grep -vE '^#' | grep -E 'night_mode_source|night_enabled|ircut_enabled|night_transitions|ircut_drives'
```

`night_mode_source` 應為 **4**（自動曝光）。`night_enabled`/`ircut_enabled` 是「現在是不是夜間」即時值，白天為 0 屬正常；入夜時會翻 1、`night_transitions_night_total` 增加。也可看 log：`logread | grep -i ircut` 應出現 `automatic day/night from the sensor's own exposure state`。

**備案（硬體光敏，通常不適用本機）**：只有在步驟 1 確定 GPIO15 真的隨明暗變化時，才改綁光敏腳（`night_mode_source` 會變成 1）：

```yaml
nightMode:
  lightMonitor: true
  irCutPin1: 8
  irCutPin2: 9
  backlightPin: 16
  irLightPwmChannel: pwm1
  lightSensorPin: 15
  lightSensorInvert: false # 依步驟 1 結果填
```

---

## 步驟 6（可選、最省事）：用 WebUI 內建自動掃描找 IR-cut 腳

不想手動試腳，可直接用 WebUI 的 IR-cut 自動掃描（`pin-hunt.js` / `ircut-scan.js`）。它的內建候選 `KNOWN_PAIRS` 已含 `[8,9]`，很可能一輪命中本機原廠腳對。

- 入口：WebUI → Camera / Night 或 Pins 相關頁面裡的 IR-cut 掃描/pin-hunt。
- 掃描會成對送短脈衝、看感光度變化判斷濾光片有沒有動；若把相機弄到沒回應，它會把該腳列入 do-not-drive 清單。
- 掃到的腳對填回步驟 5 的 `irCutPin1/2` 即可。

---

## 記錄表（填完回報即可判斷）

| 項目 | 指令/位置 | 實測結果 | 推得設定 |
|---|---|---|---|
| SoC / 版本 | 步驟 0 | | |
| 光敏 GPIO15 亮/暗值 | 步驟 1 | 亮=__ 暗=__ | `lightSensorInvert: __` |
| IR-cut GPIO8/9「喀」 | 步驟 2 | 方向正/反 | 是否對調 irCutPin1/2 |
| 紅外燈 GPIO16 | 步驟 3 | set 亮/滅 | `backlightInvert: __` |
| majestic mux log | 步驟 4 | 有無 not-a-pad | |
| metrics | 步驟 5 | night_mode_source=__ | |
