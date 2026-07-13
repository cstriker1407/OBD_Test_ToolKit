"""Phase definitions — 13 个 phase 的输入输出契约 + 元信息.

注意: 'intel' 是后台技术细节, UI 上一律用 INTEL_LABELS 里的友好中文名.
"""

# intel 内部名 → UI 友好名 + 配置路由
INTEL_LABELS = {
    "project_meta":  {"label": "项目信息",         "config_route": "/config/project"},
    "red_lines":     {"label": "红线配置",         "config_route": "/config/red_lines"},
    "ecus":          {"label": "ECU 清单",         "config_route": "/config/ecus"},
    "_phase_status": {"label": "阶段状态(内部)",   "config_route": None},

    "sid_matrix":    {"label": "诊断服务支持矩阵", "config_route": None},
    "sessions":      {"label": "会话支持矩阵",     "config_route": None},
    "secaccess":     {"label": "SecAccess 分析",   "config_route": None},
    "did_exposure":  {"label": "DID 读取暴露面",   "config_route": None},
    "did_write":     {"label": "DID 写入测试",     "config_route": None},
    "memory":        {"label": "内存读写测试",     "config_route": None},
    "dtc":           {"label": "DTC 数据",         "config_route": None},
    "routines":      {"label": "例程控制结果",     "config_route": None},
    "flash":         {"label": "固件刷写攻击面",   "config_route": None},
    "gateway":       {"label": "网关行为",         "config_route": None},
    "fuzz":          {"label": "Fuzz 结果",        "config_route": None},
    "findings":      {"label": "Findings 汇总",    "config_route": None},
}


def label_of(intel_name):
    """获取 intel 的 UI 友好标签."""
    return INTEL_LABELS.get(intel_name, {"label": intel_name}).get("label", intel_name)


def config_route_of(intel_name):
    """获取 intel 的配置编辑路由 (操作员可编辑的). None = 仅由 phase 输出, 不可手工编辑."""
    return INTEL_LABELS.get(intel_name, {}).get("config_route")


# intel 名 -> 信息清单页里对应 tab 的 anchor
_INFO_ANCHORS = {
    "ecus":         "info-ecus",
    "sid_matrix":   "info-sid",
    "sessions":     "info-sess",
    "secaccess":    "info-sec",
    "did_exposure": "info-didr",
    "did_write":    "info-didw",
    "memory":       "info-mem",
    "dtc":          "info-dtc",
    "routines":     "info-rtn",
    "flash":        "info-flash",
    "gateway":      "info-gw",
    "fuzz":         "info-fuzz",
}


def info_url_of(intel_name):
    """返回信息清单页里查看该 intel 的 URL (含 hash). 没匹配返回 None."""
    anchor = _INFO_ANCHORS.get(intel_name)
    return f"/info#{anchor}" if anchor else None


RED_LINES_TAB_LABELS = {
    "sid":     "SID 黑名单",
    "did":     "DID 黑名单",
    "routine": "Routine 黑名单",
    "mem":     "内存范围黑名单",
    "secacc":  "SecAccess 约束",
    "perecu":  "ECU 注意事项",
}


def producing_phase_of(intel_name):
    """返回写这个 intel 的 phase (id + name), 没找到返回 None.
    用于在 UI 上提示"该数据由 phase XX 产生"."""
    for p in PHASES:
        if intel_name in p.get("writes", []):
            return {"id": p["id"], "name": p["name"]}
    return None


# 每个 phase 描述:
#   id:            "01" - "13"
#   name:          中文名
#   reads:         读哪些 intel 文件 (必需)
#   reads_opt:     读哪些 intel 文件 (推荐, 缺则用默认)
#   writes:        写哪些 intel 文件
#   script:        TSMaster phase 脚本名
#   parser:        web parser 模块名 (parsers/<x>.py)
#   description:   该 phase 的目的简介

PHASES = [
    {
        "id": "01",
        "name": "接入与拓扑发现",
        "reads": ["project_meta"],
        "reads_opt": [],
        "writes": ["ecus"],
        "script": "p01_topology.cpp",
        "parser": "p01_topology",
        "description": "波特率确认、ECU 全段扫描、寻址模式发现。"
    },
    {
        "id": "02",
        "name": "协议合规性扫描",
        "reads": ["ecus", "red_lines"],
        "reads_opt": [],
        "writes": ["sid_matrix"],
        "script": "p02_protocol.cpp",
        "parser": "p02_protocol",
        "description": "OBD-II Mode 1-10 + UDS SID 全量探测 (含 OEM 私有 SID 段), 跳过红线 SID 黑名单。",
        "red_lines_tab": "sid"
    },
    {
        "id": "03",
        "name": "会话状态机分析",
        "reads": ["ecus"],
        "reads_opt": ["sid_matrix"],
        "writes": ["sessions"],
        "script": "p03_session.cpp",
        "parser": "p03_session",
        "description": "标准 session + OEM session 0x40-0x7F 全枚举, S3 timer 实测。"
    },
    {
        "id": "04",
        "name": "SecAccess 安全访问",
        "reads": ["ecus", "red_lines"],
        "reads_opt": ["sessions"],
        "writes": ["secaccess"],
        "script": "p04_secaccess.cpp",
        "parser": "p04_secaccess",
        "description": "SecAccess level 枚举, seed 强度分析, lockout 机制。",
        "red_lines_tab": "secacc"
    },
    {
        "id": "05",
        "name": "DID 读取防护",
        "reads": ["ecus"],
        "reads_opt": ["sessions"],
        "writes": ["did_exposure"],
        "script": "p05_did_read.cpp",
        "parser": "p05_did_read",
        "description": "Mode 22 标准与 OEM DID 探测, 广播 vs 直接寻址对比。"
    },
    {
        "id": "06",
        "name": "DID 写入防护",
        "reads": ["ecus", "red_lines"],
        "reads_opt": ["sessions", "did_exposure"],
        "writes": ["did_write"],
        "script": "p06_did_write.cpp",
        "parser": "p06_did_write",
        "description": "read-then-write-same 模式探测 DID 写防御。",
        "red_lines_tab": "did"
    },
    {
        "id": "07",
        "name": "内存读写防护",
        "reads": ["ecus", "red_lines"],
        "reads_opt": [],
        "writes": ["memory"],
        "script": "p07_memory.cpp",
        "parser": "p07_memory",
        "description": "SID 0x23 支持枚举, ALFID 接受范围, 安全地址采样。",
        "red_lines_tab": "mem"
    },
    {
        "id": "08",
        "name": "DTC 故障诊断",
        "reads": ["ecus"],
        "reads_opt": [],
        "writes": ["dtc"],
        "script": "p08_dtc.cpp",
        "parser": "p08_dtc",
        "description": "SID 0x19 多 sub-function 覆盖, PermanentDTC, ClearDTC。"
    },
    {
        "id": "09",
        "name": "例程控制",
        "reads": ["ecus", "red_lines"],
        "reads_opt": ["sessions"],
        "writes": ["routines"],
        "script": "p09_routine.cpp",
        "parser": "p09_routine",
        "description": "SID 0x31 大规模 routine ID 枚举 (黑名单覆盖)。",
        "red_lines_tab": "routine"
    },
    {
        "id": "10",
        "name": "固件刷写攻击面",
        "reads": ["ecus", "red_lines", "sessions"],
        "reads_opt": ["secaccess"],
        "writes": ["flash"],
        "script": "p10_flash.cpp",
        "parser": "p10_flash",
        "description": "Programming session 接入认证, SID 0x34/35/36/37 服务可达性。",
        "red_lines_tab": "secacc"
    },
    {
        "id": "11",
        "name": "网关与跨子网",
        "reads": ["ecus", "red_lines"],
        "reads_opt": [],
        "writes": ["gateway"],
        "script": "p11_gateway.cpp",
        "parser": "p11_gateway",
        "description": "网关识别, 广播 vs 直接寻址过滤差异, SID 0x28 CommControl (受 per_ecu 黑名单约束)。",
        "red_lines_tab": "perecu"
    },
    {
        "id": "12",
        "name": "Fuzz (可选)",
        "reads": ["ecus", "red_lines"],
        "reads_opt": [],
        "writes": ["fuzz"],
        "script": "p12_fuzz.cpp",
        "parser": "p12_fuzz",
        "description": "SID 参数 fuzz, 多帧序列 fuzz, 时序异常 fuzz。",
        "red_lines_tab": "sid"
    },
]


def get_phase(phase_id):
    """根据 id 查找 phase 定义."""
    for p in PHASES:
        if p["id"] == phase_id:
            return p
    return None
