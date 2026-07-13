"""Phase 02 - 协议合规性扫描 解析器."""
import re
from datetime import datetime

SID_RE = re.compile(
    r"\[p02\] SID_PROBE\s+ecu=0x([0-9A-Fa-f]+)\s+session=(\w+)\s+sid=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)
AUTH_RE = re.compile(
    r"\[p02\] AUTH_PROBE\s+ecu=0x([0-9A-Fa-f]+)\s+sub=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)


def parse(log_text):
    matrix = {}     # {ecu: {session: {sid: result}}}
    auth = {}       # {ecu: {sub: result}}

    for line in log_text.splitlines():
        m = SID_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sess = m.group(2)
            sid = f"0x{int(m.group(3), 16):02X}"
            result = m.group(4).strip()
            matrix.setdefault(ecu, {}).setdefault(sess, {})[sid] = result
            continue

        m = AUTH_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sub = f"0x{int(m.group(2), 16):02X}"
            result = m.group(3).strip()
            auth.setdefault(ecu, {})[sub] = result

    return {
        "sid_matrix": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_02_log_parse",
            "matrix": matrix,
            "authentication_0x29": auth,
        }
    }
