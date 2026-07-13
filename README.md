# OBD_Test_ToolKit

中性化、模板化的 OBD-II / UDS 渗透测试工具包。Web UI + TSMaster 双端组合。

## 目录结构

```
OBD_Test_ToolKit/
├── web/              本地 Flask 服务器 (UI + 解析器 + .h 生成器 + 报告生成)
├── intel/            ★ 情报库 (项目所有累积数据)
├── tsmaster/         TSMaster 工程 (MiniProgram phase 脚本)
└── reports/          最终报告输出
```

## 启动方式

```bash
cd OBD_Test_ToolKit
pip install -r requirements.txt
python web/app.py
```

然后浏览器打开 http://localhost:8081

## 工作流

```
1. 编辑 intel/project_meta.json 项目元信息
2. 编辑 intel/red_lines.json 安全红线 (UI 或直接编辑)
3. 打开 web, 看到 13 个 phase 卡片
4. 对每个 phase:
   a. 检查输入要求是否满足 (情报库已有数据)
   b. 点 "生成脚本输入" → web 写 tsmaster/generated/phase_inputs.h
   c. 切到 TSMaster, 加载 phases/pNN_xxx.cpp, 编译跑
   d. 右键导出 log → tsmaster/logs/NN_xxx.txt
   e. 切回 web, 上传 log → 自动解析 → 更新情报库
   f. 检查解析结果, 必要时手工修订
5. 全部 phase 完成后点 "生成最终报告"
```

## 新项目使用

整个 `OBD_Test_ToolKit/` 目录复制粘贴一份, 改名为新项目名即可。
两个项目完全独立, 互不干扰。

## Phase 列表

| ID | 名称 | 输入 (读 intel) | 输出 (写 intel) |
|---|---|---|---|
| 01 | 接入与拓扑发现 | project_meta | ecus |
| 02 | 协议合规性扫描 | ecus | sid_matrix |
| 03 | 会话状态机分析 | ecus | sessions |
| 04 | SecAccess 安全访问 | ecus, sessions | secaccess |
| 05 | DID 读取防护 | ecus, sessions | did_exposure |
| 06 | DID 写入防护 | ecus, sessions, red_lines | did_write |
| 07 | 内存读写防护 | ecus, red_lines | memory |
| 08 | DTC 故障诊断 | ecus | dtc |
| 09 | 例程控制 | ecus, sessions, red_lines | routines |
| 10 | 固件刷写攻击面 | ecus, sessions, secaccess | flash |
| 11 | 网关与跨子网 | ecus | gateway |
| 12 | Fuzz (可选) | ecus, red_lines | fuzz |
| 13 | 报告生成 | 全部 intel | reports/*.md |

## 三层职责

```
Web (Python)         UI + intel 维护 + log 解析 + .h 生成 + 报告生成
        ↓ 读/写
intel/*.json         ★ 唯一数据中心
        ↓ web 渲染
generated/*.h        TSMaster phase 脚本 #include
        ↓ TSMaster 读
TSMaster (C++)       phase 脚本执行 → 输出 log + BLF
        ↓ 操作员手动拷
logs/*.txt           人工拷给 web 解析
```
