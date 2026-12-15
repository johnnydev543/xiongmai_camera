# (2) 把 G5SF 腳位補進上游：wiki 列 + 重產 ircut-pads.js

目標：讓刷 OpenIPC 的雄邁 IVG-G5SF（GK7205V500）在 WebUI 的 IR-cut 自動掃描直接命中正確腳位，並回饋社群。

> ⚠️ 送 PR 前請先照 `docs/zh/OpenIPC_紅外線驗證清單.md` 在實機確認腳位（尤其極性）。以下數值是從原廠 `LIBXMVIDEO.json` 解出 + 反組譯佐證，**尚未實機量測**。

---

## 背景：資料流

`ircut-pads.js` 是**自動產生**的，不要手改。真正的資料源是 **`OpenIPC/wiki` 的 `en/gpio-settings.md`**：

```
OpenIPC/wiki  en/gpio-settings.md  (你要改這裡)
        │  node tools/harvest-gpio-table.js ../wiki
        ▼
majestic-webui  www/a/ircut-pads.js  (自動產生，別手改)
```

產生器（`tools/harvest-gpio-table.js`）的規則（已讀原始碼確認）：
- 以表頭 **`Processor`** 欄當 SoC key（正規化：轉小寫、去掉非英數）。
- **`IRCUT1` / `IRCUT2`** 兩欄 → `coils` 腳對（各取第一個數字）。
- 其餘每一欄只要是數字 → 進 `busy`（最後才掃、永不排除）。
- 任何在 coil 欄出現過的腳，一律不會被放進 busy（coil 優先，避免把線圈誤降級）。
- 多塊同 SoC 的板子會**合併**：coils 疊加、busy 取聯集再扣掉 coil 腳。這點很有用（見下方相容性備註）。

本機 `ipcinfo` 回報的晶片名是 **`gk7205v500`**（它能區分 V500/V510；`os-release` 的 `SOC_ALIASES=gk7205v510` 只是建置別名，不是執行期回報值）。所以 WebUI 的 `forSoc('gk7205v500')` 會對應到 Processor 欄為 `GK7205V500` 的列。

---

## 步驟 A：在 wiki 的「XiongMai, XM boards」表加一列

檔案：`OpenIPC/wiki` 的 `en/gpio-settings.md`，找到 `### XiongMai, XM boards` 底下那張表。表頭是：

```
| Board | Processor | IRCUT1 | IRCUT2 | IRSTATUS | IRCTL | ALM_IN | ALM_OUT | ETH_ACT | ETH_STA | RESET | USB_ENA | AUDIO_POW | RS485_CTL | W_LED | NOTES |
```

在 `GK7205V300` 那幾列附近，加入這一列（欄位已對齊；空欄代表尚未確認，**不要亂填**）：

```markdown
| IVG-G5SF (000889S3)                                                                                          | GK7205V500      | 8      | 9      | 15       | 16    |        |         |         |         |       |         |           |           | 53    | SC401AI; from stock LIBXMVIDEO.json, pins not yet HW-verified |
```

對照同廠姊妹板（表內既有）可知這組腳位是雄邁一貫慣例、彼此自洽：

| Processor | IRCUT1 | IRCUT2 | IRSTATUS | IRCTL |
|---|---|---|---|---|
| GK7205V200 | 8 | 9 | 15 | 16 |
| GK7205V210 | 8 | 9 | 15 | 16 |
| **GK7205V500（新增）** | **8** | **9** | **15** | **16** |

欄位來源：IRCUT1/2 = `IRCutGpios.Default {0:[1,0]→8, 1:[1,1]→9}`；IRSTATUS = `IRStatusGpio [1,7]→15`；IRCTL = `IRCtrlGpio [2,0]→16`；W_LED = `TestWlPwm [6,5]→53`。

---

## 步驟 B：重新產生 ircut-pads.js

```sh
git clone https://github.com/OpenIPC/wiki.git
git clone https://github.com/OpenIPC/majestic-webui.git
cd majestic-webui
node tools/harvest-gpio-table.js ../wiki > www/a/ircut-pads.js
```

產生器會依步驟 A 的那列，在 `TABLE` 裡（照字母序，落在 `gk7205v300` 和 `gk7205v510` 之間）生出：

```js
gk7205v500: { coils: [[8,9]], busy: [15,16,53] },
```

意義：掃描時**先試 `[8,9]`**（原廠 IR-cut）→ 第一輪就命中；`15/16/53`（光敏狀態線、紅外燈致能、白光 PWM）列為 busy，掃 IR-cut 線圈時最後才碰、避免誤驅動。

送 PR：wiki 一個 PR（改 `gpio-settings.md`），majestic-webui 一個 PR（附重產的 `ircut-pads.js`，PR 說明註明「regenerated via harvest-gpio-table.js」）。

---

## 相容性備註（重要）

- 若哪天發現某台 G5SF 的 `ipcinfo` 其實回報 `gk7205v510`（本機不是，但保險起見），可**再加一列** Processor 為 `GK7205V510`、同樣 8/9/15/16。因為產生器會把同 SoC 的 coils 合併，`gk7205v510` 會變成 `coils:[[10,11],[8,9]]`——兩種腳對都會被試到，既照顧原本的 NC-IPTC2200 PTZ 球機、也照顧 G5SF，不會互相破壞。
- 現有 `gk7205v510:{coils:[[10,11]],busy:[9]}` 來自 wiki 裡的 `NC-IPTC2200_DL` 4G PTZ 球機（`GK7205V510 — Function|GPIO/PWM` 區塊只是文件，產生器讀不到；它的 `[10,11]` 來自另一張小表）。那是**別的板子**，和 G5SF 無關。

## 驗證

刷好、重啟 majestic 後，在 WebUI 跑 IR-cut 自動掃描，應於第一輪命中 `[8,9]`；或確認 `window.MajesticIrcutPads.forSoc('gk7205v500')` 回傳 `{coils:[[8,9]],busy:[15,16,53],known:true}`。
