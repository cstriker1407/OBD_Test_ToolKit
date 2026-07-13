// GEN BLOCK BEGIN Include
#define TSMP_IMPL
#include "TSMaster.h"
#include "MPLibrary.h"
#include "Database.h"
#include "TSMasterBaseInclude.h"
#include "Configuration.h"
// GEN BLOCK END Include

// INLINE BEGIN isotp.h
// =============================================================================
// isotp.h  —  ISO 15765-2 (ISO-TP) 通用工具
// 所有 phase 脚本共用. 实现 SF/FF/CF/FC 处理.
// =============================================================================
#ifndef OBD_TOOLKIT_ISOTP_H
#define OBD_TOOLKIT_ISOTP_H

// 注意: 本头文件需在 TSMaster MiniProgram 的 GEN BLOCK Include 之后使用,
// 因为它用到了 TSMaster 提供的类型 (TCAN, TCANFD, com.transmit_can_async 等).

// -----------------------------------------------------------------------------
// 全局 RX 环形缓冲 (各 phase 脚本可复用)
// -----------------------------------------------------------------------------
#ifndef ISOTP_RX_BUF_SIZE
#define ISOTP_RX_BUF_SIZE 512
#endif

#ifndef ISOTP_PADDING_BYTE
#define ISOTP_PADDING_BYTE 0x00
#endif

static volatile s32  g_isotp_rx_head = 0;
static volatile s32  g_isotp_rx_tail = 0;
static TCANFD       g_isotp_rx_buf[ISOTP_RX_BUF_SIZE];

// 由 phase 脚本在 On_CAN_FD_Rx 回调中调用
static void isotp_rx_push(const TCANFD* p) {
    if (p == NULL) return;
    if (p->FProperties & 0x01) return;   // TX 帧, 忽略
    s32 next = (g_isotp_rx_head + 1) & (ISOTP_RX_BUF_SIZE - 1);
    if (next == g_isotp_rx_tail) {
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
    }
    g_isotp_rx_buf[g_isotp_rx_head] = *p;
    g_isotp_rx_head = next;
}

static void isotp_rx_clear(void) {
    g_isotp_rx_tail = g_isotp_rx_head;
}

// -----------------------------------------------------------------------------
// 发送: 单帧 (SF) — 数据长度 1-7
// -----------------------------------------------------------------------------
static void isotp_send_sf(s32 chn, s32 id, const u8* data, s32 len) {
    if (len < 1 || len > 7) return;
    TCAN c;
    memset(&c, 0, sizeof(c));
    c.FIdxChn     = (u8)chn;
    c.FIdentifier = id;
    c.FDLC        = 8;
    c.FData[0] = (u8)len;
    for (s32 i = 0; i < len; i++) c.FData[i + 1] = data[i];
    for (s32 i = len + 1; i < 8; i++) c.FData[i] = ISOTP_PADDING_BYTE;
    com.transmit_can_async(&c);
}

// -----------------------------------------------------------------------------
// 发送: 29-bit 扩展 ID 单帧 (FProperties bit 1 = IDE 标志)
// -----------------------------------------------------------------------------
static void isotp_send_sf_ext(s32 chn, u32 id, const u8* data, s32 len) {
    if (len < 1 || len > 7) return;
    TCAN c;
    memset(&c, 0, sizeof(c));
    c.FIdxChn     = (u8)chn;
    c.FIdentifier = (s32)id;
    c.FDLC        = 8;
    c.FProperties = 0x02;       // IDE = 1, 29-bit extended
    c.FData[0] = (u8)len;
    for (s32 i = 0; i < len; i++) c.FData[i + 1] = data[i];
    for (s32 i = len + 1; i < 8; i++) c.FData[i] = ISOTP_PADDING_BYTE;
    com.transmit_can_async(&c);
}

// -----------------------------------------------------------------------------
// 发送: 流控帧 (FC) — 接收方在收到 FF 后回 FC
// -----------------------------------------------------------------------------
static void isotp_send_fc(s32 chn, s32 req_id) {
    TCAN c;
    memset(&c, 0, sizeof(c));
    c.FIdxChn     = (u8)chn;
    c.FIdentifier = req_id;
    c.FDLC        = 8;
    c.FData[0] = 0x30;
    for (s32 i = 1; i < 8; i++) c.FData[i] = ISOTP_PADDING_BYTE;
    com.transmit_can_async(&c);
}

// -----------------------------------------------------------------------------
// 收响应: 返回 0=POS, 1=NRC (nrc_out 写入), 2=TIMEOUT
//   仅处理 SF, 不处理多帧响应 (复杂场景请单独写)
// -----------------------------------------------------------------------------
static s32 isotp_wait_resp_sf(s32 resp_id, u8 req_sid, s32 timeout_ms,
                               u8* nrc_out) {
    s64 start;
    app.get_timestamp(&start);
    s32 pending = 0;
    const s32 MAX_PENDING = 5;

    while (true) {
        s64 now;
        app.get_timestamp(&now);
        if ((now - start) / 1000 >= timeout_ms) return 2;
        if (g_isotp_rx_tail == g_isotp_rx_head) continue;
        TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
        if (f.FIdentifier != resp_id) continue;

        u8 pci = f.FData[0];
        if ((pci >> 4) != 0) continue;
        s32 len = pci & 0x0F;
        if (len < 2) continue;
        if (f.FData[1] == 0x7F && f.FData[2] == req_sid) {
            u8 nrc = f.FData[3];
            if (nrc == 0x78) {
                pending++;
                if (pending > MAX_PENDING) { *nrc_out = 0x78; return 1; }
                app.get_timestamp(&start);
                continue;
            }
            *nrc_out = nrc;
            return 1;
        }
        if (f.FData[1] == (req_sid + 0x40)) return 0;
    }
}

#endif // OBD_TOOLKIT_ISOTP_H
// INLINE END isotp.h
// INLINE BEGIN uds_dict.h
// =============================================================================
// uds_dict.h — UDS / OBD-II 常量字典
// =============================================================================
#ifndef OBD_TOOLKIT_UDS_DICT_H
#define OBD_TOOLKIT_UDS_DICT_H

// 注: OBD_CHN / BAUDRATE_KBPS 由 phase_inputs.h 提供 (来自 intel/project_meta.json).

// 广播 ID
#define UDS_BROADCAST_11BIT    0x7DF
#define UDS_BROADCAST_29BIT    0x18DB33F1

// ISO 15765-4 OBD-II 标准物理寻址
#define UDS_OBD_PHY_REQ_BEGIN  0x7E0
#define UDS_OBD_PHY_REQ_END    0x7E7
#define UDS_OBD_PHY_RESP_BEGIN 0x7E8
#define UDS_OBD_PHY_RESP_END   0x7EF

// UDS SID (常用)
#define UDS_SID_DIAG_SESSION   0x10
#define UDS_SID_ECU_RESET      0x11
#define UDS_SID_CLEAR_DTC      0x14
#define UDS_SID_READ_DTC       0x19
#define UDS_SID_READ_DID       0x22
#define UDS_SID_READ_MEM       0x23
#define UDS_SID_SEC_ACCESS     0x27
#define UDS_SID_COMM_CONTROL   0x28
#define UDS_SID_AUTHENTICATION 0x29
#define UDS_SID_READ_DID_PER   0x2A
#define UDS_SID_DYNAMIC_DID    0x2C
#define UDS_SID_WRITE_DID      0x2E
#define UDS_SID_IO_CONTROL     0x2F
#define UDS_SID_ROUTINE        0x31
#define UDS_SID_REQ_DOWNLOAD   0x34
#define UDS_SID_REQ_UPLOAD     0x35
#define UDS_SID_TRANSFER_DATA  0x36
#define UDS_SID_TRANSFER_EXIT  0x37
#define UDS_SID_WRITE_MEM      0x3D
#define UDS_SID_TESTER_PRESENT 0x3E

// UDS NRC
#define UDS_NRC_GENERAL_REJECT             0x10
#define UDS_NRC_SVC_NOT_SUPPORTED          0x11
#define UDS_NRC_SUB_FUNC_NOT_SUPPORTED     0x12
#define UDS_NRC_LENGTH_ERR                 0x13
#define UDS_NRC_RESP_TOO_LONG              0x14
#define UDS_NRC_BUSY_REPEAT                0x21
#define UDS_NRC_CONDITIONS_NOT_CORRECT     0x22
#define UDS_NRC_REQUEST_SEQUENCE_ERR       0x24
#define UDS_NRC_OUT_OF_RANGE               0x31
#define UDS_NRC_SEC_ACCESS_DENIED          0x33
#define UDS_NRC_INVALID_KEY                0x35
#define UDS_NRC_EXCEED_ATTEMPTS            0x36
#define UDS_NRC_TIME_DELAY_NOT_EXPIRED     0x37
#define UDS_NRC_UD_NOT_ACCEPTED            0x70
#define UDS_NRC_TRANSFER_SUSPENDED         0x71
#define UDS_NRC_GENERAL_PROG_FAILURE       0x72
#define UDS_NRC_WRONG_BLOCK_SEQ            0x73
#define UDS_NRC_RESPONSE_PENDING           0x78
#define UDS_NRC_SUB_FUNC_NOT_IN_SESSION    0x7E
#define UDS_NRC_SVC_NOT_IN_SESSION         0x7F

// Session
#define UDS_SESSION_DEFAULT       0x01
#define UDS_SESSION_PROGRAMMING   0x02
#define UDS_SESSION_EXTENDED      0x03
#define UDS_SESSION_SAFETY_SYSTEM 0x04

static const char* uds_nrc_name(u8 nrc) {
    switch (nrc) {
    case 0x11: return "SvcNotSupported";
    case 0x12: return "SubFuncNotSupported";
    case 0x13: return "LengthErr";
    case 0x22: return "CondNotCorrect";
    case 0x24: return "SeqErr";
    case 0x31: return "OutOfRange";
    case 0x33: return "SecAccessDenied";
    case 0x35: return "InvalidKey";
    case 0x36: return "ExceedAttempts";
    case 0x37: return "TimeDelayNotExpired";
    case 0x70: return "UploadDownloadNotAccepted";
    case 0x78: return "ResponsePending";
    case 0x7E: return "SubFuncNotSupInSession";
    case 0x7F: return "SvcNotSupInSession";
    default:   return "?";
    }
}

#endif // OBD_TOOLKIT_UDS_DICT_H
// INLINE END uds_dict.h
// INLINE BEGIN phase_inputs.h
// =============================================================================
// phase_inputs.h
// AUTO-GENERATED by OBD Test ToolKit web/generators/phase_inputs_gen.py
// 不要手工编辑! 修改 intel/*.json 后在 web 端点 "刷新脚本输入".
//
// 由所有 phase 脚本共用. 包含: ECU 列表 / 红线 / 项目元信息.
// =============================================================================

#ifndef PHASE_INPUTS_H
#define PHASE_INPUTS_H

// Generated: 2026-06-27T15:49:22 (触发自 phase 06)

// Project: 1.1 2026.01

// ---- OBD interface (from intel/project_meta.json) ----
#define BAUDRATE_KBPS  500
#define OBD_CHN        0    // TSMaster UI: CAN 1

// ---- ECU list (from intel/ecus.json) ----
struct ecu_def_t {
    int  resp;
    int  req;
    int  padding;
    const char* identity;
};

#define N_ECUS  10
static const ecu_def_t g_ecus_list[] = {
    { 0X70E, 0X706, 0X00, "tbox" },
    { 0x749, 0x741, 0x00, "" },
    { 0x759, 0x751, 0x00, "" },
    { 0x779, 0x771, 0x00, "" },
    { 0x77F, 0x777, 0x00, "" },
    { 0x78C, 0x784, 0x00, "" },
    { 0x7C8, 0x7C0, 0x00, "" },
    { 0x7C9, 0x7C1, 0x00, "" },
    { 0x7EE, 0x7E6, 0x00, "" },
    { 0x7EF, 0x7E7, 0x00, "" },
};

// ---- Per-ECU SID 0x10 (DiagnosticSessionControl) 支持提示 (来自 phase 02) ----
// 1 = 支持, phase 03 应探测; 0 = NRC_11 ServiceNotSupported, phase 03 可跳过.
static const int g_ecu_supports_sid10[10] = { 1, 1, 1, 1, 1, 1, 1, 1, 1, 1 };
#define HAS_PHASE02_HINTS  1

// ---- Red lines (摘选, 详情见 intel/red_lines.json) ----
#define MAX_TEST_DURATION_MIN  60
#define SECACCESS_SEND_KEY_ALLOWED  0


#endif // PHASE_INPUTS_H
// INLINE END phase_inputs.h

// ============================================================================
// Phase 04 — SecAccess 安全访问机制分析
// ============================================================================
// 对每个 ECU (extended session 下):
//   * 枚举 SecAccess level (0x01/0x03/0x05/0x07/0x09/0x0B/0x11/0x21/0x41/0x61)
//   * 对支持的 level: 重复 RequestSeed 多次, 记录 seed 用于强度分析
//   * 不发 SendKey (除非红线允许), 避免 lockout
//
// 日志格式 (parser 依赖):
//   [p04] LEVEL_PROBE ecu=0x77F level=0x01 result=POS seed_len=4
//   [p04] SEED ecu=0x77F level=0x01 idx=0 hex=12345678
//   [p04] LEVEL_PROBE ecu=0x77F level=0x03 result=NRC_12
//   [p04] LOCKOUT_DETECTED ecu=0x77F nrc=0x36
//   [p04] SUMMARY total=N
// ============================================================================

#define PROBE_TIMEOUT_MS  1500
#define INTER_LEVEL_MS    1000   // 每两次 RequestSeed 间至少等 1s
#define SEED_SAMPLES      8       // 同一 level 取 seed 几次
#define MAX_SEED_BYTES    16

static bool enter_session(s32 req_id, s32 resp_id, u8 sess) {
    u8 req[2] = {UDS_SID_DIAG_SESSION, sess};
    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, 2);
    u8 nrc = 0;
    return isotp_wait_resp_sf(resp_id, UDS_SID_DIAG_SESSION, 1500, &nrc) == 0;
}

// 返回: 0=POS (写入 out_seed/out_seed_len), 1=NRC (nrc_out), 2=TIMEOUT
static s32 request_seed(s32 req_id, s32 resp_id, u8 level,
                         u8* out_seed, s32* out_seed_len, u8* nrc_out) {
    u8 req[2] = {UDS_SID_SEC_ACCESS, level};
    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, 2);

    s64 start;
    app.get_timestamp(&start);
    s32 pending = 0;
    while (true) {
        s64 now;
        app.get_timestamp(&now);
        if ((now - start) / 1000 >= PROBE_TIMEOUT_MS) return 2;
        if (g_isotp_rx_tail == g_isotp_rx_head) continue;
        TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
        if (f.FIdentifier != (u32)resp_id) continue;
        u8 pci = f.FData[0];
        if ((pci >> 4) != 0) continue;
        s32 len = pci & 0x0F;
        if (len < 2) continue;
        if (f.FData[1] == 0x7F && f.FData[2] == UDS_SID_SEC_ACCESS) {
            u8 nrc = f.FData[3];
            if (nrc == 0x78) {
                pending++;
                if (pending > 5) { *nrc_out = 0x78; return 1; }
                app.get_timestamp(&start);
                continue;
            }
            *nrc_out = nrc;
            return 1;
        }
        if (f.FData[1] == (UDS_SID_SEC_ACCESS + 0x40)) {
            s32 seed_len = len - 2;
            if (seed_len < 0) seed_len = 0;
            if (seed_len > MAX_SEED_BYTES) seed_len = MAX_SEED_BYTES;
            for (s32 i = 0; i < seed_len; i++) out_seed[i] = f.FData[3 + i];
            *out_seed_len = seed_len;
            return 0;
        }
    }
}

static void log_seed_hex(s32 ecu_resp, u8 level, s32 idx, const u8* seed, s32 len) {
    char buf[64];
    s32 pos = 0;
    for (s32 i = 0; i < len && pos < 60; i++) {
        s32 n = snprintf(buf + pos, 64 - pos, "%02X", seed[i]);
        if (n > 0) pos += n;
    }
    buf[pos] = 0;
    log("[p04] SEED ecu=0x%03X level=0x%02X idx=%d hex=%s", ecu_resp, level, idx, buf);
}

static void p04_main(void) {
    app.start_log_w_filename(".\\logs\\04_secaccess.blf");   // BLF 录制 (Logging 面板需配置 BLF)
    log("");
    log("##########################################################");
    log("# Phase 04 — SecAccess 安全访问 (ECU=%d)", N_ECUS);
    log("##########################################################");

    const u8 levels[] = {0x01, 0x03, 0x05, 0x07, 0x09, 0x0B, 0x11, 0x21, 0x41, 0x61};
    const s32 N_LEVELS = sizeof(levels)/sizeof(levels[0]);
    s32 total = 0;

    for (s32 i = 0; i < N_ECUS; i++) {
        const ecu_def_t& e = g_ecus_list[i];
        log("");
        log("---- ECU 0x%03X (%s) ----", e.resp, e.identity ? e.identity : "");

        if (!enter_session(e.req, e.resp, UDS_SESSION_EXTENDED)) {
            log("[p04] SKIP ecu=0x%03X reason=no_extended", e.resp);
            continue;
        }
        app.wait(200, "");

        bool aborted = false;
        for (s32 j = 0; j < N_LEVELS && !aborted; j++) {
            u8 lv = levels[j];

            u8 seed[MAX_SEED_BYTES] = {0};
            s32 seed_len = 0;
            u8 nrc = 0;
            s32 ret = request_seed(e.req, e.resp, lv, seed, &seed_len, &nrc);
            total++;

            if (ret == 0) {
                log("[p04] LEVEL_PROBE ecu=0x%03X level=0x%02X result=POS seed_len=%d",
                    e.resp, lv, seed_len);
                log_seed_hex(e.resp, lv, 0, seed, seed_len);

                // 多次采样 seed
                for (s32 k = 1; k < SEED_SAMPLES; k++) {
                    app.wait(INTER_LEVEL_MS, "");
                    u8 s2[MAX_SEED_BYTES] = {0};
                    s32 sl = 0;
                    u8 n2 = 0;
                    s32 r2 = request_seed(e.req, e.resp, lv, s2, &sl, &n2);
                    total++;
                    if (r2 == 0) {
                        log_seed_hex(e.resp, lv, k, s2, sl);
                    } else if (r2 == 1) {
                        if (n2 == 0x36 || n2 == 0x37) {
                            log("[p04] LOCKOUT_DETECTED ecu=0x%03X nrc=0x%02X", e.resp, n2);
                            aborted = true;
                            break;
                        }
                    }
                }
            } else if (ret == 1) {
                log("[p04] LEVEL_PROBE ecu=0x%03X level=0x%02X result=NRC_%02X",
                    e.resp, lv, nrc);
                if (nrc == 0x36 || nrc == 0x37) {
                    log("[p04] LOCKOUT_DETECTED ecu=0x%03X nrc=0x%02X", e.resp, nrc);
                    aborted = true;
                }
            } else {
                log("[p04] LEVEL_PROBE ecu=0x%03X level=0x%02X result=TIMEOUT", e.resp, lv);
            }
            app.wait(INTER_LEVEL_MS, "");
        }

        // 回 default
        enter_session(e.req, e.resp, UDS_SESSION_DEFAULT);
        app.wait(200, "");
    }

    log("");
    log("[p04] SUMMARY total=%d", total);
    log("[p04] 完成. 请导出日志.");
    app.terminate_application();
}

// CODE BLOCK BEGIN On_CAN_FD_Rx NewOn_CAN_FD_Rx1 LTEsLTEsLTE_
// CAN报文接收事件 "NewOn_CAN_FD_Rx1" 针对标识符 = 任意 (FD)
void on_canfd_rx_NewOn_CAN_FD_Rx1(const TCANFD* ACANFD) { try {  // 针对标识符 = 任意 (FD)
 try {
    isotp_rx_push(ACANFD);
} catch (...) { log_nok("CRASH"); app.terminate_application(); }

} catch (...) { log_nok("CRASH detected"); app.terminate_application(); }}
// CODE BLOCK END On_CAN_FD_Rx NewOn_CAN_FD_Rx1

// CODE BLOCK BEGIN On_Start NewOn_Start1
// 启动事件 "NewOn_Start1"
void on_start_NewOn_Start1(void) { try { // 程序启动事件
 try {
    p04_main();
} catch (...) { log_nok("CRASH"); app.terminate_application(); }

} catch (...) { log_nok("CRASH detected"); app.terminate_application(); }}
// CODE BLOCK END On_Start NewOn_Start1

// CODE BLOCK BEGIN Step_Function  NQ__
// 主step函数，执行周期 5 ms
void step(void) { try { // 周期 = 5 ms
 try {
} catch (...) { log_nok("CRASH"); app.terminate_application(); }

} catch (...) { log_nok("CRASH detected"); app.terminate_application(); }}
// CODE BLOCK END Step_Function 

// CODE BLOCK BEGIN Configuration
/* 
[UI]
UICommon=0,-1,-1,0,QyC0+sLrseC8rcb3IFtwMDRfc2VjYWNjZXNzXQ__,100,1540,8635089390704756428,0
ScriptName=p04_secaccess
DisplayName=p04_secaccess
DBDeps=(none)
LastBuildTime=2026-06-27 15:49:51*/
// CODE BLOCK END Configuration

