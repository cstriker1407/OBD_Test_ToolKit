"""Phase 01 — 接入与拓扑发现 日志解析器.

输入: TSMaster 导出的 log 文本
输出: dict 包含 intel/ecus.json 的新内容

解析目标行 (与 p01_topology.cpp 的输出格式约定):
   [p01] ECU FOUND  resp=0x70E req=0x706 padding=0x55 p2_max=50 addr=oem method=11-BC
   [p01] ECU FOUND  resp=0x7EF req=0x7E7 padding=0x00 p2_max=50 addr=iso15765-4 method=SWEEP
   [p01] ECU FOUND  resp=0x18DA10F1 req=0x18DA10F1 padding=0x00 p2_max=50 addr=iso15765-4-29bit method=29-BC
   [p01] SUMMARY    total=11
"""
import re
from datetime import datetime


ECU_LINE_RE = re.compile(
    r"\[p01\] ECU FOUND\s+"
    r"resp=0x([0-9A-Fa-f]+)\s+"
    r"req=0x([0-9A-Fa-f]+)\s+"
    r"padding=0x([0-9A-Fa-f]+)\s+"
    r"p2_max=(\d+)\s+"
    r"addr=(\S+)"
    r"(?:\s+method=(\S+))?"     # 可选 method 字段
)


def _fmt_hex_id(v):
    """11-bit ID -> 0xXXX (3 位), 29-bit ID -> 0xXXXXXXXX (8 位)."""
    return f"0x{v:08X}" if v > 0x7FF else f"0x{v:03X}"


def parse(log_text):
    """解析 phase 01 日志, 返回 {'ecus': {...}}."""
    ecus = []
    seen = set()
    for line in log_text.splitlines():
        m = ECU_LINE_RE.search(line)
        if not m:
            continue
        resp = int(m.group(1), 16)
        req = int(m.group(2), 16)
        padding = int(m.group(3), 16)
        p2_max = int(m.group(4))
        addressing = m.group(5).strip()
        method = (m.group(6) or "").strip()
        if resp in seen:
            continue
        seen.add(resp)
        ecus.append({
            "resp_id": _fmt_hex_id(resp),
            "req_id": _fmt_hex_id(req),
            "padding": f"0x{padding:02X}",
            "p2_max_ms": p2_max,
            "addressing": addressing,
            "identity": "",
            "notes": f"discovered via {method}" if method else ""
        })

    # 排序 (按 resp_id 数字升序)
    ecus.sort(key=lambda e: int(e["resp_id"], 16))

    return {
        "ecus": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_01_log_parse",
            "ecus": ecus
        }
    }
