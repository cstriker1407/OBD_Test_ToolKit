"""Phase 12 - Fuzz 解析器."""
import re
from datetime import datetime

FUZZ_RE = re.compile(
    r"\[p12\] FUZZ\s+ecu=0x([0-9A-Fa-f]+)\s+sid=0x([0-9A-Fa-f]+)\s+case=(\d+)\s+result=(\S+)"
)
ANOMALY_RE = re.compile(
    r"\[p12\] ANOMALY\s+ecu=0x([0-9A-Fa-f]+)\s+case=(\d+)\s+type=(\S+)"
)


def parse(log_text):
    ecus = {}

    for line in log_text.splitlines():
        m = FUZZ_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sid = f"0x{int(m.group(2), 16):02X}"
            case = int(m.group(3))
            result = m.group(4).strip()
            data = ecus.setdefault(ecu, {"fuzz_results": {}, "anomalies": []})
            data["fuzz_results"].setdefault(sid, []).append({
                "case": case, "result": result
            })
            continue

        m = ANOMALY_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            data = ecus.setdefault(ecu, {"fuzz_results": {}, "anomalies": []})
            data["anomalies"].append({
                "case": int(m.group(2)),
                "type": m.group(3)
            })

    total_anomalies = sum(len(d["anomalies"]) for d in ecus.values())

    return {
        "fuzz": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_12_log_parse",
            "ecus": ecus,
            "summary": {
                "total_anomalies": total_anomalies,
                "ecus_with_anomalies": [e for e, v in ecus.items() if v["anomalies"]]
            }
        }
    }
