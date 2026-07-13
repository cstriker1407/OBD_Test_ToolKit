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
