"""Phase 04 - SecAccess 分析 解析器.

输出 intel/secaccess.json, 含每个 ECU 的:
   * 支持的 level
   * 每个 level 的 seed 样本 (用于强度推断)
   * 推断的 seed 强度: constant / predictable / weak_entropy / random / unknown
   * lockout 信号
"""
import re
from datetime import datetime

LEVEL_RE = re.compile(
    r"\[p04\] LEVEL_PROBE\s+ecu=0x([0-9A-Fa-f]+)\s+level=0x([0-9A-Fa-f]+)\s+"
    r"result=(\S+)(?:\s+seed_len=(\d+))?"
)
SEED_RE = re.compile(
    r"\[p04\] SEED\s+ecu=0x([0-9A-Fa-f]+)\s+level=0x([0-9A-Fa-f]+)\s+idx=(\d+)\s+hex=([0-9A-Fa-f]+)"
)
LOCKOUT_RE = re.compile(
    r"\[p04\] LOCKOUT_DETECTED\s+ecu=0x([0-9A-Fa-f]+)\s+nrc=0x([0-9A-Fa-f]+)"
)


def _infer_seed_strength(seeds):
    """根据 seed 样本推断强度: constant / predictable / weak_entropy / random / unknown."""
    seeds = [s for s in seeds if s and len(s) >= 4 and len(s) % 2 == 0]
    if len(seeds) < 2:
        return "unknown"

    try:
        # 1. 全部相同?
        if all(s == seeds[0] for s in seeds):
            return "constant"

        # 2. 递增 counter?  (每次差恒定 1, 各样本字节序看作大端数)
        try:
            ints = [int(s, 16) for s in seeds if s]
            if len(ints) >= 3:
                diffs = [ints[i+1] - ints[i] for i in range(len(ints)-1)]
                if all(d == 1 for d in diffs):
                    return "predictable_counter"
                # 步长恒定也算 predictable
                if len(set(diffs)) == 1 and diffs[0] != 0:
                    return "predictable_counter"
        except ValueError:
            pass

        # 3. 弱熵: 部分字节恒定
        if len(seeds) >= 4 and len(seeds[0]) >= 4:
            # 比较各样本各字节是否恒定
            seed_bytes = [bytes.fromhex(s) for s in seeds]
            L = len(seed_bytes[0])
            const_byte_count = 0
            for b in range(L):
                if all(sb[b] == seed_bytes[0][b] for sb in seed_bytes):
                    const_byte_count += 1
            if const_byte_count >= L / 2:
                return "weak_entropy"

        return "random"
    except Exception:
        return "unknown"


def parse(log_text):
    ecus = {}   # {ecu: {levels: {level_hex: {result, seeds, strength}}, lockout: True/False}}

    for line in log_text.splitlines():
        m = LEVEL_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            level = f"0x{int(m.group(2), 16):02X}"
            result = m.group(3).strip()
            seed_len = int(m.group(4)) if m.group(4) else 0
            data = ecus.setdefault(ecu, {"levels": {}, "lockout_detected": False})
            data["levels"].setdefault(level, {})["result"] = result
            data["levels"][level]["seed_len"] = seed_len
            data["levels"][level].setdefault("seeds", [])
            continue

        m = SEED_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            level = f"0x{int(m.group(2), 16):02X}"
            seed_hex = m.group(4).upper()
            data = ecus.setdefault(ecu, {"levels": {}, "lockout_detected": False})
            data["levels"].setdefault(level, {}).setdefault("seeds", []).append(seed_hex)
            continue

        m = LOCKOUT_RE.search(line)
        if m:
            ecu = f"0x{int(m.group(1), 16):03X}"
            data = ecus.setdefault(ecu, {"levels": {}, "lockout_detected": False})
            data["lockout_detected"] = True

    # 推断 seed 强度
    for ecu, data in ecus.items():
        for level, ldata in data["levels"].items():
            ldata["seed_strength"] = _infer_seed_strength(ldata.get("seeds", []))

    return {
        "secaccess": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": "phase_04_log_parse",
            "ecus": ecus
        }
    }
