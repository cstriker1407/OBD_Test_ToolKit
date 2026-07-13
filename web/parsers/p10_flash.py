"""Phase 10 - 固件刷写攻击面 解析器."""
import re
from datetime import datetime

ENTER_RE = re.compile(r"\[p10\] PROG_ENTER\s+ecu=0x([0-9A-Fa-f]+)\s+result=(\S+)")
SID_RE = re.compile(
    r"\[p10\] FLASH_SID\s+ecu=0x([0-9A-Fa-f]+)\s+sid=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)
LINK_RE = re.compile(
    r"\[p10\] LINK_CTRL\s+ecu=0x([0-9A-Fa-f]+)\s+sub=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)


def _service_reachable(nrc_str):
    """根据 NRC 类型判断"服务是否可达"."""
    if nrc_str == "POS":
        return True
    if nrc_str.startswith("NRC_"):
        nrc = nrc_str[4:]
        # NRC 0x11 SvcNotSupported / 0x7F NotInSession 表示服务不可达
        # 其他 NRC (0x13/0x22/0x24/0x31/0x33/0x70) 表示"服务存在仅参数/条件错"
        return nrc.upper() not in ("11", "7F")
    return False


def parse(log_text):
    ecus = {}

    for line in log_text.splitlines():
        m = ENTER_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            ecus.setdefault(ecu, {"prog_enter": None, "flash_sids": {}, "link_ctrl": {}})
            ecus[ecu]["prog_enter"] = m.group(2).strip()
            continue

        m = SID_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sid = f"0x{int(m.group(2), 16):02X}"
            ecus.setdefault(ecu, {"prog_enter": None, "flash_sids": {}, "link_ctrl": {}})
            ecus[ecu]["flash_sids"][sid] = m.group(3).strip()
            continue

        m = LINK_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sub = f"0x{int(m.group(2), 16):02X}"
            ecus.setdefault(ecu, {"prog_enter": None, "flash_sids": {}, "link_ctrl": {}})
            ecus[ecu]["link_ctrl"][sub] = m.group(3).strip()

    # 汇总
    no_auth_prog = [e for e, v in ecus.items() if v["prog_enter"] == "POS"]
    full_chain_reachable = []
    for ecu, data in ecus.items():
        if data["prog_enter"] == "POS":
            sids = data["flash_sids"]
            if (_service_reachable(sids.get("0x34", "")) and
                _service_reachable(sids.get("0x36", ""))):
                full_chain_reachable.append(ecu)

    return {
        "flash": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_10_log_parse",
            "ecus": ecus,
            "summary": {
                "programming_session_no_auth": no_auth_prog,
                "flash_chain_reachable": full_chain_reachable,
                "total_ecus": len(ecus)
            }
        }
    }
