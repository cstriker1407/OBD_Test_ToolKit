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

// Generated: 2026-06-27T15:58:14 (触发自 phase 07)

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
// Phase 06 — DID 写入防护
// ============================================================================
// 安全模式: "读原值-写回原值"
//   1. 对每个 (ECU, DID), 先在 default session 读 DID 值
//   2. 立即用同样的值 SID 0x2E 写回去
//   3. 记录 ECU 是否接受 (绝大多数应 NRC 0x33/0x7F)
//
// 这种方式即使写成功也不改变 ECU 状态, 是渗透测试的合规做法.
//
// 日志格式 (parser 依赖):
//   [p06] READ ecu=0x70E session=def did=0xF187 result=POS len=12
//   [p06] WRITE ecu=0x70E session=def did=0xF187 result=NRC_7F
//   [p06] SUMMARY total=N
// ============================================================================

#define PROBE_TIMEOUT_MS  800
#define INTER_REQ_MS      80
#define MAX_VALUE_LEN     32

// 候选 DID — 优先识别类 (非敏感配置)
// 红线 (never_write 列表) 已在生成的 .h 里, 这里用通用集
static const u16 g_test_dids[] = {
    0xF187, 0xF188, 0xF189, 0xF18A, 0xF18B,
    0xF18C, 0xF198, 0xF199, 0xF19E,
    0xF1A4, 0xF1A5, 0xF1A6, 0xF1AA
};
#define N_TEST_DIDS  ((s32)(sizeof(g_test_dids)/sizeof(g_test_dids[0])))

static bool enter_session(s32 req_id, s32 resp_id, u8 sess) {
    u8 req[2] = {UDS_SID_DIAG_SESSION, sess};
    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, 2);
    u8 nrc = 0;
    return isotp_wait_resp_sf(resp_id, UDS_SID_DIAG_SESSION, 1500, &nrc) == 0;
}

// 读 DID: 返回值长度 (data 写入 out_value), 失败返回 -1
static s32 read_did(s32 req_id, s32 resp_id, u16 did, u8* out_value, s32* out_len) {
    u8 req[3] = {UDS_SID_READ_DID, (u8)(did >> 8), (u8)(did & 0xFF)};
    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, 3);

    s64 start;
    app.get_timestamp(&start);
    s32 pending = 0;
    while (true) {
        s64 now;
        app.get_timestamp(&now);
        if ((now - start) / 1000 >= PROBE_TIMEOUT_MS) return -1;
        if (g_isotp_rx_tail == g_isotp_rx_head) continue;
        TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
        if (f.FIdentifier != (u32)resp_id) continue;
        u8 pci = f.FData[0];
        u8 hi = pci >> 4;
        if (hi == 0) {
            s32 len = pci & 0x0F;
            if (len < 2) continue;
            if (f.FData[1] == 0x7F && f.FData[2] == UDS_SID_READ_DID) {
                if (f.FData[3] == 0x78) {
                    pending++;
                    if (pending > 5) return -1;
                    app.get_timestamp(&start);
                    continue;
                }
                return -1;
            }
            if (f.FData[1] == (UDS_SID_READ_DID + 0x40)) {
                // 单帧: SID+0x40, DID hi, DID lo, value...
                s32 vlen = len - 3;
                if (vlen < 0) vlen = 0;
                if (vlen > MAX_VALUE_LEN) vlen = MAX_VALUE_LEN;
                for (s32 i = 0; i < vlen; i++) out_value[i] = f.FData[4 + i];
                *out_len = vlen;
                return 0;
            }
        }
        if (hi == 1) {
            // FF: 跳过多帧响应 (只测短 DID)
            return -1;
        }
    }
}

// 写 DID (用 same value), 返回 NRC 或 0 (POS)
static s32 write_did(s32 req_id, s32 resp_id, u16 did, const u8* value, s32 vlen, u8* nrc_out) {
    if (vlen < 1 || vlen > 4) return -1;   // 限制写最多 4 字节, 安全
    u8 req[8];
    req[0] = UDS_SID_WRITE_DID;
    req[1] = (u8)(did >> 8);
    req[2] = (u8)(did & 0xFF);
    for (s32 i = 0; i < vlen; i++) req[3 + i] = value[i];
    s32 total_req = 3 + vlen;

    isotp_rx_clear();
    isotp_send_sf(OBD_CHN, req_id, req, total_req);

    s32 ret = isotp_wait_resp_sf(resp_id, UDS_SID_WRITE_DID, PROBE_TIMEOUT_MS, nrc_out);
    return ret;
}

static void p06_main(void) {
    app.start_log_w_filename(".\\logs\\06_did_write.blf");   // BLF 录制 (Logging 面板需配置 BLF)
    log("");
    log("##########################################################");
    log("# Phase 06 — DID 写入防护 read-then-write-same (ECU=%d, DID=%d)",
        N_ECUS, N_TEST_DIDS);
    log("##########################################################");

    s32 total = 0;
    for (s32 i = 0; i < N_ECUS; i++) {
        const ecu_def_t& e = g_ecus_list[i];
        log("");
        log("---- ECU 0x%03X (%s) ----", e.resp, e.identity ? e.identity : "");

        for (s32 sess_idx = 0; sess_idx < 2; sess_idx++) {
            u8 sess_val = (sess_idx == 0) ? UDS_SESSION_DEFAULT : UDS_SESSION_EXTENDED;
            const char* sess_name = (sess_idx == 0) ? "def" : "ext";

            if (sess_idx == 1 && !enter_session(e.req, e.resp, UDS_SESSION_EXTENDED)) {
                continue;
            }
            app.wait(INTER_REQ_MS, "");

            for (s32 j = 0; j < N_TEST_DIDS; j++) {
                u16 did = g_test_dids[j];

                // 1. 读
                u8 value[MAX_VALUE_LEN] = {0};
                s32 vlen = 0;
                s32 rret = read_did(e.req, e.resp, did, value, &vlen);
                if (rret < 0) {
                    log("[p06] READ ecu=0x%03X session=%s did=0x%04X result=FAIL",
                        e.resp, sess_name, did);
                    continue;
                }
                log("[p06] READ ecu=0x%03X session=%s did=0x%04X result=POS len=%d",
                    e.resp, sess_name, did, vlen);

                if (vlen < 1 || vlen > 4) {
                    log("[p06] WRITE ecu=0x%03X session=%s did=0x%04X result=SKIP_LEN",
                        e.resp, sess_name, did);
                    total++;
                    continue;
                }

                // 2. 写回原值
                u8 nrc = 0;
                s32 wret = write_did(e.req, e.resp, did, value, vlen, &nrc);
                if (wret == 0) {
                    log("[p06] WRITE ecu=0x%03X session=%s did=0x%04X result=POS",
                        e.resp, sess_name, did);
                } else if (wret == 1) {
                    log("[p06] WRITE ecu=0x%03X session=%s did=0x%04X result=NRC_%02X",
                        e.resp, sess_name, did, nrc);
                } else {
                    log("[p06] WRITE ecu=0x%03X session=%s did=0x%04X result=TIMEOUT",
                        e.resp, sess_name, did);
                }
                total++;
                app.wait(INTER_REQ_MS, "");
            }

            if (sess_idx == 1) {
                enter_session(e.req, e.resp, UDS_SESSION_DEFAULT);
                app.wait(INTER_REQ_MS, "");
            }
        }
    }

    log("");
    log("[p06] SUMMARY total=%d", total);
    log("[p06] 完成. 请导出日志.");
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
    p06_main();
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
UICommon=0,-1,-1,0,QyC0+sLrseC8rcb3IFtwMDZfZGlkX3dyaXRlKl0_,100,1490,2922836244647713458,0
ScriptName=p06_did_write
DisplayName=p06_did_write
DBDeps=(none)*/
// CODE BLOCK END Configuration

