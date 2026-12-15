# (3) Fork OpenIPC 自己維護 G5SF 的做法

目標：讓雄邁 IVG-G5SF（GK7205V500）**刷機即自動設定好紅外線**（重刷也不失憶），而不是每次刷完手動改 `/etc/majestic.yaml`。

> 先認清一件事：**majestic 是閉源 binary（Prosperity 授權）**，fork OpenIPC 拿不到它的原始碼，也改不了它內部的 pinmux/pad 表。好消息是 **G5SF 不需要改 majestic**——它的 pad 表本來就涵蓋 GPIO 8/9/15/16，問題純粹是「沒附設定檔」。所以自維護要做的只是：**把 G5SF 的 `majestic.yaml` 烤進你自己的韌體映像**。

可 fork 自改的（皆 MIT）：`OpenIPC/firmware`、`OpenIPC/majestic-webui`、`OpenIPC/wiki`。不可 fork 的：`OpenIPC/majestic`（無原始碼）。

---

## 關鍵檔案位置（已從 firmware repo 原始碼確認）

- 烤進 rootfs 的 overlay：`general/overlay/`（例如 `general/overlay/etc/` 就是映像裡的 `/etc`）。
  - 現況：**這裡沒有 `majestic.yaml`**，所以 majestic 開機吃內建預設、沒有 G5SF 腳位——這正是 IR 失效的根因（從原始碼端再次確認）。
- 本機 SoC 板級設定：`br-ext-chip-goke/board/gk7205v500/`（只有 kernel defconfig，沒有 majestic 設定）。
- defconfig：`br-ext-chip-goke/configs/gk7205v500_lite_defconfig`、`..._ultimate_defconfig`。
- 開機腳本：`general/overlay/etc/rc.local`（預設只有 `exit 0`）。

---

## 方案 A：直接把 majestic.yaml 烤進 overlay（最簡單，單板建議）

適合你只替 G5SF 出 build。

1. Fork 並 clone：
   ```sh
   git clone https://github.com/<你的帳號>/firmware.git
   cd firmware
   git remote add upstream https://github.com/OpenIPC/firmware.git
   git checkout -b g5sf-ircut
   ```
2. 新增設定檔 `general/overlay/etc/majestic.yaml`（實機驗證過的 schema，自動曝光判斷、對齊原廠軟體光敏；見 `docs/zh/OpenIPC_紅外線控制分析.md` §2.5、§6）：
   ```yaml
   nightMode:
     lightMonitor: true   # 「自動日夜」總開關，必填
     irCutPin1: 8
     irCutPin2: 9
     backlightPin: 16     # 極性不對加 backlightInvert: true
     irLightPwmChannel: pwm1  # 必填：IR 燈是 PWM 驅動；不加則燈不亮
   ```
   > 預設日夜是 `switchBy: picture`（`night_mode_source=4`、曝光狀態、免校正）。這顆 SC401AI 即使全黑也沒在夜裡觸發（見 `docs/zh/OpenIPC_紅外線控制分析.md` §6）；若如此，請加增益門檻 `nightMode.autoNightGain`（這版確實有此鍵）——整數倍率,已驗證值 `autoNightGain: 8` / `autoDayGain: 4`（§6）。
   > 注意：放這裡會進入**每一個**你建的映像。你只建 G5SF 就沒問題；若要同一套原始碼出多板，改用方案 B。
3. 建置（用官方 Docker 建置環境，省去裝 toolchain）：
   ```sh
   make BOARD=gk7205v500_lite
   # 產物在 output/images/，燒錄方式同你原本刷 OpenIPC 的流程
   ```
4. 刷上去，確認 `/etc/majestic.yaml` 已存在且日夜會切。

---

## 方案 B：first-boot 腳本按板子種入（多板友善）

同一套原始碼要支援多種板子時，別用全域 overlay，改在開機時依晶片/主機名判斷再種設定。

編輯 `general/overlay/etc/rc.local`，在 `exit 0` 之前插入：

```sh
# --- G5SF IR 預設（只在尚未設定時種一次）---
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

（`ipcinfo --chip-name` 的旗標名以你板子上的實際版本為準；本機 ipcinfo 支援 `--chip-name`。也可改用主機名 `openipc-gk7205v500` 判斷。）

---

## 方案 C（通常不需要）：連 WebUI 的腳位表也一起內建

把 `docs/zh/OpenIPC_G5SF_webui_pinmap_patch.md` 產生的 `ircut-pads.js` 放進你 fork 的 `majestic-webui`，或等上游合併後更新 `general/package/majestic-webui` 指向的版本。一般交給上游 PR 即可，不必自己維護這塊。

---

## 跟上游同步（長期維護）

```sh
git fetch upstream
git rebase upstream/master        # 把你的 g5sf-ircut 疊回最新上游
# 解完衝突後重建
make distclean && make BOARD=gk7205v500_lite
```

建議：把 G5SF 的改動維持成**一兩個小 commit**（一個加 overlay/rc.local，一個放 webui 設定），rebase 時最省事。長期最好是把方案 A/B 的設定同時走 wiki PR（方案見另一份文件），上游收了之後你的 fork 就能縮到幾乎零維護。

---

## 授權備忘

- `firmware` / `majestic-webui` / `wiki`：MIT，可自由 fork、修改、散佈（保留授權聲明）。
- `majestic`：Prosperity 授權，閉源 binary。非商用自用/散佈映像照其條款可行；**不可改它、不可為了散佈而逆向**。商用需另洽授權。
- 若哪天真的需要「連 streamer 都開源可改」，方向是換掉 majestic（OpenIPC 自家開源 streamer **divinus**，或改走 **thingino** 韌體），那是另一個等級的工程，G5SF 這題用不到。
