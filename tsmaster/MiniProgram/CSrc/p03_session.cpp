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

// Generated: 2026-06-27T15:16:38 (触发自 phase 04)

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
    { 0x70E, 0x706, 0x00, "" },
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
// Phase 03 — 会话状态机分析
// ============================================================================
// 对每个 ECU:
//   * 标准 session 0x01-0x04 切换支持
//   * OEM session 0x40-0x7F 全枚举
//   * S3 timer 实测 (无 TesterPresent 时是否退回)
//   * 状态机不对称性 (default→0x60 vs extended→0x60)
//
// 日志格式 (parser 依赖):
//   [p03] SESSION_PROBE ecu=0x70E session=0x03 result=POS p2max=50 p2starmax=500
//   [p03] SESSION_PROBE ecu=0x70E session=0x60 result=NRC_12
//   [p03] S3_TEST ecu=0x70E elapsed_ms=20000 still_in_extended=true
//   [p03] ASYM ecu=0x78C from=default to=0x60 result=POS
//   [p03] ASYM ecu=0x78C from=extended to=0x60 result=NRC_7E
//   [p03] SUMMARY total=N
// ============================================================================

#define PROBE_TIMEOUT_MS  1500
#define INTER_REQ_MS      80
#define S3_TEST_DURATION_MS  20000

static const char* try_session(s32 req_id, s32 resp_id, u8 sess,
                                s32* p2_out, s32* p2star_out) {
    static char res[16];
    u8 req[2] = {UDS_SID_DIAG_SESSION, sess};
    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, 2);

    s64 start;
    app.get_timestamp(&start);
    s32 pending = 0;
    while (true) {
        s64 now;
        app.get_timestamp(&now);
        if ((now - start) / 1000 >= PROBE_TIMEOUT_MS) return "TIMEOUT";
        if (g_isotp_rx_tail == g_isotp_rx_head) continue;
        TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
        if (f.FIdentifier != (u32)resp_id) continue;
        u8 pci = f.FData[0];
        if ((pci >> 4) != 0) continue;
        s32 len = pci & 0x0F;
        if (len < 2) continue;
        if (f.FData[1] == 0x7F && f.FData[2] == UDS_SID_DIAG_SESSION) {
            u8 nrc = f.FData[3];
            if (nrc == 0x78) {
                pending++;
                if (pending > 5) { snprintf(res, 16, "NRC_78"); return res; }
                app.get_timestamp(&start);
                continue;
            }
            snprintf(res, 16, "NRC_%02X", nrc);
            return res;
        }
        if (f.FData[1] == (UDS_SID_DIAG_SESSION + 0x40)) {
            // 解析 P2 / P2*
            if (len >= 6) {
                if (p2_out) *p2_out = (f.FData[3] << 8) | f.FData[4];
                if (p2star_out) *p2star_out = ((f.FData[5] << 8) | f.FData[6]) * 10;
            } else {
                if (p2_out) *p2_out = -1;
                if (p2star_out) *p2star_out = -1;
            }
            return "POS";
        }
    }
}

// S3 timer 测试: 切到 extended 后等待, 检测是否退回
static void test_s3_timer(s32 req_id, s32 resp_id, s32 ecu_resp) {
    // 先进 extended
    s32 p2, p2s;
    const char* r = try_session(req_id, resp_id, UDS_SESSION_EXTENDED, &p2, &p2s);
    if (strcmp(r, "POS") != 0) {
        log("[p03] S3_TEST ecu=0x%03X elapsed_ms=0 still_in_extended=false (无法进入)", ecu_resp);
        return;
    }

    // 等 20 秒, 不发 TesterPresent
    s64 start;
    app.get_timestamp(&start);
    while (true) {
        s64 now;
        app.get_timestamp(&now);
        s32 elapsed = (s32)((now - start) / 1000);
        if (elapsed >= S3_TEST_DURATION_MS) break;
    }

    // 读 0xF186 (active session DID) 看现在是哪个 session
    u8 req[3] = {UDS_SID_READ_DID, 0xF1, 0x86};
    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, 3);

    bool still_ext = false;
    s64 wstart;
    app.get_timestamp(&wstart);
    while (true) {
        s64 now;
        app.get_timestamp(&now);
        if ((now - wstart) / 1000 >= 1000) break;
        if (g_isotp_rx_tail == g_isotp_rx_head) continue;
        TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
        if (f.FIdentifier != (u32)resp_id) continue;
        u8 pci = f.FData[0];
        // SF positive
        if ((pci >> 4) == 0) {
            if (f.FData[1] == (UDS_SID_READ_DID + 0x40) &&
                f.FData[2] == 0xF1 && f.FData[3] == 0x86) {
                still_ext = (f.FData[4] == UDS_SESSION_EXTENDED);
                break;
            }
        }
    }
    log("[p03] S3_TEST ecu=0x%03X elapsed_ms=%d still_in_extended=%s",
        ecu_resp, S3_TEST_DURATION_MS, still_ext ? "true" : "false");
}

static void test_asymmetry(s32 req_id, s32 resp_id, s32 ecu_resp, u8 target_sess) {
    // 路径 1: default → target
    try_session(req_id, resp_id, UDS_SESSION_DEFAULT, NULL, NULL);
    app.wait(100, "");
    s32 p2, p2s;
    const char* r1 = try_session(req_id, resp_id, target_sess, &p2, &p2s);
    log("[p03] ASYM ecu=0x%03X from=default to=0x%02X result=%s", ecu_resp, target_sess, r1);
    app.wait(100, "");

    // 路径 2: default → extended → target
    try_session(req_id, resp_id, UDS_SESSION_DEFAULT, NULL, NULL);
    app.wait(100, "");
    try_session(req_id, resp_id, UDS_SESSION_EXTENDED, NULL, NULL);
    app.wait(100, "");
    const char* r2 = try_session(req_id, resp_id, target_sess, &p2, &p2s);
    log("[p03] ASYM ecu=0x%03X from=extended to=0x%02X result=%s", ecu_resp, target_sess, r2);

    try_session(req_id, resp_id, UDS_SESSION_DEFAULT, NULL, NULL);
}

static void p03_main(void) {
    app.start_log_w_filename(".\\logs\\03_session.blf");   // BLF 录制 (Logging 面板需配置 BLF)
    log("");
    log("##########################################################");
    log("# Phase 03 — 会话状态机分析 (ECU=%d)", N_ECUS);
#if HAS_PHASE02_HINTS
    log("# 已加载 phase 02 提示, 会跳过不支持 SID 0x10 的 ECU");
#else
    log("# 无 phase 02 数据, 对所有 ECU 全量探测");
#endif
    log("##########################################################");

    s32 total_probes = 0;
    s32 n_skipped = 0;
    for (s32 i = 0; i < N_ECUS; i++) {
        const ecu_def_t& e = g_ecus_list[i];

#if HAS_PHASE02_HINTS
        // phase 02 提示: 该 ECU 对 SID 0x10 (DiagnosticSessionControl) 返回 NRC_11 (ServiceNotSupported),
        // 不可能切会话, 跳过该 ECU 的所有 session 探测.
        if (!g_ecu_supports_sid10[i]) {
            log("");
            log("---- ECU 0x%03X SKIP (phase 02: SID 0x10 = NRC_11 ServiceNotSupported) ----", e.resp);
            log("[p03] SKIP ecu=0x%03X reason=sid10_not_supported", e.resp);
            n_skipped++;
            continue;
        }
#endif

        log("");
        log("---- ECU 0x%03X (%s) ----", e.resp, e.identity ? e.identity : "");

        // 标准 session + OEM session 0x40-0x7F 全枚举
        const u8 sess_to_test_std[] = {0x01, 0x02, 0x03, 0x04};
        for (s32 j = 0; j < 4; j++) {
            // 每次先回 default
            try_session(e.req, e.resp, UDS_SESSION_DEFAULT, NULL, NULL);
            app.wait(INTER_REQ_MS, "");

            s32 p2 = -1, p2s = -1;
            const char* r = try_session(e.req, e.resp, sess_to_test_std[j], &p2, &p2s);
            log("[p03] SESSION_PROBE ecu=0x%03X session=0x%02X result=%s p2max=%d p2starmax=%d",
                e.resp, sess_to_test_std[j], r, p2, p2s);
            total_probes++;
            app.wait(INTER_REQ_MS, "");
        }

        // OEM session 段
        for (u8 sess = 0x40; sess <= 0x7F; sess++) {
            try_session(e.req, e.resp, UDS_SESSION_DEFAULT, NULL, NULL);
            app.wait(INTER_REQ_MS, "");
            s32 p2 = -1, p2s = -1;
            const char* r = try_session(e.req, e.resp, sess, &p2, &p2s);
            // 仅 POS 时输出, 节省日志
            if (strcmp(r, "POS") == 0) {
                log("[p03] SESSION_PROBE ecu=0x%03X session=0x%02X result=%s p2max=%d p2starmax=%d",
                    e.resp, sess, r, p2, p2s);
            }
            total_probes++;
        }

        // S3 timer 测试 (仅对支持 extended 的 ECU)
        test_s3_timer(e.req, e.resp, e.resp);

        // 状态机不对称 (针对 0x60, 这是常见 OEM session)
        test_asymmetry(e.req, e.resp, e.resp, 0x60);
    }

    log("");
    log("[p03] SUMMARY total_probes=%d skipped_ecus=%d", total_probes, n_skipped);
    log("[p03] 完成. 请导出日志.");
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
    p03_main();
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
UICommon=0,-1,-1,0,QyC0+sLrseC8rcb3IFtwMDNfc2Vzc2lvbipd,100,1496,7732680607665720228,0
ScriptName=p03_session
DisplayName=p03_session
DBDeps=(none)*/
// CODE BLOCK END Configuration

