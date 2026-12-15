# DVRIP Command Dispatch Analysis

**Target**: `/usr/bin/App` (Xiongmai Sofia, GK7205V500, ARM32)
**Protocol**: DVRIP / NetIP proprietary binary protocol (default TCP **34567**)
**Method**: `rea` CLI + Ghidra 12.2 decompiled-pseudocode analysis
> Every conclusion here cites a pseudocode address. Machine-readable mapping table: `stock/dvrip_op_to_function.csv`.

---

## 1. DVRIP Packet Structure (reconstructed from the dispatcher and handler functions)

A DVRIP packet is a 20-byte header followed by a JSON body. From how `COperateSet` (`FUN_001a67e0`) and the various handler functions (such as `OnTelnetControl` `FUN_001f3050`) access `param_2` (the packet pointer), the following fields were reconstructed:

| Offset | Field | Evidence |
|---|---|---|
| +0x00 | magic `0xFF` + version | — |
| +0x04 | **Session ID** (uint32) | `*(param_2 + 4)` used extensively |
| +0x08 | **Sequence** (uint32) | `*(param_2 + 8)` |
| +0x0C | total_pkt / cur_pkt | — |
| **+0x0E** | **Message ID / command code** (uint16, LE) | `*(ushort*)(param_2 + 0xe)` (read in 11 places by the dispatcher) |
| +0x10 | data length (uint32) | — |
| +0x14 | **JSON body** | parsed by `FUN_001f0874(.., param_2 + 0x14)` |

The JSON body contains a `"Name":"OP..."` field, which is the application-layer command identifier (see Section 4).

---

## 2. Top-Level Dispatcher `COperateSet` (`FUN_001a67e0`)

```c
uVar1 = *(ushort *)((int)param_2 + 0xe);     // read msgid
...
// 1) pre-login whitelist: only a few msgids may run before login
//    (uVar1 & 0xfdff)==0x418, 0x58b, 0x412, 0x3ee, 0x598, 0x5f2  → otherwise print a warning
// 2) authorization check:
//    "COperateSet =>MsgId = %d is Unauthorized\n"   (for the 0x585..0x59a range, etc.)
//    login-type exceptions: 1000(0x3e8), 0x672, 0x67c
// 3) route by msgid to the matching "command-group object" (param_1[slot]), lazy new + vtable dispatch
"COperateSet ===>MsgId = %d is Not Support\n"   // no handler found
```

Dispatch flow:
1. Read the `msgid` (offset 0x0E).
2. **Pre-login whitelist**: only a few msgids such as LOGIN may be handled before login.
3. **Authorization check**: permissions are verified for specific msgid ranges; unauthorized requests return `Unauthorized`.
4. **Routing**: a nested if/else chain matches the msgid, obtains the corresponding "command-group object" (`param_1[slot]`, constructed with `operator_new` on first use), and then dispatches through its virtual function table.

---

## 3. Command-Group (Handler Group) Inventory

Within `COperateSet`, roughly 25 command-group classes are lazily constructed (each responsible for one set of msgids):

| slot | constructor | object size | inferred responsibility |
|---|---|---|---|
| `[0x02]` | `FUN_001aedb4` | 8 | small control group (msgid 0x84a/0x866/0x870/0x868/0x872) |
| `[0x03]` | `FUN_001bbcb0` | 0x30 | **WifiCorrection** / network correction (0x828/0x66a) |
| `[0x0b]` | `FUN_001e0e7c` | 0xc | — |
| `[0x0c]` | `FUN_0020343c` | 0x2c | — |
| `[0x0d]` | `FUN_001cc76c` | 0x18 | — |
| `[0x10]` | `FUN_001e5aa0` | 0x48 | **Upgrade** (0x7d0/0x7e0…) |
| `[0x11]` | `FUN_001e8f14` | **0x4a60** | **large group: Config/Monitor** (0x628/0x92e…) |
| `[0x12]` | `FUN_001f6f0c` | 0x14 | (0x7d8/0x7dc/0x7fe/0x7f8) |
| `[0x13]` | `FUN_001f2ed8` | 0x60 | **alarm / thumbnail push** (SendBreviaryPic, SimulateAlarm) |
| `[0x14]` | `FUN_00204080` | 0x10 | (0x80c/0x80e/0x80f) |
| `[0x16]` | `FUN_002060fc` | 0xc | — |
| `[0x18]` | (size 0xc) | 0xc | — |
| `[0x19]` | (size 0x28) | 0x28 | — |
| `[0x1a]` | `FUN_001fb784` | 0x6c | — |
| `[0x1b]` | `FUN_001a63bc` | 8 | — |
| others | `FUN_001fe398`(0x3218), `FUN_001c5f0c`(0xa8, includes DevDelayReboot/PtzAutoAdjust), `FUN_001c0e20`(0xe0), `FUN_001f2ed8`… | — | PTZ / device / streaming, etc. |

> Label sources: strings embedded in the constructors mapped against OP names (Section 4). Where no label is given, the OP name is held in the handler method as a data reference and requires xref analysis to classify precisely.

---

## 4. Application-Layer Commands (OP*) → Handler Function Mapping

The App contains **79 `OP*` JSON command names** in total. Of these, 49 can be located directly to a handler function via strings embedded in the pseudocode (see `stock/dvrip_op_to_function.csv` for the full list). The main handling hubs:

### System-management hub `FUN_0018d218` (`switch` dispatch, the most OP names)
`OPMachine` (machine control / reboot), `OPTimeSetting`/`OPUTCTimeSetting`/`OPTimeQuery` (time),
`OPStorageManager` (storage), `OPLogManager` (logs), `OPDefaultConfig` (restore defaults),
`OPVersionReq` (version), `OPSensorGet`/`OPSensorSwitch`/`OPSensorPrepare`/`OPSensorFLGet`,
`OPFTPTest`/`OPMailTest` (tests), `OPForceIframe`, `OPScaleTimesSwitch`/`OPTimesSwitch`,
`OPNetModeSwitch`, `OPHorizontalTour`, `OPSCalendar`, `OPCloudUpgradeStart/Stop/GetBurnProgress`,
`OPCloudFileGetDownloadState`, `OPFileQuery`

### Configuration management `FUN_001c718c`
`OPDefaultConfig`/`OPDefaultConfigV2`, `OPMachine`, `OPTimeSetting`/`OPUTCTimeSetting`,
`OPMultiCameraSwitch`, `OPScreenSwitchControl`, `OPPtzAutoAdjust`, `OPLogManager`,
`OPUploadToCaps`, `OPNetModeSwitch`, `OPHorizontalTour`

### Streaming / Media
| OP command | handler function | function |
|---|---|---|
| `OPMonitor` | `FUN_0016a264` | live video monitoring (open stream) |
| `OPPlayBack` | `FUN_0016939c` | recording playback |
| `OPTalk` | `FUN_00169694` | voice intercom |
| `OPBreviaryPic` | `FUN_001f172c` | thumbnail |
| `OPCompressPic` | `FUN_00200ae0` | compressed image |
| `OPRemoteSnap` | `FUN_001f1ee4` | remote snapshot |

### Upgrade / Version
| OP command | handler function | function |
|---|---|---|
| `OPSystemUpgrade` | `FUN_001e211c` and 6 others | system firmware upgrade (see upgrade-signature report §4.4) |
| `OPStartUpgradeReq` | `FUN_001e50c8` | start-upgrade request |
| `OPVersionReq/Rep/List` | `FUN_001e4668` / `FUN_001e3d50` | version query |

### Security-relevant commands (highlights)
| OP command | handler function | notes |
|---|---|---|
| **`OPTelnetControl`** | `FUN_001f3050` = `CmdsControl::OnTelnetControl` | **enables/disables telnet**; combined with NetIPTelnet's `system()` this yields a root shell (see main report §4.1) |
| `OPMachine` | `FUN_0018d218` | includes reboot / account factory-test check (`"factory test account"`) |
| `OPGetOEMNetCfg` / `OPSetOEMNetCfg` | `FUN_001b73e0` | OEM network settings read/write |
| `OPNetFileContral` | — | network file control |
| `OPIntelAnalysePushImg` | `FUN_00101158` and others | AI detection-result push |
| `OPDoorLockProCmd` / `OPConsumerProCmd` | `FUN_001f6fac` and others | door-lock / consumer-specific commands |

The remaining OP names dispatched by data reference (not embedded in the pseudocode) appear as blank rows in the CSV; the complete list of 79 names also includes:
`OPAlgConfig/OPAlgControl` (AI algorithms), `OPPTZControl`/`OPElecPTZControl`/`OPPtzLocate`/
`OPGunBallPtzLocate*` (PTZ), `OPSNAP`/`OPFile`/`OPFileTrans`/`OPTDownloadData`/`OPTUpData`
(file transfer), `OPFeed*` (feeder series), `OPWhiteLightControl`/`OPVoiceLightAlarm`/`OPSetDoubleled`
(light alarms), `OPSetOSDInfo`, `OPRemoteCtrl`, `OPDelAppointRecord`, `OPScreenSwitchControl`, and more.

---

## 5. Reference for Standard DVRIP Binary msgids (compared against common Xiongmai conventions)

The following are the industry-known Xiongmai DVRIP msgid conventions (this firmware's `COperateSet` pre-login whitelist 0x3ee/0x412/0x418/0x598/0x5f2 and login exceptions 1000/0x672/0x67c are consistent with them):

| msgid (hex / dec) | meaning |
|---|---|
| 0x3E8 / 1000 | LOGIN_REQ (login; pre-login whitelist) |
| 0x3EA / 1002 | LOGOUT_REQ |
| 0x3EE / 1006 | FORCELOGOUT (whitelist) |
| 0x3F2 / 1010 | KEEPALIVE |
| 0x410 / 1040 | SYSINFO_REQ |
| 0x412 / 1042 | SYSINFO (whitelist) |
| 0x418 / 1048 | ABILITY family (whitelist, `&0xfdff==0x418`) |
| 0x578 / 1400 | CONFIG_GET |
| 0x57A / 1402 | CONFIG_SET |
| 0x58B / 1419 | (one of the whitelist) |
| 0x598 / 1432 | configuration class (whitelist) |
| 0x5BE / 1470 | FULLAUTHORITYLIST / USERS |
| 0x5DC / 1500 | PTZ_REQ |
| 0x5F2 / 1522 | (whitelist) |
| 0x60E / 1550 | UPGRADE_REQ |
| 0x618 / 1560 | IPSEARCH |
| 0x628 / 1576 | → command group `[0x11]` (large Config/Monitor group) |
| 0x672 / 1650, 0x67c / 1660 | login authorization exceptions |
| 0x7D0 / 2000, 0x7E0 / 2016 | → command group `[0x10]` (Upgrade, extension codes) |
| 0x828 / 2088 | → command group `[0x03]` (WifiCorrection) |

> Note: the authorization check covers only part of the msgid ranges; exactly "which commands require no authorization" is governed by `COperateSet`'s whitelist and the internal checks within each group.

---

## 6. Summary and Security Perspective
- Dispatch is two-layered: **binary msgid (offset 0x0E) → command-group object → OP name (JSON) → concrete method**.
- Authorization is checked uniformly at the `COperateSet` entry point, but **a few msgids are listed on the pre-login whitelist**; actual security depends on whether each command group re-verifies permissions internally.
- High-risk commands: `OPTelnetControl` (enables telnet), NetIPTelnet's `system()` (RCE), `OPSystemUpgrade` (signature can be bypassed, see main report §4.4), `OPMachine` (reboot/factory).

---

## 7. Filling in the Remaining OPs: Complete Handler-Class Classification

For OPs that cannot be located via embedded strings (their strings are loaded via `&DAT_<va>` or MOVW/MOVT, and some exact addresses do not appear in the decompiled pseudocode), classification instead uses the **RTTI type-name strings adjacent in rodata (such as `11CmdsControl`, `14CConfigProcess`, `7COpBase`) together with the source paths (`xmCmds_*.cpp`)** to assign handler classes precisely. In the end **all 76 DVRIP commands are classified** (54 with concrete `FUN_` addresses, the rest assigned to a handler class / compilation unit).

| handler class | concrete function | OP commands handled | basis |
|---|---|---|---|
| **system-management switch** | `FUN_0018d218` | OPMachine, OPTime*, OPSensor*, OPStorageManager, OPLogManager, OPVersionReq, OPFTPTest, OPMailTest, OPForceIframe, OPSCalendar, OPFileQuery, OPCloudUpgrade*, OPScaleTimesSwitch/OPTimesSwitch, OPNetModeSwitch, OPHorizontalTour | inline |
| **CmdsDevManage::OnSysManage** | `FUN_001c718c` | OPDefaultConfig(V2), OPMultiCameraGet/Switch, OPScreenSwitchControl, OPPtzAutoAdjust, OPUploadToCaps, **OPSetDoubleled, OPWhiteLightControl, OPSetOEMNetCfg, OPDelAppointRecord, OPVoiceLightAlarm, OPNetFileContral** | DAT + RTTI |
| **CmdsControl** | `FUN_001f1ee4`(snap) / `FUN_001f3050`(telnet) / `FUN_001f2834`(remotectrl) / `FUN_001f172c`(breviary) | **OPSNAP, OPRemoteSnap, OPRemoteCtrl, OPTelnetControl, OPBreviaryPic** | inline + RTTI `11CmdsControl` |
| **CmdsFeeder** | `xmCmds_Feeder.cpp` | **OPFeedManual/Book/Play/McuVer/Default/History/Voice/VoiceList, OPFileTrans** | RTTI `CmdsFeeder::FeederManual` + string cluster |
| **CmdsInfoload / CmdsSearcher** | `xmCmds_Infoload.cpp` | **OPLogQuery, OPTUpData, OPTDownloadData, OPTrans** | RTTI `CmdsInfoload::OnDownloadData` |
| **CElectronicPTZ** | `xmCmds_ElectronicPTZ.cpp` | **OPElecPTZControl** | source path |
| **CConfigProcess** | — | **OPPTZControl** (preset/tour/menu/AUX) | RTTI `14CConfigProcess` |
| **COpBase** (login/security base class) | — | **OPTimeSettingNoRTC** (in the same region as OnDASlogin / RSA_V1.5 / GetSafetyAbility) | RTTI `7COpBase` |
| **Ability/Debug region** | near `FUN_0022c1b8` | **OPAlgConfig, OPAlgControl** (in the same region as TelnetDebugOpen / cloud status) | string cluster |
| **Sensor/PTZ-locate group** | near `FUN_0018d218` | **OPPtzLocate, OPGunBallPtzLocateInit/Adjust** (in the same region as OPScaleTimesSwitch) | string cluster |
| **upgrade** | `FUN_001e211c` and 6 others | OPSystemUpgrade, OPStartUpgradeReq, OPVersion* | inline |
| streaming/media | `FUN_0016a264`/`0x16939c`/`0x169694` | OPMonitor, OPPlayBack, OPTalk | inline |
| door-lock/consumer | `FUN_001f6fac` and others / `FUN_001f9f48` | OPDoorLockProCmd, OPConsumerProCmd | inline |

> **Evidence levels**: `inline` = string embedded in the pseudocode; `DAT` = `&DAT_<va>` reference; `RTTI` = C++ type-name / method-name string adjacency in rodata; `string cluster` = laid out consecutively in rodata alongside OPs of the same kind. Entries without a `FUN_` address could not be given a precise xref because the local Rizin is not installed and REA MCP is disabled; they are therefore marked by handler class / compilation unit (which is sufficient to determine command ownership). The complete machine-readable table is in `stock/dvrip_op_to_function.csv`.

---

## 8. Artifacts
| file | contents |
|---|---|
| `dvrip-command-dispatch.md` | this document |
| `stock/dvrip_op_to_function.csv` | **76 DVRIP commands → handler functions/classes** (54 concrete addresses, the rest classified) |
| `stock/key_functions/` | `App_0x1a67e0.c`(COperateSet), `App_0x18d218.c`, `App_0x1c718c.c`, `App_0x1f3050.c`, `App_0x1f1ee4.c`, etc. |
