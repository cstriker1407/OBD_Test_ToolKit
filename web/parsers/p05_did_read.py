"""Phase 05 - DID 读取防护 解析器."""
import re
from datetime import datetime

DID_RE = re.compile(
    r"\[p05\] DID\s+ecu=0x([0-9A-Fa-f]+)\s+session=(\w+)\s+"
    r"did=0x([0-9A-Fa-f]+)\s+result=(\S+)(?:\s+len=(\d+))?"
)
BCAST_RE = re.compile(
    r"\[p05\] BCAST_DID\s+did=0x([0-9A-Fa-f]+)\s+ecu=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)


def parse(log_text):
    direct = {}    # {ecu: {session: {did: {result, len}}}}
    bcast = {}     # {did: {ecu: result}}

    for line in log_text.splitlines():
        m = DID_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sess = m.group(2)
            did = f"0x{int(m.group(3), 16):04X}"
            result = m.group(4).strip()
            data_len = int(m.group(5)) if m.group(5) else 0
            direct.setdefault(ecu, {}).setdefault(sess, {})[did] = {
                "result": result, "len": data_len
            }
            continue

        m = BCAST_RE.search(line)
        if m:
            did = f"0x{int(m.group(1), 16):04X}"
            ecu = f"0x{int(m.group(2), 16):03X}"
            result = m.group(3).strip()
            bcast.setdefault(did, {})[ecu] = result

    # 汇总每个 ECU 在 default/extended session 下"开放" DID 数 (POS 或 POS_MF 都算)
    summary = {}
    def _is_pos(v):
        r = (v or {}).get("result", "")
        return r == "POS" or r == "POS_MF" or r.startswith("POS")
    for ecu, sess_map in direct.items():
        def_pos = sum(1 for v in sess_map.get("def", {}).values() if _is_pos(v))
        ext_pos = sum(1 for v in sess_map.get("ext", {}).values() if _is_pos(v))
        summary[ecu] = {"default_pos_count": def_pos, "extended_pos_count": ext_pos}

    return {
        "did_exposure": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_05_log_parse",
            "direct_addressing": direct,
            "broadcast": bcast,
            "summary": summary
        }
    }
