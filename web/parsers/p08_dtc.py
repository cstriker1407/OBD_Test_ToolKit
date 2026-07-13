"""Phase 08 - DTC 故障诊断 解析器."""
import re
from datetime import datetime

SUB_RE = re.compile(
    r"\[p08\] DTC_SUB\s+ecu=0x([0-9A-Fa-f]+)\s+sub=0x([0-9A-Fa-f]+)\s+"
    r"result=(\S+)(?:\s+count=(\d+))?(?:\s+resp_len=(\d+))?"
)
CLEAR_RE = re.compile(
    r"\[p08\] CLEAR_DTC\s+ecu=0x([0-9A-Fa-f]+)\s+session=(\w+)\s+result=(\S+)"
)
CTRL_RE = re.compile(
    r"\[p08\] CTRL_DTC\s+ecu=0x([0-9A-Fa-f]+)\s+session=(\w+)\s+sub=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)


def parse(log_text):
    ecus = {}

    for line in log_text.splitlines():
        m = SUB_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sub = f"0x{int(m.group(2), 16):02X}"
            result = m.group(3).strip()
            count = int(m.group(4)) if m.group(4) else None
            rlen = int(m.group(5)) if m.group(5) else None
            data = ecus.setdefault(ecu, {
                "subs": {}, "clear_dtc": {}, "ctrl_dtc": {}
            })
            entry = {"result": result}
            if count is not None:
                entry["count"] = count
            if rlen is not None:
                entry["resp_len"] = rlen
            data["subs"][sub] = entry
            continue

        m = CLEAR_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sess = m.group(2)
            result = m.group(3).strip()
            data = ecus.setdefault(ecu, {
                "subs": {}, "clear_dtc": {}, "ctrl_dtc": {}
            })
            data["clear_dtc"][sess] = result
            continue

        m = CTRL_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sess = m.group(2)
            sub = f"0x{int(m.group(3), 16):02X}"
            result = m.group(4).strip()
            data = ecus.setdefault(ecu, {
                "subs": {}, "clear_dtc": {}, "ctrl_dtc": {}
            })
            data["ctrl_dtc"].setdefault(sess, {})[sub] = result

    # 汇总
    permanent_supported = []
    clear_dtc_open = []
    for ecu, data in ecus.items():
        if data["subs"].get("0x15", {}).get("result") == "POS":
            permanent_supported.append(ecu)
        if data["clear_dtc"].get("def") == "POS":
            clear_dtc_open.append(ecu)

    return {
        "dtc": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_08_log_parse",
            "ecus": ecus,
            "summary": {
                "permanent_dtc_supported": permanent_supported,
                "clear_dtc_open_default": clear_dtc_open,
                "total_ecus": len(ecus)
            }
        }
    }
