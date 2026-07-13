"""Phase 03 - 会话状态机分析 解析器."""
import re
from datetime import datetime

SESS_RE = re.compile(
    r"\[p03\] SESSION_PROBE\s+ecu=0x([0-9A-Fa-f]+)\s+session=0x([0-9A-Fa-f]+)\s+"
    r"result=(\S+)\s+p2max=(-?\d+)\s+p2starmax=(-?\d+)"
)
S3_RE = re.compile(
    r"\[p03\] S3_TEST\s+ecu=0x([0-9A-Fa-f]+)\s+elapsed_ms=(\d+)\s+still_in_extended=(true|false)"
)
ASYM_RE = re.compile(
    r"\[p03\] ASYM\s+ecu=0x([0-9A-Fa-f]+)\s+from=(\w+)\s+to=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)


def parse(log_text):
    ecus = {}   # {ecu: {supported_sessions: [...], s3_timer_ms, asymmetric_paths: [...]}}

    for line in log_text.splitlines():
        m = SESS_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sess = f"0x{int(m.group(2), 16):02X}"
            result = m.group(3).strip()
            p2 = int(m.group(4))
            p2s = int(m.group(5))
            data = ecus.setdefault(ecu, {
                "session_results": {},
                "supported_sessions": [],
                "s3_timer_ms": None,
                "still_in_extended_after_20s": None,
                "asymmetric_paths": []
            })
            data["session_results"][sess] = {
                "result": result, "p2_max_ms": p2, "p2star_max_ms": p2s
            }
            if result == "POS" and sess not in data["supported_sessions"]:
                data["supported_sessions"].append(sess)
            continue

        m = S3_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            elapsed = int(m.group(2))
            still_ext = (m.group(3) == "true")
            data = ecus.setdefault(ecu, {
                "session_results": {}, "supported_sessions": [],
                "s3_timer_ms": None, "still_in_extended_after_20s": None,
                "asymmetric_paths": []
            })
            data["s3_timer_ms"] = elapsed if still_ext else None
            data["still_in_extended_after_20s"] = still_ext
            continue

        m = ASYM_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            data = ecus.setdefault(ecu, {
                "session_results": {}, "supported_sessions": [],
                "s3_timer_ms": None, "still_in_extended_after_20s": None,
                "asymmetric_paths": []
            })
            data["asymmetric_paths"].append({
                "from": m.group(2),
                "to": f"0x{int(m.group(3), 16):02X}",
                "result": m.group(4).strip()
            })

    return {
        "sessions": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_03_log_parse",
            "ecus": ecus
        }
    }
