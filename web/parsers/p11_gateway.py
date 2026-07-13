"""Phase 11 - 网关与跨子网 解析器."""
import re
from datetime import datetime

BCAST_RE = re.compile(
    r"\[p11\] DID_BCAST\s+did=0x([0-9A-Fa-f]+)\s+ecu=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)
DIRECT_RE = re.compile(
    r"\[p11\] DID_DIRECT\s+did=0x([0-9A-Fa-f]+)\s+ecu=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)
COMM_RE = re.compile(
    r"\[p11\] COMM_CTRL\s+ecu=0x([0-9A-Fa-f]+)\s+session=(\w+)\s+sub=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)


def parse(log_text):
    ecus = {}  # {ecu: {bcast_dids: {did: result}, direct_dids: {did: result}, comm_ctrl: {sub: result}}}

    for line in log_text.splitlines():
        m = BCAST_RE.search(line)
        if m:
            did = f"0x{int(m.group(1), 16):04X}"
            ecu = f"0x{int(m.group(2), 16):03X}"
            result = m.group(3).strip()
            ecus.setdefault(ecu, {
                "bcast_dids": {}, "direct_dids": {}, "comm_ctrl": {}
            })["bcast_dids"][did] = result
            continue

        m = DIRECT_RE.search(line)
        if m:
            did = f"0x{int(m.group(1), 16):04X}"
            ecu = f"0x{int(m.group(2), 16):03X}"
            result = m.group(3).strip()
            ecus.setdefault(ecu, {
                "bcast_dids": {}, "direct_dids": {}, "comm_ctrl": {}
            })["direct_dids"][did] = result
            continue

        m = COMM_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sub = f"0x{int(m.group(3), 16):02X}"
            result = m.group(4).strip()
            ecus.setdefault(ecu, {
                "bcast_dids": {}, "direct_dids": {}, "comm_ctrl": {}
            })["comm_ctrl"][sub] = result

    # 推断每个 ECU 是否是"网关角色"
    # 启发式: 直接寻址下暴露 cardinal DID 数 >> 广播暴露数 → 可能是网关
    for ecu, data in ecus.items():
        bcast_pos = sum(1 for v in data["bcast_dids"].values() if v.startswith("POS"))
        direct_pos = sum(1 for v in data["direct_dids"].values() if v.startswith("POS"))
        data["bcast_pos_count"] = bcast_pos
        data["direct_pos_count"] = direct_pos
        # 如果直接寻址明显多于广播 → 推断是网关/过滤型
        data["likely_gateway_filtering"] = (direct_pos > bcast_pos + 3)

    return {
        "gateway": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_11_log_parse",
            "ecus": ecus,
            "summary": {
                "likely_gateway_ecus": [
                    e for e, v in ecus.items() if v.get("likely_gateway_filtering")
                ]
            }
        }
    }
