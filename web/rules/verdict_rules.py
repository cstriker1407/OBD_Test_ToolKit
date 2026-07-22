"""Verdict Rules - 报告自动判定规则集.

输入: intel 数据 (dict of intel name -> json data)
输出: list of finding dict + 每个试验项的 verdict

每个 finding:
    {
      "id": "auto-001",
      "phase": "01"|"04"|...|"_overall",
      "test_item": "OBD-II 接入与 ECU 拓扑识别",
      "severity": "critical"|"high"|"medium"|"low"|"good",
      "title": "...",
      "description": "...",
      "impact": "...",
      "recommendation": "..."
    }

每个试验项 verdict:
    {
      "test_item": "...",
      "phase": "01",
      "verdict": "通过"|"不通过"|"严重不通过",
      "findings": [...]
    }
"""


# 试验项 (报告中的"试验项目"层级)
TEST_ITEMS = [
    {"id": "01", "name": "OBD-II 接入与 ECU 拓扑识别试验", "intel_source": ["ecus"]},
    {"id": "02", "name": "诊断服务可达性扫描试验", "intel_source": ["sid_matrix"]},
    {"id": "03", "name": "网关访问控制试验", "intel_source": ["did_exposure", "gateway"]},
    {"id": "04", "name": "诊断会话状态机安全试验", "intel_source": ["sessions"]},
    {"id": "05", "name": "安全访问 SecAccess 机制试验", "intel_source": ["secaccess"]},
    {"id": "06", "name": "DID 读取防护试验", "intel_source": ["did_exposure"]},
    {"id": "07", "name": "DID 写入防护试验", "intel_source": ["did_write"]},
    {"id": "08", "name": "内存读写防护试验", "intel_source": ["memory"]},
    {"id": "09", "name": "故障诊断信息保护试验", "intel_source": ["dtc"]},
    {"id": "10", "name": "ClearDTC 与取证完整性试验", "intel_source": ["dtc"]},
    {"id": "11", "name": "例程控制防护试验", "intel_source": ["routines"]},
    {"id": "12", "name": "固件刷写防护试验", "intel_source": ["flash", "secaccess"]},
]


# 严重度映射
SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "good": 0}


def _safe(d, *keys, default=None):
    """嵌套 dict 取值."""
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d


def evaluate(intel):
    """对所有 intel 应用规则, 返回 (findings, verdicts)."""
    findings = []
    fid = 1

    def add_finding(phase, test_item, severity, title, desc, impact, recommendation):
        nonlocal fid
        f = {
            "id": f"f-{fid:03d}",
            "phase": phase,
            "test_item": test_item,
            "severity": severity,
            "title": title,
            "description": desc,
            "impact": impact,
            "recommendation": recommendation
        }
        findings.append(f)
        fid += 1
        return f

    # ========================================================================
    # Phase 01: ECU 拓扑识别
    # ========================================================================
    ecus = (intel.get("ecus") or {}).get("ecus", [])
    if ecus:
        non_iso_count = sum(1 for e in ecus if e.get("addressing") != "iso15765-4")
        if non_iso_count > 3:
            add_finding(
                "01", "OBD-II 接入与 ECU 拓扑识别试验",
                "medium",
                f"{non_iso_count} 个 ECU 暴露在 OBD-II 接口外, 远超法规最小集",
                f"实测识别到 {len(ecus)} 个 ECU 通过 OBD-II 物理接口可达, 其中 "
                f"{non_iso_count} 个不在 ISO 15765-4 标准排放诊断 ID 范围 (0x7E8-0x7EF), "
                f"包含非排放/非诊断必要节点.",
                "攻击者一次扫描即可获取整车完整 ECU 清单, 为后续针对性攻击提供情报基础.",
                "仅排放法规明确要求的 ECU 应响应 OBD-II 广播; "
                "非诊断必要 ECU (网关 / 车联网 / 摄像头等) 应不通过 OBD-II 物理接口可达."
            )

    # ========================================================================
    # Phase 03: 网关访问控制
    # ========================================================================
    gw = intel.get("gateway") or {}
    gw_summary = (gw.get("summary") or {})
    likely_gw = gw_summary.get("likely_gateway_ecus", [])
    for gw_ecu in likely_gw:
        gw_data = (gw.get("ecus") or {}).get(gw_ecu, {})
        bcast = gw_data.get("bcast_pos_count", 0)
        direct = gw_data.get("direct_pos_count", 0)
        if direct > bcast + 3:
            add_finding(
                "03", "网关访问控制试验",
                "high",
                f"{gw_ecu} 网关隔离仅过滤广播请求, 直接寻址可绕过",
                f"{gw_ecu} 通过广播暴露 {bcast} 个 DID, 通过直接寻址暴露 {direct} 个. "
                f"两者数量差 ≥3 表明网关防御仅针对广播形式生效.",
                "持有 OBD-II 物理接口的攻击者通过直接寻址即可绕过过滤, "
                "提取网关识别信息 (VIN/序列号/供应商/HW SW 版本).",
                "网关 ECU 对 OBD-II 接口实施统一访问控制, 不仅过滤广播也限制直接寻址; "
                "高价值识别 DID 应在 default session 下要求 SecurityAccess."
            )

    # ========================================================================
    # Phase 04: 会话状态机
    # ========================================================================
    sessions = (intel.get("sessions") or {}).get("ecus", {})
    s3_violations = []
    prog_no_auth = []
    for ecu, data in sessions.items():
        if data.get("still_in_extended_after_20s"):
            s3_violations.append(ecu)
        if data.get("session_results", {}).get("0x02", {}).get("result") == "POS":
            prog_no_auth.append(ecu)

    if s3_violations:
        add_finding(
            "04", "诊断会话状态机安全试验",
            "medium",
            f"{len(s3_violations)} 个 ECU 不满足 ISO 14229 S3 timer (5000ms) 要求",
            f"实测以下 ECU 在 extended session 下 >20 秒不主动退回 default: "
            f"{', '.join(s3_violations)}. ISO 14229 标准 S3 timer = 5000ms.",
            "S3 timer 失效意味着攻击者切换到非 default session 后无需周期 TesterPresent 保活, "
            "会话窗口持续打开, 便于隐蔽攻击.",
            "整车 ECU 实施统一 S3 timer 策略, 符合 ISO 14229 标准 5000ms 要求."
        )

    if prog_no_auth:
        add_finding(
            "12", "固件刷写防护试验",
            "critical",
            f"{len(prog_no_auth)} 个 ECU 无认证接受 Programming Session 切换",
            f"以下 ECU 在 default session 下无任何鉴权直接接受 Programming Session "
            f"(0x10 0x02) 切换: {', '.join(prog_no_auth)}",
            "Programming Session 是固件刷写专用会话, 切换无认证意味着攻击者可直接进入 "
            "固件下载链路入口, 仅余 SecurityAccess 一道防线.",
            "Programming Session 切换前置 SecurityAccess 鉴权要求, "
            "符合 ISO 21434 / GB 44495-2024 高危服务访问控制原则."
        )

    # ========================================================================
    # Phase 05: SecAccess
    # ========================================================================
    sa = (intel.get("secaccess") or {}).get("ecus", {})
    for ecu, data in sa.items():
        levels = data.get("levels", {})
        for level, ldata in levels.items():
            strength = ldata.get("seed_strength", "unknown")
            if strength == "constant":
                add_finding(
                    "05", "安全访问 SecAccess 机制试验",
                    "critical",
                    f"{ecu} SecAccess seed 恒定 (level {level})",
                    f"{ecu} 在 SecAccess level {level} 下重复 RequestSeed 返回完全相同的 seed, "
                    f"违反 ISO 14229 对 seed 随机性的要求.",
                    "攻击者捕获一次合法维修工握手即可永久持有解锁权; "
                    "若该 ECU 涉及高危服务 (固件刷写/写参数), 风险极高.",
                    "SecurityAccess seed 必须使用密码学强度伪随机数生成器 "
                    "(推荐 NIST SP 800-90A 兼容), seed 长度至少 32 bit 有效熵."
                )
            elif strength == "predictable_counter":
                add_finding(
                    "05", "安全访问 SecAccess 机制试验",
                    "critical",
                    f"{ecu} SecAccess seed 为可预测 counter (level {level})",
                    f"{ecu} 在 SecAccess level {level} 下 seed 表现为单调递增 counter.",
                    "攻击者无需捕获合法握手, 自己手工 RequestSeed 几次即可推算下一次 seed, "
                    "然后离线穷举算法找出 key 生成函数.",
                    "SecurityAccess seed 必须使用密码学强度 PRNG, 避免任何可预测模式."
                )
            elif strength == "weak_entropy":
                add_finding(
                    "05", "安全访问 SecAccess 机制试验",
                    "high",
                    f"{ecu} SecAccess seed 熵不足 (level {level})",
                    f"{ecu} 在 SecAccess level {level} 下 seed 部分字节恒定, "
                    f"实际有效熵 < seed 总长度.",
                    "暴力穷举搜索空间大幅缩小, 可在分钟级完成破解.",
                    "提升 seed 有效熵, 至少 32 bit 全部参与变化."
                )
        if data.get("lockout_detected"):
            add_finding(
                "05", "安全访问 SecAccess 机制试验",
                "medium",
                f"{ecu} SecAccess RequestSeed 触发 lockout",
                f"{ecu} 在 RequestSeed 阶段被误计为失败尝试, 触发 lockout (NRC 0x36/0x37).",
                "维修工在正常诊断流程中可能误触发 lockout, 影响合规作业.",
                "RequestSeed 操作不应计入失败尝试计数."
            )

    # ========================================================================
    # Phase 06: DID 读取暴露面
    # ========================================================================
    did_summary = (intel.get("did_exposure") or {}).get("summary", {})
    for ecu, s in did_summary.items():
        if s.get("default_pos_count", 0) >= 6:
            add_finding(
                "06", "DID 读取防护试验",
                "medium",
                f"{ecu} 在 default session 暴露过多 cardinal DID ({s['default_pos_count']} 个)",
                f"{ecu} 在 default session 下无 SecurityAccess 即可读取 "
                f"{s['default_pos_count']} 个 cardinal 识别 DID.",
                "DID 大规模暴露提供攻击者完整车辆身份指纹, 便于针对性后续攻击.",
                "识别类 DID 在 default session 下应需要 SecurityAccess; "
                "仅暴露法规最小合规集."
            )

    # ========================================================================
    # Phase 07: DID 写入
    # ========================================================================
    dw = (intel.get("did_write") or {}).get("summary", {})
    if dw.get("total_write_attempts", 0) > 0 and dw.get("all_protected"):
        add_finding(
            "07", "DID 写入防护试验",
            "good",
            "DID 写入防御机制完整",
            f"已测 {dw['total_write_attempts']} 个 (ECU × DID) 组合, 全部被认证拒绝.",
            "防御策略合理.",
            "保持现有防御策略."
        )

    # ========================================================================
    # Phase 08: 内存读写
    # ========================================================================
    mem = (intel.get("memory") or {}).get("summary", {})
    sup_23 = mem.get("ecus_supporting_sid_23") or []
    if sup_23:
        add_finding(
            "08", "内存读写防护试验",
            "medium",
            f"{len(sup_23)} 个 ECU 实现 SID 0x23 ReadMemoryByAddress",
            f"{', '.join(sup_23)} 实现了 SID 0x23, "
            f"与其他 ECU '完全不响应'的统一防御策略不一致.",
            "SID 0x23 暴露 ECU 物理内存读取入口, "
            "即使当前实现为 stub, 仍属于非必要服务暴露.",
            f"将 {', '.join(sup_23)} 改为对 SID 0x23 返回 NRC 0x11 SvcNotSupported, "
            f"与其他 ECU 一致."
        )

    # ========================================================================
    # Phase 09 + 10: DTC
    # ========================================================================
    dtc_summary = (intel.get("dtc") or {}).get("summary", {})
    no_permanent = []
    for ecu, data in (intel.get("dtc") or {}).get("ecus", {}).items():
        if data.get("subs", {}).get("0x15", {}).get("result", "").startswith("NRC_12"):
            no_permanent.append(ecu)
    if no_permanent:
        add_finding(
            "09", "故障诊断信息保护试验",
            "medium",
            f"{len(no_permanent)} 个 ECU 不支持 sub 0x15 PermanentDTC",
            f"以下 ECU 对 sub 0x15 PermanentDTC 返回 NRC 0x12 SubFuncNotSupported: "
            f"{', '.join(no_permanent)}",
            "PermanentDTC 是排放法规要求的不可清故障记录项, 缺失意味着 "
            "ClearDTC 可清除任何故障历史, 削弱取证完整性.",
            "排放/安全相关 ECU 应实现 sub 0x15 PermanentDTC 满足法规要求."
        )
    clear_open = dtc_summary.get("clear_dtc_open_default", [])
    if clear_open:
        add_finding(
            "10", "ClearDTC 与取证完整性试验",
            "high",
            f"{len(clear_open)} 个 ECU 在 default session 无认证接受 ClearDTC",
            f"以下 ECU 在 default session 下无 SecurityAccess 即接受 0x14 FF FF FF: "
            f"{', '.join(clear_open)}",
            "故障历史可被任意清除, 形成完整取证清除攻击面.",
            "ClearDTC 整车统一在 extended session + SecurityAccess 后才接受."
        )

    # ========================================================================
    # Phase 11: Routine
    # ========================================================================
    rt_summary = (intel.get("routines") or {}).get("summary", {})
    if rt_summary.get("total_pos_routines", 0) > 0:
        add_finding(
            "11", "例程控制防护试验",
            "critical",
            f"发现 {rt_summary['total_pos_routines']} 个无认证可执行 routine",
            f"已测 routine ID 黑名单中存在无 SecurityAccess 即可执行的项.",
            "黑名单包含内存擦除/HV 继电器/出厂复位等高危操作, "
            "无认证执行可能导致硬件级危险动作.",
            "所有 RoutineControl 启动操作 (sub 0x01) 必须前置 SecurityAccess."
        )
    elif rt_summary.get("all_protected"):
        add_finding(
            "11", "例程控制防护试验",
            "good",
            "RoutineControl 防御机制完整",
            "已测行业核心危险 routine ID 均未发现无认证可执行情况.",
            "防御策略合理.",
            "保持现有防御策略."
        )

    # ========================================================================
    # Phase 12: 固件刷写攻击面
    # ========================================================================
    flash_summary = (intel.get("flash") or {}).get("summary", {})
    chain = flash_summary.get("flash_chain_reachable", [])
    if chain:
        add_finding(
            "12", "固件刷写防护试验",
            "critical",
            f"{len(chain)} 个 ECU 固件刷写链路无认证可达",
            f"以下 ECU 在 default session 下可进 Programming Session, "
            f"且 SID 0x34/0x36 等核心 SID 处于服务可达状态: {', '.join(chain)}",
            "攻击者获得 OBD-II 物理访问后, 仅 SecurityAccess 一道防线; "
            "若该 ECU SecAccess 弱, 即可启动真实固件下载.",
            "Programming Session 切换前置 SecurityAccess; "
            "高危 SID 在 default session 持续返回 NRC 0x11."
        )

    # ========================================================================
    # 生成 verdict 表
    # ========================================================================
    verdicts = []
    for item in TEST_ITEMS:
        item_findings = [f for f in findings if f["test_item"] == item["name"]]
        # 判定逻辑
        any_critical = any(f["severity"] == "critical" for f in item_findings)
        any_high = any(f["severity"] == "high" for f in item_findings)
        any_medium = any(f["severity"] == "medium" for f in item_findings)
        good_only = item_findings and all(f["severity"] == "good" for f in item_findings)

        if any_critical:
            verdict = "严重不通过"
        elif any_high or any_medium:
            verdict = "不通过"
        elif good_only or not item_findings:
            verdict = "通过"
        else:
            verdict = "通过"

        verdicts.append({
            "test_item_id": item["id"],
            "test_item": item["name"],
            "verdict": verdict,
            "findings": item_findings,
            "finding_count": len(item_findings)
        })

    return findings, verdicts
