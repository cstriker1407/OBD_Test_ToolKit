# OBD_Test_ToolKit

> 车载 UDS / OBD-II 渗透测试与合规评估工具箱
> Vehicle diagnostic penetration-testing & compliance toolkit for automotive security researchers.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Flask](https://img.shields.io/badge/flask-3.x-lightgrey)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-beta-orange)

一个 **Web UI + TSMaster** 的双端组合工具箱：
浏览器负责编排 / 解析 / 出报告，**总线 I/O 交给 TSMaster** 完成。围绕 **12 个渗透阶段** 覆盖从
物理接入到固件刷写的完整 UDS 攻击面，最终产出可交付的 **HTML 试验报告 + 自动判定 (verdict)**。

详细技术细节见 [TECHNICAL.md](TECHNICAL.md)。

---

## 目录 (Contents)

- [它是什么](#它是什么)
- [它不是什么](#它不是什么)
- [12 个阶段一览](#12-个阶段一览)
- [界面截图 (Screenshots)](#界面截图-screenshots)
- [架构总览](#架构总览)
- [快速上手 (Quick Start)](#快速上手-quick-start)
- [依赖 (Requirements)](#依赖-requirements)
- [配置 (Configuration)](#配置-configuration)
- [报告与清空 (Report & Clear)](#报告与清空-report--clear)
- [安全声明 (Safety)](#安全声明-safety)
- [贡献 (Contributing)](#贡献-contributing)
- [许可 (License)](#许可-license)

---

## 它是什么

OBD_Test_ToolKit 是一个**面向 OEM / Tier-1 / 独立安全研究者**的 UDS 渗透测试脚手架。
它把车辆诊断安全测试拆成 **12 个可独立执行、结果可追溯** 的阶段，每个阶段的输入 / 输出都以
JSON 形式沉淀到 `intel/` 目录（"情报库"），跨阶段引用完全可审计。

- **Web UI**（Flask 3.x）—— 提供项目管理、红线配置、日志上传解析、报告生成，浏览器打开
  `http://localhost:8081` 即可全流程操作。
- **TSMaster 集成**（C++ MiniProgram）—— `web` 侧生成 `phase_inputs.h` 头文件描述测试参数，
  `tsmaster/` 侧 12 个 `.cpp` 脚本读入后完成实际总线 I/O，产出 `.txt` + `.blf` 日志。
- **合规判定引擎** —— `web/rules/verdict_rules.py` 内置 ISO 14229 / GB 44495-2024 / ISO 21434
  常见基线规则，对 `intel/*.json` 应用规则生成 finding + verdict（通过 / 不通过 / 严重不通过）。
- **单文件 HTML 报告** —— 全部内联样式，无外链，可离线归档 / 邮件转发。

## 它不是什么

**本工具箱不直接与 CAN 总线通信。** 这是刻意的设计取舍：

- Python 侧 **零总线 I/O 代码**。不依赖 `python-can` 驱动、不 open PCAN / Vector /
  Kvaser 设备、不发一个 CAN 帧。
- 总线 I/O 全部下沉给 **TSMaster IDE** 及其 C++ MiniProgram。工具箱只**消费** TSMaster
  导出的 `.blf` / `.txt` 日志，转成结构化 intel。

好处：

1. 解耦 —— 换硬件（TS Master USB / VN1610 / PEAK）不用改 Python 代码，只改 TSMaster 通道映射。
2. 可复现 —— 日志文件本身就是"取证证据"，任何时候都可回放到 Web 端重新解析。
3. 安全 —— 意外 kill Web 进程不会让攻击流量卡在总线上；TSMaster 停即所有 I/O 停。

代价 —— 你**需要一份 TSMaster IDE**（TOSUN 官方免费下载）作为运行时。

## 12 个阶段一览

| ID | 阶段 | 关键动作 | 输出 intel |
|----|------|----------|------------|
| 01 | 接入与拓扑发现 | 11-bit / 29-bit / J1939 全段 ECU 扫描 | `ecus.json` |
| 02 | 协议合规性扫描 | OBD-II Mode 1-10 + UDS SID 全量探测 | `sid_matrix.json` |
| 03 | 会话状态机分析 | Session 0x01-0x7F 枚举 + S3 timer 实测 | `sessions.json` |
| 04 | SecAccess 安全访问 | Level 枚举 / seed 熵分析 / lockout 检测 | `secaccess.json` |
| 05 | DID 读取防护 | 广播 vs 直接寻址 DID 暴露面对比 | `did_exposure.json` |
| 06 | DID 写入防护 | Read-then-write-same 模式探测 | `did_write.json` |
| 07 | 内存读写防护 | SID 0x23 / 0x3D 可达性、ALFID 边界 | `memory.json` |
| 08 | DTC 故障诊断 | SID 0x19 多 sub 覆盖 + ClearDTC | `dtc.json` |
| 09 | 例程控制 | SID 0x31 危险 routine 黑名单枚举 | `routines.json` |
| 10 | 固件刷写攻击面 | Programming Session 门槛 + 0x34/35/36 可达性 | `flash.json` |
| 11 | 网关与跨子网 | 网关识别 + 广播 / 直连过滤差异 | `gateway.json` |
| 12 | Fuzz (可选) | SID 参数 fuzz / 多帧序列 fuzz / 时序 fuzz | `fuzz.json` |

第 13 步 "报告生成" 消费全部 intel 输出到 `reports/*.html`。

## 界面截图 (Screenshots)

### 测试总览 (首页)
每个 phase 一张卡片, 显示完成度 + 快捷入口. 顶部是项目信息与运行状态.

![测试总览](docs/测试总览.png)

### 单个 phase 页
以某个阶段为例: 说明 → 生成 TSMaster 输入 → 上传日志 → 解析后回显数据.

![测试阶段](docs/测试阶段.png)

### 信息清单 — ECU 列表
Phase 01 自动写入的 ECU 清单, 可手工微调 identity / 寻址方式 / 填充字节.

![信息清单 - ECU](docs/信息清单-ECU.png)

### 信息清单 — 诊断服务矩阵
按 ECU × SID 展示每个诊断服务的可达性, 汇总跨阶段的探测结果.

![信息清单 - 诊断服务 (1)](docs/信息清单-诊断服务.png)

![信息清单 - 诊断服务 (2)](docs/信息清单-诊断服务-2.png)

### 测试红线 (Red Lines)
出厂默认覆盖常见危险 SID / DID / routine / 内存段. UI 直接编辑, 上真车前必看.

![测试红线](docs/测试红线.png)

### 测试报告
基于全部 intel 自动出的判定汇总 + 发现项详情. 一键下载或归档到 `reports/`.

![测试报告](docs/测试报告.png)

### 帮助中心
所有阶段的方法学 / 判定基线 / 常见 pitfalls 内置在 UI 里, 不用离页.

![帮助](docs/帮助.png)

## 架构总览

```
┌─────────────────────────────────────────────────────────────────────┐
│                       OBD_Test_ToolKit                              │
│                                                                     │
│  ┌──────────────┐    (1) 表单输入 / 红线    ┌──────────────┐         │
│  │              │  ────────────────────►   │              │         │
│  │   Web UI     │                          │  intel/*.json│         │
│  │  (Flask)     │  ◄────────────────────   │  (情报库)    │         │
│  │              │    (5) 解析后写回        │              │         │
│  └──┬───────────┘                          └──────┬───────┘         │
│     │                                             │                 │
│     │ (2) 生成 phase_inputs.h                     │ (6) verdict 引擎│
│     ▼                                             ▼                 │
│  ┌──────────────┐                          ┌──────────────┐         │
│  │ CSrc/*.h     │                          │ verdict_rules│         │
│  │ (由 web 写)  │                          │  .evaluate() │         │
│  └──┬───────────┘                          └──────┬───────┘         │
│     │ (3) TSMaster #include (inline)              │                 │
│     ▼                                             ▼                 │
│  ┌──────────────┐   (4) BLF + TXT log      ┌──────────────┐         │
│  │  TSMaster    │  ────────────────────►   │   Report     │         │
│  │  MiniProgram │      logs/*.txt          │   HTML       │         │
│  │  (12 × cpp)  │      logs/*.blf          │  (Jinja2)    │         │
│  └──────┬───────┘                          └──────────────┘         │
│         │                                                           │
│         │ CAN 帧收发                                                │
│         ▼                                                           │
│      OBD-II 接口 ──── 车辆 CAN 总线                                 │
└─────────────────────────────────────────────────────────────────────┘
```

数据流：
1. 操作员在 Web UI 填写项目信息 / ECU 清单 / 红线；
2. 点击 "刷新脚本输入" —— Web 侧渲染 `phase_inputs.h` 到 `tsmaster/MiniProgram/CSrc/`；
3. 切到 TSMaster IDE，加载 `pXX_xxx.cpp` 编译运行；
4. TSMaster 输出 `.blf`（原始 CAN 帧）+ `.txt`（结构化标记行）到 `tsmaster/logs/`；
5. 回到 Web 端上传 `.txt` —— parser 转成 `intel/<phase_output>.json`；
6. 12 阶段全跑完后 `POST /report` 触发 verdict 引擎 + Jinja2 渲染最终 HTML 报告。

## 快速上手 (Quick Start)

```bash
git clone https://github.com/<yourname>/OBD_Test_ToolKit.git
cd OBD_Test_ToolKit

python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt

# 启动 Web UI (默认 :8081)
python -m web.app
# 或直接:
python web/app.py
```

浏览器打开 <http://localhost:8081/>，从首页 "12 phase 卡片" 开始。

TSMaster 侧（首次配置）：

```powershell
# 用 TSMaster IDE 打开项目
tsmaster\.TSProj

# 修改了共享头 (isotp.h / uds_dict.h / phase_inputs.h) 后, 让 12 个 .cpp 同步一次:
python tsmaster\inline_common.py
```

新项目？把整个目录复制一份 —— `intel/*.json` 是全部状态，天然是"项目文件夹"。

## 依赖 (Requirements)

必需：

- **Python 3.10+** —— 使用 pattern matching / structural typing 特性
- **Flask 3.x + Jinja2 3.x** —— 见 `requirements.txt`
- **TSMaster IDE**（[官方下载](https://www.tosun.tech/)，商业版可选，社区版足以覆盖本工具箱功能）

可选（推荐但非强依赖）：

- `waitress` —— 生产模式 WSGI 服务器（Flask dev server 用于本地调试即可）
- `python-can`、`cantools` —— **不是本项目运行依赖**，仅当你想自己扩展某个 parser 直接
  读 `.blf` 时才需要（默认 parser 只吃 `.txt`）

硬件：任意 TSMaster 支持的 CAN 设备（TS USB CAN、Kvaser、Vector、PEAK …）。

## 配置 (Configuration)

**所有配置都是 JSON 文件**（`intel/` 目录），Web UI 提供表单编辑，也可直接改文本文件。

核心三份：

- `intel/project_meta.json` —— 项目 ID / 版本 / 测试日期 / 波特率 / TSMaster 通道
- `intel/ecus.json` —— ECU 清单（`resp_id` / `req_id` / `padding` / 寻址方式），Phase 01
  自动写入，也可手工微调 `identity` 字段命名
- `intel/red_lines.json` —— **安全红线**：绝对不测的 SID / 不写的 DID / 不启动的 routine /
  危险内存段。这个文件是**安全护栏**，别嫌麻烦，跑真车前一定要看过

红线的默认值见 `web/red_lines_defaults.py`。UI 有 "恢复默认" 按钮，改坏了可以退回。

## 报告与清空 (Report & Clear)

报告页 (`/report`) 提供 4 组操作:

| 按钮 | 端点 | 说明 |
|---|---|---|
| **在线预览** | `GET /report/preview` | 浏览器打开当前状态的 HTML 报告, 不落盘 |
| **下载 HTML 报告** | `GET /report/download` | 存为 `<项目ID>_<时间戳>.html` |
| **生成并归档** | `POST /report/generate` | 写到 `reports/` 目录 (下方历史列表) |
| **清空所有测试数据** | `POST /report/clear` | 删除全部 `intel/*.json` phase 输出, 使报告回到"未开测"状态. **保留** 项目信息 / ECU 清单 / 红线配置 |
| **清空历史归档** | `POST /report/clear_archive` | 删除 `reports/` 目录下所有 HTML 归档 (不动 intel) |

清空是**破坏性**操作, UI 上会二次确认. 前一按钮不动归档、后一按钮不动 intel, 两者独立.

## 安全声明 (Safety)

> **警告：本工具箱是主动式渗透测试工具，会向 ECU 发送变形 / 不合规 / 高频诊断请求。**

- 严禁对**上路 / 载人 / 高速行驶中**的车辆运行任何 phase。
- 强烈建议先在**实验室台架 / 报废车 / OEM 官方开发车**上运行。
- Phase 04（SecAccess 枚举）可能触发 ECU 永久 lockout —— 部分 OEM ECU 要拆下来重刷 boot
  才能恢复。
- Phase 07（内存读写）默认已通过 `red_lines.json` 屏蔽危险地址段，但**任何"内存"操作都
  可能砖 ECU**，红线也可能没覆盖你手上的 MCU 特殊寄存器。
- Phase 09（例程控制）默认屏蔽 EraseMemory / EraseFlash / HV Relay / FactoryReset 等危险
  routine ID —— 但 OEM 私有 routine ID 我们不可能穷举，**你必须在 UI 里额外加你 OEM 已知
  的危险 routine**。
- Phase 10 / 12（固件刷写 / Fuzz）在**任何非授权车辆**上运行都可能构成刑事犯罪。

作者 **不对** 使用本工具箱造成的任何硬件损坏、数据丢失、法律后果承担责任。你必须：
持有测试对象的合法所有权 / OEM 明确书面授权 / 已购买合规覆盖范围内的实验车。

## 贡献 (Contributing)

欢迎 PR，尤其欢迎：新 OEM 私有 SID / DID / routine 常量补丁、新的 parser 兼容格式、
verdict 规则的行业基线扩展。开 issue 前请附 sanitize 过的日志片段（去掉 VIN / 车厂标识）
—— 参见 `intel/project_meta.json` 里的 `vehicle_type_redacted` 字段做法。

代码风格：Python 侧遵循 PEP 8 + 中文注释；C++ 侧遵循 TSMaster MiniProgram 惯例（`app.` 命名）。

## 许可 (License)

MIT License — 见 [LICENSE](LICENSE)。

## 联系作者 / Author

汽车网络安全工程师 · ISO/SAE 21434 从业者。

- 博客 / Blog: <https://cstriker1407.blog.csdn.net>

如有问题反馈、功能建议或合作意向，欢迎通过博客联系。
