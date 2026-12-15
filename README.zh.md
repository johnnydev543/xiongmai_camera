# 雄邁 (Xiongmai) IVG-G5SF 網路攝影機韌體逆向分析

*English: [README.md](README.md)*

Xiongmai IVG-G5SF 網路攝影機（GOKE **GK7205V500**，ARM32，Sony **SC401AI** 感測器）的韌體逆向工程紀錄。涵蓋同一顆硬體上的兩套韌體：

- **原廠雄邁 (stock XM)** — `firmware/General_IPC_GK7205V500_G5SF.Nat.dss.OnvifS.HIK_V1.10.T01.20260423_all.bin`，XM「Sofia」應用堆疊。
- **OpenIPC** — `firmware/000889S3_OpenIPC_IPC_GK7205V500_G5SF.bin`，使用者實際刷入的 2.6.12.x lite（Buildroot + squashfs + majestic）。

最實用的成果是一組**實機驗證過**的 IR-cut／日夜切換修法——這顆板子刷上 OpenIPC 後就會壞。見 [docs/zh/OpenIPC_紅外線控制分析.md](docs/zh/OpenIPC_紅外線控制分析.md)。

> 僅用於作者自有裝置的安全研究與教育用途。

## 重點

- **OpenIPC 的 IR-cut／日夜修法（實機驗證）。** OpenIPC 映像未附 `/etc/majestic.yaml`、overlay 全空，majestic 退回內建預設值，而預設值不含 G5SF 的 GPIO 腳位——IR-cut、紅外燈、日夜切換全失效。修法：在 `/etc/majestic.yaml` 補上 `nightMode.lightMonitor: true` + `irCutPin1: 8` / `irCutPin2: 9` / `backlightPin: 16` / `irLightPwmChannel: pwm1`（IR 燈是 PWM 驅動）後重啟 majestic。這顆 SC401AI 的預設自動觸發在真正天黑時可能仍不切夜——用增益門檻 `autoNightGain` 可解決。完整根因（靜態＋實機，2026-12-15 目視驗證）見 [OpenIPC_紅外線控制分析.md](docs/zh/OpenIPC_紅外線控制分析.md)。
- **原廠韌體安全發現。** UART 無密碼 root、`/etc/passwd` 內建 root 雜湊、NetIPTelnet 可達的 `system()` root RCE、主/隨機密碼派生機制、**可繞過的韌體簽章檢查**、僅做 CRC 的低階升級器。見 [韌體解析報告.md](docs/zh/韌體解析報告.md)。
- **DVRIP 協定對照。** DVRIP（TCP 34567）全部 76 個 `OP*` 指令歸類到處理函式／類別。見 [DVRIP指令分派分析.md](docs/zh/DVRIP指令分派分析.md)。
- **可送上游的腳位 patch。** 一列 GPIO 表與重產的 `ircut-pads.js`，用於把 G5SF 腳位貢獻回 `OpenIPC/wiki` 與 `OpenIPC/majestic-webui`。見 [OpenIPC_G5SF_webui_pinmap_patch.md](docs/zh/OpenIPC_G5SF_webui_pinmap_patch.md)。

## 報告

每份報告都有英文（`docs/en/`）與繁體中文（`docs/zh/`）版本。

| 主題 | 繁體中文 | English |
|---|---|---|
| 原廠韌體解析（結構、密碼、RCE、簽章、升級器） | [韌體解析報告.md](docs/zh/韌體解析報告.md) | [firmware-analysis.md](docs/en/firmware-analysis.md) |
| DVRIP 指令分派（76 個 `OP*` → 處理函式） | [DVRIP指令分派分析.md](docs/zh/DVRIP指令分派分析.md) | [dvrip-command-dispatch.md](docs/en/dvrip-command-dispatch.md) |
| OpenIPC IR／日夜控制——根因與修法 | [OpenIPC_紅外線控制分析.md](docs/zh/OpenIPC_紅外線控制分析.md) | [openipc-ir-control-analysis.md](docs/en/openipc-ir-control-analysis.md) |
| OpenIPC IR 實機驗證清單 | [OpenIPC_紅外線驗證清單.md](docs/zh/OpenIPC_紅外線驗證清單.md) | [openipc-ir-verification-checklist.md](docs/en/openipc-ir-verification-checklist.md) |
| OpenIPC G5SF WebUI 腳位 patch（上游） | [OpenIPC_G5SF_webui_pinmap_patch.md](docs/zh/OpenIPC_G5SF_webui_pinmap_patch.md) | [openipc-g5sf-webui-pinmap-patch.md](docs/en/openipc-g5sf-webui-pinmap-patch.md) |
| OpenIPC fork／自維護指南 | [OpenIPC_fork_自維護指南.md](docs/zh/OpenIPC_fork_自維護指南.md) | [openipc-fork-maintenance-guide.md](docs/en/openipc-fork-maintenance-guide.md) |
| 大華 HFW2643M-A-IL2（SigmaStar SSC378Q）：OpenIPC 可行性 | [大華_HFW2643M_OpenIPC可行性.md](docs/zh/大華_HFW2643M_OpenIPC可行性.md) | [dahua-hfw2643m-openipc-feasibility.md](docs/en/dahua-hfw2643m-openipc-feasibility.md) |

## 目錄結構

```
.
├── docs/en/   分析報告（英文）
├── docs/zh/   分析報告（繁體中文）
├── tools/     解包／解碼腳本
└── stock/     dvrip_op_to_function.csv（DVRIP 指令 → 處理函式對照表）
```

### `tools/`

皆以 `argv` 傳入路徑、無硬編路徑。

| 腳本 | 用途 |
|---|---|
| [uncramfs.py](tools/uncramfs.py) | 抽取 cramfs 影像（macOS 無 cramfs 工具時用）：`python3 tools/uncramfs.py <img> <outdir>` |
| [xmfv_decode.py](tools/xmfv_decode.py) | 解碼 XMFV1001 混淆的 JSON（`/usr/jsons/*.json`）：`python3 tools/xmfv_decode.py <src_dir> <dst_dir>` |
| [dahua_fw_inspect.py](tools/dahua_fw_inspect.py) | 檢查大華 V3 韌體：還原 `DH` magic 的 ZIP 並解開，或分析 `SS` 加密容器：`python3 tools/dahua_fw_inspect.py <fw.bin> [outdir]` |

### 不納入本 repo 的內容

為了保持 repo 精簡、避免散布專有程式碼，以下以 `.gitignore` 排除。它們只在作者本機、而且**可重新產生**（報告有寫方法）：

- **韌體映像**（`firmware/*.bin`）——可從裝置或 OpenIPC/xmupdates 鏡像取得。
- **大華韌體與解包產物**（`dahua/firmware/`、`dahua/extract/`）——可從大華官方伺服器重新下載，網址見報告。
- **反組譯虛擬碼**（`stock/decompiled/`、`openipc/decompiled_majestic/`）——用 `rea decompile-all <bin> --provider ghidra`（Ghidra 12.2）重產。
- **解包的檔案系統**（`stock/rootfs/`、`stock/images/`、`openipc/rootfs/`、`openipc/rootfs.sqfs`、`openipc/zip/`）。
- **原廠 `App` 的逆向虛擬碼與解碼設定**（`stock/key_functions/*.c`、`stock/jsons_dec/*.json`）——衍生自雄邁專有 binary；報告內文已附引用片段，`tools/xmfv_decode.py` 可重現解碼 JSON。
- **上游 `OpenIPC/majestic-webui` 原始碼**（`openipc/majestic-webui-src/`）——自上游 clone。

> 注意：`majestic` 本體是**閉源** binary（Prosperity 授權）；其 pinmux／pad 邏輯僅作分析、未在此散布。可落地、source-available 的槓桿是 MIT 授權的 `firmware` / `majestic-webui` / `wiki` 專案。

## 來源驗證

分析對象 = Xiongmai IVG-G5SF，XM 裝置 ID **000889S3**，硬體字串 `IPC_GK7205V500_G5SF`。原廠 `_all.bin`（SHA256 `e58a1b8a63c5b23b36ab0f1cd590cfd80a5240af74a6b16d59ab7d40b39bde73`）與 OpenIPC/xmupdates 鏡像的官方 XM stock 映像**位元組一致**，確認為**雄邁原廠**而非 OpenIPC 韌體。
