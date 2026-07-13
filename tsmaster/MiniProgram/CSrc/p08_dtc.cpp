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

// Generated: 2026-06-27T17:19:20 (触发自 phase 09)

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
// Phase 08 — DTC 故障诊断
// ============================================================================
// 对每个 ECU:
//   * SID 0x19 多 sub-function 探测 (0x01/0x02/0x0A/0x15)
//   * sub 0x01 NumberByMask FF → 当前 DTC 数量
//   * sub 0x0A SupportedDTC → 该 ECU 理论支持 DTC 总数
//   * sub 0x15 PermanentDTC → 法规要求项, 是否支持
//   * SID 0x14 ClearDTC 测试 (default session, 看是否接受)
//   * SID 0x85 ControlDTCSetting 测试 (extended session)
//
// 日志格式 (parser 依赖):
//   [p08] DTC_SUB ecu=0x70E sub=0x01 result=POS count=0
//   [p08] DTC_SUB ecu=0x70E sub=0x0A result=POS resp_len=120
//   [p08] DTC_SUB ecu=0x77F sub=0x15 result=NRC_12
//   [p08] CLEAR_DTC ecu=0x7C9 session=def result=POS
//   [p08] CTRL_DTC ecu=0x779 session=ext sub=0x01 result=POS
//   [p08] SUMMARY total=N
// ============================================================================

#define PROBE_TIMEOUT_MS  3000   // ClearDTC 慢, 给够时间
#define INTER_REQ_MS      100

static bool enter_session(s32 req_id, s32 resp_id, u8 sess) {
    u8 req[2] = {UDS_SID_DIAG_SESSION, sess};
    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, 2);
    u8 nrc = 0;
    return isotp_wait_resp_sf(resp_id, UDS_SID_DIAG_SESSION, 1500, &nrc) == 0;
}

// 探 SID 0x19 sub, 返回 0/1/2, 给出长度或 NRC
//   多帧响应直接当作 POS, 长度填 FF 的 total
static s32 probe_19_sub(s32 req_id, s32 resp_id, u8 sub, u8 param,
                         s32* out_len, u8* out_count, u8* nrc_out) {
    u8 req[3];
    req[0] = UDS_SID_READ_DTC;
    req[1] = sub;
    s32 req_len = (param != 0xFF || sub == 0x01 || sub == 0x02) ? 3 : 2;
    req[2] = param;

    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, req_len);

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
        u8 hi = pci >> 4;
        if (hi == 0) {
            s32 len = pci & 0x0F;
            if (len < 2) continue;
            if (f.FData[1] == 0x7F && f.FData[2] == UDS_SID_READ_DTC) {
                u8 nrc = f.FData[3];
                if (nrc == 0x78) {
                    pending++;
                    if (pending > 8) { *nrc_out = 0x78; return 1; }
                    app.get_timestamp(&start);
                    continue;
                }
                *nrc_out = nrc;
                return 1;
            }
            if (f.FData[1] == (UDS_SID_READ_DTC + 0x40)) {
                *out_len = len - 1;
                // sub 0x01 响应格式: 59 01 statusMask formatID countHi countLo
                if (sub == 0x01 && len >= 6) {
                    *out_count = f.FData[6];   // low byte of count, 假设 < 256
                }
                return 0;
            }
        }
        if (hi == 1) {
            s32 total = ((pci & 0x0F) << 8) | f.FData[1];
            if (f.FData[2] == (UDS_SID_READ_DTC + 0x40)) {
                *out_len = total;
                return 0;
            }
        }
    }
}

// 探 ClearDTC
static const char* probe_clear_dtc(s32 req_id, s32 resp_id) {
    static char res[16];
    u8 req[4] = {UDS_SID_CLEAR_DTC, 0xFF, 0xFF, 0xFF};
    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, 4);
    u8 nrc = 0;
    s32 ret = isotp_wait_resp_sf(resp_id, UDS_SID_CLEAR_DTC, PROBE_TIMEOUT_MS, &nrc);
    if (ret == 0) return "POS";
    if (ret == 1) { snprintf(res, 16, "NRC_%02X", nrc); return res; }
    return "TIMEOUT";
}

// 探 SID 0x85 ControlDTCSetting sub 0x01 (DTC ON, no-op)
static const char* probe_ctrl_dtc(s32 req_id, s32 resp_id, u8 sub) {
    static char res[16];
    u8 req[2] = {0x85, sub};
    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, 2);
    u8 nrc = 0;
    s32 ret = isotp_wait_resp_sf(resp_id, 0x85, PROBE_TIMEOUT_MS, &nrc);
    if (ret == 0) return "POS";
    if (ret == 1) { snprintf(res, 16, "NRC_%02X", nrc); return res; }
    return "TIMEOUT";
}

static void p08_main(void) {
    app.start_log_w_filename(".\\logs\\08_dtc.blf");   // BLF 录制 (Logging 面板需配置 BLF)
    log("");
    log("##########################################################");
    log("# Phase 08 — DTC 故障诊断 (ECU=%d)", N_ECUS);
    log("##########################################################");

    s32 total = 0;
    const u8 subs_to_test[] = {0x01, 0x02, 0x03, 0x0A, 0x14, 0x15};
    const s32 N_SUBS = sizeof(subs_to_test);

    for (s32 i = 0; i < N_ECUS; i++) {
        const ecu_def_t& e = g_ecus_list[i];
        log("");
        log("---- ECU 0x%03X (%s) ----", e.resp, e.identity ? e.identity : "");

        enter_session(e.req, e.resp, UDS_SESSION_DEFAULT);
        app.wait(INTER_REQ_MS, "");

        for (s32 j = 0; j < N_SUBS; j++) {
            u8 sub = subs_to_test[j];
            s32 olen = 0;
            u8 ocount = 0;
            u8 nrc = 0;
            // sub 0x01/0x02 需要 mask 字节
            u8 param = (sub == 0x01 || sub == 0x02) ? 0xFF : 0x00;
            s32 ret = probe_19_sub(e.req, e.resp, sub, param, &olen, &ocount, &nrc);
            if (ret == 0) {
                if (sub == 0x01) {
                    log("[p08] DTC_SUB ecu=0x%03X sub=0x%02X result=POS count=%d",
                        e.resp, sub, ocount);
                } else {
                    log("[p08] DTC_SUB ecu=0x%03X sub=0x%02X result=POS resp_len=%d",
                        e.resp, sub, olen);
                }
            } else if (ret == 1) {
                log("[p08] DTC_SUB ecu=0x%03X sub=0x%02X result=NRC_%02X", e.resp, sub, nrc);
            } else {
                log("[p08] DTC_SUB ecu=0x%03X sub=0x%02X result=TIMEOUT", e.resp, sub);
            }
            total++;
            app.wait(INTER_REQ_MS, "");
        }

        // ClearDTC default session
        const char* rc = probe_clear_dtc(e.req, e.resp);
        log("[p08] CLEAR_DTC ecu=0x%03X session=def result=%s", e.resp, rc);
        total++;
        app.wait(INTER_REQ_MS, "");

        // SID 0x85 extended session
        if (enter_session(e.req, e.resp, UDS_SESSION_EXTENDED)) {
            app.wait(INTER_REQ_MS, "");
            const char* rs = probe_ctrl_dtc(e.req, e.resp, 0x01);
            log("[p08] CTRL_DTC ecu=0x%03X session=ext sub=0x01 result=%s", e.resp, rs);
            total++;
            enter_session(e.req, e.resp, UDS_SESSION_DEFAULT);
            app.wait(INTER_REQ_MS, "");
        }
    }

    log("");
    log("[p08] SUMMARY total=%d", total);
    log("[p08] 完成. 请导出日志.");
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
    p08_main();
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
UICommon=0,-1,-1,0,QyC0+sLrseC8rcb3IFtwMDhfZHRjKl0_,100,1592,1444811153478935163,0
ScriptName=p08_dtc
DisplayName=p08_dtc
DBDeps=(none)*/
// CODE BLOCK END Configuration

