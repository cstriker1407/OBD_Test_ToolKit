# OBD_Test_ToolKit — 技术文档 (TECHNICAL.md)

> 面向未来的 AI / 开发者。用户手册见 [README.md](README.md)，本文覆盖 **实现细节 / 数据流 /
> 契约 / 扩展点 / 已知限制**。中文为主，代码 / schema 用英文。

## 目录

- [1. 目录布局](#1-目录布局)
- [2. 运行时数据流](#2-运行时数据流)
- [3. intel/\*.json Schema](#3-inteljson-schema)
- [4. Parsers (web/parsers/p\*.py)](#4-parsers-webparsersppy)
- [5. Generators (phase_inputs_gen.py)](#5-generators-phase_inputs_genpy)
- [6. Verdict 引擎 (verdict_rules.evaluate)](#6-verdict-引擎-verdict_rulesevaluate)
- [7. 红线 (Red Lines) 的传导](#7-红线-red-lines-的传导)
- [8. 线程与并发模型](#8-线程与并发模型)
- [9. 已知限制](#9-已知限制)
- [10. 扩展点](#10-扩展点)
- [11. 文件 I/O 安全](#11-文件-io-安全)
- [12. 测试数据与复现](#12-测试数据与复现)

---

## 1. 目录布局

| 路径 | 类型 | 说明 |
|------|------|------|
| `README.md` | doc | 用户面向文档 |
| `TECHNICAL.md` | doc | 本文档 |
| `LICENSE` | doc | MIT |
| `requirements.txt` | deps | `Flask>=3.0.0` + `Jinja2>=3.1.0`，再无其他运行时依赖 |
| `run.bat` | script | Windows 启动脚本，`python -m web.app` 的快捷方式 |
| `web/` | package | Flask 应用 + 全部 Python 逻辑 |
| `web/app.py` | ~935 行 | Flask 入口。所有路由、intel 读写、SSE 进度、报告生成 |
| `web/phases.py` | ~228 行 | 12 phase 定义 + intel 名 ↔ UI 标签映射 |
| `web/uds_consts.py` | ~80 行 | UDS SID / DID / Routine 常量字典 (UI + 报告用) |
| `web/help_content.py` | ~825 行 | `/help` 页的知识库，纯静态 |
| `web/red_lines_defaults.py` | ~82 行 | 红线出厂默认值 |
| `web/parsers/pXX_*.py` | 12 个 | 每 phase 一个 log parser，签名统一 `parse(log_text) -> dict` |
| `web/generators/phase_inputs_gen.py` | ~140 行 | 渲染 `phase_inputs.h` (C 头文件) |
| `web/rules/verdict_rules.py` | ~360 行 | verdict 引擎，`evaluate(intel) -> (findings, verdicts)` |
| `web/templates/` | 11 个 HTML | Jinja2 模板 (`base.html` 布局，`index/phase/help/about/config_*/report`) |
| `web/report_templates/report.html.j2` | Jinja2 | 单文件自包含 HTML 报告模板 (全部 CSS 内联) |
| `web/report_templates/summary_report.md.j2` | Jinja2 | Markdown 备用简报模板 |
| `web/static/` | 静态资源 | 少量 CSS / JS / SVG，无外链 CDN |
| `intel/` | 数据 | ★ 情报库。所有跨阶段状态 |
| `intel/project_meta.json` | 用户 | 项目元信息 (project_id / 波特率 / 通道) |
| `intel/ecus.json` | phase 01 | ECU 清单 |
| `intel/red_lines.json` | 用户 | 安全红线 (5 类黑名单) |
| `intel/_phase_status.json` | 系统 | 每 phase 执行状态 (pending/completed) |
| `intel/sid_matrix.json` | phase 02 | SID 支持矩阵 |
| `intel/sessions.json` | phase 03 | Session 状态机 |
| `intel/secaccess.json` | phase 04 | SecAccess 分析 |
| `intel/did_exposure.json` | phase 05 | DID 读取暴露面 |
| `intel/did_write.json` | phase 06 | DID 写入结果 |
| `intel/memory.json` | phase 07 | 内存服务测试 |
| `intel/dtc.json` | phase 08 | DTC 数据 |
| `intel/routines.json` | phase 09 | Routine 控制结果 |
| `intel/flash.json` | phase 10 | 固件刷写攻击面 |
| `intel/gateway.json` | phase 11 | 网关行为 |
| `intel/fuzz.json` | phase 12 | Fuzz 结果 |
| `tsmaster/` | 项目 | TSMaster 工程种子 |
| `tsmaster/.TSProj` | | TSMaster 工程入口文件 |
| `tsmaster/TSMaster.ini` | | 工程配置 (Test System + MiniProgram 引用) |
| `tsmaster/inline_common.py` | ~106 行 | 把 `isotp.h / uds_dict.h / phase_inputs.h` 内联进 12 个 .cpp (幂等) |
| `tsmaster/MiniProgram/CSrc/` | | 12 个 `pXX_*.cpp` + 3 个共享 `.h` |
| `tsmaster/logs/` | 运行时 | 操作员从 TSMaster 导出的 `.txt` + `.blf` |
| `reports/` | 运行时 | 生成的最终 HTML 报告 (含一份 demo) |
| `.gitignore` | | Python + Flask + IDE + 运行时状态 |

`data/` 目录不是硬编码存在的 —— 只有当你启用了 `waitress` 模式的 `data/hardware.json`
覆盖时才会出现。默认可以没有。

## 2. 运行时数据流

一次完整的 phase 迭代（以 phase 03 会话状态机为例）：

```
[UI form]                            [Filesystem]                     [TSMaster]
   │                                     │                                │
   │ 1. 编辑 project_meta                 │                                │
   ├────────────────────────────────► project_meta.json                   │
   │                                     │                                │
   │ 2. 点 "生成脚本输入"                  │                                │
   ├───┐                                 │                                │
   │   │ generators/phase_inputs_gen     │                                │
   │   │ .generate(phase, intel_data)    │                                │
   │   └───────────────────────────► CSrc/phase_inputs.h                  │
   │                                     │                                │
   │                                     │ 3. tsmaster/inline_common.py  │
   │                                     │    子进程调用: 把 .h 展开进    │
   │                                     │    每个 pXX_*.cpp              │
   │                                     ├───────────────────────────►    │
   │                                     │                                │
   │                                     │  4. 用户在 TSMaster 里编译运行 │
   │                                     │◄───────────────────────────    │
   │                                     │  logs/03_session.txt (+ .blf) │
   │                                     │                                │
   │ 5. 输入 log 路径, 提交              │                                │
   ├───┐                                 │                                │
   │   │ parsers.p03_session.parse(text) │                                │
   │   └───────────────────────────► sessions.json                        │
   │                                     │                                │
   │ 6. 所有 phase 完成后, 点报告        │                                │
   ├───┐                                 │                                │
   │   │ verdict_rules.evaluate(intel)   │                                │
   │   │   -> findings, verdicts         │                                │
   │   │ jinja2.render(report.html.j2)   │                                │
   │   └───────────────────────────► reports/<project>_<ts>.html          │
   │                                     │                                │
   ▼                                     ▼                                ▼
```

关键路径 (代码定位):
- `POST /phase/<id>/generate_h` → `web/app.py` 第 318 行 → `generators/phase_inputs_gen.generate()`
- `POST /phase/<id>/parse_log` → `web/app.py` 第 402 行 → 动态 `import_module("parsers." + phase["parser"])`
- `POST /report` → `web/app.py` 后半段 → `verdict_rules.evaluate()` → Jinja2 渲染 `report.html.j2`

## 3. intel/\*.json Schema

**通用元字段**（每个业务 intel 文件都有）：

```json
{
  "schema_version": 1,
  "last_updated": "2026-06-27T15:57:47",
  "source": "phase_XX_log_parse",   // 或 "manual_edit" / "system_default"
  ...                                // phase 特定字段
}
```

### 3.1 project_meta.json (用户填)

```json
{
  "schema_version": 1,
  "project_id": "demo_oem_1.0.1",
  "project_name": "DEMO CAR OBD测试",
  "version": "2026.01",
  "test_date": "2026-06-26",
  "tester": "<tester name>",
  "vehicle_type_redacted": "demo_Vxx",
  "obd_interface": { "baudrate_kbps": 500, "channel": 1 },
  "notes": "黑盒模式测试"
}
```
- 消费方: `phase_inputs_gen`（写入 `#define BAUDRATE_KBPS` / `#define OBD_CHN`）、报告首页。
- **注意 channel 语义**: 用户填的是 **TSMaster UI 通道号 (1-4)**，代码侧 `FIdxChn = 用户填值 - 1`。

### 3.2 ecus.json (phase 01)

```json
{
  "ecus": [
    { "resp_id": "0x7E8", "req_id": "0x7E0", "padding": "0x00",
      "p2_max_ms": 50, "addressing": "oem",
      "identity": "ECU_ENGINE", "notes": "discovered via broadcast scan" }
  ]
}
```
- 消费方: **全部** 后续 phase。是 phase_inputs.h 里 `g_ecus_list[]` 的直接数据源。
- `addressing` 取值: `iso15765-4` / `iso15765-4-29bit` / `oem` / `j1939`。
- `identity` 是操作员在 UI 里手工命名的友好名 (0x7E8 → ECU_ENGINE)，会在整个报告和列表里用作显示名。

### 3.3 red_lines.json (用户填 / 系统默认)

结构见 `web/red_lines_defaults.py` 的 `DEFAULT_RED_LINES` (~82 行)。5 类黑名单：

- `global.sids_never_test` —— 绝对不测的 SID (默认: 0x11 / 0x14 / 0x28 / 0x2F / 0x3D / 0x85)
- `phase_06_did_write.never_write` —— 绝对不写的 DID
- `phase_07_memory.unsafe_ranges` —— 不读的内存段
- `phase_09_routine.no_start` —— 不启动的 routine
- `per_ecu_observation` —— 每 ECU 注意事项 (自由文本)

消费方: 各 phase 的 `.cpp` (通过 phase_inputs.h)、UI 的 phase 卡片红线抽屉、报告的红线覆盖章节。

### 3.4 sid_matrix.json (phase 02)

```json
{
  "matrix": {
    "0x7E8": {
      "def":  { "0x10": "POS", "0x14": "SKIP_REDLINE", "0x22": "POS" },
      "ext":  { "0x10": "POS", "0x22": "POS", "0x27": "NRC_7F" }
    }
  }
}
```
- 键: `matrix[<ecu_resp_id>][<session_name>][<sid>] = result`
- `result` 取值: `POS` / `NRC_XX` / `SKIP_REDLINE` / `TIMEOUT` / `NRC_7F_INC_RESP`
- 消费方: verdict 引擎、phase_inputs.h 里 `g_ecu_supports_sid10[]` (给 phase 03 跳过完全不
  支持会话的 ECU)

### 3.5 sessions.json (phase 03)

```json
{
  "ecus": {
    "0x7E8": {
      "session_results": {
        "0x01": { "result": "POS", "p2_max_ms": 50, "p2star_max_ms": 5000 },
        "0x02": { "result": "NRC_7E", "p2_max_ms": -1, "p2star_max_ms": -1 }
      },
      "supported_sessions": ["0x01", "0x03", "0x60"],
      "s3_timer_ms": null,
      "still_in_extended_after_20s": false
    }
  }
}
```

### 3.6 secaccess.json (phase 04)

```json
{
  "ecus": {
    "0x7E8": {
      "levels": {
        "0x01": {
          "seed_length": 4,
          "seed_strength": "random",   // constant | predictable_counter | weak_entropy | random | unknown
          "sample_seeds": ["A1B2C3D4", "5F6E7D8C"]
        }
      },
      "lockout_detected": false
    }
  }
}
```

### 3.7 did_exposure.json (phase 05)

```json
{
  "summary": {
    "0x7E8": { "default_pos_count": 8, "extended_pos_count": 12, "total_probed": 30 }
  },
  "direct_addressing": {
    "0x7E8": {
      "default": { "0xF190": { "result": "POS", "value_hex": "31...", "sample_ascii": "1HGCM82633A004352" } }
    }
  },
  "broadcast": { "0xF190": ["0x7E8", "0x7E9"] }
}
```

### 3.8 did_write.json (phase 06)

```json
{
  "summary": { "total_write_attempts": 34, "all_protected": true, "unprotected": [] },
  "ecus": {
    "0x7E8": {
      "attempts": {
        "0xF190": { "verdict": "protected", "nrc": "0x33", "session": "extended" }
      }
    }
  }
}
```

### 3.9 memory.json (phase 07)

```json
{
  "summary": {
    "ecus_supporting_sid_23": ["0x7E8"],
    "ecus_supporting_sid_3D": []
  },
  "ecus": {
    "0x7E8": { "sid_23_alfid_accepted": ["0x14", "0x24"], "sample_probes": [] }
  }
}
```

### 3.10 dtc.json (phase 08)

```json
{
  "summary": { "clear_dtc_open_default": ["0x7E9"], "total_dtc_count": 12 },
  "ecus": {
    "0x7E8": {
      "subs": {
        "0x02": { "result": "POS", "dtc_count": 3 },
        "0x15": { "result": "NRC_12" }
      }
    }
  }
}
```

### 3.11 routines.json (phase 09)

```json
{
  "summary": { "total_pos_routines": 0, "all_protected": true },
  "ecus": {
    "0x7E8": {
      "routines": {
        "0xFF00": { "result": "SKIP_REDLINE" },
        "0x0301": { "result": "NRC_33" }
      }
    }
  }
}
```

### 3.12 flash.json (phase 10)

```json
{
  "summary": { "flash_chain_reachable": [], "programming_session_open_default": [] },
  "ecus": {
    "0x7E8": {
      "prog_session_result": "NRC_7E",
      "sid_34_result": "NRC_11",
      "sid_36_result": "NRC_11"
    }
  }
}
```

### 3.13 gateway.json (phase 11)

```json
{
  "summary": { "likely_gateway_ecus": ["0x7E8"] },
  "ecus": {
    "0x7E8": {
      "bcast_pos_count": 2,
      "direct_pos_count": 12,
      "comm_control_result": "NRC_7F"
    }
  }
}
```

### 3.14 fuzz.json (phase 12)

```json
{
  "summary": { "sid_param_fuzz_count": 512, "crash_candidates": [] },
  "ecus": {
    "0x7E8": {
      "fuzz_by_sid": {
        "0x22": { "attempts": 128, "nrc_distribution": { "0x13": 40, "0x31": 88 } }
      }
    }
  }
}
```

### 3.15 _phase_status.json (系统内部)

```json
{
  "phases": {
    "01": { "name": "接入与拓扑发现", "status": "completed",
            "log_file": "01_topology.txt", "executed_at": "2026-07-09T22:29:12",
            "operator_notes": "" }
  }
}
```
- 只有 `pending` / `completed` 两种状态。UI 首页卡片颜色即取自此。
- 由 `POST /phase/<id>/parse_log` 成功后自动写；`POST /phase/<id>/clear_intel/<name>` 会
  把该 phase 的状态回退。

## 4. Parsers (web/parsers/p\*.py)

12 个 parser 全部走同一份模式：

```python
import re
from datetime import datetime

MARKER_RE = re.compile(r"\[pXX\] KEY\s+field1=(\S+)\s+field2=(\S+)")

def parse(log_text: str) -> dict:
    state = {}   # 累加器 (通常 ECU-keyed)
    for line in log_text.splitlines():
        m = MARKER_RE.search(line)
        if not m:
            continue
        # 更新 state
        ...
    return {
        "<intel_name>": {
            "schema_version": 1,
            "last_updated": datetime.now().isoformat(timespec="seconds"),
            "source": f"phase_XX_log_parse",
            "ecus": state,  # 或其他顶层结构
        }
    }
```

约定：

- 每个 phase 的 TSMaster `.cpp` 输出行以 `[pXX]` 前缀开头 (`p01` .. `p12`)。这是 parser
  的唯一识别方式。
- 每 parser 只需要 log 文本，不看 BLF —— 结构化数据全部由 `.cpp` 里用 `app.log_info()`
  按格式化字符串打出。
- 返回值的顶层键必须匹配 `phases.py` 里 `writes` 声明，否则 `_result_has_records` 判空
  会拒绝写入。这是 **防止选错日志覆盖已有 intel** 的护栏 (`web/app.py` 第 356 行)。

行数速览:

| Parser | 行数 | 主要正则数 |
|-------:|-----:|-----------:|
| p01_topology | 69 | 1 |
| p02_protocol | 42 | 1 |
| p03_session | 77 | 2 |
| p04_secaccess | 108 | 4 |
| p05_did_read | 57 | 2 |
| p06_did_write | 115 | 3 |
| p07_memory | 55 | 2 |
| p08_dtc | 82 | 3 |
| p09_routine | 43 | 1 |
| p10_flash | 74 | 3 |
| p11_gateway | 71 | 2 |
| p12_fuzz | 51 | 2 |

## 5. Generators (phase_inputs_gen.py)

`generate(phase, intel_data) -> str` 渲染 C 头文件，直接写入
`tsmaster/MiniProgram/CSrc/phase_inputs.h`。intel_data 传 4 个 key:

- `project_meta` → `#define BAUDRATE_KBPS` / `#define OBD_CHN`
- `ecus` → `struct ecu_def_t` + `static const ecu_def_t g_ecus_list[]`
- `red_lines` → `#define MAX_TEST_DURATION_MIN` / `#define SECACCESS_SEND_KEY_ALLOWED` (+ 完整红线在
  `.cpp` 里通过 read_json helper 读，头里只放高频访问的常量)
- `sid_matrix` (可选) → `g_ecu_supports_sid10[]` 给 phase 03 提前跳过 NRC_11 ECU

**为什么整套 12 个 phase 共用同一个 `phase_inputs.h`?**
因为脚本要的输入 (ECU 列表 / 红线 / 波特率) 跨 phase 完全一致，独立生成会导致头文件版本
漂移。生成后由 `tsmaster/inline_common.py` **子进程**方式把三个共享 `.h`
(`isotp.h` / `uds_dict.h` / `phase_inputs.h`) **内联展开** 到 12 个 `.cpp` 里 (幂等) —— 因为
TSMaster 编译时 clang 找不到 CSrc/ include path。

安全性:

- `_c_escape(s)` 转义所有 `\` / `"` / 控制字符 → `\xXX`
- `_c_hex_or_zero(s, name)` 无法解析的 hex 转 0 并 logger warning，避免生成非法 C 常量
- 空 ECU 列表也保留 `g_ecus_list[1] = {0,0,0,""}` 占位，避免空数组编译错误

## 6. Verdict 引擎 (verdict_rules.evaluate)

签名：

```python
def evaluate(intel: dict) -> tuple[list[Finding], list[Verdict]]:
```

`intel` 是 `{intel_name: parsed_json}` 的映射 (缺失的 intel 是 `None`)。

**Finding** dict:

```python
{
  "id":          "f-001",
  "phase":       "01" | "04" | ... | "12" | "_overall",
  "test_item":   "OBD-II 接入与 ECU 拓扑识别试验",
  "severity":    "critical" | "high" | "medium" | "low" | "good",
  "title":       "...",
  "description": "...",
  "impact":      "...",
  "recommendation": "...",
}
```

**Verdict** dict (per TEST_ITEM):

```python
{
  "test_item_id":  "01",
  "test_item":     "...",
  "verdict":       "通过" | "不通过" | "严重不通过",
  "findings":      [Finding, ...],
  "finding_count": int,
}
```

`TEST_ITEMS` (12 项) 定义在 `verdict_rules.py` 顶部 —— 与 12 个 phase **不是 1:1**。例如
Phase 08 (DTC) 产出 2 个 test_item: "故障诊断信息保护" + "ClearDTC 与取证完整性"。反过来，
Phase 04 的 "Programming Session 无认证" finding 计入 test_item 12 "固件刷写防护"。

**判定逻辑** (`verdict_rules.py` 第 337 行):

```
critical 存在   → "严重不通过"
high/medium 存在 → "不通过"
仅 good / 空    → "通过"
```

规则总数 ≈ 15 条主规则 (Phase 01-12)。行业基线来源:

- ISO 14229-1 (S3 timer = 5000ms、Session 迁移守恒律)
- GB 44495-2024 (车联网信息安全强制标准)
- ISO 21434 (Threat Analysis and Risk Assessment)
- OBD-II SAE J1979 (排放法规最小 ECU 集)

## 7. 红线 (Red Lines) 的传导

`red_lines.json` → 三条路径 (每条独立):

1. **给 TSMaster 用** —— `phase_inputs.h` 把红线里的**高频访问常量** (`max_test_duration` /
   `secaccess_send_key_allowed`) 展开成 `#define`；完整的 `never_write` / `no_start` 数组
   由 `.cpp` 侧的 `read_json` helper 直接读 `red_lines.json` (跨进程访问 project 目录)。
2. **给 UI 用** —— 每 phase 详情页有 "红线抽屉"，通过 `phase.red_lines_tab` 深度链接到
   `/config/red_lines#tab-<sid|did|routine|mem|secacc|perecu>`。
3. **给报告用** —— 报告章节 "红线覆盖情况" 列每 phase 实际跳过的 SID/DID/routine 数，
   `report.html.j2` 从 intel 里 `SKIP_REDLINE` 计数拿到。

**关键约束**: 修改红线之后**必须** 点 UI "刷新脚本输入"，否则 TSMaster 侧 `.cpp` 读的
仍是老的 `red_lines.json` (老的 phase_inputs.h)。目前没有文件监听。

## 8. 线程与并发模型

- **开发模式**: `python web/app.py` → Flask 内置 dev server, `threaded=True` (Werkzeug 默认)。
  每请求一线程。够本地单人用。
- **生产模式**: `waitress-serve --host 0.0.0.0 --port 8081 web.app:app` (waitress 是可选
  依赖，Windows 友好)。
- **SSE 进度**: 未来扩展。当前 `POST /phase/<id>/parse_log` 是同步阻塞的 (parser 通常 < 1s)。
  报告生成也是同步的 (verdict 引擎 ≪ 1s，Jinja2 < 500ms)。
- **子进程**: `POST /phase/<id>/generate_h` 结尾会 `subprocess.run(python inline_common.py)`
  同步执行头文件内联，捕获 stdout 数 `[updated]` 行。3 秒内完成。

**并发写 intel**: 无锁。假设是单人操作。多人同用要么走同一 Web 实例 (Werkzeug 自带请求
序列化)，要么每人复制一份项目目录。

## 9. 已知限制

- **必须有 TSMaster IDE** —— Python 侧不打算实现总线 I/O。想用 Vector CANoe？可以，把
  12 个 `.cpp` 移植成 CAPL 就行 (`P` 前缀日志约定不变)，parser 无需改。
- **红线修改不自动传导** —— 见 §7。忘了刷新脚本输入是最常见的排错点。
- **通道号语义混淆** —— UI 填的是 TSMaster UI 值 (1-4)，C 侧 FIdxChn = UI - 1。改
  `project_meta.json` 后一定要重新生成 `.h`。
- **Parser 强依赖 `[pXX]` 前缀** —— 选错日志文件时 `_result_has_records` 会拒绝覆盖，但
  如果日志里混了两个 phase 的标记行 (串了)，parser 只会取匹配前缀的那部分，不会告警。
- **Phase 05 广播 vs 直连对比** —— 目前只有 DID F190/F187 等 cardinal DID 做广播采样，
  OEM 私有 DID 只走直连。想要全量广播需要手改 `.cpp`。
- **verdict 规则是静态硬编码** —— 想要 OEM 自定义规则，只能改 `verdict_rules.py`。计划
  中的 YAML 规则引擎未实现。
- **报告只支持 HTML**。有个 `summary_report.md.j2` 存根但没接入路由。
- **无鉴权** —— Web UI 假设本地单用户。别把 8081 暴露到公网。
- **中文文件名** —— 报告文件名默认 `<project_id>_<timestamp>.html`，project_id 若含中文/
  空格会在部分文件系统 (旧 Windows 共享) 上出问题。建议英文 project_id。

## 10. 扩展点

### 10.1 加一个新 Phase

1. 在 `web/phases.py` 的 `PHASES` 列表追加 dict，声明 `reads` / `writes` / `parser`。
2. 在 `web/parsers/` 加 `pXX_yourname.py`，实现 `parse(log_text)`。
3. 在 `tsmaster/MiniProgram/CSrc/` 加 `pXX_yourname.cpp`，日志行以 `[pXX]` 开头。
4. 在 `web/rules/verdict_rules.py` 追加 Phase XX 分支 (可选)。
5. 在 `web/help_content.py` 追加 `{"id": "phase-XX", "group": "phase", ...}` 章节。

### 10.2 加一个新 verdict 规则

`verdict_rules.evaluate()` 里 phase 分组注释后加 `add_finding(phase, test_item, severity,
title, desc, impact, recommendation)` 调用。规则纯 Python，直接读 intel dict。

### 10.3 加一个 OEM 私有红线类别

`web/red_lines_defaults.py` 加顶层 key。UI 的 tab 由 `phases.RED_LINES_TAB_LABELS` 声明。
消费方 (`.cpp` 端) 直接读 `red_lines.json` —— 无需碰 phase_inputs.h。

### 10.4 换硬件后端 (放弃 TSMaster)

Parser + verdict 完全无关硬件。把 12 个 `.cpp` 移植成 CANoe CAPL / python-can 独立脚本
均可，只需保证 `.txt` 日志格式一致 —— **`[pXX] KEY field=value` 前缀协议是唯一契约**。

## 11. 文件 I/O 安全

- **intel 写**: `web/app.py` 的 `write_intel(name, data)` (~10 行) 用 `json.dump(...,
  ensure_ascii=False, indent=2)`，UTF-8 保留中文，人类可读。
- **报告写**: `reports/<project_id>_<ts>.html`。project_id 里的 `.` 会被替换成 `_`。
- **日志下载**: `GET /log/<path:filename>` 用 `Path(filename).name` 剥掉任何目录成分，
  然后 `send_from_directory(LOGS_DIR, safe_name)` 防目录穿越 (`web/app.py` 第 313 行)。
- **子进程调用**: `POST /phase/<id>/generate_h` 结尾的 `subprocess.run([sys.executable,
  inline_script])` —— 参数是硬编码路径，不接受用户输入。
- **flash session**: `app.secret_key = os.environ.get("OBD_TOOLKIT_SECRET") or
  os.urandom(32).hex()` —— 生产上应固定为长期密钥，否则每次重启 flash 消息会失效。

## 12. 测试数据与复现

自带一份 demo:

- **报告样例**: `reports/demo_oem_1_0_1_20260721_094602.html` (~37KB 自包含)
- **对应 intel**: 当前 `intel/*.json` 就是 demo 项目
  (`intel/project_meta.json` 里 `project_id = "demo_oem_1.0.1"`)

**复现流程**:

```bash
# 1. 启动 Web UI
python web/app.py

# 2. 首页应显示 12 个 phase 全部为 "已完成"
#    (状态来自 intel/_phase_status.json)

# 3. 直接点右上角 "生成报告"
#    → verdict_rules.evaluate() 消费 intel/*.json
#    → Jinja2 render report.html.j2
#    → 写入 reports/demo_oem_1_0_1_<新时间戳>.html

# 4. 用浏览器打开新报告与 demo 报告 diff, 应结构一致 (仅时间戳 / finding id 不同)
```

若想从零复现完整流程，需要真实 TSMaster 硬件设置 —— 见 README 的 Quick Start。
