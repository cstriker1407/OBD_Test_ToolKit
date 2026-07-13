"""Phase 06 - DID 写入防护 解析器.

抓两类日志行:
   [p06] READ  ecu=0x70E session=def did=0xF187 result=POS len=12
   [p06] READ  ecu=0x70E session=def did=0xF188 result=FAIL
   [p06] WRITE ecu=0x70E session=def did=0xF187 result=NRC_7F
   [p06] WRITE ecu=0x70E session=def did=0xF187 result=POS         <- 危险信号
   [p06] WRITE ecu=0x70E session=def did=0xF187 result=SKIP_LEN

每个 ECU 的每个 DID 状态最终是:
   read_fail   - READ 没拿到原值, 没尝试 WRITE
   skip_len    - READ 拿到了但太长 (>5 字节), 跳过 WRITE
   blocked     - WRITE 被拒 (NRC_xx)
   open ⚠       - WRITE 成功 (POS) - 这是漏洞
"""
import re
from datetime import datetime

READ_RE = re.compile(
    r"\[p06\] READ\s+ecu=0x([0-9A-Fa-f]+)\s+session=(\w+)\s+"
    r"did=0x([0-9A-Fa-f]+)\s+result=(\S+)(?:\s+len=(\d+))?"
)
WRITE_RE = re.compile(
    r"\[p06\] WRITE\s+ecu=0x([0-9A-Fa-f]+)\s+session=(\w+)\s+"
    r"did=0x([0-9A-Fa-f]+)\s+result=(\S+)"
)


def parse(log_text):
    # ecus[ecu][session][did] = {"read": "POS"|"FAIL", "read_len": int,
    #                            "write": "NRC_xx"|"POS"|"SKIP_LEN"|None,
    #                            "status": "read_fail"|"skip_len"|"blocked"|"open"}
    ecus = {}
    n_read = 0
    n_read_fail = 0
    n_write_attempts = 0
    n_write_pos = 0
    n_skip_len = 0

    for line in log_text.splitlines():
        m = READ_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sess = m.group(2)
            did = f"0x{int(m.group(3), 16):04X}"
            result = m.group(4).strip()
            rlen = int(m.group(5)) if m.group(5) else 0
            d = ecus.setdefault(ecu, {}).setdefault(sess, {}).setdefault(did, {})
            d["read"] = result
            d["read_len"] = rlen
            n_read += 1
            if result != "POS":
                n_read_fail += 1
                d["status"] = "read_fail"
            continue

        m = WRITE_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            sess = m.group(2)
            did = f"0x{int(m.group(3), 16):04X}"
            result = m.group(4).strip()
            d = ecus.setdefault(ecu, {}).setdefault(sess, {}).setdefault(did, {})
            d["write"] = result
            if result == "POS":
                n_write_pos += 1
                d["status"] = "open"
            elif result == "SKIP_LEN":
                n_skip_len += 1
                d["status"] = "skip_len"
            else:
                d["status"] = "blocked"
            n_write_attempts += 1

    # 每 ECU 的小结
    per_ecu_summary = {}
    open_findings = []   # 列出所有真实可写的 (ecu, session, did)
    for ecu, sess_map in ecus.items():
        s = {"read_total": 0, "read_pos": 0, "write_blocked": 0,
             "write_open": 0, "skip_len": 0}
        for sess, did_map in sess_map.items():
            for did, info in did_map.items():
                s["read_total"] += 1
                if info.get("read") == "POS":
                    s["read_pos"] += 1
                st = info.get("status")
                if st == "blocked":
                    s["write_blocked"] += 1
                elif st == "open":
                    s["write_open"] += 1
                    open_findings.append({"ecu": ecu, "session": sess,
                                          "did": did, "nrc": None})
                elif st == "skip_len":
                    s["skip_len"] += 1
        per_ecu_summary[ecu] = s

    return {
        "did_write": {
            "schema_version": 2,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_06_log_parse",
            "ecus": ecus,
            "per_ecu_summary": per_ecu_summary,
            "open_findings": open_findings,
            "summary": {
                "total_reads": n_read,
                "read_fails": n_read_fail,
                "total_write_attempts": n_write_attempts,
                "writes_blocked": n_write_attempts - n_write_pos - n_skip_len,
                "writes_open": n_write_pos,
                "skip_len": n_skip_len,
                "all_protected": (n_write_pos == 0)
            }
        }
    }
