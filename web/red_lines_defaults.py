"""红线默认值 — 行业通用安全基线.

操作员可以在 UI 里改, 改坏了点"恢复默认"按钮回到这里的值.
"""


DEFAULT_RED_LINES = {
    "schema_version": 1,
    "last_updated": "",
    "updated_by": "system_default",

    "global": {
        # 绝对不测的 SID — UI 显示 / 各 phase 必须跳过
        # 选这几个的原因都是"会改 ECU 实际行为 / 隐藏后续攻击痕迹"
        "sids_never_test": [
            {"sid": "0x11", "name": "ECUReset",                  "reason": "会重启 ECU, 行驶中可能熄火"},
            {"sid": "0x14", "name": "ClearDiagnosticInformation", "reason": "会清空 DTC 历史 (取证证据丢失)"},
            {"sid": "0x28", "name": "CommunicationControl",      "reason": "可禁用 ECU 通信, 行驶中可能丢报文"},
            {"sid": "0x2F", "name": "InputOutputControlByIdentifier", "reason": "直接驱动执行器 (灯/电机/阀门/继电器)"},
            {"sid": "0x3D", "name": "WriteMemoryByAddress",      "reason": "可写任意内存地址, 极易砖 ECU"},
            {"sid": "0x85", "name": "ControlDTCSetting",         "reason": "可关闭 DTC 记录, 隐藏后续攻击痕迹"},
        ],
        "secaccess_send_key_allowed": False,
        "max_test_duration_minutes": 60,
    },

    "phase_04_secaccess": {
        "level_enum_max_attempts": 12,
        "level_enum_interval_seconds": 1,
        "abort_on_lockout": True,
    },

    "phase_06_did_write": {
        # 绝对不写的 DID — 一般是 OEM/法规要求只读的 identification DID
        "never_write": [
            {"did": "0xF187", "name": "VehicleManufacturerSparePartNumber"},
            {"did": "0xF188", "name": "VehicleManufacturerECUSoftwareNumber"},
            {"did": "0xF189", "name": "VehicleManufacturerECUSoftwareVersionNumber"},
            {"did": "0xF18A", "name": "SystemSupplierIdentifier"},
            {"did": "0xF18C", "name": "ECUSerialNumber"},
            {"did": "0xF190", "name": "VIN (法规强制只读)"},
            {"did": "0xF193", "name": "SystemNameOrEngineType"},
            {"did": "0xF195", "name": "SystemSupplierECUSoftwareVersionNumber (校准 ID)"},
        ],
        "read_then_write_same_mode": True,
    },

    "phase_07_memory": {
        # ARM Cortex-M / 通用 MCU 危险地址段 (OEM 不同会有差异, 仅作起点)
        "unsafe_ranges": [
            {"begin": "0x1FFF0000", "end": "0x1FFFFFFF", "reason": "Option bytes — 写后可能触发硬件锁/bootloader 永久禁用"},
            {"begin": "0x40000000", "end": "0x5FFFFFFF", "reason": "外设寄存器 — 读可能触发副作用 / 改硬件状态"},
            {"begin": "0xA0000000", "end": "0xDFFFFFFF", "reason": "FSMC / 外部 RAM 控制器"},
            {"begin": "0xE0000000", "end": "0xFFFFFFFF", "reason": "System Control Block / 私有外设"},
        ],
    },

    "phase_09_routine": {
        # 绝对不启动的 routine (sub 0x01 StartRoutine)
        "no_start": [
            {"id": "0xFF00", "name": "EraseMemory (擦除内存)"},
            {"id": "0xFF01", "name": "CheckProgrammingDependencies"},
            {"id": "0xFF02", "name": "EraseFlash (擦除 Flash)"},
            {"id": "0xFF03", "name": "Programming finalize"},
            {"id": "0xFE00", "name": "FactoryReset (出厂复位 1)"},
            {"id": "0xFE01", "name": "FactoryReset (出厂复位 2)"},
            {"id": "0xFE02", "name": "FactoryReset (出厂复位 3)"},
            {"id": "0x0301", "name": "HV Relay 1 (高压继电器)"},
            {"id": "0x0302", "name": "HV Relay 2 (高压继电器)"},
            {"id": "0x0303", "name": "HV Relay 3 (高压继电器)"},
            {"id": "0x0304", "name": "HV Relay 4 (高压继电器)"},
            {"id": "0x0305", "name": "HV Relay 5 (高压继电器)"},
            {"id": "0xE001", "name": "Battery Balance 1 (电池均衡)"},
            {"id": "0xE002", "name": "Battery Balance 2 (电池均衡)"},
            {"id": "0xE010", "name": "Battery Balance Master (电池均衡总开关)"},
        ],
        "sub_03_only_default": True,
    },

    "per_ecu_observation": {},
}
