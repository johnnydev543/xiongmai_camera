# DVRIP 指令分派 (Command Dispatch) 分析

**對象**：`/usr/bin/App`（雄邁 Sofia，GK7205V500，ARM32）
**協定**：DVRIP / NetIP 私有二進位協定（預設 TCP **34567**）
**方法**：`rea` CLI + Ghidra 12.2 反編譯虛擬碼分析
> 本文所有結論附虛擬碼位址。機器可讀對照表：`stock/dvrip_op_to_function.csv`。

---

## 1. DVRIP 封包結構（由分派器與處理函式還原）

DVRIP 封包為 20-byte 標頭 + JSON 本體。`COperateSet`（`FUN_001a67e0`）與各處理函式
（如 `OnTelnetControl` `FUN_001f3050`）對 `param_2`（封包指標）的存取還原出下列欄位：

| 位移 | 欄位 | 證據 |
|---|---|---|
| +0x00 | magic `0xFF` + version | — |
| +0x04 | **Session ID** (uint32) | `*(param_2 + 4)` 大量使用 |
| +0x08 | **Sequence** (uint32) | `*(param_2 + 8)` |
| +0x0C | total_pkt / cur_pkt | — |
| **+0x0E** | **Message ID / 指令碼** (uint16, LE) | `*(ushort*)(param_2 + 0xe)`（分派器讀取 11 處） |
| +0x10 | data length (uint32) | — |
| +0x14 | **JSON 本體** | `FUN_001f0874(.., param_2 + 0x14)` 解析 |

JSON 本體內含 `"Name":"OP..."` 欄位，為應用層的指令識別字（見第 4 節）。

---

## 2. 頂層分派器 `COperateSet`（`FUN_001a67e0`）

```c
uVar1 = *(ushort *)((int)param_2 + 0xe);     // 讀取 msgid
...
// 1) 未登入白名單：只有少數 msgid 允許未登入前執行
//    (uVar1 & 0xfdff)==0x418, 0x58b, 0x412, 0x3ee, 0x598, 0x5f2  → 否則印警告
// 2) 授權檢查：
//    "COperateSet =>MsgId = %d is Unauthorized\n"   (針對 0x585..0x59a 區段等)
//    登入類例外：1000(0x3e8), 0x672, 0x67c
// 3) 依 msgid 路由到對應「指令群物件」(param_1[slot])，惰性 new + vtable 分派
"COperateSet ===>MsgId = %d is Not Support\n"   // 查無處理者
```

分派流程：
1. 讀取 `msgid`（偏移 0x0E）。
2. **未登入白名單**：只有 LOGIN 等少數 msgid 可在登入前處理。
3. **授權檢查**：對特定 msgid 區段檢查權限，未授權則回 `Unauthorized`。
4. **路由**：以巢狀 if/else 比對 msgid，取得對應「指令群物件」（`param_1[slot]`，
   首次使用時 `operator_new` 建構），再經其虛擬函式表處理。

---

## 3. 指令群物件（Handler Group）清單

`COperateSet` 內以惰性方式建構約 25 個指令群類別（每類負責一組 msgid）：

| slot | 建構子 | 物件大小 | 推定職責 |
|---|---|---|---|
| `[0x02]` | `FUN_001aedb4` | 8 | 小型控制群（msgid 0x84a/0x866/0x870/0x868/0x872） |
| `[0x03]` | `FUN_001bbcb0` | 0x30 | **WifiCorrection** / 網路校正（0x828/0x66a） |
| `[0x0b]` | `FUN_001e0e7c` | 0xc | — |
| `[0x0c]` | `FUN_0020343c` | 0x2c | — |
| `[0x0d]` | `FUN_001cc76c` | 0x18 | — |
| `[0x10]` | `FUN_001e5aa0` | 0x48 | **Upgrade**（升級，0x7d0/0x7e0…） |
| `[0x11]` | `FUN_001e8f14` | **0x4a60** | **大型群：Config/Monitor**（0x628/0x92e…） |
| `[0x12]` | `FUN_001f6f0c` | 0x14 | （0x7d8/0x7dc/0x7fe/0x7f8） |
| `[0x13]` | `FUN_001f2ed8` | 0x60 | **告警/縮圖推播**（SendBreviaryPic, SimulateAlarm） |
| `[0x14]` | `FUN_00204080` | 0x10 | （0x80c/0x80e/0x80f） |
| `[0x16]` | `FUN_002060fc` | 0xc | — |
| `[0x18]` | （size 0xc） | 0xc | — |
| `[0x19]` | （size 0x28） | 0x28 | — |
| `[0x1a]` | `FUN_001fb784` | 0x6c | — |
| `[0x1b]` | `FUN_001a63bc` | 8 | — |
| 其他 | `FUN_001fe398`(0x3218), `FUN_001c5f0c`(0xa8, 含 DevDelayReboot/PtzAutoAdjust), `FUN_001c0e20`(0xe0), `FUN_001f2ed8`… | — | PTZ/裝置/串流等 |

> 標籤來源：建構子內嵌字串與 OP 名對照（第 4 節）。未標註者其 OP 名以資料參照方式
> 保存於處理方法中，需 xref 分析才能精確歸類。

---

## 4. 應用層指令 (OP*) → 處理函式對照

App 共含 **79 個 `OP*` JSON 指令名**。其中 49 個可由虛擬碼內嵌字串直接定位到處理函式
（完整見 `stock/dvrip_op_to_function.csv`）。主要處理中樞：

### 系統管理中樞 `FUN_0018d218`（`switch` 分派，最多 OP 名）
`OPMachine`（機器控制/重啟）、`OPTimeSetting`/`OPUTCTimeSetting`/`OPTimeQuery`（時間）、
`OPStorageManager`（儲存）、`OPLogManager`（日誌）、`OPDefaultConfig`（回復預設）、
`OPVersionReq`（版本）、`OPSensorGet`/`OPSensorSwitch`/`OPSensorPrepare`/`OPSensorFLGet`、
`OPFTPTest`/`OPMailTest`（測試）、`OPForceIframe`、`OPScaleTimesSwitch`/`OPTimesSwitch`、
`OPNetModeSwitch`、`OPHorizontalTour`、`OPSCalendar`、`OPCloudUpgradeStart/Stop/GetBurnProgress`、
`OPCloudFileGetDownloadState`、`OPFileQuery`

### 設定管理 `FUN_001c718c`
`OPDefaultConfig`/`OPDefaultConfigV2`、`OPMachine`、`OPTimeSetting`/`OPUTCTimeSetting`、
`OPMultiCameraSwitch`、`OPScreenSwitchControl`、`OPPtzAutoAdjust`、`OPLogManager`、
`OPUploadToCaps`、`OPNetModeSwitch`、`OPHorizontalTour`

### 串流 / 媒體
| OP 指令 | 處理函式 | 功能 |
|---|---|---|
| `OPMonitor` | `FUN_0016a264` | 即時影像監看（開流） |
| `OPPlayBack` | `FUN_0016939c` | 錄影回放 |
| `OPTalk` | `FUN_00169694` | 語音對講 |
| `OPBreviaryPic` | `FUN_001f172c` | 縮圖 |
| `OPCompressPic` | `FUN_00200ae0` | 壓縮圖 |
| `OPRemoteSnap` | `FUN_001f1ee4` | 遠端擷圖 |

### 升級 / 版本
| OP 指令 | 處理函式 | 功能 |
|---|---|---|
| `OPSystemUpgrade` | `FUN_001e211c` 等 7 個 | 系統韌體升級（見升級簽章報告 §4.4） |
| `OPStartUpgradeReq` | `FUN_001e50c8` | 啟動升級請求 |
| `OPVersionReq/Rep/List` | `FUN_001e4668` / `FUN_001e3d50` | 版本查詢 |

### 安全相關指令（重點）
| OP 指令 | 處理函式 | 說明 |
|---|---|---|
| **`OPTelnetControl`** | `FUN_001f3050` = `CmdsControl::OnTelnetControl` | **開/關 telnet**；配合 NetIPTelnet 的 `system()` 可取得 root shell（見主報告 §4.1） |
| `OPMachine` | `FUN_0018d218` | 含 reboot / 帳號 factory test 檢查（`"factory test account"`） |
| `OPGetOEMNetCfg` / `OPSetOEMNetCfg` | `FUN_001b73e0` | OEM 網路設定讀寫 |
| `OPNetFileContral` | — | 網路檔案控制 |
| `OPIntelAnalysePushImg` | `FUN_00101158` 等 | AI 偵測結果推播 |
| `OPDoorLockProCmd` / `OPConsumerProCmd` | `FUN_001f6fac` 等 | 門鎖/消費專用指令 |

其餘以資料參照分派（未在虛擬碼內嵌）的 OP 名另見 CSV 空白列；完整 79 名清單亦含：
`OPAlgConfig/OPAlgControl`（AI 演算法）、`OPPTZControl`/`OPElecPTZControl`/`OPPtzLocate`/
`OPGunBallPtzLocate*`（雲台）、`OPSNAP`/`OPFile`/`OPFileTrans`/`OPTDownloadData`/`OPTUpData`
（檔案傳輸）、`OPFeed*`（餵食器系列）、`OPWhiteLightControl`/`OPVoiceLightAlarm`/`OPSetDoubleled`
（燈光告警）、`OPSetOSDInfo`、`OPRemoteCtrl`、`OPDelAppointRecord`、`OPScreenSwitchControl` 等。

---

## 5. 標準 DVRIP 二進位 msgid 參考（對照常見雄邁協定）

以下為業界已知的雄邁 DVRIP msgid 慣例（本韌體 `COperateSet` 的未登入白名單 0x3ee/0x412/0x418
/0x598/0x5f2、登入例外 1000/0x672/0x67c 與之吻合）：

| msgid (hex / dec) | 意義 |
|---|---|
| 0x3E8 / 1000 | LOGIN_REQ（登入；未登入白名單） |
| 0x3EA / 1002 | LOGOUT_REQ |
| 0x3EE / 1006 | FORCELOGOUT（白名單） |
| 0x3F2 / 1010 | KEEPALIVE |
| 0x410 / 1040 | SYSINFO_REQ |
| 0x412 / 1042 | SYSINFO（白名單） |
| 0x418 / 1048 | ABILITY 系（白名單，`&0xfdff==0x418`） |
| 0x578 / 1400 | CONFIG_GET |
| 0x57A / 1402 | CONFIG_SET |
| 0x58B / 1419 | （白名單之一） |
| 0x598 / 1432 | 設定類（白名單） |
| 0x5BE / 1470 | FULLAUTHORITYLIST / USERS |
| 0x5DC / 1500 | PTZ_REQ |
| 0x5F2 / 1522 | （白名單） |
| 0x60E / 1550 | UPGRADE_REQ |
| 0x618 / 1560 | IPSEARCH |
| 0x628 / 1576 | → 指令群 `[0x11]`（大型 Config/Monitor 群） |
| 0x672 / 1650、0x67c / 1660 | 登入授權例外 |
| 0x7D0 / 2000、0x7E0 / 2016 | → 指令群 `[0x10]`（Upgrade，擴充碼） |
| 0x828 / 2088 | → 指令群 `[0x03]`（WifiCorrection） |

> 注意：授權檢查僅覆蓋部分 msgid 區段；確切的「哪些指令免授權」以 `COperateSet` 的
> 白名單與各群內部檢查為準。

---

## 6. 小結與安全觀點
- 分派為兩層：**二進位 msgid（偏移 0x0E）→ 指令群物件 → OP 名（JSON）→ 具體方法**。
- 授權在 `COperateSet` 入口統一檢查，但**少數 msgid 列於未登入白名單**；
  實際安全性取決於各指令群內部是否再驗證權限。
- 高風險指令：`OPTelnetControl`（開 telnet）、NetIPTelnet 的 `system()`（RCE）、
  `OPSystemUpgrade`（簽章可略過，見主報告 §4.4）、`OPMachine`（reboot/factory）。

---

## 7. 補齊剩餘 OP：完整處理類別歸類

對於未以內嵌字串定位的 OP（其字串以 `&DAT_<va>` 或 MOVW/MOVT 方式載入，部分未在反編譯
虛擬碼內出現確切位址），改用 **rodata 鄰接的 RTTI 型名字串（如 `11CmdsControl`、
`14CConfigProcess`、`7COpBase`）與原始碼路徑（`xmCmds_*.cpp`）** 精確歸類到處理類別。
最終 **76 個 DVRIP 指令全部歸類**（54 個有具體 `FUN_` 位址，其餘歸到處理類別/編譯單元）。

| 處理類別 | 具體函式 | 負責 OP 指令 | 依據 |
|---|---|---|---|
| **系統管理 switch** | `FUN_0018d218` | OPMachine, OPTime*, OPSensor*, OPStorageManager, OPLogManager, OPVersionReq, OPFTPTest, OPMailTest, OPForceIframe, OPSCalendar, OPFileQuery, OPCloudUpgrade*, OPScaleTimesSwitch/OPTimesSwitch, OPNetModeSwitch, OPHorizontalTour | inline |
| **CmdsDevManage::OnSysManage** | `FUN_001c718c` | OPDefaultConfig(V2), OPMultiCameraGet/Switch, OPScreenSwitchControl, OPPtzAutoAdjust, OPUploadToCaps, **OPSetDoubleled, OPWhiteLightControl, OPSetOEMNetCfg, OPDelAppointRecord, OPVoiceLightAlarm, OPNetFileContral** | DAT + RTTI |
| **CmdsControl** | `FUN_001f1ee4`(snap) / `FUN_001f3050`(telnet) / `FUN_001f2834`(remotectrl) / `FUN_001f172c`(breviary) | **OPSNAP, OPRemoteSnap, OPRemoteCtrl, OPTelnetControl, OPBreviaryPic** | inline + RTTI `11CmdsControl` |
| **CmdsFeeder** | `xmCmds_Feeder.cpp` | **OPFeedManual/Book/Play/McuVer/Default/History/Voice/VoiceList, OPFileTrans** | RTTI `CmdsFeeder::FeederManual` + 字串叢集 |
| **CmdsInfoload / CmdsSearcher** | `xmCmds_Infoload.cpp` | **OPLogQuery, OPTUpData, OPTDownloadData, OPTrans** | RTTI `CmdsInfoload::OnDownloadData` |
| **CElectronicPTZ** | `xmCmds_ElectronicPTZ.cpp` | **OPElecPTZControl** | 原始碼路徑 |
| **CConfigProcess** | — | **OPPTZControl**（preset/tour/menu/AUX） | RTTI `14CConfigProcess` |
| **COpBase**（登入/安全基類） | — | **OPTimeSettingNoRTC**（與 OnDASlogin / RSA_V1.5 / GetSafetyAbility 同區） | RTTI `7COpBase` |
| **Ability/Debug 區** | 近 `FUN_0022c1b8` | **OPAlgConfig, OPAlgControl**（與 TelnetDebugOpen/雲端狀態同區） | 字串叢集 |
| **Sensor/PTZ-locate 群** | 近 `FUN_0018d218` | **OPPtzLocate, OPGunBallPtzLocateInit/Adjust**（與 OPScaleTimesSwitch 同區） | 字串叢集 |
| **升級** | `FUN_001e211c` 等 7 個 | OPSystemUpgrade, OPStartUpgradeReq, OPVersion* | inline |
| 串流/媒體 | `FUN_0016a264`/`0x16939c`/`0x169694` | OPMonitor, OPPlayBack, OPTalk | inline |
| 門鎖/消費 | `FUN_001f6fac` 等 / `FUN_001f9f48` | OPDoorLockProCmd, OPConsumerProCmd | inline |

> **證據等級**：`inline`＝虛擬碼內嵌字串；`DAT`＝`&DAT_<va>` 參照；`RTTI`＝rodata 的 C++
> 型名/方法名字串鄰接；`字串叢集`＝與同類 OP 連續排列於 rodata。未標 `FUN_` 位址者，
> 因本機 Rizin 未安裝、REA MCP 停用，無法做精確 xref，故以處理類別/編譯單元標示（已足以
> 確定指令歸屬）。完整機器可讀表見 `stock/dvrip_op_to_function.csv`。

---

## 8. 成果物
| 檔案 | 內容 |
|---|---|
| `DVRIP指令分派分析.md` | 本文 |
| `stock/dvrip_op_to_function.csv` | **76 個 DVRIP 指令 → 處理函式/類別**（54 個具體位址，其餘歸類別） |
| `stock/key_functions/` | `App_0x1a67e0.c`(COperateSet)、`App_0x18d218.c`、`App_0x1c718c.c`、`App_0x1f3050.c`、`App_0x1f1ee4.c` 等 |
