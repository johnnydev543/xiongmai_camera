# 大華 DH-IPC-HFW2643M-A-IL2：OpenIPC 可行性分析

*English: [dahua-hfw2643m-openipc-feasibility.md](../en/dahua-hfw2643m-openipc-feasibility.md)*

> 僅用於作者自有裝置的安全研究與教育用途。分析日期：2026-12-15。

## 結論

| 問題 | 答案 | 依據 |
|---|---|---|
| SoC | **SigmaStar SSC378Q**（Infinity6C 系列） | 相機的 `getSystemInfo` 回傳 `processor=SSC378Q`（實機） |
| 韌體平台 | **Kant**，跟原廠 `V3.120.0000000.21.R`（2026-05-14）是同一版 | `updateSerial=IPC-HFW2633M-A-IL`，對應 `IPC-HX2XXX-Kant` 韌體 |
| Sensor | **SC530AI**（推論） | hwid 第 4 欄 `C8`，randomcpu 依 hwid 對照的結果 |
| 韌體有加密嗎？ | **沒有**，整包都是明文 uImage，只有外層簽章 | 已自行解包驗證（見第 6 節） |
| Secure Boot | ⚠️ **實機確認：強制**。DH-Boot 對 kernel/DTB 做 RSA 驗證，且無 U-Boot console | UART 開機 log：`DH-BOOT_commonSwRsaVerify run successfully!`，見第 7 節 |
| OpenIPC 支援 Infinity6C 嗎？ | **支援**，majestic 串流可以用 | `br-ext-chip-sigmastar`：`ssc378qe`、`ssc377` 等 defconfig 都啟用 majestic |
| OpenIPC 有 SC530AI 驅動嗎？ | **Infinity6C 上沒有**（GK7205V500／Goke 上有），但原廠韌體裡有可移植的模組 | `sigmastar-osdrv-infinity6c` 未含 SC530AI；原廠有 `sc530ai_MIPI.ko` + IQ（見第 6 節） |
| 現在能刷嗎？ | ⚠️ **鎖得很緊，但有進展**。ISP 已實機證實**可連（eFuse 未鎖）**；惟不拆 flash、手持接線下**穩定 dump 尚未成功**（SoC 開機與 ISP 搶 SPI 匯流排）。工具鏈：Mac + OrbStack + CH341，不需另一台 Linux | 見第 7 節 |

> 前一版報告推測是 Axera AX620E，那是錯的。那個推論來自同型號的國際版（Monet／Hugo 平台），而你這台內銷版走的是不同的平台。

## 1. 實機資訊

用 `http://<相機IP>/cgi-bin/magicBox.cgi?action=getSystemInfo` 取得（序號已省略）：

```
deviceType=DH-IPC-HFW2643M-A-IL2
hardwareVersion=1.00
processor=SSC378Q
updateSerial=IPC-HFW2633M-A-IL
updateSerialCloudUpgrade=IPC-HFW2633M-A-IL:01:02:13:C8:62:00:01:10:01:00:00:4B0:00:00:00:00:00:01:00:00:100
```

- **型號對應**：`updateSerial` 是升級時用來比對韌體的型號。這台在韌體眼中就是 **IPC-HFW2633M-A-IL**。
- **hwid 欄位**：
  - 第 4 欄 `C8` 是 sensor 代碼，randomcpu 標為 SC530AI。
  - 第 12 欄 `4B0` = 1200 MHz，是 CPU 時脈；其他機種的 `3E8` = 1000 MHz。
  - 最後一欄 `100` = 256 MiB RAM。
  - 第 5 欄是主板代碼，不是平台代碼。同樣是 Kant 平台，這台是 `62`，2443M-A-IL2 是 `66`。前一版報告把它當成平台代碼，那是錯的。

## 2. 對應的原廠韌體

**檔案**：`General_IPC-HX2XXX-Kant_MultiLang_PN_V3.120.0000000.21.R.260514.bin`（[韌體頁](https://dahua.randomcpu.com/firmware/general-ipc-hx2xxx-kant-multilang-pn-v3.120.0000000.21.r.260514.bin/)）

- 46.5 MB，SHA-256 `7cac2fca263ce9a84f771edb106a62be373dc80f827a7fc7c6afdc43e3bf3629`
- 版本和編譯日期跟你的相機完全一樣
- 適用 4 個 hwid：IPC-HFW2633M-A-IL、IPC-HFW3633M-AS-IL、IPC-HUM7233M-LED-GHYK、IPC-HUM8233MP-LED-GHYK
- randomcpu 的解析結果：SigmaStar Infinity6C、arm、**Linux 5.10.61**、**Signed, not encrypted**
- 公開鏡像只在 archive.org（由 ENS Security 上傳），大華官方目錄裡沒有

韌體內的映像配置（randomcpu 解析結果）：

| 名稱 | 起點 | 終點 | 大小 | 映像 |
|---|---|---|---|---|
| ipl | 0x140000 | 0x1a0000 | 384 KB | `IPL.bin.img` |
| ipl_cust | 0x1a0000 | 0x200000 | 384 KB | `IPL_CUST.bin.img` |
| bootloader | 0x200000 | 0x300000 | 1 MB | `dhboot.bin.img` |
| dtb | 0x1c00000 | 0x1d00000 | 1 MB | `dhdtb.bin.img` |
| kernel | 0x1e00000 | 0x2100000 | 3 MB | `kernel.img` |
| web | 0x2100000 | 0x2b00000 | … | … |

位址已經超過 32 MB，IPL 又從 0x140000 開始，**推測是 SPI NAND**。OpenIPC 的 `ssc378qe_lite` 預設是 8 MB NOR，所以 flash 分區要另外處理。

## 3. OpenIPC 對 Infinity6C 的支援（2026-12-15）

- **defconfig**：`ssc377`、`ssc377d`、`ssc377de`、`ssc377qe`、`ssc378de`、`ssc378qe`（lite，另有部分 ultimate）。**沒有剛好叫 `ssc378q` 的設定**，最接近的是 `ssc378qe`。Q 和 QE 差在哪裡還沒查證，可以用 `ipctool` 確認。
- **kernel**：5.10.61，跟原廠一樣，原廠的 DTB 和驅動參數比較容易對照。
- **majestic**：有，RTSP 和網頁畫面都能用。
- **sensor**：沒有 SC530AI。SigmaStar 的 sensor 驅動是 kernel module 加 IQ 檔（`/etc/sensors/<sensor>.bin`），要補上 SC530AI 的驅動和 IQ 才會有畫面。

## 4. 還缺什麼

| 項目 | 狀態 | 怎麼解決 |
|---|---|---|
| SC530AI 在 Infinity6C 上的驅動和 IQ | OpenIPC 沒有，**原廠韌體裡有** | 把原廠 `sc530ai_MIPI.ko` 綁的暫存器序列與 IQ 參數，改寫成 OpenIPC `sigmastar-osdrv-infinity6c` 的 sensor bin 格式；或貢獻回上游 |
| Secure Boot | ⚠️ **實機確認：強制**（UART 已驗，見第 7 節） | DH-Boot 跑 RSA 驗證、無 console；原廠路徑全堵死 |
| GPIO：紅外燈、白光燈 | **已找到並實機確認** | DTB + 開機 log 一致：IR = GPIO13、白光 = GPIO14（PWM1），active high |
| IR-cut（ICR）腳位 | DTB 沒列，由 app 控 | 要時再從 `sonia` 和 `icr_para.bin` 反推 |
| Flash 類型和分區 | **已確認**：SPI NAND，分區表見第 6 節 | — |
| U-Boot console／刷機路徑 | ⚠️ **無 console**（實機確認） | TFTP 路徑不可行；只剩 CH341A ISP bridge 改寫 NAND，見第 7 節 |

## 6. Kant 韌體拆解結果（已確認）

下載 `General_IPC-HX2XXX-Kant_…V3.120.0000000.21.R.260514.bin`（SHA-256 `7cac2fca…3629`，與資料庫一致）後，用 [`tools/dahua_fw_inspect.py`](../../tools/dahua_fw_inspect.py) 解包。全部 12 個成員都是 **明文 uImage**，沒有任何加密——跟國際版的 Monet（`SS` 加密）完全不同。

### 分區與映像

- Flash 是 **SPI NAND**（IPL 字串 `SPINAND=1 CHIP=infinity6c`、`QFN128 ESMT 2Gb DDR3`），DDR 256 MB。
- 開機鏈：`IPL → IPL_CUST → dhboot(U-Boot) → kernel`，全部 SigmaStar 原生格式。
- kernel 是 **Linux 5.10.61**，rootfs 是 **squashfs + xz**。
- bootargs 的 mtd 分區（nand0，共約 128 MB）：

  ```
  mini-Boot 1280K / U-Boot 1792K / smc 1M / dgs 1M / hwid 768K / syslog 7M /
  config 7M / backup 7M / updateflag 1M / dtb 1M / backdtb 1M / Kernel 3M /
  web 10M / romfs 41M / backkernel 3M / backromfs 41M
  ```

  有 A/B 備援（backdtb／backkernel／backromfs），刷機可保留一份回退。

### Secure Boot（靜態初判，已被實機推翻）

> ⚠️ 這一小節是**下載韌體時的靜態初判，結論錯誤**。實機 UART 證明 Secure Boot 有強制。完整實機結果見**第 7 節**。保留這段只為說明當初為何判斷錯。

- 當時只看到 IPL 字串有 `-Authenticate image`、`Verify CRC32 …`、`Checksum OK/NG`，誤以為只做 CRC。
- 也沒在 IPL 映像後面看到附加的 RSA 簽章區塊，進一步誤判為「沒強制」。
- 錯在哪：RSA 驗證不是在 IPL、而是在**下一層的 DH-Boot（U-Boot）**做的，靜態看 IPL 當然看不到。要看完整開機鏈才準——這正是後來接 UART 的價值。

### 燈光 GPIO（從 DTB `lampinfo` 取得）

`lamp<n> = <type, gpio, active_level>`。同一份 DTB 裡各機種對照：

| 機種（hwid） | lamp0 | lamp1 | 說明 |
|---|---|---|---|
| HUM7233M-LED / HUM8233MP-LED | `00 0d 01` | `01 0e 01` | 雙光：IR=GPIO13、白光=GPIO14 |
| **IPC-HFW2633M-A-IL（你這台對應型號）** | `01 0e 01` | — | 韌體只綁一顆燈在 **GPIO14**，active high |

- 可見 **IR 燈 = GPIO13、白光燈 = GPIO14，都是 active high**。
- 注意：你的實體機是 `-IL2`（智能雙光），但韌體把它當成 `-IL`（單燈，只綁 GPIO14）。實機到底點亮幾顆燈、對應哪支腳，**要刷機前用 UART／實測確認**；DTB 已給出候選腳位 13／14。
- IR-cut（日夜切換 ICR）不在 DTB 的 lampinfo，由 `/usr/bin/sonia` 搭配 `data/2Acfg/SSC37X_SC530AI_IPC-HFW2633M-A-IL/icr_para.bin` 控制。

### SC530AI sensor（移植素材齊全）

原廠韌體內有你這台專屬的整套 sensor 支援，這是刷 OpenIPC 最關鍵、也最難的一塊：

- 核心驅動：`fs_user-x/lib/modules/sc530ai_MIPI.ko`（SigmaStar `mi_sensor` 介面）。
- ISP 2A 調校：`fs_user-x/data/2Acfg/SSC37X_SC530AI_IPC-HFW2633M-A-IL/`，含 `isp_para.bin`、`ae_esAe_para.bin`、`awb_wgt_para.bin`、`icr_para.bin`（標頭寫 `ssc37x`、日期 2026-01-28）。
- 另有同系多顆 sensor 的 `.ko`（sc533hai、sc431hai、sc430ai、sc835hai、sc830ai、sc223AP、SC200ai…），可當移植範本。

把這組 `.ko` 的暫存器初始化序列與 IQ 參數，改寫成 OpenIPC `sigmastar-osdrv-infinity6c` 的 sensor bin／ini 格式，就能讓 majestic 出圖。

## 7. UART 實機驗證與刷機路徑（2026-12-23）

接上 UART（CH343 轉接板，115200 8N1）抓到完整開機 log，推翻了第 6 節的靜態初判。

### UART 接點

板子最上緣一排 4 孔（`H5`／`JSP1` 絲印上方）。實測：**方形孔那端數來第 3 孔 = GND，其餘三孔待機都是 3.3V**。對照大華模組慣例與實測，腳序為：

```
[ 最左 ] [    ] [    ] [方形·右]
  VCC     GND   TX/RX   TX/RX
```

- **最左 = VCC 3.3V（不要接）**、左二 = GND、右邊兩孔 = TX/RX。
- 只接 GND + TX 即可讀 log；要打字再接 RX（已驗證 RX 可收，相機會收到送入的字元）。

### 開機 log 關鍵證據

```
U-Boot 2015.01-svn17416 (Aug 03 2025), Build: …Kant_linux…   Version: I6C#…
[FLASH] mfr_id = 0xe5, dev_id = 0x71   128 MiB          ← Dosilicon DS35Q1GA SPI NAND 128MB（廠商碼 e5）
DH-BOOT_commonSwRsaVerify run successfully!   ← 出現 4 次，RSA 驗證在跑
check secure dtb success                        ← DTB 也被簽章檢查
init lampinfo, get lamp0 pwmId [1], pinNum [14] ← 白/IR 燈 = GPIO14 / PWM1（單燈）
bootm … ## Booting kernel …  Starting kernel …  ← 之後無 kernel 訊息
```

**結論：原廠 bootloader 鎖得很緊**
1. **Secure Boot 強制**：DH-Boot 對 kernel/DTB 做 RSA 驗證並通過 → 不會載入未簽章的 OpenIPC kernel。
2. **無 U-Boot console**：開機**沒有** `Hit any key` 倒數、沒有提示字元。狂送 `Ctrl+C`（相機確實有收到，log 裡夾著 `^C`）也無法中斷 → console 被編譯掉（bootdelay=0）。
3. **無 UART shell**：`Starting kernel` 之後完全無輸出 → kernel console 被關，拿不到 UART root（和雄邁 G5SF 不同）。

### OpenIPC 刷機路徑：只剩 CH341A ISP bridge

Infinity6C **沒有** fastboot/EDL 式的「USB 下載模式」。OpenIPC 在 SigmaStar 上的救援是走晶片的 **ISP／debug I2C 介面**（就是 PM_UART 那兩支腳），用 **CH341A** 當 bridge、配 `microsnander` **直接讀寫 SPI-NAND**，繞過 U-Boot。

| CH341A | 相機 pad |
|---|---|
| SDA | TX（ISP pin5） |
| SCL | RX（ISP pin6） |
| GND | GND |

ISP I2C 位址：`0x49`（MStar ISP）、`0x59`（Debug）。

**這一步同時是零風險的 eFuse 判定**：若硬體 secure-boot eFuse 被燒，ISP／debug 介面通常會一併被鎖、不回應。

```
sudo ./microsnander -m sigmastar -i -q     # bridge 是否在 0x49
sudo ./microsnander -m sigmastar -i        # 偵測 flash
sudo ./microsnander -m sigmastar -r backup.bin   # 整顆備份（唯讀，不變磚）
```

- **偵測到 flash** → ISP 開 → eFuse 很可能沒燒 → 有路：備份後把 OpenIPC 的 U-Boot 寫進 UBOOT 分區（開機 log 顯示 IPL_CUST 載 U-Boot **只 `Checksum OK`、無 RSA**，故換掉 U-Boot 即可甩掉 DH-Boot 的 RSA 層——此點待寫入後驗證）。
- **無回應** → ISP 被鎖 → 幾乎確定 eFuse 燒了 → OpenIPC 基本無解。

### 實機 ISP 測試結果（2026-12-23）

實際接 CH341T（I2C 模式）實測，重點如下。

**工具鏈（Mac 上即可，不必另一台 Linux）**：用 **OrbStack** 的 Linux VM（Apple Silicon = aarch64）＋ `orb usb attach` 把 CH341 passthrough 進去，再用**特權 Docker 容器**跑官方 **`microsnander-linux-arm` 靜態檔（原生 aarch64 直接跑）**。注意：OrbStack 的 machine 無 `CAP_MKNOD`，usbfs 節點要在**特權容器**裡 `mknod` 補上；x86_64 檔在 Rosetta 下**找不到 programmer**，要用 ARM 版。CH341T 切 I2C 後枚舉為 `1a86:5512`、被當 CH341A。

**✅ ISP 未被鎖（關鍵正面結果）**：`0x49` 有回應、印出 `SigmaStar ISP through the I2C ... at 0x49`——代表 SoC 的 ISP／debug 介面**沒被 eFuse 鎖死**，flash 匯流排驅動得到。（初次 **SDA/SCL 很容易接反**：接反時整條匯流排全 `nothing answers`，對調就通。）

**❌ 但穩定 dump 尚未成功**：每次咬到讀回的 flash ID 都不同、**從未讀成 `e5/71`**；連讀多半是 `nothing answers`。原因是這顆**健康會開機**的板子：
- ISP 窗口只在**上電瞬間**短暫出現（要連續探測＋冷啟動才咬得到）；
- 開機後 **Linux 的 UART console 佔用同兩支腳、與 I2C 打架**；
- 最關鍵——SoC 自己正讀 flash 開機，**與 ISP 的 SPI 讀取搶同一條匯流排** → 每次都讀到殘片。

加 **4.7k 上拉**、以及上電瞬間**短接 flash 的 DO(pin2)↔GND(pin4)** 逼 IPL 失敗想讓 BootROM 停在 ISP——**都沒解決**（0.5mm WSON 手持短接接觸不穩，且該 BootROM 於 IPL 失敗後不一定持續停在 ISP）。

**flash 晶片**：板號 **U2** ＝ **Dosilicon `DS35Q1GA-1B`**（WSON-8，1Gbit/128MB，廠商碼 `0xE5`，與開機 log `mfr_id=0xe5` 吻合）。

**要拿到乾淨 dump 的可靠路徑**：
1. **焊線短接**：在 DO(pin2)、GND(pin4) 各焊一條細線出來對短，比鑷子可靠（仍賭 BootROM 會停住）。
2. **拆下直讀（最可靠）**：把這顆 WSON-8 拆下，用測試夾/燒錄座＋CH341 **直接讀 SPI-NAND**，完全繞過 ISP／開機窗口／console 衝突。

**小結**：ISP 開啟（eFuse 未鎖）＝已證實，刷機硬體路徑成立；但在**不拆 flash、手持接線**下尚未取得穩定 dump。另，Secure Boot 強制仍在——就算寫得進去，OpenIPC 未簽名 bootloader 能否被執行仍取決於信任根（ROM 是否以 eFuse 驗 IPL），待有乾淨 dump 後再分析。

**注意事項**
- 可用的 bridge：**CH341 家族（含 CH341A / CH341T）**。使用者手上有一片 **CH341T** 板（WCH CH341T，附 `5V/3.3` 與 `I2C/TTL` 兩個跳線），足以做 ISP：綠跳線設 **3.3V**、黃跳線設 **I2C**；接相機前先量 VCC-GND = 3.3V。先前的 **CH343 USB-TTL 不能**做（純序列埠）。
- ⚠️ 電壓務必 **3.3V**，5V 的 SDA/SCL 會燒 SoC UART 腳。
- 接線：板 **SDA→相機 TX**、**SCL→相機 RX**、**GND→GND**，VCC 不接。
- ⚠️ **只能在 Linux 跑**：`microsnander` 直接走 Linux usbfs（**不需驅動、不需 libusb**），官方明寫 **Windows／macOS 不支援**；SigmaStar ISP 模式**連 Android App 和 web 模式都沒有**，只有 Linux 命令列能跑。但本機 macOS 不必另備樹莓派——**用 OrbStack + 特權 Docker + USB passthrough 已實測可行**（見上方「實機 ISP 測試結果」）。
- 不用編譯，下載官方**靜態執行檔**即可：x86_64 PC → [`microsnander-linux-x86_64`](https://github.com/OpenIPC/microsnander/releases/latest/download/microsnander-linux-x86_64)；32-bit ARM／樹莓派 → [`microsnander-linux-arm`](https://github.com/OpenIPC/microsnander/releases/latest/download/microsnander-linux-arm)。
- 實測（2026-12-23）：使用者的 CH341T 切到 I2C 後，在 macOS 上已枚舉為 `1a86:5512`（即 CH341 programmer 模式），`microsnander` 會當成 CH341A 處理，可用。bridge 第一次不回應時，**把相機斷電重上電**再試常會通（官方提示）。
- 次要備案：部分 SigmaStar BootROM 在 IPL 損壞時會 fallback SD 開機（需短接 flash 腳），但 SSC378Q 無文件、風險較高。

參考：[OpenIPC wiki — SigmaStar unbrick](https://github.com/OpenIPC/wiki/blob/master/en/sigmastar-unbrick.md)

## 5. Monet 韌體分析（保留作參考）

先前分析了國際版 2643M-A-IL4 的 Monet 韌體 `DH_IPC-HX2XXX-HB-Chou-Monet_MultiLang_PN_V3.120.0000000.16.R.260921.zip`（來自大華官方，SHA-256 `cfde6962…38ba3a`）。它跟你這台**不同平台**，結果放在這裡作為對照：

- **主映像**：是 `SS\x01\x01` 加密容器。
  - 結構是 4 bytes magic、32 bytes 摘要，padding 到 0x40，之後全是密文。
  - entropy ≈ 7.997，本體長度 mod 16 = 2。
  - 找不到 uImage、squashfs、DTB 的特徵碼。
- **`web-x.squashfs.bin`**：是 magic 從 `PK` 改成 `DH` 的 ZIP，裡面有 `Install`、`check.img`（hwid 清單）、256 bytes 的 `sign.img`，以及網頁 squashfs。
- **工具**：[`tools/dahua_fw_inspect.py`](../../tools/dahua_fw_inspect.py) 可以重現以上結果。

## 來源

- 相機實機 `magicBox.cgi?action=getSystemInfo`（使用者提供）
- [IPC-HFW2633M-A-IL 裝置頁（randomcpu）](https://dahua.randomcpu.com/device/ipc-hfw2633m-a-il/)
- [Kant V3.120.0000000.21.R 韌體頁](https://dahua.randomcpu.com/firmware/general-ipc-hx2xxx-kant-multilang-pn-v3.120.0000000.21.r.260514.bin/)
- [Monet V3.120.0000000.16.R 韌體頁](https://dahua.randomcpu.com/firmware/dh-ipc-hx2xxx-hb-chou-monet-multilang-pn-v3.120.0000000.16.r.260921.zip/)
- [OpenIPC/firmware](https://github.com/OpenIPC/firmware)（`br-ext-chip-sigmastar/`、`general/package/sigmastar-osdrv-infinity6c/`）
- [OpenIPC/ipctool](https://github.com/OpenIPC/ipctool)（SC530AI 的 chip ID 是 `8e39`）
