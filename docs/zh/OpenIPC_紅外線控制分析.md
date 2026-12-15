# OpenIPC 韌體紅外線（IR-cut / 紅外燈 / 光敏）失效分析

板子：雄邁 IVG-G5SF（DevID 000889S3，GK7205V500，SC401AI）
分析檔案：`firmware/000889S3_OpenIPC_IPC_GK7205V500_G5SF.bin`
對照：原廠 `General_IPC_GK7205V500_G5SF...V1.10.T01.20260423_all.bin`

## 1. 結論

OpenIPC 映像**沒有附帶 `/etc/majestic.yaml`**，overlay 分割區（`mtd-x.jffs2.img`）是全空的。所以 majestic 第一次開機時使用內建的預設值。程式本身也會記下這件事：`No %s yet: running on built-in defaults until a setting is saved`。

這些內建預設值**不含任何雄邁 G5SF 的 GPIO 腳位**。rootfs 裡也沒有任何針對 G5SF/000889S3 的自動偵測或腳位預設（`grep G5SF|000889` 沒有結果，`/usr/share/openipc/muxes.sh` 也不存在）。因此：

- majestic 不知道光敏訊號接在哪一支腳，所以讀不到紅外燈板送來的「天黑／天亮」訊號。
- majestic 不知道 IR-cut 線圈接在哪兩支腳，所以不會推動濾光片。
- majestic 不知道紅外燈的致能腳在哪裡，所以不會開關紅外燈。

原廠韌體的腳位定義放在加密的 `LIBXMVIDEO.json` 裡，由原廠的 `libXmVideo` 讀取。刷成 OpenIPC 後這些檔案已經不存在，必須自己在 majestic 裡填入腳位。

## 2. 原廠腳位定義（解密後的 `LIBXMVIDEO.json`）

原廠 `/usr/jsons/*.json` 用 `XMFV1001` 格式混淆。解法取自 `libXmComm.so` 的 `LibXmComm_Json_parseBuffer`（位址 0x21e98）：略過前 8 個位元組的標頭後，第 k 個位元組（k 從 1 起算）**向左旋轉 (k & 7) 位元**。
解碼工具：`tools/xmfv_decode.py`；解碼結果：`stock/jsons_dec/`。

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

GK7205V500 每組 GPIO 有 8 支腳，所以 Linux GPIO 編號 = 組 × 8 + 腳：

| 功能 | 原廠 | Linux GPIO | 對應 majestic 設定 |
|---|---|---|---|
| IR-cut 線圈 A | GPIO1_0 | **8** | `nightMode.irCutPin1` |
| IR-cut 線圈 B | GPIO1_1 | **9** | `nightMode.irCutPin2` |
| 紅外燈板光敏狀態輸入（IRStatus） | GPIO1_7 | **15** | `nightMode.lightSensorPin` |
| 紅外燈致能（IRCtrl） | GPIO2_0 | **16** | `nightMode.backlightPin` |
| 白光燈 PWM | GPIO6_5 | 53 | `whiteLightPin` / PWM |
| 白光燈 PWM 關閉用 GPIO | GPIO0_4 | 4 | — |

各旗標的意義：

- `bIrCutReverseLevel: 1`：原廠的 IR-cut 極性是反的。如果 OpenIPC 推動濾光片的方向相反，把 `irCutPin1` 和 `irCutPin2` 對調即可。
- `bIRStatusReversed: 0`：原廠沒有反轉光敏輸入。不過 majestic 對 `lightSensorPin` 的預設定義是「dark = HIGH」，兩邊的定義未必相同，需要實測後再決定 `lightSensorInvert` 要設成什麼。
- `bIRDriveReversed: 0`：紅外燈是高電位點亮，所以 `backlightInvert: false`。

原廠的 `XmIrCut.ko` 和 `XmGpio.ko` 只是通用驅動，本身沒有寫死腳位，腳位都由使用者空間傳入。

> 📋 實機照跑的逐步驗證清單（含記錄表）：`docs/zh/OpenIPC_紅外線驗證清單.md`。

## 2.5 原廠是「軟體光敏」判斷日夜，GPIO15 不是光敏（反組譯確認）

重要修正：反組譯原廠 `App`（`stock/rootfs/user/bin/App` → `stock/decompiled/App/`）後確認，**原廠 G5SF 預設是用「軟體光敏」（看 ISP 畫面亮度／增益）判斷日夜，不是靠 GPIO15 這支硬體光敏腳**。證據：

- **預設日夜初始化只有一條 `BY_SOFT_PHOTOSENSITIVE` 路徑**（`dealInitCameraConfig` @`0xf8048`）：把 `DayNightColor` 設成 4 或 5（軟體自動）。它只受「軟體光敏能力位元（ability 0x145）」和一個**永遠回傳 1**的 `FUN_0001c780` 控制。整個 App **找不到任何 `BY_HARD` / 硬體光敏的日夜路徑**。
- **日夜判斷迴圈讀的是 AE／增益／亮度**（`camera_set_Photosensitive` @`0xf2afc`、`onTimerCheckDayPeriod`、`AutoGain`/`Brightness`/`AeMeansure`/`AeSensitivity`），不是讀某支 GPIO。
- **GPIO15（IRStatusGpio [1,7]）只被 IR-cut 驅動／紅外燈自檢用到**（`IRStatusGet` @`0x337a3c` 只在 `IspCtrl_testIRCut` / `IR_CTRL` @`0x3396b4` 這條路徑被呼叫）。它是「紅外燈板有沒有回報狀態」的回授線，對應設定裡的 `bIrLedSelfCheckEnable: 1`，**不是量環境亮暗的光敏**。
- 設定檔也一致：`LedCtrl` 裡 `bWithPhotoR: 0`、`bNoPhotoResistor: 0`（沒有類比光敏電阻），`bIrChangedByFac: 1`。
- `HardPhotosensitiveFlag`（`/mnt/mtd/Flags/`）在出廠 overlay 裡**不存在**，所以走預設（軟體）；就算放了這個旗標也只是關掉軟體能力，App 裡並沒有相對應的硬體光敏日夜初始化。

**結論**：要在 OpenIPC 上重現原廠行為，開 **`nightMode.lightMonitor: true`（自動日夜總開關）**，搭配預設的 **`switchBy: picture`**——majestic 會直接用感測器自己的曝光狀態判斷日夜（`night_mode_source=4`，免校正），這正是原廠軟體光敏的對應。**不要**綁 `lightSensorPin: 15`（GPIO15 是紅外燈板的狀態回授線，不是環境光敏）。IR-cut（8/9）和紅外燈致能（16）仍然正確。

> ✅ **2026-12-15 已在實機（192.168.3.12）驗證**：寫入下方設定後 `night_mode_source` 變 4，log 出現「automatic day/night from the sensor's own exposure state (no calibration needed)」，8/9/16 的 pinmux+驅動成功且無「not a pad」錯誤。詳見本檔末「實機驗證紀錄」。

## 3. 在相機上驗證（SSH 進 OpenIPC）

先停止 majestic，避免它佔用這些腳位：

```sh
/etc/init.d/S95majestic stop
```

**光敏輸入（GPIO15）**：先手動匯出成輸入腳再讀值。注意：OpenIPC 的 `gpio set/clear/toggle` 會把腳位設成輸出，讀光敏時不要用它們。（但依 §2.5，這支其實是紅外燈板的 IRStatus 回授線、不是環境光敏；下面的明暗判讀多半不會成立，原廠也不是靠它判斷日夜——主要日夜建議改用 `autoNightGain`。）

```sh
echo 15 > /sys/class/gpio/export
echo in > /sys/class/gpio/gpio15/direction
cat /sys/class/gpio/gpio15/value   # 照光時讀一次，再用手遮住光敏電阻讀一次
```

- 天黑時讀到 1：`lightSensorInvert: false`
- 天黑時讀到 0：`lightSensorInvert: true`
- 數值完全不變：可能是 pad mux 沒有切到 GPIO（見第 5 節），或者這塊燈板的訊號不是接在這支腳。

**IR-cut（GPIO8/9）**：只送短脈衝，不要讓線圈持續通電。

```sh
gpio set 8; gpio clear 9; sleep 0.2; gpio clear 8   # 應該聽到「喀」一聲
gpio set 9; gpio clear 8; sleep 0.2; gpio clear 9   # 反方向
```

**紅外燈（GPIO16）**：

```sh
gpio set 16   # 用手機鏡頭看紅外燈是否亮起
gpio clear 16
```

## 4. majestic 設定

`/etc/majestic.yaml` 只需要寫和預設值不同的項目。也可以從 WebUI 的 Camera → Day / Night 頁面（`camera.cgi?tab=nightMode`）或 Pins 頁面設定。

**實機驗證過的設定（這版 majestic 的正確 schema）**：

```yaml
nightMode:
  lightMonitor: true   # 「自動日夜」總開關。少了它，下面的腳位只會在開機被 exercise 一次，不會自動切
  irCutPin1: 8
  irCutPin2: 9         # 濾片方向反了就和 irCutPin1 對調
  backlightPin: 16     # 紅外燈致能；極性不對加 backlightInvert: true
  irLightPwmChannel: pwm1  # 本板必填：IR 燈是 PWM 驅動（原廠 UsePWMNo:1）。不加則 /night/duty 回 -1、GPIO16 拉高燈也不亮（2026-12-15 實機驗證）
```

重點（都在實機確認過）：
- **`lightMonitor: true` 是關鍵**。它對應 WebUI「Automatic day/night」開關（原始碼 `ircut-check.js` 的 `monitor = on(nm.lightMonitor)`）。只設腳位但不開這個，`night_mode_source` 會停在 0（手動），只會在開機 exercise 一次。
- **預設日夜觸發是 `switchBy: picture`（`night_mode_source=4`）**：用感測器曝光（AE「用盡」）狀態判斷、免校正。⚠️ 但這顆 SC401AI 即使真正天黑也**沒**觸發（2026-12-15:增益衝到 21.5×,夜間卻一直沒自己切——見 §6),所以單靠自動模式可能整夜卡在白天。majestic 二進位**確實**吃 `nightMode.autoNightGain`(增益門檻觸發)與 legacy `minThreshold` / `maxThreshold`(原始 sensor 增益),可改用增益判斷;把 `autoNightGain` 設在你量到的白天與夜間增益之間。**單位已實機確認(2026-12-15):整數倍率(`8` = 8×),不是千分之一倍;且 `autoDayGain` 必須小於 `autoNightGain` 才形成遲滯帶。本機 `autoNightGain: 8` / `autoDayGain: 4` 可用(白天 ≈1.5×、夜間 ≈18–21×)。`night_mode_source` 維持 4 —— 增益帶是疊加在 automatic 模式上、不是取代:夜間在 AE 用盡*或*增益 ≥ `autoNightGain` 時觸發,增益 ≤ `autoDayGain` 時回日。** *(本報告先前草稿誤稱這版沒有 `autoNightGain` 鍵。)*
- `irCut` 預設 `auto`、`backlight` 預設 `auto`，不必另寫。

改完重啟：`/etc/init.d/S95majestic restart`。確認：

```sh
curl -s http://127.0.0.1/metrics | grep -vE '^#' | grep -E 'night_mode_source|night_enabled|ircut_enabled|night_transitions|ircut_drives'
```

`night_mode_source` 應為 **4**。`night_enabled`/`ircut_enabled` 是「現在是不是夜間」的即時值（白天為 0 屬正常）；真正入夜時會翻成 1、`night_transitions_night_total` 增加。

**備案（硬體光敏，不建議）**：若你確定這塊燈板真的把環境光敏接到了 GPIO15，才加 `lightSensorPin: 15` + `lightSensorInvert`（`night_mode_source` 會變 1）。但依 §2.5，原廠不是靠這支判斷日夜，多半讀不到乾淨訊號。

## 4.5 majestic 會自己切 pinmux（靜態已確認）

原本擔心「刷掉原廠後，少了 `XmDemux.ko`，沒人替 GPIO8/9/15/16 切 pad mux」。反組譯 `usr/bin/majestic` 後確認**不需要擔心**：majestic 內建自己的 pad-mux 機制，拿到腳位時會直接改 pinmux 暫存器。

- 切 mux 的函式在 `0x71238`（log 標籤 `higpio`/`set_mux_reg`）：它用 `/dev/mem` 把 SoC 的 IOCFG pad-control 暫存器（基底 **`0x100C0000`**）讀出來，套上該腳的遮罩與 mux 值，再寫回去。等於 majestic 自己做了 `XmDemux.ko` 的工作。
- majestic 裡有一張**依晶片而定的 pad 對照表**（`.rodata`，42 筆，依 Linux GPIO 線性編號 0–41 排序，每筆是 `{IOCFG 暫存器位址, 遮罩, mux 值}`）。查表查不到就會印：`GPIO%d_%d is not a pad this SoC can mux`，整張表都沒有就印 `no pad table for this SoC (%d); GPIO%d_%d left as it is`，這時那支腳維持原狀、不會動。
- 我已從 binary 直接讀出這張表：**GPIO8（GPIO1_0）、9（GPIO1_1）、15（GPIO1_7）、16（GPIO2_0）全部都有有效條目**。所以把這四支腳填進 `majestic.yaml` 後，majestic 會自動把它們切成 GPIO 功能，不用另外手動設 pinmux。
- **例外：白光燈的 GPIO53（GPIO6_5）不在這張 0–41 的表內**，majestic 無法替它切 mux，會印「not a pad this SoC can mux」。白光 PWM 若要動，得靠 `/api/v1/pinmux`（Pins 頁面）手動處理，或確認 u-boot/開機時已把該腳 mux 好。IR 三件事（IR-cut、光敏、紅外燈）都在表內，不受影響。

## 4.6 更省事的作法：用 WebUI 內建的 IR-cut 自動掃描

這版 OpenIPC 的 WebUI 直接附了一組**自動找 IR-cut 腳位**的工具（`/var/www/a/` 下的 `pin-hunt.js`、`ircut-scan.js`、`ircut-pads.js`、`mj-pins.js`），走 `/night/ircut` 和 `/api/v1/gpio`。它會成對驅動候選腳、看感光度（gmin）變化來判斷濾光片有沒有動。

重點：`ircut-scan.js` 的內建候選清單 `KNOWN_PAIRS` **已經包含 `[8,9]`**（還有 `[14,15]`、`[13,15]`），也就是本機原廠的 IR-cut 腳對。所以直接在 WebUI 跑這個掃描，很可能第一輪就命中 [8,9]，不必手動填。

- 不過 `ircut-pads.js` 的逐晶片對照表裡**沒有 `gk7205v500` 這個鍵**（只有 `gk7205v510`，而本機 `os-release` 的 `SOC_ALIASES=gk7205v510`）。`gk7205v510` 的預設把 `9` 列為 busy、coils 只給 `[10,11]` ——**這正是 OpenIPC 社群的參考板腳位，和雄邁 G5SF 不同**，也再次說明「IR 失效」就是因為 OpenIPC 預設根本沒有 G5SF 的腳位。好在 busy 只會把該腳對往後排，不會排除，`[8,9]` 仍在 `KNOWN_PAIRS` 裡會被試到。
- 掃描若把相機弄到沒回應，工具會把該腳列入 do-not-drive 清單；驅動線圈時只送短脈衝，和第 3 節的提醒一致。

## 5. 尚未驗證／注意事項

- **Pad mux**：majestic 會自己切 pinmux（見 4.5，靜態已確認 GPIO8/9/15/16 都在它的 pad 表內），所以手動 sysfs 測試若沒反應，比較可能是「這塊燈板的訊號其實沒接在該腳」，而不是 mux 沒切。真要確認 mux 有沒有切，可在設定好 `majestic.yaml` 後看 majestic 的 log 有沒有出現 `is not a pad this SoC can mux`，或用 `devmem 0x100C00xx` 比對 majestic 接手前後該 IOCFG 暫存器的值。白光 GPIO53 不在表內（見 4.5），要另外處理。
- 我還沒確定 42 筆的 pad 表裡**哪一張**對應 `gk7205v500`（binary 內有多張 42 筆表，應是不同晶片各一張；用到的那張由開機時讀到的 chip id 挑選）。但兩張候選表對 GPIO8/9/15/16 都有條目，所以結論不變。各腳實際的 IOCFG 暫存器位址要等確定是哪張表後才能給定值，建議用上一點的實機比對法確認。
- 上述腳位都是從原廠設定檔讀出來的，**沒有在實機上量測過**，極性尤其需要依第 3 節的方法確認。
- 原廠 App 另外有軟體光敏模式（`BY_SOFT_PHOTOSENSITIVE`，用 ISP 亮度判斷），以及 `/mnt/mtd/Flags/HardPhotosensitiveFlag` 等旗標。這點與 OpenIPC 的 `lightMonitor: true` + `switchBy: picture`（自動曝光判斷）對應，已於實機確認可用。

## 6. 實機驗證紀錄（2026-12-15，192.168.3.12）

- 相機：OpenIPC 2.6.12.13 lite，`ipcinfo --chip-name` = `gk7205v500`、感測器 `sc401ai`（與分析一致；非 v510）。
- 刷機後 `/etc/majestic.yaml` 只有 onvif 帳密、無 nightMode → `night_mode_source 0`（手動）、`ircut_enabled 0` = IR 不自動切。根因如 §1、§2.5 所述。
- 寫入 `nightMode: {lightMonitor: true, irCutPin1: 8, irCutPin2: 9, backlightPin: 16}` 重啟後：
  - `night_mode_source` → **4**（自動曝光），log：`automatic day/night from the sensor's own exposure state (no calibration needed)`。
  - 開機 `ircut: exercising the filter once at start`，`ircut_drives_*` 有增加 → **GPIO8/9 驅動成功**；log **無** `not a pad this SoC can mux` → **8/9/16 的 pinmux 成功**（印證 §4.5 的靜態結論）。
- **強制切夜測試（`/night/toggle`，runtime、可逆）**：切夜 → `night_enabled/ircut_enabled/picture_night` 全翻 1、`night_transitions_night_total`+1、`ircut_drives_night_total`+1、log `Change mode to NIGHT` 載入夜間 IQ；再 toggle 回日 → 全歸 0、`night_transitions_day_total`+1、log `Change mode to DAY`。**IR-cut 線圈兩個方向都成功驅動,且手動 toggle 後 `night_mode_source` 仍為 4(自動模式未被卡成手動)**。
- **入夜後肉眼確認（2026-12-15）**：強制切夜（`/night/on`)點亮了**紅外燈的紅光(肉眼可見的 850 nm)**,畫面轉**黑白**,且自動切換到一半時短暫出現**偏紅/洋紅色調——這正是 IR-cut 濾片已物理移到夜間位的直接證據**(IR 打進感光元件)。所以 IR-cut 方向正確(不需對調 `irCutPin1/2`)、紅外燈極性正確(不需 `backlightInvert`)。但紅外燈要先設 `irLightPwmChannel: pwm1` 才會亮——燈是 PWM 驅動(原廠 `UsePWMNo: 1`),只設 `backlightPin` 時 `/night/duty` 回 `-1`、燈不亮。
- **自動觸發在夜裡沒啟動——需加增益門檻**:只用預設 `switchBy: picture` 時,真正入夜增益到 **21.5×(`night_auto_gain_milli` 21480)**、白天約 1.5×(1492),但 `night_auto_pending` 一直是 `0`、夜間始終沒自己切(這顆 SC401AI 從未送出自動監測器在等的 AE「用盡」訊號)。強制 `/night/on` 全程正常;要**無人值守**日夜自動,請加增益門檻 `nightMode.autoNightGain`。**當晚已實機驗證**:`autoNightGain: 8` + `autoDayGain: 4` 被接受(`night_day_threshold_milli` → 4000 = 4×,證實值是整數倍率、非千分之一倍),相機隨即在黑暗中正確維持夜間、並有明確的回日門檻。`night_mode_source` 維持 `4`(增益帶疊加在 automatic 模式上,不是切到 `source 2`);`source 2`「gain thresholds」是另一組 **legacy `minThreshold`/`maxThreshold`**(原始 sensor 增益單位),兩個都要設(`only one of min/maxThreshold is set; set both for threshold mode`)。
- 附帶觀察：majestic 重寫 managed yaml 時出現 `video1: enabled: true`（第二路串流），與 IR 無關，如不需要可自行關掉。
