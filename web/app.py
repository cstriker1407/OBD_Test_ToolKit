"""OBD_Test_ToolKit Web Server.

Flask 应用: UI + 配置维护 + log 解析 + .h 生成 + 报告生成.
所有 JSON 操作都对 UI 用户隐藏 — 通过专用表单和列表呈现.
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, jsonify, flash, abort

# 项目根 = web/ 的上一级
PROJECT_ROOT = Path(__file__).resolve().parent.parent
INTEL_DIR = PROJECT_ROOT / "intel"
TSMASTER_DIR = PROJECT_ROOT / "tsmaster"
# phase_inputs.h 与 isotp.h / uds_dict.h 同一目录 (CSrc/), 由 inline_common.py 内联进各 .cpp
GENERATED_HEADER = TSMASTER_DIR / "MiniProgram" / "CSrc" / "phase_inputs.h"
LOGS_DIR = TSMASTER_DIR / "logs"
REPORTS_DIR = PROJECT_ROOT / "reports"

# 让 phases / parsers / generators 模块可导入
sys.path.insert(0, str(Path(__file__).resolve().parent))
from phases import PHASES, get_phase, INTEL_LABELS, label_of, config_route_of, info_url_of, producing_phase_of, RED_LINES_TAB_LABELS
from uds_consts import UDS_SIDS, ROUTINE_BLACKLIST, CARDINAL_DIDS, sid_label
from red_lines_defaults import DEFAULT_RED_LINES

app = Flask(__name__)
app.secret_key = os.environ.get("OBD_TOOLKIT_SECRET") or os.urandom(32).hex()


# 当前版本 + 变更日志 (供 /about 页展示 + 导航栏版本徽章)
APP_VERSION = "1.0.4"
CHANGELOG = [
    {
        "version": "1.0.4", "date": "2026-07-09",
        "highlights": [
            "BLF 录制集成 — 每个 phase 脚本自动启动 TSMaster Logging 面板",
            "phase 视图新增日志文件卡片, 一键下载 txt / blf",
            "全部 12 phase UI 卡片视图完成 (替换 JSON pretty-print)",
            "跨 phase 数据补全 (DID 写入的读失败会显示 phase 05 的具体 NRC)",
            "知识 / 帮助中心 (/help + 每 phase ❓ 抽屉)",
            "/about 页 + 导航栏版本徽章",
        ],
    },
    {
        "version": "1.0.3", "date": "2026-06-30",
        "highlights": [
            "SecAccess / 内存 / DTC / 例程 / 刷写 / 网关 / Fuzz 6 个 phase UI 卡片视图",
            "会话状态机 SVG 转换图",
            "SID / DID 矩阵热力图 + 紧凑视图双子 tab",
            "参数化红线深度链接 (phase → 对应 tab)",
        ],
    },
    {
        "version": "1.0.2", "date": "2026-06-27",
        "highlights": [
            "信息清单 (/info) 多 tab 视图, ECU 命名联动 (0x70E → tbox)",
            "首页 stat 卡片 12 个 phase 计数",
            "phase 01-04 UI 卡片视图 (ECU 表 / SID 矩阵 / Session / SecAccess)",
            "红线配置分 tab + 按 section 独立恢复默认",
        ],
    },
    {
        "version": "1.0.1", "date": "2026-06-25",
        "highlights": [
            "12 phase Python parser 就位",
            "web 端一键刷新脚本输入 (含自动内联 phase_inputs.h 到所有 .cpp)",
            "phase 01 拓扑发现 5 阶段全方法 (11-bit / 29-bit / 被动 / 物理扫 / J1939)",
        ],
    },
    {
        "version": "1.0.0", "date": "2026-06-20",
        "highlights": [
            "初始版本: 12 phase 脚手架 + Flask web UI 骨架",
            "TSMaster MiniProgram C++ 通用工具库 (isotp.h / uds_dict.h)",
            "intel/*.json 数据流 + phase_inputs.h 自动生成",
        ],
    },
]

AUTHOR_INFO = {
    "role": "汽车网络安全工程师 · ISO/SAE 21434 从业者",
    "website": "cstriker1407.blog.csdn.net",
    "website_url": "https://cstriker1407.blog.csdn.net",
    "note": "如有问题反馈、功能建议或合作意向，欢迎通过上述网站联系。",
}


# ============================================================================
# intel 读写 (后台技术细节, UI 用户看不到)
# ============================================================================

def read_intel(name):
    p = INTEL_DIR / f"{name}.json"
    if not p.exists():
        return None
    try:
        with p.open(encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        app.logger.warning(f"intel/{name}.json 损坏: {e}")
        return None


def write_intel(name, data):
    p = INTEL_DIR / f"{name}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _form_int(val, default):
    """把表单字段安全转成 int, 空/非法值回退 default. 不给用户看 500."""
    if val is None:
        return default
    try:
        return int(str(val).strip())
    except (ValueError, TypeError):
        return default


def intel_satisfied(intel_name):
    """判断某个 intel 是否"有数据"."""
    data = read_intel(intel_name)
    if data is None:
        return False
    if intel_name == "ecus":
        return bool(data.get("ecus"))
    if intel_name == "red_lines":
        return True
    if intel_name == "project_meta":
        return bool(data.get("project_id"))
    return True


def get_phase_with_status(phase):
    p = dict(phase)
    p["reads_satisfied"] = {n: intel_satisfied(n) for n in phase["reads"]}
    p["reads_opt_satisfied"] = {n: intel_satisfied(n) for n in phase["reads_opt"]}
    p["can_run"] = all(p["reads_satisfied"].values())

    status_data = read_intel("_phase_status") or {"phases": {}}
    phase_state = status_data.get("phases", {}).get(phase["id"], {})
    p["status"] = phase_state.get("status", "pending")
    p["log_file"] = phase_state.get("log_file", "")
    p["executed_at"] = phase_state.get("executed_at", "")
    p["operator_notes"] = phase_state.get("operator_notes", "")
    return p


# 注入到所有模板的全局上下文
@app.context_processor
def inject_globals():
    return dict(
        label_of=label_of,
        config_route_of=config_route_of,
        info_url_of=info_url_of,
        producing_phase_of=producing_phase_of,
        RED_LINES_TAB_LABELS=RED_LINES_TAB_LABELS,
        app_version=APP_VERSION,
        UDS_SIDS=UDS_SIDS,
        ROUTINE_BLACKLIST=ROUTINE_BLACKLIST,
        CARDINAL_DIDS=CARDINAL_DIDS,
        sid_label=sid_label,
    )


# ============================================================================
# 首页 + 阶段详情
# ============================================================================

def _count_ecus(intel, key="ecus"):
    """对 ECU-keyed dict 类 intel, 返回 len(intel[key]) 或 None (intel 缺失)."""
    if not intel:
        return None
    v = intel.get(key)
    if isinstance(v, dict):
        return len(v)
    if isinstance(v, list):
        return len(v)
    return None


def _intel_summary():
    """汇总各 intel 文件的关键指标, 用于首页"识别信息"区块.
    每项: (label, count_or_None, anchor_tab_in_info_page, icon, color_class)
    None = 该 intel 文件不存在 -> UI 显示"尚未运行".
    """
    rows = []

    rows.append(("已识别 ECU", _count_ecus(read_intel("ecus"), "ecus"),
                 "info-ecus", "bi-cpu", "primary"))

    # 诊断服务: 矩阵里 result == POS 的总数
    sm = read_intel("sid_matrix")
    if isinstance(sm, dict) and isinstance(sm.get("matrix"), dict):
        n_pos = 0
        for ecu_data in sm["matrix"].values():
            if not isinstance(ecu_data, dict):
                continue
            for sess_data in ecu_data.values():
                if not isinstance(sess_data, dict):
                    continue
                for r in sess_data.values():
                    if r == "POS":
                        n_pos += 1
        rows.append(("已支持诊断服务", n_pos, "info-sid", "bi-grid-3x3", "success"))
    else:
        rows.append(("已支持诊断服务", None, "info-sid", "bi-grid-3x3", "success"))

    # 以下 9 个 phase 输出都是 ECU-keyed dict, 直接数 ECU 数
    rows.append(("已分析 Session 的 ECU", _count_ecus(read_intel("sessions")),
                 "info-sess", "bi-arrow-repeat", "info"))
    rows.append(("SecAccess 分析",      _count_ecus(read_intel("secaccess")),
                 "info-sec",  "bi-shield-lock", "warning"))

    # p05 结构特殊: direct_addressing[ecu][session][did]
    didr = read_intel("did_exposure")
    rows.append(("DID 读取",            _count_ecus(didr, "direct_addressing"),
                 "info-didr", "bi-eye", "secondary"))

    rows.append(("DID 写入",            _count_ecus(read_intel("did_write")),
                 "info-didw", "bi-pencil", "secondary"))
    rows.append(("内存读写",            _count_ecus(read_intel("memory")),
                 "info-mem",  "bi-memory", "secondary"))
    rows.append(("DTC",                 _count_ecus(read_intel("dtc")),
                 "info-dtc",  "bi-bug", "danger"))
    rows.append(("例程控制",            _count_ecus(read_intel("routines")),
                 "info-rtn",  "bi-play-circle", "secondary"))
    rows.append(("固件刷写",            _count_ecus(read_intel("flash")),
                 "info-flash","bi-fire", "secondary"))
    rows.append(("网关行为",            _count_ecus(read_intel("gateway")),
                 "info-gw",   "bi-router", "secondary"))
    rows.append(("Fuzz 结果",           _count_ecus(read_intel("fuzz")),
                 "info-fuzz", "bi-shuffle", "secondary"))

    return rows


@app.route("/")
def index():
    phases_with_status = [get_phase_with_status(p) for p in PHASES]
    project_meta = read_intel("project_meta") or {}
    return render_template(
        "index.html",
        phases=phases_with_status,
        project_meta=project_meta,
        intel_summary=_intel_summary()
    )


def _log_files_for_phase(phase):
    """返回该 phase 的 (txt_log, blf_log) 两个文件元信息."""
    default_stem = phase["parser"][1:]  # 'p01_topology' -> '01_topology'
    out = {}
    for ext in ("txt", "blf"):
        p = LOGS_DIR / f"{default_stem}.{ext}"
        if p.exists() and p.stat().st_size > 0:
            out[ext] = {"name": p.name, "size": p.stat().st_size, "exists": True}
        else:
            out[ext] = {"name": f"{default_stem}.{ext}", "size": 0, "exists": False}
    return out


@app.route("/phase/<phase_id>")
def phase_view(phase_id):
    phase = get_phase(phase_id)
    if not phase:
        abort(404)
    phase = get_phase_with_status(phase)
    output_data = {w: read_intel(w) for w in phase["writes"]}
    log_files = _log_files_for_phase(phase)
    return render_template("phase.html", phase=phase, output_data=output_data,
                           log_files=log_files)


@app.route("/help")
def help_index():
    """完整帮助中心 - 术语总表 + 各 phase 详解, 可锚点跳转."""
    from help_content import HELP_SECTIONS, sections_by_group
    return render_template("help.html",
                           concepts=sections_by_group("concept"),
                           phases_help=sections_by_group("phase"),
                           all_sections=HELP_SECTIONS)


@app.route("/help/section/<section_id>")
def help_section(section_id):
    """返回单个 section 的 HTML — 给 offcanvas AJAX 加载用."""
    from help_content import get_section
    s = get_section(section_id)
    if not s:
        return f'<div class="text-muted small p-3">未找到 section: {section_id}</div>', 404
    return render_template("_help_snippet.html", section=s)


@app.route("/about")
def about():
    """项目介绍 + 版本更新记录 + 作者."""
    return render_template("about.html",
                           app_version=APP_VERSION,
                           changelog=CHANGELOG,
                           author=AUTHOR_INFO,
                           n_phases=len(PHASES))


@app.route("/log/<path:filename>")
def log_download(filename):
    """下载 tsmaster/logs/ 下的 txt / blf 文件."""
    # 安全性: 只允许下载 LOGS_DIR 内的文件, 不允许 ../ 跳出
    from flask import send_from_directory
    safe_name = Path(filename).name   # 拿掉任何路径成分
    return send_from_directory(str(LOGS_DIR), safe_name, as_attachment=True)


@app.route("/phase/<phase_id>/generate_h", methods=["POST"])
def phase_generate_h(phase_id):
    phase = get_phase(phase_id)
    if not phase:
        abort(404)
    try:
        from importlib import import_module
        gen = import_module("generators.phase_inputs_gen")
        # phase_inputs.h 是所有 phase 共用的, 读 3 个共享 intel + sid_matrix 派生的 phase-02 提示
        intel_data = {
            "project_meta": read_intel("project_meta"),
            "ecus": read_intel("ecus"),
            "red_lines": read_intel("red_lines"),
            "sid_matrix": read_intel("sid_matrix"),
        }
        h_content = gen.generate(phase, intel_data)
        GENERATED_HEADER.parent.mkdir(parents=True, exist_ok=True)
        with open(GENERATED_HEADER, "w", encoding="utf-8") as f:
            f.write(h_content)

        # 自动把 isotp.h / uds_dict.h / phase_inputs.h 内联进 12 个 p*.cpp
        import subprocess
        inline_script = TSMASTER_DIR / "inline_common.py"
        n_updated = 0
        if inline_script.exists():
            r = subprocess.run(
                [sys.executable, str(inline_script)],
                capture_output=True, text=True, encoding="utf-8"
            )
            for line in (r.stdout or "").splitlines():
                if "[updated]" in line:
                    n_updated += 1
        flash(f"脚本输入头文件已生成, 并内联到 {n_updated} 个 .cpp", "success")
    except Exception as e:
        flash(f"生成失败: {e}", "error")
    return redirect(url_for("phase_view", phase_id=phase_id))


def _result_has_records(phase, result):
    """检查 parse 出的 intel 数据是否真有内容 (避免空结果覆盖现有 intel).

    每种 intel 用自己的"非空"定义: ecus 看 ecus 列表, sid_matrix 看 matrix 字典等.
    """
    if not result:
        return False
    for intel_name in phase["writes"]:
        section = result.get(intel_name)
        if not isinstance(section, dict):
            continue
        # 跳过元信息字段, 看实际业务数据
        meta_keys = {"schema_version", "last_updated", "source"}
        for k, v in section.items():
            if k in meta_keys:
                continue
            if isinstance(v, (list, dict)) and len(v) > 0:
                return True
            if isinstance(v, (int, float, bool, str)) and v:
                return True
    return False


@app.route("/phase/<phase_id>/clear_intel/<intel_name>", methods=["POST"])
def phase_clear_intel(phase_id, intel_name):
    """清除某个 phase 输出的 intel 数据 (删除 intel/<name>.json), 同时把该 phase 的状态重置为 pending."""
    phase = get_phase(phase_id)
    if not phase:
        abort(404)
    if intel_name not in phase.get("writes", []):
        flash(f"phase {phase_id} 不写 {intel_name}, 拒绝清除", "error")
        return redirect(url_for("phase_view", phase_id=phase_id))

    target = INTEL_DIR / f"{intel_name}.json"
    if target.exists():
        target.unlink()
        # 状态回退到 pending
        status_data = read_intel("_phase_status") or {"phases": {}}
        status_data["phases"].pop(phase_id, None)
        write_intel("_phase_status", status_data)
        flash(f"已清除「{label_of(intel_name)}」 ({target.name}). 该阶段状态已重置为待执行.", "success")
    else:
        flash(f"「{label_of(intel_name)}」 文件不存在, 无需清除", "info")
    return redirect(url_for("phase_view", phase_id=phase_id))


@app.route("/phase/<phase_id>/parse_log", methods=["POST"])
def phase_parse_log(phase_id):
    phase = get_phase(phase_id)
    if not phase:
        abort(404)

    log_path = request.form.get("log_path", "").strip()
    if not log_path:
        flash("请提供日志路径", "error")
        return redirect(url_for("phase_view", phase_id=phase_id))

    log_path_obj = Path(log_path)
    if not log_path_obj.is_absolute():
        log_path_obj = LOGS_DIR / log_path

    if not log_path_obj.exists():
        flash(f"日志文件不存在: {log_path_obj}", "error")
        return redirect(url_for("phase_view", phase_id=phase_id))

    if log_path_obj.stat().st_size == 0:
        flash(f"日志文件为空 ({log_path_obj.name}) — 请先在 TSMaster 里把日志保存进去再解析", "error")
        return redirect(url_for("phase_view", phase_id=phase_id))

    try:
        from importlib import import_module
        parser_module = import_module(f"parsers.{phase['parser']}")
        with open(log_path_obj, "r", encoding="utf-8", errors="replace") as f:
            log_text = f.read()
        result = parser_module.parse(log_text)

        # 兜底: 如果解析出 0 条本 phase 的记录, 拒绝覆盖现有 intel
        # (避免选错日志文件 / 文件里没有 [pXX] 标签, 把已经有的数据清空)
        if not _result_has_records(phase, result):
            flash(
                f"日志里找不到 phase {phase_id} 的标记行 ([p{phase_id}] xxx). "
                f"通常意味着你选了别的 phase 的日志, 或者脚本没跑完. "
                f"为安全起见, 没有覆盖现有 {', '.join(label_of(w) for w in phase['writes'])}.",
                "error"
            )
            return redirect(url_for("phase_view", phase_id=phase_id))

        for intel_name in phase["writes"]:
            if intel_name in result:
                write_intel(intel_name, result[intel_name])

        status_data = read_intel("_phase_status") or {"phases": {}}
        status_data["phases"][phase_id] = {
            "name": phase["name"],
            "status": "completed",
            "log_file": str(log_path_obj.name),
            "executed_at": datetime.now().isoformat(timespec="seconds"),
            "operator_notes": ""
        }
        status_data["last_updated"] = datetime.now().isoformat(timespec="seconds")
        write_intel("_phase_status", status_data)

        flash(f"日志解析完成, 已更新业务数据", "success")
    except Exception as e:
        app.logger.exception("parse failed")
        flash(f"解析失败: {type(e).__name__}: {e}", "error")

    return redirect(url_for("phase_view", phase_id=phase_id))


# ============================================================================
# 配置: 项目信息
# ============================================================================

@app.route("/config/project", methods=["GET", "POST"])
def config_project():
    if request.method == "POST":
        data = read_intel("project_meta") or {"schema_version": 1}
        data["project_id"] = request.form.get("project_id", "").strip()
        data["project_name"] = request.form.get("project_name", "").strip()
        data["version"] = request.form.get("version", "").strip()
        data["test_date"] = request.form.get("test_date", "").strip()
        data["tester"] = request.form.get("tester", "").strip()
        data["vehicle_type_redacted"] = request.form.get("vehicle_type_redacted", "").strip()
        data["obd_interface"] = {
            "baudrate_kbps": _form_int(request.form.get("baudrate_kbps"), 500),
            "channel": _form_int(request.form.get("channel"), 0)
        }
        data["notes"] = request.form.get("notes", "").strip()
        write_intel("project_meta", data)
        flash("项目信息已保存", "success")
        return redirect(url_for("config_project"))

    data = read_intel("project_meta") or {}
    return render_template("config_project.html", data=data)


# ============================================================================
# 配置: ECU 清单
# ============================================================================

def _ecus_load():
    data = read_intel("ecus") or {"schema_version": 1, "ecus": []}
    if "ecus" not in data:
        data["ecus"] = []
    return data


def _ecus_save(data):
    data["last_updated"] = datetime.now().isoformat(timespec="seconds")
    if not data.get("source"):
        data["source"] = "manual_input"
    write_intel("ecus", data)


@app.route("/info")
@app.route("/config/ecus")    # 兼容旧链接
def config_ecus():
    """信息清单页 — ECU + 所有 phase 输出 intel 汇总, 标签页切换."""
    data = _ecus_load()
    # 拉所有 phase 输出 intel (有则显示, 无则空)
    intel_tabs = {}
    for intel_name in ["sid_matrix", "sessions", "secaccess",
                       "did_exposure", "did_write", "memory", "dtc",
                       "routines", "flash", "gateway", "fuzz"]:
        intel_tabs[intel_name] = read_intel(intel_name)

    # sid_matrix 矩阵的所有 SID 列 (跨 ECU/session 取并集, hex 升序)
    sm = intel_tabs.get("sid_matrix") or {}
    matrix = sm.get("matrix") or {}
    seen_sids = set()
    for ecu_data in matrix.values():
        for sess_data in ecu_data.values():
            for sid in sess_data.keys():
                seen_sids.add(sid)
    sid_columns = sorted(seen_sids, key=lambda s: int(s, 16) if s.startswith("0x") else 0)

    # did_exposure 矩阵的所有 DID 列 (跨 ECU/session 取并集, hex 升序)
    de = intel_tabs.get("did_exposure") or {}
    direct = de.get("direct_addressing") or {}
    seen_dids = set()
    for ecu_data in direct.values():
        for sess_data in ecu_data.values():
            for did in sess_data.keys():
                seen_dids.add(did)
    did_columns = sorted(seen_dids, key=lambda s: int(s, 16) if s.startswith("0x") else 0)

    # ECU resp_id -> identity (自定义名字), 给模板拼 "0x70E (Engine)" 用.
    # 关键: form 保存时 resp_id 会被 .upper() (0X70E), 但 intel 文件解析出来是小写 (0x70E).
    # 统一用 upper() 作 key, 模板里 lookup 也 .upper().
    ecu_names = {(e.get("resp_id") or "").strip().upper(): (e.get("identity") or "").strip()
                 for e in data["ecus"] if (e.get("identity") or "").strip()}

    # 红线数据 — 用于在内存 tab 展示"禁读段"
    red_lines_data = read_intel("red_lines") or {}

    # ECU intel meta (last_updated / source) 供 tab 顶部展示"来源"
    ecus_meta = {
        "last_updated": data.get("last_updated", ""),
        "source": data.get("source", ""),
    }

    return render_template("config_ecus.html",
                           ecus=data["ecus"],
                           ecus_meta=ecus_meta,
                           intel_tabs=intel_tabs,
                           sid_columns=sid_columns,
                           did_columns=did_columns,
                           ecu_names=ecu_names,
                           red_lines_data=red_lines_data)


@app.route("/config/ecus/new", methods=["GET", "POST"])
def config_ecus_new():
    if request.method == "POST":
        data = _ecus_load()
        new_ecu = {
            "resp_id": request.form.get("resp_id", "").strip().upper(),
            "req_id": request.form.get("req_id", "").strip().upper(),
            "padding": request.form.get("padding", "0x00").strip().upper(),
            "p2_max_ms": _form_int(request.form.get("p2_max_ms"), 50),
            "addressing": request.form.get("addressing", "oem"),
            "identity": request.form.get("identity", "").strip(),
            "notes": request.form.get("notes", "").strip()
        }
        data["ecus"].append(new_ecu)

        def _ecu_sort_key(e):
            try:
                rid = (e.get("resp_id") or "").strip()
                if rid.startswith("0X") or rid.startswith("0x"):
                    return int(rid, 16)
            except (ValueError, TypeError):
                pass
            return 0
        data["ecus"].sort(key=_ecu_sort_key)
        _ecus_save(data)
        flash("ECU 已添加", "success")
        return redirect(url_for("config_ecus"))
    return render_template("config_ecus_edit.html", ecu=None, index=-1)


@app.route("/config/ecus/<int:index>/edit", methods=["GET", "POST"])
def config_ecus_edit(index):
    data = _ecus_load()
    if index < 0 or index >= len(data["ecus"]):
        abort(404)
    ecu = data["ecus"][index]
    if request.method == "POST":
        ecu["resp_id"] = request.form.get("resp_id", "").strip().upper()
        ecu["req_id"] = request.form.get("req_id", "").strip().upper()
        ecu["padding"] = request.form.get("padding", "0x00").strip().upper()
        ecu["p2_max_ms"] = _form_int(request.form.get("p2_max_ms"), 50)
        ecu["addressing"] = request.form.get("addressing", "oem")
        ecu["identity"] = request.form.get("identity", "").strip()
        ecu["notes"] = request.form.get("notes", "").strip()
        _ecus_save(data)
        flash("ECU 已更新", "success")
        return redirect(url_for("config_ecus"))
    return render_template("config_ecus_edit.html", ecu=ecu, index=index)


@app.route("/config/ecus/<int:index>/delete", methods=["POST"])
def config_ecus_delete(index):
    data = _ecus_load()
    if 0 <= index < len(data["ecus"]):
        removed = data["ecus"].pop(index)
        _ecus_save(data)
        flash(f"已删除 ECU {removed.get('resp_id')}", "success")
    return redirect(url_for("config_ecus"))


# ============================================================================
# 配置: 红线
# ============================================================================

@app.route("/config/red_lines", methods=["GET", "POST"])
def config_red_lines():
    if request.method == "POST":
        data = read_intel("red_lines") or {"schema_version": 1}

        # 全局
        data["global"] = {
            "sids_never_test": _parse_list_field(request.form, "sids_never_test", ["sid", "name", "reason"]),
            "secaccess_send_key_allowed": request.form.get("send_key_allowed") == "on",
            "max_test_duration_minutes": _form_int(request.form.get("max_duration"), 60)
        }

        # Phase 04 SecAccess
        data["phase_04_secaccess"] = {
            "level_enum_max_attempts": _form_int(request.form.get("p04_max_attempts"), 12),
            "level_enum_interval_seconds": _form_int(request.form.get("p04_interval_sec"), 1),
            "abort_on_lockout": request.form.get("p04_abort_lockout") == "on"
        }

        # Phase 06 DID Write
        data["phase_06_did_write"] = {
            "never_write": _parse_list_field(request.form, "p06_never_write", ["did", "name"]),
            "read_then_write_same_mode": request.form.get("p06_read_then_write") == "on"
        }

        # Phase 07 Memory
        data["phase_07_memory"] = {
            "unsafe_ranges": _parse_list_field(request.form, "p07_unsafe", ["begin", "end", "reason"])
        }

        # Phase 09 Routine
        data["phase_09_routine"] = {
            "no_start": _parse_list_field(request.form, "p09_no_start", ["id", "name"]),
            "sub_03_only_default": request.form.get("p09_sub03_only") == "on"
        }

        # Per ECU observation
        data["per_ecu_observation"] = {}
        per_ecus = _parse_list_field(request.form, "per_ecu", ["ecu", "note"])
        for r in per_ecus:
            if r.get("ecu"):
                data["per_ecu_observation"][r["ecu"]] = r.get("note", "")

        data["last_updated"] = datetime.now().isoformat(timespec="seconds")
        data["updated_by"] = request.form.get("updated_by", "operator")
        write_intel("red_lines", data)
        flash("红线配置已保存", "success")
        return redirect(url_for("config_red_lines"))

    data = read_intel("red_lines") or DEFAULT_RED_LINES
    # 把 per_ecu_observation 字典转列表方便模板渲染
    per_ecu_list = [{"ecu": k, "note": v}
                    for k, v in data.get("per_ecu_observation", {}).items()]
    return render_template("config_red_lines.html", data=data, per_ecu_list=per_ecu_list)


# 红线 tab -> 默认值里要重置的"小段"
# (key, label, target_path) ; target_path 是要替换的具体 JSON 路径
RED_LINES_RESET_MAP = {
    "sid":     ("SID 黑名单",      ("global", "sids_never_test")),
    "did":     ("DID 黑名单",      ("phase_06_did_write", "never_write")),
    "routine": ("Routine 黑名单",  ("phase_09_routine", "no_start")),
    "mem":     ("内存范围黑名单",  ("phase_07_memory", "unsafe_ranges")),
    "secacc":  ("SecAccess 约束",  None),   # 多字段, 特殊处理
    "perecu":  ("ECU 注意事项",    ("per_ecu_observation",)),
}


@app.route("/config/red_lines/reset/<section>", methods=["POST"])
def config_red_lines_reset(section):
    """只重置某个 tab 对应的红线小段, 不动其它 tab."""
    import copy
    if section not in RED_LINES_RESET_MAP:
        flash(f"未知 section: {section}", "error")
        return redirect(url_for("config_red_lines"))

    label, path = RED_LINES_RESET_MAP[section]
    data = read_intel("red_lines") or copy.deepcopy(DEFAULT_RED_LINES)
    defaults = DEFAULT_RED_LINES

    if section == "secacc":
        # SecAccess tab 涵盖 3 个字段
        data.setdefault("global", {})["secaccess_send_key_allowed"] = defaults["global"]["secaccess_send_key_allowed"]
        data["global"]["max_test_duration_minutes"] = defaults["global"]["max_test_duration_minutes"]
        data["phase_04_secaccess"] = copy.deepcopy(defaults["phase_04_secaccess"])
    elif len(path) == 1:
        # 顶层字段 (per_ecu_observation)
        data[path[0]] = copy.deepcopy(defaults[path[0]])
    else:
        # 嵌套字段
        parent, leaf = path
        data.setdefault(parent, {})[leaf] = copy.deepcopy(defaults[parent][leaf])

    data["last_updated"] = datetime.now().isoformat(timespec="seconds")
    data["updated_by"] = f"system_default (reset {section})"
    write_intel("red_lines", data)
    flash(f"已恢复「{label}」为默认安全基线 (其它 tab 未动)", "success")
    return redirect(url_for("config_red_lines") + f"#tab-{section}")


def _parse_list_field(form, prefix, fields):
    """从 form 中解析 '<prefix>__<i>__<field>' 这种动态列表字段."""
    rows = {}
    for key, val in form.items():
        if not key.startswith(f"{prefix}__"):
            continue
        parts = key.split("__")
        if len(parts) != 3:
            continue
        try:
            idx = int(parts[1])
        except ValueError:
            continue
        field = parts[2]
        if field not in fields:
            continue
        rows.setdefault(idx, {})[field] = val.strip()
    # 按 idx 排序, 过滤完全空行
    sorted_rows = [rows[i] for i in sorted(rows.keys())]
    return [r for r in sorted_rows if any(r.get(f) for f in fields)]


# ============================================================================
# HTMX 端点: 返回空行 HTML 片段 (动态添加)
# ============================================================================

@app.route("/api/empty_row/<section>/<int:index>")
def api_empty_row(section, index):
    """返回空白表行 HTML 片段. SID/DID/Routine 列均为 datalist input — 可挑标准项或手输自定义 hex."""
    if section == "sids_never_test":
        return f'''
<tr>
  <td><input type="text" list="dl-uds-sids" autocomplete="off" class="form-control form-control-sm font-monospace" name="sids_never_test__{index}__sid" placeholder="0x11 或自定义 0xBA…"></td>
  <td><input type="text" class="form-control form-control-sm" name="sids_never_test__{index}__name" placeholder="自动填充, 自定义时手填"></td>
  <td><input type="text" class="form-control form-control-sm" name="sids_never_test__{index}__reason" placeholder="为什么不能测"></td>
  <td class="text-end"><button type="button" class="btn btn-sm btn-outline-danger" onclick="this.closest('tr').remove()"><i class="bi bi-trash"></i></button></td>
</tr>
'''

    if section == "p06_never_write":
        return f'''
<tr>
  <td><input type="text" list="dl-cardinal-dids" autocomplete="off" class="form-control form-control-sm font-monospace" name="p06_never_write__{index}__did" placeholder="0xF18C 或自定义 4 位 hex"></td>
  <td><input type="text" class="form-control form-control-sm" name="p06_never_write__{index}__name" placeholder="自动填充, 自定义时手填"></td>
  <td class="text-end"><button type="button" class="btn btn-sm btn-outline-danger" onclick="this.closest('tr').remove()"><i class="bi bi-trash"></i></button></td>
</tr>
'''

    if section == "p07_unsafe":
        return f'''
<tr>
  <td><input type="text" class="form-control form-control-sm font-monospace" name="p07_unsafe__{index}__begin" placeholder="0x1FFF0000"></td>
  <td><input type="text" class="form-control form-control-sm font-monospace" name="p07_unsafe__{index}__end" placeholder="0x1FFFFFFF"></td>
  <td><input type="text" class="form-control form-control-sm" name="p07_unsafe__{index}__reason" placeholder="Option bytes - 可能触发硬件锁"></td>
  <td class="text-end"><button type="button" class="btn btn-sm btn-outline-danger" onclick="this.closest('tr').remove()"><i class="bi bi-trash"></i></button></td>
</tr>
'''

    if section == "p09_no_start":
        return f'''
<tr>
  <td><input type="text" list="dl-routine-blacklist" autocomplete="off" class="form-control form-control-sm font-monospace" name="p09_no_start__{index}__id" placeholder="0xFF00 或自定义 routine ID"></td>
  <td><input type="text" class="form-control form-control-sm" name="p09_no_start__{index}__name" placeholder="自动填充, 自定义时手填"></td>
  <td class="text-end"><button type="button" class="btn btn-sm btn-outline-danger" onclick="this.closest('tr').remove()"><i class="bi bi-trash"></i></button></td>
</tr>
'''

    if section == "per_ecu":
        return f'''
<tr>
  <td><input type="text" class="form-control form-control-sm font-monospace" name="per_ecu__{index}__ecu" placeholder="0x77F"></td>
  <td><input type="text" class="form-control form-control-sm" name="per_ecu__{index}__note" placeholder="锁机 >3h 不恢复"></td>
  <td class="text-end"><button type="button" class="btn btn-sm btn-outline-danger" onclick="this.closest('tr').remove()"><i class="bi bi-trash"></i></button></td>
</tr>
'''

    return "<tr><td colspan='99'>Unknown section</td></tr>", 400


# ============================================================================
# Phase 13: 报告生成
# ============================================================================

@app.route("/report")
def report_view():
    """报告控制中心: 当前判定预览 + 下载/预览 + 历史报告列表."""
    from rules.verdict_rules import evaluate
    intel = {n: read_intel(n) for n in INTEL_LABELS.keys() if n != "_phase_status"}
    findings, verdicts = evaluate(intel)
    # 历史报告文件
    reports = []
    if REPORTS_DIR.exists():
        for p in sorted(REPORTS_DIR.glob("*.html"), key=lambda x: x.stat().st_mtime, reverse=True):
            reports.append({
                "name": p.name,
                "size": p.stat().st_size,
                "mtime": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            })
    return render_template("report.html",
                           findings=findings,
                           verdicts=verdicts,
                           project=read_intel("project_meta") or {},
                           reports=reports)


def _render_html_report():
    """渲染正式测试报告 HTML (自包含, 内联 CSS). 返回 (html_string, filename_stem)."""
    from rules.verdict_rules import evaluate
    from jinja2 import Environment, FileSystemLoader
    import re

    intel = {n: read_intel(n) for n in INTEL_LABELS.keys() if n != "_phase_status"}
    findings, verdicts = evaluate(intel)
    project = read_intel("project_meta") or {}
    ecus_data = read_intel("ecus") or {"ecus": []}

    env = Environment(
        loader=FileSystemLoader(str(Path(__file__).resolve().parent / "report_templates")),
        autoescape=True,
    )
    tpl = env.get_template("report.html.j2")
    rendered = tpl.render(
        project=project,
        verdicts=verdicts,
        findings=findings,
        ecus=ecus_data.get("ecus", []),
        ecu_count=len(ecus_data.get("ecus", [])),
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        app_version=APP_VERSION,
    )

    # 文件名: <项目 ID>_<日期>.html, 无项目 ID 则用时间戳
    stem = project.get("project_id", "").strip() or "OBD_Security_Report"
    stem = re.sub(r'[^\w\-]', '_', stem)
    stem = f"{stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    return rendered, stem


@app.route("/report/generate", methods=["POST"])
def report_generate():
    """生成正式 HTML 报告文件并落盘, 完成后回到预览页."""
    try:
        rendered, stem = _render_html_report()
        out_path = REPORTS_DIR / f"{stem}.html"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(rendered)
        flash(f"HTML 报告已生成: {out_path.name}", "success")
    except Exception as e:
        app.logger.exception("parse failed")
        flash(f"解析失败: {type(e).__name__}: {e}", "error")
    return redirect(url_for("report_view"))


@app.route("/report/preview")
def report_preview():
    """在线预览: 直接返回渲染出的 HTML 报告 (不落盘)."""
    rendered, _ = _render_html_report()
    return rendered


@app.route("/report/download")
def report_download():
    """一键生成并下载 HTML 报告 (不落盘, 只下载)."""
    from flask import Response
    rendered, stem = _render_html_report()
    return Response(
        rendered,
        mimetype="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{stem}.html"'}
    )


@app.route("/report/clear", methods=["POST"])
def report_clear():
    """清空所有 phase 输出 (intel/*.json) 使报告归零. 保留 project_meta / red_lines / ecus
    (操作员配置). 对应 OBD_Hacker 的同名端点."""
    # phase 输出 intel (12 phase + _phase_status + sid_matrix, 不含配置类)
    preserved = {"project_meta", "red_lines", "ecus"}
    cleared = []
    for name in list(INTEL_LABELS.keys()):
        if name in preserved:
            continue
        f = INTEL_DIR / f"{name}.json"
        if f.exists():
            try:
                f.unlink()
                cleared.append(f"{name}.json")
            except Exception as e:
                app.logger.warning(f"清空 {name}.json 失败: {e}")
    # _phase_status 也一并清 (让首页/信息页的完成度重置)
    ps = INTEL_DIR / "_phase_status.json"
    if ps.exists():
        try:
            ps.unlink()
            cleared.append("_phase_status.json")
        except Exception:
            pass
    flash(f"已清空 phase 输出: {', '.join(cleared) if cleared else '(无内容需清空)'}. "
          f"项目信息 / ECU 清单 / 红线配置 保留.", "success")
    return redirect(url_for("report_view"))


@app.route("/report/clear_archive", methods=["POST"])
def report_clear_archive():
    """清空 reports/ 目录下的历史 HTML 报告归档 (不动 intel)."""
    cleared = 0
    if REPORTS_DIR.exists():
        for p in REPORTS_DIR.glob("*.html"):
            try:
                p.unlink()
                cleared += 1
            except Exception as e:
                app.logger.warning(f"删除 {p.name} 失败: {e}")
    flash(f"已清空 reports/ 目录: 删除 {cleared} 份历史 HTML 报告.", "success")
    return redirect(url_for("report_view"))


@app.route("/reports/<path:filename>")
def report_file(filename):
    """访问已落盘的历史报告文件."""
    from flask import send_from_directory
    safe = Path(filename).name
    return send_from_directory(str(REPORTS_DIR), safe)


# ============================================================================
# 状态 API
# ============================================================================

@app.route("/api/status")
def api_status():
    phases_with_status = [get_phase_with_status(p) for p in PHASES]
    return jsonify({
        "phases": phases_with_status,
        "project_meta": read_intel("project_meta")
    })


# ============================================================================
# 启动
# ============================================================================

if __name__ == "__main__":
    print(f"项目根: {PROJECT_ROOT}")
    print(f"启动 http://localhost:8081 ...")
    for d in [INTEL_DIR, GENERATED_HEADER.parent, LOGS_DIR, REPORTS_DIR]:
        d.mkdir(parents=True, exist_ok=True)
    app.run(host="127.0.0.1", port=8081, debug=os.environ.get("OBD_TOOLKIT_DEBUG") == "1")
