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

// Generated: 2026-06-27T14:42:24 (触发自 phase 03)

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

// ---- Red lines (摘选, 详情见 intel/red_lines.json) ----
#define MAX_TEST_DURATION_MIN  60
#define SECACCESS_SEND_KEY_ALLOWED  0


#endif // PHASE_INPUTS_H
// INLINE END phase_inputs.h

// ============================================================================
// Phase 01 — 接入与拓扑发现
// ============================================================================
// 输入: ../../generated/phase_inputs.h  (web 自动生成, 含 BAUDRATE / OBD_CHN)
// 输出: TSMaster log() — 由 web 端的 parsers/p01_topology.py 解析
//
// 探测方式:
//   1. 11-bit OBD 广播 (0x7DF) Mode 22 F186 探活
//   2. 11-bit 物理寻址范围 (0x000-0x7FF) 暴破: 试 0x10 0x01 (default session)
//   3. 29-bit OBD 广播 (0x18DB33F1) 探活
//   4. 对每个发现的 ECU 推断 padding byte / P2_max
//
// 日志输出格式 (parser 依赖此格式):
//   [p01] ECU FOUND  resp=0xXXX req=0xXXX padding=0xXX p2_max=XX addr=oem|iso15765-4
//   [p01] SUMMARY    total=XX
// ============================================================================

// ----------------------------------------------------------------------------
// 已发现的 ECU 列表 (运行时维护)
// ----------------------------------------------------------------------------
struct found_ecu_t {
    u32  resp;
    u32  req;
    u8   padding;
    s32  p2_max_ms;
    bool is_29bit;
    bool is_iso15765_4;        // 11-bit 标准 OBD 范围 0x7E8-0x7EF
    char method[8];            // 怎么发现的: "11-BC"/"29-BC"/"PASS"/"SWEEP"/"J1939"
};

#define MAX_FOUND 64
static found_ecu_t g_found[MAX_FOUND];
static s32 g_found_count = 0;

static bool already_found(u32 resp_id) {
    for (s32 i = 0; i < g_found_count; i++)
        if (g_found[i].resp == resp_id) return true;
    return false;
}

static void register_ecu(u32 resp_id, u32 req_id, u8 padding,
                         bool is_29bit, const char* method) {
    if (g_found_count >= MAX_FOUND) return;
    if (already_found(resp_id)) return;
    found_ecu_t& e = g_found[g_found_count++];
    e.resp = resp_id;
    e.req  = req_id;
    e.padding = padding;
    e.p2_max_ms = 50;
    e.is_29bit = is_29bit;
    e.is_iso15765_4 = (!is_29bit && resp_id >= 0x7E8 && resp_id <= 0x7EF);
    s32 i;
    for (i = 0; i < 7 && method[i]; i++) e.method[i] = method[i];
    e.method[i] = 0;
}

// ----------------------------------------------------------------------------
// Phase A: 11-bit 功能广播 0x7DF, 4 个 probe
// ----------------------------------------------------------------------------
static void collect_11bit_resps(s32 wait_ms, const char* method_tag) {
    s64 start; app.get_timestamp(&start);
    while (true) {
        s64 now; app.get_timestamp(&now);
        if ((now - start) / 1000 >= wait_ms) break;
        if (g_isotp_rx_tail == g_isotp_rx_head) continue;
        TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
        bool is_ext = (f.FProperties & 0x02) != 0;
        if (is_ext) continue;
        if (f.FIdentifier > 0x7FF) continue;
        if (f.FIdentifier == UDS_BROADCAST_11BIT) continue;
        u8 pci = f.FData[0];
        if ((pci >> 4) != 0 && (pci >> 4) != 1) continue;
        u32 req_id = (u32)f.FIdentifier - 8;
        register_ecu((u32)f.FIdentifier, req_id, 0x00, false, method_tag);
    }
}

static void phase_a_11bit_broadcast(void) {
    log("[p01] === Phase A: 11-bit 广播 0x7DF (4 probes) ===");

    struct { u8 d[2]; const char* tag; } probes[4] = {
        {{0x01, 0x00}, "OBD M01 P00 (supported PIDs)"},
        {{0x09, 0x02}, "OBD M09 P02 (VIN)"},
        {{0x10, 0x01}, "UDS DSC default session"},
        {{0x3E, 0x00}, "UDS TesterPresent"},
    };
    for (s32 i = 0; i < 4; i++) {
        log("[p01]   probe %d: 02 %02X %02X (%s)", i+1, probes[i].d[0], probes[i].d[1], probes[i].tag);
        isotp_rx_clear();
        isotp_send_sf(OBD_CHN, UDS_BROADCAST_11BIT, probes[i].d, 2);
        collect_11bit_resps(400, "11-BC");
    }
    log("[p01] Phase A 累计 %d 个 ECU", g_found_count);
}

// ----------------------------------------------------------------------------
// Phase B: 29-bit 功能广播 0x18DB33F1, 3 个 probe (ISO 15765-4 扩展寻址)
// ----------------------------------------------------------------------------
static void collect_29bit_resps(s32 wait_ms) {
    s64 start; app.get_timestamp(&start);
    while (true) {
        s64 now; app.get_timestamp(&now);
        if ((now - start) / 1000 >= wait_ms) break;
        if (g_isotp_rx_tail == g_isotp_rx_head) continue;
        TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
        bool is_ext = (f.FProperties & 0x02) != 0;
        if (!is_ext) continue;
        u32 id = (u32)f.FIdentifier;
        // 期望响应形如 0x18DAxxF1 (xx=ECU 物理地址, F1=tester)
        if ((id & 0xFFFF00FF) != 0x18DA00F1) continue;
        u8 ecu = (u8)((id >> 8) & 0xFF);
        u32 req_id = 0x18DA00F1 | ((u32)ecu << 8);  // 同一 form, 后续 phase 校正
        register_ecu(id, req_id, 0x00, true, "29-BC");
    }
}

static void phase_b_29bit_broadcast(void) {
    log("[p01] === Phase B: 29-bit 广播 0x18DB33F1 (3 probes) ===");

    struct { u8 d[2]; const char* tag; } probes[3] = {
        {{0x01, 0x00}, "OBD M01 P00"},
        {{0x10, 0x01}, "UDS DSC default"},
        {{0x3E, 0x00}, "UDS TesterPresent"},
    };
    for (s32 i = 0; i < 3; i++) {
        log("[p01]   probe %d: 02 %02X %02X (%s)", i+1, probes[i].d[0], probes[i].d[1], probes[i].tag);
        isotp_rx_clear();
        isotp_send_sf_ext(OBD_CHN, 0x18DB33F1, probes[i].d, 2);
        collect_29bit_resps(700);
    }
    log("[p01] Phase B 累计 %d 个 ECU", g_found_count);
}

// ----------------------------------------------------------------------------
// Phase C: 被动监听 — 不发任何报文, 收车自发广播 (仪表/网关/动力等周期帧)
// ----------------------------------------------------------------------------
static void phase_c_passive_listen(s32 duration_ms) {
    log("[p01] === Phase C: 被动监听 %d ms (不发任何报文) ===", duration_ms);
    isotp_rx_clear();
    s64 start; app.get_timestamp(&start);
    while (true) {
        s64 now; app.get_timestamp(&now);
        if ((now - start) / 1000 >= duration_ms) break;
        if (g_isotp_rx_tail == g_isotp_rx_head) continue;
        TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
        bool is_ext = (f.FProperties & 0x02) != 0;
        u32 id = (u32)f.FIdentifier;
        if (!is_ext && id == UDS_BROADCAST_11BIT) continue;
        if ( is_ext && id == 0x18DB33F1) continue;
        // 推断 req_id = resp - 8 (只对 11-bit 适用); 29-bit 先记 0, 后续 phase 校正
        u32 req_id = is_ext ? 0 : (id - 8);
        register_ecu(id, req_id, 0x00, is_ext, "PASS");
    }
    log("[p01] Phase C 累计 %d 个 ECU (含周期广播 ECU)", g_found_count);
}

// ----------------------------------------------------------------------------
// Phase D: 11-bit 物理扫 0x500-0x7FF, 每个 ID 发 TesterPresent
// ----------------------------------------------------------------------------
static void phase_d_11bit_sweep(void) {
    log("[p01] === Phase D: 11-bit 物理扫 0x500-0x7FF (TesterPresent) ===");

    for (s32 req_id = 0x500; req_id <= 0x7FF; req_id++) {
        if (req_id == UDS_BROADCAST_11BIT) continue;
        // 跳过已知 ECU 对应的 req
        bool skip = false;
        for (s32 i = 0; i < g_found_count; i++) {
            if (!g_found[i].is_29bit && g_found[i].req == (u32)req_id) { skip = true; break; }
        }
        if (skip) continue;

        u8 req[2] = {0x3E, 0x00};
        isotp_rx_clear();
        isotp_send_sf(OBD_CHN, req_id, req, 2);

        s64 start; app.get_timestamp(&start);
        while (true) {
            s64 now; app.get_timestamp(&now);
            if ((now - start) / 1000 >= 40) break;
            if (g_isotp_rx_tail == g_isotp_rx_head) continue;
            TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
            g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
            bool is_ext = (f.FProperties & 0x02) != 0;
            if (is_ext) continue;
            if (f.FIdentifier > 0x7FF) continue;
            if (f.FIdentifier == (u32)req_id) continue;
            // req 用 +8 约定 (resp-8) 而非当前 sweep ID — 否则延迟到达的响应会被错记
            u32 resp = (u32)f.FIdentifier;
            u32 inferred_req = (resp >= 8) ? (resp - 8) : 0;
            register_ecu(resp, inferred_req, 0x00, false, "SWEEP");
        }

        if ((req_id & 0x3F) == 0) {
            log("[p01]   sweep 进度: 0x%03X (已发现 %d 个)", req_id, g_found_count);
        }
    }
    log("[p01] Phase D 累计 %d 个 ECU", g_found_count);
}

// ----------------------------------------------------------------------------
// Phase E: J1939 PGN 请求 (商用车协议补盲, 概率低但成本低)
// ----------------------------------------------------------------------------
static void phase_e_j1939(void) {
    log("[p01] === Phase E: J1939 PGN 请求 ===");
    isotp_rx_clear();

    // Request PGN 0xEE00 (NAME) via PGN 0xEA00
    u8 req1[3] = {0x00, 0xEE, 0x00};
    isotp_send_sf_ext(OBD_CHN, 0x18EAFFFE, req1, 3);
    app.wait(200, "");
    // Request PGN 0xFECA (Active DTCs)
    u8 req2[3] = {0xCA, 0xFE, 0x00};
    isotp_send_sf_ext(OBD_CHN, 0x18EAFFFE, req2, 3);

    s64 start; app.get_timestamp(&start);
    while (true) {
        s64 now; app.get_timestamp(&now);
        if ((now - start) / 1000 >= 1500) break;
        if (g_isotp_rx_tail == g_isotp_rx_head) continue;
        TCANFD f = g_isotp_rx_buf[g_isotp_rx_tail];
        g_isotp_rx_tail = (g_isotp_rx_tail + 1) & (ISOTP_RX_BUF_SIZE - 1);
        bool is_ext = (f.FProperties & 0x02) != 0;
        if (!is_ext) continue;
        u32 id = (u32)f.FIdentifier;
        // J1939 响应通常在 0x18xxxxxx 范围
        if ((id & 0xFF000000) != 0x18000000) continue;
        // 排除我们自己的请求 ID
        if (id == 0x18EAFFFE) continue;
        register_ecu(id, 0, 0x00, true, "J1939");
    }
    log("[p01] Phase E 累计 %d 个 ECU", g_found_count);
}

// ----------------------------------------------------------------------------
// 输出汇总 (parser 读这部分)
// ----------------------------------------------------------------------------
static void print_summary(void) {
    log("[p01] === SUMMARY ===");
    for (s32 i = 0; i < g_found_count; i++) {
        const found_ecu_t& e = g_found[i];
        const char* addr_kind = e.is_29bit ? "iso15765-4-29bit"
                              : (e.is_iso15765_4 ? "iso15765-4" : "oem");
        if (e.is_29bit) {
            log("[p01] ECU FOUND  resp=0x%08X req=0x%08X padding=0x%02X p2_max=%d addr=%s method=%s",
                e.resp, e.req, e.padding, e.p2_max_ms, addr_kind, e.method);
        } else {
            log("[p01] ECU FOUND  resp=0x%03X req=0x%03X padding=0x%02X p2_max=%d addr=%s method=%s",
                e.resp, e.req, e.padding, e.p2_max_ms, addr_kind, e.method);
        }
    }

    // 各阶段计数 (操作员视图)
    s32 c_11bc = 0, c_29bc = 0, c_pass = 0, c_swp = 0, c_j = 0;
    for (s32 i = 0; i < g_found_count; i++) {
        const char* m = g_found[i].method;
        if (m[0] == '1') c_11bc++;
        else if (m[0] == '2') c_29bc++;
        else if (m[0] == 'P') c_pass++;
        else if (m[0] == 'S') c_swp++;
        else if (m[0] == 'J') c_j++;
    }
    log("[p01] BREAKDOWN  11bit-bc=%d  29bit-bc=%d  passive=%d  sweep=%d  j1939=%d",
        c_11bc, c_29bc, c_pass, c_swp, c_j);
    log("[p01] SUMMARY    total=%d", g_found_count);
}

// ----------------------------------------------------------------------------
// 主函数
// ----------------------------------------------------------------------------
static void p01_main(void) {
    app.start_log_w_filename(".\\logs\\01_topology.blf");   // BLF 录制 (Logging 面板需配置 BLF)
    log("");
    log("##########################################################");
    log("# Phase 01 — 接入与拓扑发现 (5 阶段全方法)");
    log("# Baudrate: %d kbps, Channel: %d", BAUDRATE_KBPS, OBD_CHN);
    log("##########################################################");

    g_found_count = 0;

    phase_a_11bit_broadcast();
    app.wait(200, "");

    phase_b_29bit_broadcast();
    app.wait(200, "");

    phase_c_passive_listen(3000);
    app.wait(200, "");

    phase_d_11bit_sweep();
    app.wait(200, "");

    phase_e_j1939();
    app.wait(200, "");

    print_summary();
    log("");
    log("[p01] 完成. 请右键导出日志到 tsmaster/logs/01_topology.txt, 然后在 web 端解析.");
    app.terminate_application();
}

// ============================================================================
// CODE BLOCK
// ============================================================================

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
    p01_main();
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
UICommon=0,-1,-1,0,QyC0+sLrseC8rcb3IFtwMDFfdG9wb2xvZ3ld,100,1097,3511963469303612868,0
ScriptName=p01_topology
DisplayName=p01_topology
DBDeps=(none)*/
// CODE BLOCK END Configuration

