"""Phase 07 - 内存读写防护 解析器."""
import re
from datetime import datetime

SID23_RE = re.compile(r"\[p07\] SID23\s+ecu=0x([0-9A-Fa-f]+)\s+result=(\S+)")
ALFID_RE = re.compile(r"\[p07\] ALFID\s+ecu=0x([0-9A-Fa-f]+)\s+alfid=0x([0-9A-Fa-f]+)\s+result=(\S+)")
SID3D_RE = re.compile(r"\[p07\] SID3D\s+ecu=0x([0-9A-Fa-f]+)\s+result=(\S+)")


def parse(log_text):
    ecus = {}

    for line in log_text.splitlines():
        m = SID23_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            ecus.setdefault(ecu, {"sid_23": None, "alfid_accept": {}, "sid_3d": None})
            ecus[ecu]["sid_23"] = m.group(2).strip()
            continue

        m = ALFID_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            alfid = f"0x{int(m.group(2), 16):02X}"
            ecus.setdefault(ecu, {"sid_23": None, "alfid_accept": {}, "sid_3d": None})
            ecus[ecu]["alfid_accept"][alfid] = m.group(3).strip()
            continue

        m = SID3D_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            ecus.setdefault(ecu, {"sid_23": None, "alfid_accept": {}, "sid_3d": None})
            ecus[ecu]["sid_3d"] = m.group(2).strip()

    # 汇总
    supports_23 = [e for e, v in ecus.items()
                   if v["sid_23"] and not v["sid_23"].startswith("NRC_11")
                   and v["sid_23"] != "TIMEOUT"]
    supports_3d = [e for e, v in ecus.items()
                   if v["sid_3d"] and not v["sid_3d"].startswith("NRC_11")
                   and v["sid_3d"] != "TIMEOUT"]

    return {
        "memory": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_07_log_parse",
            "ecus": ecus,
            "summary": {
                "ecus_supporting_sid_23": supports_23,
                "ecus_supporting_sid_3d": supports_3d,
                "total_ecus": len(ecus)
            }
        }
    }
