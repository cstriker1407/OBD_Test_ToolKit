"""Phase 09 - Routine 控制 解析器."""
import re
from datetime import datetime
from collections import Counter

ROUTINE_RE = re.compile(
    r"\[p09\] ROUTINE\s+ecu=0x([0-9A-Fa-f]+)\s+rid=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)


def parse(log_text):
    ecus = {}

    for line in log_text.splitlines():
        m = ROUTINE_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            rid = f"0x{int(m.group(2), 16):04X}"
            result = m.group(3).strip()
            ecus.setdefault(ecu, {"results": {}})["results"][rid] = result

    # 汇总: 每 ECU 的 NRC 分布 (用于识别 blanket response 策略)
    for ecu, data in ecus.items():
        counter = Counter(data["results"].values())
        data["nrc_distribution"] = dict(counter)
        data["pos_routines"] = [r for r, v in data["results"].items() if v == "POS"]
        data["sec_access_denied"] = [r for r, v in data["results"].items() if v == "NRC_33"]

    # 整体: 任何 POS routine = 严重风险
    pos_total = sum(len(d["pos_routines"]) for d in ecus.values())

    return {
        "routines": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_09_log_parse",
            "ecus": ecus,
            "summary": {
                "total_pos_routines": pos_total,
                "all_protected": (pos_total == 0)
            }
        }
    }
