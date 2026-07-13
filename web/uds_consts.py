"""UDS 常量字典 — 给模板和后台共用."""

# 标准 UDS SID + OBD-II 排放 + UDS 14229:2020 0x29
UDS_SIDS = [
    ("0x01", "OBD Mode 1 - 实时数据"),
    ("0x03", "OBD Mode 3 - 读已存储 DTC"),
    ("0x04", "OBD Mode 4 - 清除 DTC"),
    ("0x09", "OBD Mode 9 - 车辆信息"),
    ("0x10", "DiagnosticSessionControl - 会话控制"),
    ("0x11", "ECUReset - 重启 ECU ★"),
    ("0x14", "ClearDiagnosticInformation - 清除 DTC"),
    ("0x19", "ReadDTCInformation - 读 DTC"),
    ("0x22", "ReadDataByIdentifier - 读 DID"),
    ("0x23", "ReadMemoryByAddress - 读内存"),
    ("0x24", "ReadScalingDataByIdentifier - 读缩放数据"),
    ("0x27", "SecurityAccess - 安全访问"),
    ("0x28", "CommunicationControl - 通信控制"),
    ("0x29", "Authentication - UDS 14229:2020 新认证 ★"),
    ("0x2A", "ReadDataByPeriodicIdentifier - 周期 DID"),
    ("0x2C", "DynamicallyDefineDataIdentifier - 动态 DID"),
    ("0x2E", "WriteDataByIdentifier - 写 DID"),
    ("0x2F", "InputOutputControlByIdentifier - IO 控制 ★"),
    ("0x31", "RoutineControl - 例程控制"),
    ("0x34", "RequestDownload - 固件下载 ★"),
    ("0x35", "RequestUpload - 固件上传"),
    ("0x36", "TransferData - 数据传输"),
    ("0x37", "RequestTransferExit - 传输结束"),
    ("0x38", "RequestFileTransfer - 文件传输 (DoIP)"),
    ("0x3D", "WriteMemoryByAddress - 写内存 ★★"),
    ("0x3E", "TesterPresent - 保活"),
    ("0x83", "AccessTimingParameter - 时序参数"),
    ("0x84", "SecuredDataTransmission - 安全数据传输"),
    ("0x85", "ControlDTCSetting - DTC 开关"),
    ("0x86", "ResponseOnEvent - 事件响应"),
    ("0x87", "LinkControl - 链路控制"),
]


# 危险 routine ID (默认黑名单)
ROUTINE_BLACKLIST = [
    ("0xFF00", "内存擦除"),
    ("0xFF01", "内存编程"),
    ("0xFF02", "Flash 擦除"),
    ("0x0301", "HV 继电器 1"),
    ("0x0302", "HV 继电器 2"),
    ("0x0303", "HV 继电器 3"),
    ("0xE001", "电池均衡 1"),
    ("0xE010", "电池均衡总开关"),
    ("0xFE00", "出厂复位 1"),
    ("0xFE01", "出厂复位 2"),
    ("0x0200", "Flash 擦除区域 1"),
    ("0x0203", "Flash 擦除区域 2"),
]


# 标识 DID 常见值
CARDINAL_DIDS = [
    ("0xF186", "Active Session - 当前会话"),
    ("0xF187", "VIN-related"),
    ("0xF188", "HW Version - 硬件版本"),
    ("0xF189", "SW Version - 软件版本"),
    ("0xF18A", "Supplier ID - 供应商 ID"),
    ("0xF18B", "Production Date - 生产日期"),
    ("0xF18C", "Serial Number - 序列号"),
    ("0xF190", "VIN - 车架号"),
    ("0xF195", "Calibration ID - 校准 ID ★"),
    ("0xF198", "Repair Shop Code"),
    ("0xF199", "CVN - 校准验证码"),
    ("0xF19E", "ODX ID"),
    ("0xF1A4", "Boot SW Ver"),
]


def sid_label(sid_hex):
    """根据 SID 16 进制返回友好名."""
    for s, label in UDS_SIDS:
        if s.upper() == sid_hex.upper():
            return label
    return ""
