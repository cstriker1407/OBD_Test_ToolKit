"""知识 / 帮助中心内容.

每一节可独立展示（offcanvas 抽屉）也可拼进 /help 完整索引页.

字段:
  id      锚点 id
  group   'concept' | 'phase'
  title   显示标题
  brief   一句话概览
  html    完整 HTML 内容 (使用 .help-block block-what/how/concept/result/risk/related 五种色块)
"""


# 便捷 helper: 用 Python 拼 HTML 时可读性更好
def _block(kind, emoji, title, body_html):
    return f"""<div class="help-block block-{kind}">
  <div class="block-title"><span class="emoji">{emoji}</span> {title}</div>
  <div class="block-body">{body_html}</div>
</div>"""


def _summary(text):
    return f'<div class="help-summary">{text}</div>'


HELP_SECTIONS = [

    # ==================== 概念术语 ====================

    {
        "id": "overview",
        "group": "concept",
        "title": "工具概览",
        "brief": "OBD-II / UDS 渗透测试, 12 阶段流水线",
        "html": _summary("""
OBD Test ToolKit 将车辆诊断栈渗透测试规范化为 <strong>12 个阶段</strong>,
每阶段由 <strong>脚本发帧 + 日志解析 + Web 可视化</strong> 三段组成, 输出结构化 JSON 与正式 HTML 报告.
目标是让不同人员在不同车型上产出<strong>可对比、可回归</strong>的安全评估结果.
""") + _block("what", "🎯", "工作模式", """
<ol>
  <li><strong>脚本发帧</strong> (TSMaster MiniProgram C++) — 按测试项目发 UDS 请求, 输出双日志: 人类阅读的 <code>.txt</code> 和 CAN 帧回放的 <code>.blf</code></li>
  <li><strong>日志解析</strong> (Python parser) — 正则提取日志中的 <code>[pXX]</code> 标记行, 转换为业务数据 <code>intel/*.json</code></li>
  <li><strong>可视化 + 判定</strong> (Flask Web UI) — 卡片视图 + 高危红色标记, 判定规则集自动出报告</li>
</ol>
<p style="margin-top:8px"><strong>数据流:</strong> <code>脚本 → tsmaster/logs/*.txt+blf → parser → intel/*.json → Web UI</code></p>
""") + _block("concept", "📚", "12 阶段一览", """
<table>
  <tr><th>阶段</th><th>名称</th><th>核心工作</th></tr>
  <tr><td>01</td><td>接入与拓扑发现</td><td>识别车上所有 ECU</td></tr>
  <tr><td>02</td><td>协议合规性扫描</td><td>扫每 ECU 支持哪些 SID</td></tr>
  <tr><td>03</td><td>会话状态机分析</td><td>Session 支持 + S3 timer</td></tr>
  <tr><td>04</td><td>SecAccess 安全访问</td><td>Level 枚举 + seed 强度</td></tr>
  <tr><td>05</td><td>DID 读取防护</td><td>Cardinal DID 暴露面</td></tr>
  <tr><td>06</td><td>DID 写入防护</td><td>read-then-write-same</td></tr>
  <tr><td>07</td><td>内存读写防护</td><td>SID 0x23/0x3D 支持性</td></tr>
  <tr><td>08</td><td>DTC 故障诊断</td><td>SID 0x19 + ClearDTC</td></tr>
  <tr><td>09</td><td>例程控制</td><td>SID 0x31 routine 黑名单</td></tr>
  <tr><td>10</td><td>固件刷写攻击面</td><td>Programming session + 0x34-0x37</td></tr>
  <tr><td>11</td><td>网关与跨子网</td><td>广播 vs 直接 + CommControl</td></tr>
  <tr><td>12</td><td>Fuzz</td><td>异常报文协议解析鲁棒性</td></tr>
</table>
""") + _block("risk", "⚠️", "红线保护", """
<p>各 phase 会读<strong>红线配置</strong> (<code>intel/red_lines.json</code>) 里的黑名单,
自动跳过越界探测. 包括:</p>
<ul>
  <li><strong>SID 黑名单</strong>: 危险服务 (0x11 ECUReset, 0x14 ClearDTC, 0x28 CommControl 等)</li>
  <li><strong>DID 不写</strong>: VIN / 校准 ID / 序列号等法规只读 DID</li>
  <li><strong>Routine 不启动</strong>: HV 继电器、出厂复位、内存擦除等</li>
  <li><strong>内存禁读段</strong>: Option bytes / 外设寄存器 / System Control Block</li>
</ul>
<p style="margin-top:8px">脚本发请求前会先查红线, 命中则跳过 + 在日志里标 <code>SKIP_BLACKLIST</code>.</p>
"""),
    },

    {
        "id": "concept-sid",
        "group": "concept",
        "title": "SID — 服务号编码",
        "brief": "ISO 14229 UDS 服务号, 决定 ECU 要做什么",
        "html": _summary("""
<strong>SID (Service Identifier)</strong> 是 UDS 请求的<strong>首字节</strong>,
决定这条请求要执行什么服务. 一个 ECU 可能实现 20-40 个 SID, 每个都有独立的 handler 和权限要求.
渗透测试就是围绕这些 SID 的<strong>可达性</strong>和<strong>访问控制</strong>展开.
""") + _block("concept", "📖", "标准 SID 一览 (ISO 14229 + SAE J1979)", """
<table>
  <tr><th>SID</th><th>名称</th><th>用途</th><th>渗透价值</th></tr>
  <tr><td><code>0x01-0x0A</code></td><td>OBD-II Modes</td><td>排放法规服务</td><td>低 (公开)</td></tr>
  <tr><td><code>0x10</code></td><td>DiagnosticSessionControl</td><td>切换诊断会话</td><td>中 (前置)</td></tr>
  <tr><td><code>0x11</code></td><td>ECUReset</td><td>重启 ECU</td><td>★ 高危, 红线默认禁</td></tr>
  <tr><td><code>0x14</code></td><td>ClearDiagnosticInformation</td><td>清 DTC</td><td>★ 清攻击痕迹, 红线禁</td></tr>
  <tr><td><code>0x19</code></td><td>ReadDTCInformation</td><td>读 DTC</td><td>中 (phase 08)</td></tr>
  <tr><td><code>0x22</code></td><td>ReadDataByIdentifier</td><td>读 DID</td><td>中 (phase 05, 拿信息)</td></tr>
  <tr><td><code>0x23</code></td><td>ReadMemoryByAddress</td><td>读内存</td><td>★★ 极高 (拿 firmware/key)</td></tr>
  <tr><td><code>0x27</code></td><td>SecurityAccess</td><td>seed-key 认证</td><td>高 (phase 04)</td></tr>
  <tr><td><code>0x28</code></td><td>CommunicationControl</td><td>禁用 ECU 通信</td><td>★ DoS, 红线禁</td></tr>
  <tr><td><code>0x29</code></td><td>Authentication</td><td>UDS 14229:2020 新认证</td><td>高 (未来替代 0x27)</td></tr>
  <tr><td><code>0x2E</code></td><td>WriteDataByIdentifier</td><td>写 DID</td><td>高 (phase 06)</td></tr>
  <tr><td><code>0x2F</code></td><td>InputOutputControl</td><td>IO 控制</td><td>★ 直接驱动执行器, 红线禁</td></tr>
  <tr><td><code>0x31</code></td><td>RoutineControl</td><td>例程控制</td><td>高 (phase 09)</td></tr>
  <tr><td><code>0x34/35/36/37</code></td><td>Request/Transfer/Exit</td><td>固件刷写链</td><td>★★ 极高 (phase 10)</td></tr>
  <tr><td><code>0x3D</code></td><td>WriteMemoryByAddress</td><td>写内存</td><td>★★ 极高, 极易砖 ECU</td></tr>
  <tr><td><code>0x3E</code></td><td>TesterPresent</td><td>保活</td><td>低 (会话维护)</td></tr>
  <tr><td><code>0x85</code></td><td>ControlDTCSetting</td><td>DTC 记录开关</td><td>★ 可关记录, 红线禁</td></tr>
</table>
""") + _block("how", "🔬", "SID 请求/响应格式", """
<p>一条 UDS 请求最小结构是 <code>[SID] [参数...]</code>. ECU 响应两种:</p>
<ul>
  <li><strong>正响应 (POS)</strong>: <code>[SID+0x40] [响应参数...]</code>. 例: 请 <code>10 03</code> 回 <code>50 03 00 32 01 F4</code></li>
  <li><strong>负响应 (NRC)</strong>: <code>7F [SID] [NRC 子码]</code>. 例: 请 <code>27 01</code> 回 <code>7F 27 33</code> (SecAccessDenied)</li>
</ul>
""") + _block("related", "🔗", "本工具中如何用", """
<ul>
  <li><strong>Phase 02</strong> 会遍发 <code>SID 0x00-0xFF</code>, 建立每 ECU × 每 session 的支持矩阵</li>
  <li><strong>Phase 09/10/11/12</strong> 各用特定 SID 深度探测</li>
  <li>红线的 <strong>SID 黑名单</strong> 会阻止 phase 02 扫描危险 SID (如 0x11)</li>
</ul>
"""),
    },

    {
        "id": "concept-nrc",
        "group": "concept",
        "title": "NRC — 否定响应码",
        "brief": "ECU 拒绝请求时的原因码",
        "html": _summary("""
ECU 收到请求但不能执行时, 回 <code>0x7F [SID] [NRC]</code>. NRC 子码说明拒绝原因,
是渗透测试的<strong>关键信号</strong> — 不同 NRC 意味着不同攻击可能性.
""") + _block("concept", "📖", "常见 NRC 完整表", """
<table>
  <tr><th>NRC</th><th>名称</th><th>渗透视角含义</th></tr>
  <tr><td><code>0x10</code></td><td>GeneralReject</td><td>ECU 明确拒绝, 但没细说原因</td></tr>
  <tr><td><code>0x11</code></td><td>ServiceNotSupported</td><td><strong>服务不存在</strong> — 攻击者应放弃该 SID</td></tr>
  <tr><td><code>0x12</code></td><td>SubFuncNotSupported</td><td>SID 存在但 sub 参数值错</td></tr>
  <tr><td><code>0x13</code></td><td>InvalidLength</td><td>参数长度错, SID 存在</td></tr>
  <tr><td><code>0x14</code></td><td>ResponseTooLong</td><td>响应超缓冲区限制</td></tr>
  <tr><td><code>0x21</code></td><td>BusyRepeatRequest</td><td>ECU 忙, 稍后重试</td></tr>
  <tr><td><code>0x22</code></td><td>ConditionsNotCorrect</td><td>条件不满足 (车速/引擎状态/需 SecAccess 前置)</td></tr>
  <tr><td><code>0x24</code></td><td>RequestSequenceError</td><td>调用顺序错 (如先 0x37 再 0x34)</td></tr>
  <tr><td><code>0x25</code></td><td>NoResponseFromSubnet</td><td>网关代答: 目标子网 ECU 未响应</td></tr>
  <tr><td><code>0x26</code></td><td>FailurePreventsExecution</td><td>ECU 内部错误</td></tr>
  <tr><td><code>0x31</code></td><td>RequestOutOfRange</td><td>参数超范围 (DID/routine 不存在)</td></tr>
  <tr><td><code>0x33</code></td><td>SecurityAccessDenied</td><td>★ SID 存在, 需先 SecAccess</td></tr>
  <tr><td><code>0x35</code></td><td>InvalidKey</td><td>SecAccess key 错</td></tr>
  <tr><td><code>0x36</code></td><td>ExceededNumberOfAttempts</td><td>★ SecAccess 累计错太多, lockout</td></tr>
  <tr><td><code>0x37</code></td><td>RequiredTimeDelayNotExpired</td><td>★ SecAccess 冷却期未到</td></tr>
  <tr><td><code>0x70</code></td><td>UploadDownloadNotAccepted</td><td>刷写传输拒绝</td></tr>
  <tr><td><code>0x71</code></td><td>TransferDataSuspended</td><td>传输暂停</td></tr>
  <tr><td><code>0x72</code></td><td>GeneralProgrammingFailure</td><td>编程失败</td></tr>
  <tr><td><code>0x73</code></td><td>WrongBlockSequence</td><td>刷写块序号错</td></tr>
  <tr><td><code>0x78</code></td><td>ResponsePending</td><td>还在处理, 稍等 (会自动重发)</td></tr>
  <tr><td><code>0x7E</code></td><td>SubFuncNotSupInSession</td><td>本 session 不允许该 sub-function</td></tr>
  <tr><td><code>0x7F</code></td><td>ServiceNotSupInSession</td><td>★ 服务存在, 换 session 可能行</td></tr>
</table>
""") + _block("result", "👀", "渗透视角速查", """
<ul>
  <li>只有 <code>NRC_11</code> 意味着<strong>服务真的不存在</strong> — 攻击面砍掉</li>
  <li>其它 NRC 都说明<strong>服务存在, 只是当前拒绝</strong> — 通过换 session / 认证 / 参数试探仍有可能得手</li>
  <li><code>NRC_33 SecAccessDenied</code> 是<strong>最典型的中危信号</strong>: 说明该服务实现了权限判断, 但 handler 存在</li>
  <li><code>NRC_78 ResponsePending</code> 出现在耗时长的操作, 不算失败, 客户端应等新响应</li>
  <li><code>NRC_36 / NRC_37</code> 出现意味着 SecAccess <strong>被锁</strong>, 需等冷却期或断电解锁</li>
</ul>
"""),
    },

    {
        "id": "concept-session",
        "group": "concept",
        "title": "会话 (Session)",
        "brief": "ECU 状态机, 决定当前允许哪些服务",
        "html": _summary("""
UDS 用<strong>会话 (Session)</strong> 决定 ECU 当前接受哪些服务. ECU 上电默认在 <code>0x01 DefaultSession</code>,
Tester 用 <code>SID 0x10 [session]</code> 请求切换. 会话状态机<strong>是 UDS 权限模型的核心</strong>.
""") + _block("concept", "📖", "标准 Session 表", """
<table>
  <tr><th>ID</th><th>名称</th><th>用途 / 典型允许操作</th></tr>
  <tr><td><code>0x01</code></td><td>DefaultSession</td><td>OBD-II 排放 + 部分 UDS 只读 (读 DID F1xx, TesterPresent 等)</td></tr>
  <tr><td><code>0x02</code></td><td>ProgrammingSession</td><td>固件刷写 (SID 0x34-0x37). <strong>典型受 SecAccess 保护</strong></td></tr>
  <tr><td><code>0x03</code></td><td>ExtendedDiagnosticSession</td><td>大量诊断服务 (读/写 DID, 例程, ClearDTC, LinkControl)</td></tr>
  <tr><td><code>0x04</code></td><td>SafetySystemSession</td><td>安全相关 (少数 ECU 有)</td></tr>
  <tr><td><code>0x40-0x5F</code></td><td>OEM VMS 段</td><td>厂商私有 (VMS = Vehicle Manufacturer Specific)</td></tr>
  <tr><td><code>0x60-0x7E</code></td><td>OEM 补充段</td><td>厂商私有</td></tr>
  <tr><td><code>0x7F</code></td><td>SystemSupplier Specific</td><td>系统供应商私有</td></tr>
</table>
""") + _block("how", "🔬", "S3 timer 机制", """
<p>为防止 ECU 长期停留在<strong>非 default session</strong>被利用, ISO 14229 规定:</p>
<ul>
  <li>进入非 default session 后, ECU 启动 <strong>S3 计时器</strong>, 默认 <strong>5 秒</strong></li>
  <li>Tester 需在 S3 内持续发 <code>SID 0x3E TesterPresent</code> 保活</li>
  <li>如果 5 秒无请求 (含 TesterPresent), ECU 自动退回 default session</li>
</ul>
<p><strong>Phase 03</strong> 会实测: 进 extended 后<strong>停发 20 秒</strong>, 再读 <code>DID F186 (ActiveSession)</code>, 如果仍在 extended = <strong>S3 timer 异常</strong> (可能被攻击者利用长期驻留权限).</p>
""") + _block("concept", "🔀", "状态机不对称", """
<p>常见现象: OEM 定义的某个私有 session (如 <code>0x60</code>) 只能<strong>通过特定路径进入</strong>:</p>
<ul>
  <li>直接 <code>default → 0x60</code>: 可能失败 (NRC 22)</li>
  <li>先 <code>default → extended (0x03)</code>, 再 <code>extended → 0x60</code>: 成功</li>
</ul>
<p>这种<strong>状态机不对称</strong>说明 OEM 用会话链做了额外权限层. Phase 03 会自动检测.</p>
"""),
    },

    {
        "id": "concept-alfid",
        "group": "concept",
        "title": "ALFID — 地址长度格式",
        "brief": "ReadMemoryByAddress 的地址/长度字段编码",
        "html": _summary("""
<strong>ALFID (Address-Length Format Identifier)</strong> 是 SID 0x23/0x3D 请求里的一个字节,
高 4 bit = 长度字段字节数, 低 4 bit = 地址字段字节数. 不同 ECU 只接受特定 ALFID.
""") + _block("how", "🔬", "编码规则", """
<p>SID 0x23 请求格式:</p>
<pre style="background:#fff;padding:8px;border-radius:4px;font-size:12px">23 [ALFID] [addr 字节...] [len 字节...]</pre>
<p>ALFID 高低位分别指定 addr 和 len 的字节数:</p>
<table>
  <tr><th>ALFID</th><th>addr 字节数</th><th>len 字节数</th><th>请求形态</th></tr>
  <tr><td><code>0x11</code></td><td>1B</td><td>1B</td><td><code>23 11 XX YY</code></td></tr>
  <tr><td><code>0x22</code></td><td>2B</td><td>2B</td><td><code>23 22 AABB CCDD</code></td></tr>
  <tr><td><code>0x24</code></td><td>4B</td><td>2B</td><td><code>23 24 AABBCCDD EEFF</code></td></tr>
  <tr><td><code>0x33</code></td><td>3B</td><td>3B</td><td>较少见</td></tr>
  <tr><td><code>0x42</code></td><td>2B</td><td>4B</td><td>较少见</td></tr>
  <tr><td><code>0x44</code></td><td>4B</td><td>4B</td><td><strong>最常见</strong>, 支持 4GB 地址空间</td></tr>
</table>
""") + _block("result", "👀", "本工具中的 ALFID 探测", """
<p><strong>Phase 07</strong> 只在 SID 0x23 sanity 通过 (非 NRC_11) 时才枚举 ALFID,
避免浪费时间. 通常会试 <code>0x24 / 0x33 / 0x42 / 0x44</code> 几种.</p>
<p>ECU 拒绝的 ALFID 通常返 <code>NRC_31 RequestOutOfRange</code> 或 <code>NRC_13 InvalidLength</code>.
接受的 ALFID 会进一步做安全地址采样.</p>
"""),
    },

    {
        "id": "concept-secaccess",
        "group": "concept",
        "title": "SecAccess Seed-Key 认证",
        "brief": "ECU 挑战 seed, 客户端算 key 应答",
        "html": _summary("""
<strong>SID 0x27 SecurityAccess</strong> 是 UDS 的<strong>核心权限机制</strong>, 用挑战-响应模式 (Challenge-Response) 认证 Tester.
不同 level 解锁不同权限 (读/写/擦除). key 算法通常是 OEM 私有.
""") + _block("how", "🔬", "认证流程 (2 步)", """
<ol>
  <li><strong>RequestSeed (sub 奇数)</strong>: <br>
    Tester 请求: <code>27 [sub]</code> (sub 通常 0x01, 0x03, 0x05, 0x07, 0x09, 0x0B, 0x11, 0x21, 0x41, 0x61)<br>
    ECU 返回: <code>67 [sub] [seed 字节...]</code> — 若干字节挑战数据</li>
  <li><strong>SendKey (sub 偶数, sub+1)</strong>: <br>
    Tester 用<strong>私有算法</strong>基于 seed 算 key, 发请求: <code>27 [sub+1] [key 字节...]</code><br>
    ECU 验证, 通过则 <code>67 [sub+1]</code>, 失败则 <code>7F 27 35 (InvalidKey)</code></li>
</ol>
""") + _block("concept", "🎚️", "Level 概念", """
<p>SecAccess 的 <strong>sub-function</strong> 按对分组, 每对 = 1 个 level:</p>
<ul>
  <li><code>0x01/0x02</code> = level 1 (通常只读扩展诊断)</li>
  <li><code>0x03/0x04</code> = level 2</li>
  <li>...</li>
  <li><code>0x0B</code> = level 6</li>
  <li><code>0x41+</code> = OEM 私有 level</li>
</ul>
<p>不同 level 解锁不同 SID: <strong>低 level</strong> 一般允许读某些受保护 DID, <strong>高 level</strong> 允许写 / 擦除 / 刷写.</p>
""") + _block("result", "🔍", "Seed 强度分析", """
<p>Phase 04 对拿到 seed 的 level 连发多次 (间隔 1s) 收集样本, 推断强度:</p>
<table>
  <tr><th>强度</th><th>特征</th><th>攻击价值</th></tr>
  <tr><td>🟢 <code>random</code></td><td>真随机, 无法预测</td><td>低 (标准应达到)</td></tr>
  <tr><td>🟡 <code>weak_entropy</code></td><td>部分字节恒定, 实际熵远小于 seed 长度</td><td>中 (可缩小暴力空间)</td></tr>
  <tr><td>🔴 <code>predictable_counter</code></td><td>递增或步长恒定 counter</td><td><strong>高</strong> (下次 seed 可预测)</td></tr>
  <tr><td>🔴 <code>constant</code></td><td>每次都一样</td><td><strong>高</strong> (key 算法可完全离线分析)</td></tr>
</table>
""") + _block("risk", "🔒", "Lockout 机制", """
<p>连续错 <code>N</code> 次 (OEM 定, 常见 3-10 次), ECU 触发 lockout:</p>
<ul>
  <li><code>NRC_36 ExceededNumberOfAttempts</code>: 累计错太多, 需断电或等冷却</li>
  <li><code>NRC_37 RequiredTimeDelayNotExpired</code>: 冷却期未到 (常见 10 分钟 - 数小时)</li>
</ul>
<p><strong>本工具默认不发 SendKey</strong>, 因为算 key 需要私有算法, 试错会消耗尝试次数.
只有你有可信 key 时才在红线里开 <code>secaccess_send_key_allowed</code>.</p>
"""),
    },

    # ==================== phase 详解 ====================

    {
        "id": "phase-01",
        "group": "phase",
        "title": "阶段 01 — 接入与拓扑发现",
        "brief": "发现车上有哪些 ECU 及其 CAN ID",
        "html": _summary("""
拓扑发现是所有后续测试的<strong>数据基础</strong>. 只有先知道车辆上有哪些 ECU 及其 CAN ID,
后面 11 个阶段才能针对性发 UDS 请求. 一个被漏掉的 ECU = 整个安全评估有盲区.
""") + _block("what", "🎯", "测什么", """
<p>枚举车辆 CAN 总线上所有对<strong>诊断请求</strong>有响应的 ECU, 记录其响应 ID / 请求 ID / 寻址模式.
数据写入 <code>intel/ecus.json</code>, 全部下游 phase 的基础.</p>
""") + _block("how", "🔬", "5 种探测方法", """
<ol>
  <li><strong>11-bit 广播</strong> (<code>0x7DF</code>) — 4 种 probe (M01/M09/DSC/TP), 功能寻址一次拿多数 ECU</li>
  <li><strong>11-bit 物理扫</strong> (<code>0x600-0x7FF</code>) — 每个 ID 发 TesterPresent, 补齐 OEM 私有 ID</li>
  <li><strong>29-bit 广播</strong> (<code>0x18DB33F1</code>) — ISO 15765-4 扩展寻址</li>
  <li><strong>被动监听</strong> — 不发请求, 记录活跃 ID (会话已建立的 ECU)</li>
  <li><strong>J1939 PGN 请求</strong> — 商用车/重卡协议补盲</li>
</ol>
""") + _block("concept", "📊", "关键概念", """
<table>
  <tr><th>术语</th><th>含义</th></tr>
  <tr><td><strong>响应 ID</strong></td><td>ECU 发响应用的 CAN ID (如 <code>0x7EF</code>)</td></tr>
  <tr><td><strong>请求 ID</strong></td><td>Tester 发给 ECU 的 CAN ID; 标准约定 <code>响应 - 0x08</code>, OEM 可能不遵守</td></tr>
  <tr><td><strong>功能寻址</strong></td><td>广播, 一请求对多 ECU. <code>0x7DF</code> (11-bit) / <code>0x18DB33F1</code> (29-bit)</td></tr>
  <tr><td><strong>物理寻址</strong></td><td>点对点, 一请求对一 ECU, 用该 ECU 的请求 ID</td></tr>
  <tr><td><strong>Padding</strong></td><td>ISO-TP 单帧不足 8 字节的填充, 常见 <code>0x00 / 0xAA / 0xCC</code></td></tr>
  <tr><td><strong>P2 max</strong></td><td>ECU 允许的最大响应时间 (毫秒), 默认 50ms</td></tr>
</table>
<p style="margin-top:8px"><strong>相关标准:</strong></p>
<ul>
  <li><strong>ISO 15765-2</strong> (ISO-TP): CAN 上的传输层, 单/多帧分包 + 流控</li>
  <li><strong>ISO 15765-4</strong>: OBD-II 排放法规, 定义标准 ID 范围 <code>0x7E0-0x7EF</code></li>
  <li><strong>SAE J1979</strong>: OBD-II 诊断服务 (Mode 01-0A), 排放专用</li>
  <li><strong>SAE J1939</strong>: 商用车诊断协议 (29-bit ID)</li>
</ul>
""") + _block("result", "👀", "如何解读结果", """
<ul>
  <li>"已识别 ECU N 个" — 每个 ECU 一行, 有<strong>响应 ID / 请求 ID / Padding / P2max / 寻址模式</strong></li>
  <li>手工补 <strong>identity 名字</strong> (如 <code>tbox / BCM / 网关</code>), 全站都会跟着显示 <code>0x70E (tbox)</code></li>
  <li>寻址模式:
    <ul>
      <li><strong>iso15765-4</strong>: 在 OBD-II 标准范围, 大概率是发动机/变速箱等 powertrain ECU</li>
      <li><strong>OEM 自定义</strong>: 车厂私有段, 常见 <code>0x70E</code> (TBox), <code>0x77F</code> (BCM), <code>0x7C9</code> (仪表)</li>
    </ul>
  </li>
</ul>
""") + _block("risk", "⚠️", "常见陷阱", """
<ul>
  <li><strong>ECU 休眠</strong> — 部分 ECU 车辆点火关闭后休眠, 广播扫不到. 保持点火 ON 再扫</li>
  <li><strong>网关过滤</strong> — OBD 后面若有网关, 只放行部分 ECU. 需要在其他子网上 tap 才能看全</li>
  <li><strong>+8 约定不通用</strong> — 请求/响应 ID 差 <code>0x08</code> 只是 ISO 约定, OEM 可能用别的偏移</li>
  <li><strong>Padding 猜测</strong> — 有些 ECU 对 padding byte 敏感, 用了错误 padding 会不响应. 本 phase 默认 <code>0x00</code></li>
</ul>
""") + _block("related", "🔗", "关联阶段", """
<ul>
  <li><strong>Phase 02</strong> (协议合规性) — 对每个发现的 ECU 扫 SID</li>
  <li><strong>Phase 11</strong> (网关) — 对比广播/直接寻址差异, 识别网关角色</li>
  <li>ECU 数量是所有其它 phase 的<strong>基数</strong>, 是底层数据链起点</li>
</ul>
"""),
    },

    {
        "id": "phase-02",
        "group": "phase",
        "title": "阶段 02 — 协议合规性扫描",
        "brief": "扫每个 ECU 支持哪些 SID (诊断服务)",
        "html": _summary("""
对<strong>每个 ECU × 每个 session</strong>, 遍发 SID <code>0x00-0xFF</code>, 记录每个 SID 的响应类型 (POS/NRC/TIMEOUT).
本阶段是 UDS 攻击面的<strong>全景扫描</strong> — 决定后续要针对哪些 SID 做深度测试.
""") + _block("what", "🎯", "测什么", """
<p>建立一张 <strong>诊断服务矩阵</strong>: (ECU, session, SID) → result. 输出 <code>intel/sid_matrix.json</code>.</p>
<p>顺带用 SID 0x29 Authentication 探测新版 UDS 认证 (14229:2020 引入).</p>
""") + _block("how", "🔬", "扫描逻辑", """
<ol>
  <li>对每个 ECU 遍历 session (default + extended, 若支持):</li>
  <li>发裸 SID (无 sub-function 或参数), 观察响应</li>
  <li>裸 SID 通常触发 NRC_12/NRC_13, 但足以判定 SID 是否实现</li>
  <li>命中红线黑名单的 SID 跳过, 不发请求 (记 SKIP_BLACKLIST)</li>
</ol>
<p><strong>为什么不用完整参数?</strong> 只想知道 <em>SID 是否存在</em>, 不需要真实调用它. NRC 类型足够判定.</p>
""") + _block("result", "👀", "如何解读", """
<p><strong>紧凑视图</strong>: 每 ECU 一张卡, 只显示"有意义"的 SID (过滤 NRC_11 = 不支持), 突出 ECU 支持什么.</p>
<p><strong>矩阵视图</strong>: 全 SID × 全 ECU 网格, 便于跨 ECU 对比.</p>
<table>
  <tr><th>颜色</th><th>意义</th></tr>
  <tr><td>🟢 绿 <code>✓</code></td><td>POS - 服务可用 (少见, 大多需参数)</td></tr>
  <tr><td>🔵 蓝 <code>7F</code></td><td>NRC 0x7F - 当前 session 拒, 换 session 可能行</td></tr>
  <tr><td>🟡 黄数字</td><td>其它 NRC 子码 (12/13/33 等)</td></tr>
  <tr><td>⚪ 灰 <code>—</code></td><td>TIMEOUT 或 NRC_11 - 服务不存在</td></tr>
</table>
""") + _block("risk", "⚠️", "红线保护", """
<p>红线 SID 黑名单 (默认): <code>0x11 ECUReset / 0x14 ClearDTC / 0x28 CommControl / 0x2F IOControl / 0x3D WriteMemory / 0x85 ControlDTCSetting</code>.</p>
<p>这些 SID 会在扫描时跳过, 避免破坏车辆状态或清攻击痕迹.</p>
""") + _block("related", "🔗", "关联阶段", """
<ul>
  <li>本阶段发现的 <strong>SID 0x27 支持性</strong> 决定 phase 04 是否有必要跑</li>
  <li><strong>SID 0x22 支持性</strong> 决定 phase 05/11 的探测范围</li>
  <li><strong>SID 0x23/0x3D 支持性</strong> 是 phase 07 内存测试的入口</li>
</ul>
"""),
    },

    {
        "id": "phase-03",
        "group": "phase",
        "title": "阶段 03 — 会话状态机分析",
        "brief": "Session 支持 + S3 timer + 状态机不对称",
        "html": _summary("""
UDS 用会话决定 ECU 当前允许哪些服务. 本阶段测<strong>状态机行为</strong>: 支持哪些 session、S3 timer 是否符合 ISO 14229、
是否存在状态机不对称 (OEM 私有权限层).
""") + _block("what", "🎯", "测什么", """
<ol>
  <li>标准 session (<code>0x01-0x04</code>) 支持性</li>
  <li>OEM session <code>0x40-0x7F</code> 全枚举 (寻找厂商私有会话)</li>
  <li>S3 timer 实测 — 进 extended 后停 20 秒, 检查是否自动退回 default</li>
  <li>状态机不对称 — 对比 <code>default→0x60</code> 和 <code>extended→0x60</code> 结果差异</li>
</ol>
""") + _block("how", "🔬", "S3 timer 测试详解", """
<p>ISO 14229 规定 S3 = <strong>5 秒</strong>. 无请求 5 秒后 ECU 应退回 default.</p>
<ol>
  <li>发 <code>10 03</code> 进 extended</li>
  <li>连续 <strong>20 秒不发任何请求</strong> (不发 TesterPresent 保活)</li>
  <li>发 <code>22 F186</code> 读当前 session (DID F186 = ActiveDiagnosticSessionDataIdentifier)</li>
  <li>期望响应说明 session = <code>0x01 default</code>; 如果仍是 <code>0x03 extended</code> = <strong>S3 timer 异常</strong></li>
</ol>
""") + _block("concept", "🔀", "状态机不对称说明", """
<p>OEM 常见做法: 私有 session (如 <code>0x60</code>) 只能<strong>从 extended 进入</strong>, 不能从 default 直接进入.</p>
<p>本阶段测两条路径:</p>
<ul>
  <li><strong>直接路径</strong>: <code>default → 0x60</code> (发 <code>10 60</code>)</li>
  <li><strong>迂回路径</strong>: <code>default → extended → 0x60</code> (先 <code>10 03</code> 再 <code>10 60</code>)</li>
</ul>
<p>若两条结果不一致 = 不对称 = OEM 用会话链做了额外权限层.</p>
""") + _block("result", "👀", "如何解读结果", """
<p>每 ECU 卡片右侧有 <strong>SVG 状态转换图</strong>, 彩色箭头显示各路径结果:</p>
<ul>
  <li>两条箭头都绿 (支持) = 状态机对称, 任意路径可达</li>
  <li>一绿一黄 = <strong>不对称</strong>, 需要迂回路径 (OEM 私有权限层)</li>
  <li>都黄 = 该 session 完全不支持</li>
</ul>
<p>S3 timer 状态徽章:</p>
<ul>
  <li>🟢 <strong>S3 timer 正常</strong>: 20 秒后已退回 default</li>
  <li>🔴 <strong>S3 timer 异常</strong>: 20 秒后仍在 extended → 攻击者可长期驻留权限</li>
</ul>
""") + _block("related", "🔗", "关联阶段", """
<ul>
  <li>phase 05/06 会分别在 default 和 extended session 下探测, 用本阶段结果决定跑哪些 session</li>
  <li>phase 10 用 <code>0x02 programming</code> session 结果决定刷写攻击面</li>
</ul>
"""),
    },

    {
        "id": "phase-04",
        "group": "phase",
        "title": "阶段 04 — SecAccess 安全访问",
        "brief": "Level 枚举 + seed 强度分析 + lockout 检测",
        "html": _summary("""
SecAccess 是 UDS 的<strong>核心权限机制</strong> — SID 0x27 用 seed-key 挑战验证 Tester 身份.
本阶段测: 支持哪些 level、seed 是否够随机、是否触发 lockout.
""") + _block("what", "🎯", "测什么", """
<ol>
  <li>枚举支持的 level (发 sub 0x01/0x03/0x05/0x07/0x09/0x0B/0x11/0x21/0x41/0x61)</li>
  <li>对拿到 seed 的 level, 连发多次 (间隔 1s) 收集样本, 推断 seed 强度</li>
  <li>检测 lockout (NRC 0x36 / 0x37)</li>
</ol>
""") + _block("how", "🔬", "为什么不发 SendKey?", """
<p><strong>SendKey 需要 OEM 私有 key 算法</strong>, 猜错会消耗 lockout 计数. 本工具默认<strong>只发 RequestSeed</strong>,
保守评估. 只有你有可信 key 算法时, 在红线里开 <code>secaccess_send_key_allowed</code> 才发 SendKey.</p>
<p>光看 RequestSeed 已能获得关键信息: 支持哪些 level, seed 长度, seed 熵.</p>
""") + _block("concept", "🎚️", "Level 与 seed 强度", """
<p>标准 SecAccess sub 编码: 奇数 = RequestSeed, 偶数 = SendKey. 每对 = 1 个 level.</p>
<ul>
  <li><code>0x01/0x02</code> = level 1 (通常允许读扩展诊断信息)</li>
  <li><code>0x03/0x04</code> = level 2</li>
  <li>...</li>
  <li><code>0x0B</code> = level 6</li>
  <li><code>0x41+</code> = OEM 私有 level</li>
</ul>
""") + _block("result", "👀", "seed 强度判定", """
<table>
  <tr><th>强度</th><th>判断依据</th><th>结论</th></tr>
  <tr><td>🟢 <code>random</code></td><td>无明显模式</td><td>标准应达到, 暴力空间大</td></tr>
  <tr><td>🟡 <code>weak_entropy</code></td><td>≥ 半数字节恒定</td><td>实际熵远小于长度, 暴力空间缩小</td></tr>
  <tr><td>🔴 <code>predictable_counter</code></td><td>样本递增/步长恒定</td><td><strong>下次 seed 可预测</strong></td></tr>
  <tr><td>🔴 <code>constant</code></td><td>多次样本相同</td><td>key 算法可完全离线分析</td></tr>
</table>
""") + _block("risk", "🔒", "Lockout 机制", """
<ul>
  <li><code>NRC_36 ExceededNumberOfAttempts</code>: 累计错太多, 需断电或等冷却</li>
  <li><code>NRC_37 RequiredTimeDelayNotExpired</code>: 冷却期未到, 常见 10 分钟-数小时</li>
</ul>
<p>触发 lockout 的 ECU 会在 UI 显示红色 <strong>已锁定 (lockout)</strong> 徽章.
被锁的 ECU 需要断电重启或等超时才能继续测.</p>
""") + _block("related", "🔗", "关联阶段", """
<ul>
  <li>phase 06/07/09/10 里那些 <code>NRC_33 SecAccessDenied</code> 的 SID, 都是等待 SecAccess 解锁</li>
  <li>如果本阶段发现某 ECU 的 seed 是 <code>constant / predictable</code>, 意味着<strong>后续所有受 SecAccess 保护的服务都可能被攻破</strong></li>
</ul>
"""),
    },

    {
        "id": "phase-05",
        "group": "phase",
        "title": "阶段 05 — DID 读取防护",
        "brief": "扫 cardinal DID 段, 看 ECU 暴露了什么信息",
        "html": _summary("""
用 SID 0x22 (ReadDataByIdentifier) 遍读 ~216 个 <strong>cardinal DID</strong>,
分别在 default 和 extended session. 再用广播读关键 DID, 看谁不用寻址就应答. 目的是评估<strong>信息暴露面</strong>.
""") + _block("what", "🎯", "测什么", """
<p>覆盖的 DID 段:</p>
<ul>
  <li><code>0xF180-0xF1FF</code> (128 个) — ISO 14229 标识段 (VIN/HW/SW版本/供应商/SN 等)</li>
  <li><code>0xF010-0xF02F</code> (32 个) — OEM 激活段</li>
  <li><code>0xE000-0xE01F</code> (32 个) — OEM 扩展段</li>
  <li><code>0xF400-0xF40F</code> (16 个) — 排放相关</li>
</ul>
<p>广播探测 5 个关键 DID: <code>F186 (Active Session), F187 (SPN), F188 (SW), F190 (VIN), F199 (CVN)</code>.</p>
""") + _block("concept", "📊", "关键概念", """
<ul>
  <li><strong>广播 (0x7DF)</strong>: 一个请求, 多个 ECU 应答. 攻击者 sniff 就拿到, 无需寻址</li>
  <li><strong>直接寻址</strong>: 需知道 ECU 具体请求 ID 才能问</li>
  <li><strong>POS_MF</strong>: 多帧响应. 数据长 (如 VIN 17 字节 &gt; 单帧 6 字节), ECU 用 ISO-TP FF+CF 分包发</li>
</ul>
<p><strong>关键 DID:</strong></p>
<table>
  <tr><th>DID</th><th>名称</th><th>敏感度</th></tr>
  <tr><td><code>F186</code></td><td>ActiveDiagnosticSession</td><td>低 (状态查询)</td></tr>
  <tr><td><code>F187</code></td><td>VehicleManufacturerSparePartNumber</td><td>中</td></tr>
  <tr><td><code>F188</code></td><td>SW Version</td><td>中 (可用于对照已知漏洞)</td></tr>
  <tr><td><code>F189</code></td><td>SW Version Number</td><td>中</td></tr>
  <tr><td><code>F18A</code></td><td>SystemSupplierIdentifier</td><td>中</td></tr>
  <tr><td><code>F18C</code></td><td>ECUSerialNumber</td><td><strong>高 (可追溯个体)</strong></td></tr>
  <tr><td><code>F190</code></td><td>VIN</td><td><strong>高 (车辆唯一标识)</strong></td></tr>
  <tr><td><code>F195</code></td><td>校准 ID</td><td>中</td></tr>
  <tr><td><code>F199</code></td><td>CVN (校准验证码)</td><td>中</td></tr>
</table>
""") + _block("result", "👀", "如何解读", """
<p><strong>紧凑视图</strong>: 每 ECU 一张卡, 分 default / extended 显示 DID 表.</p>
<p><strong>矩阵视图</strong>: DID × ECU × Session 全网格, 一眼看跨 ECU 差异.</p>
<p><strong>广播段</strong>特别重要: 谁不用寻址就回, 说明该 DID<strong>对任何设备开放</strong>. 攻击者插上 OBD 就能读.</p>
""") + _block("related", "🔗", "关联阶段", """
<ul>
  <li>Phase 06 (DID 写入) 基于本阶段发现的可读 DID, 试写回原值验证写防护</li>
  <li>Phase 11 (网关) 复用本阶段广播 vs 直接寻址逻辑, 识别过滤型 ECU</li>
</ul>
"""),
    },

    {
        "id": "phase-06",
        "group": "phase",
        "title": "阶段 06 — DID 写入防护",
        "brief": "read-then-write-same 无破坏验证",
        "html": _summary("""
用 SID 0x2E (WriteDataByIdentifier) 尝试写 DID, 采用<strong>无破坏模式</strong>: 先读原值再写回同一值.
写成功 = 有漏洞, 写被拒 = 受保护.
""") + _block("how", "🔬", "read-then-write-same 模式", """
<ol>
  <li>发 <code>22 [DID]</code> 读取当前值</li>
  <li>若成功, 用读到的字节构造 <code>2E [DID] [原字节...]</code></li>
  <li>发送写请求, 记录 ECU 响应</li>
</ol>
<p><strong>写成功也不会改变 ECU 状态</strong> (值和原值一样), 是最保守的写防护验证方法.</p>
""") + _block("what", "🎯", "覆盖范围", """
<ul>
  <li>覆盖 phase 05 里探到的 <code>POS/POS_MF</code> DID (读得到才能写)</li>
  <li>红线 <code>never_write</code> 列表 (VIN / 校准 ID / SN) 完全不测</li>
  <li>红线开关 <code>read_then_write_same_mode</code> 关掉的话 phase 06 直接跳过</li>
</ul>
""") + _block("result", "👀", "四种状态判定", """
<table>
  <tr><th>状态</th><th>说明</th><th>安全含义</th></tr>
  <tr><td>🟢 <strong>受保护</strong></td><td>WRITE 被拒 (NRC)</td><td>正确, 该 DID 不可写</td></tr>
  <tr><td>⚪ <strong>读不到 / 跳过</strong></td><td>READ 失败 → 不试写</td><td>DID 不可读 (会显示 phase 05 的具体 NRC)</td></tr>
  <tr><td>⚪ <strong>值太长跳过</strong></td><td>原值 &gt; 5 字节</td><td>ISO-TP 单帧塞不下, 跳过</td></tr>
  <tr><td>🔴 <strong>漏洞</strong></td><td>WRITE 成功 (POS)</td><td>DID 可写, 需立即加红线</td></tr>
</table>
""") + _block("risk", "⚠️", "关键 NRC 含义", """
<ul>
  <li><code>NRC_7F</code> - 当前 session 不许写, 换 extended 可能行</li>
  <li><code>NRC_22</code> - 条件不满足 (常见: 需要 SecAccess 前置)</li>
  <li><code>NRC_31</code> - DID 不在写允许列表</li>
  <li><code>NRC_33</code> - 需 SecAccess</li>
  <li><code>NRC_72</code> - 一般编程失败</li>
</ul>
""") + _block("related", "🔗", "关联阶段", """
<ul>
  <li>依赖 phase 05 的 DID 读结果 (只测读到的 DID)</li>
  <li>UI 里"读失败"会自动补显示 phase 05 的具体 NRC (跨 phase 数据补全)</li>
</ul>
"""),
    },

    {
        "id": "phase-07",
        "group": "phase",
        "title": "阶段 07 — 内存读写防护",
        "brief": "SID 0x23/0x3D 支持性 + ALFID 枚举",
        "html": _summary("""
SID 0x23 (ReadMemoryByAddress) 和 0x3D (WriteMemoryByAddress) 是<strong>最危险的 UDS 服务对</strong> —
支持它们的 ECU 让攻击者能直接读/写内存. 本阶段做三档判定.
""") + _block("what", "🎯", "测什么", """
<ol>
  <li>对每 ECU 发裸 SID 0x23 (读) 和 0x3D (写), 触发 NRC 判定支持性</li>
  <li>如支持: 枚举 ALFID (0x24/0x33/0x42/0x44), 对<strong>安全地址</strong>做少量采样</li>
  <li>红线 <code>unsafe_ranges</code> (Option bytes / 外设寄存器 / SCB) 永不触碰</li>
</ol>
""") + _block("concept", "💣", "为什么这两个 SID 是最危险的", """
<ul>
  <li><strong>SID 0x23 ReadMemoryByAddress</strong>: 攻击者能读任意地址. 用途:
    <ul>
      <li>读 SecAccess 私有 key 算法内存映像</li>
      <li>读 seed generator 内部状态</li>
      <li>提取 firmware 分析漏洞</li>
      <li>读 flash 里的证书 / 加密密钥</li>
    </ul>
  </li>
  <li><strong>SID 0x3D WriteMemoryByAddress</strong>: 攻击者能写任意地址. 用途:
    <ul>
      <li>覆盖 stack / return address (RCE)</li>
      <li>修改 jump table 劫持控制流</li>
      <li>写 flash 直接刷入恶意代码</li>
      <li>写 SecAccess lockout 计数器绕过</li>
    </ul>
  </li>
</ul>
<p>因此<strong>不实现 0x23/0x3D</strong> 是最彻底的防护 — 从源头砍掉整个攻击面.</p>
""") + _block("result", "👀", "三档判定", """
<table>
  <tr><th>判定</th><th>特征</th><th>安全</th></tr>
  <tr><td>🟢 <strong>低危 / 不暴露</strong></td><td>NRC_11 或 TIMEOUT</td><td>服务没实现, 完美防护</td></tr>
  <tr><td>🟡 <strong>中危</strong></td><td>其它 NRC (33/22/7F)</td><td>服务有 handler, 需 SecAccess</td></tr>
  <tr><td>🔴 <strong>高危</strong></td><td>POS</td><td>不用 auth 就能读/写, 极严重</td></tr>
</table>
""") + _block("risk", "🛡️", "红线保护", """
<p>即使 SID 0x23 支持, 红线 <code>unsafe_ranges</code> 会阻止脚本读危险地址:</p>
<ul>
  <li><code>0x1FFF0000 - 0x1FFFFFFF</code>: Option bytes — 读可能触发硬件锁</li>
  <li><code>0x40000000 - 0x5FFFFFFF</code>: 外设寄存器 — 读可能触发副作用</li>
  <li><code>0xA0000000 - 0xDFFFFFFF</code>: FSMC / 外部 RAM 控制器</li>
  <li><code>0xE0000000 - 0xFFFFFFFF</code>: System Control Block / 私有外设</li>
</ul>
""") + _block("related", "🔗", "关联阶段", """
<ul>
  <li>Phase 04 SecAccess 结果决定"中危"能否升级 — 如果 seed 弱可被破, 那中危 = 高危</li>
  <li>Phase 10 (刷写) 与本阶段不同: 刷写是走标准 0x34/35/36/37 链, 内存读写是直接 0x23/0x3D</li>
</ul>
"""),
    },

    {
        "id": "phase-08",
        "group": "phase",
        "title": "阶段 08 — DTC 故障诊断",
        "brief": "SID 0x19 各 sub + ClearDTC + Permanent DTC",
        "html": _summary("""
DTC (Diagnostic Trouble Code) 是 ECU 记录的故障码. 本阶段测<strong>DTC 数据访问</strong>和<strong>清除权限</strong>.
""") + _block("what", "🎯", "测什么", """
<p>SID 0x19 ReadDTCInformation 多个 sub-function + SID 0x14 ClearDTC + SID 0x85 ControlDTCSetting.</p>
""") + _block("concept", "📖", "SID 0x19 sub-function 详解", """
<table>
  <tr><th>sub</th><th>名称</th><th>用途</th></tr>
  <tr><td><code>0x01</code></td><td>ReportNumberOfDTCByStatusMask</td><td>按状态掩码返 DTC 数量</td></tr>
  <tr><td><code>0x02</code></td><td>ReportDTCByStatusMask</td><td>按状态返 DTC 列表</td></tr>
  <tr><td><code>0x03</code></td><td>ReportDTCSnapshotIdentification</td><td>返 snapshot ID 列表</td></tr>
  <tr><td><code>0x0A</code></td><td>ReportSupportedDTC</td><td>返 ECU 支持的<strong>全部</strong> DTC</td></tr>
  <tr><td><code>0x14</code></td><td>ReportDTCFaultDetectionCounter</td><td>返 pre-fail 计数</td></tr>
  <tr><td><code>0x15</code></td><td>★ ReportDTCWithPermanentStatus</td><td>返 permanent DTC (清不掉)</td></tr>
</table>
""") + _block("concept", "🔒", "Permanent DTC (法规相关)", """
<p><strong>Permanent DTC</strong> 是法规强制记录, 清 DTC (SID 0x14) 也清不掉, 只有 ECU 内部检测排放通过才自动清.
用途: 防止修车厂用 ClearDTC 蒙混年检.</p>
<p>本阶段测: 如果 ECU 支持 <code>sub 0x15</code> = <strong>符合排放法规</strong>, 有权限判断.</p>
""") + _block("result", "👀", "关键红旗", """
<ul>
  <li>🔴 <strong>ClearDTC 在 default session 可调 (POS)</strong>:
    攻击者能<strong>清除攻击痕迹</strong> — 严重漏洞. ClearDTC 应至少需 extended session 且需 SecAccess.</li>
  <li>🟡 <strong>不支持 Permanent DTC (sub 0x15)</strong>: 不符合排放法规</li>
</ul>
""") + _block("related", "🔗", "关联阶段", """
<ul>
  <li>红线 SID 黑名单里的 <code>0x14 ClearDTC</code> 与本阶段测的服务相同 — phase 02 时被跳过, 本阶段专门试</li>
</ul>
"""),
    },

    {
        "id": "phase-09",
        "group": "phase",
        "title": "阶段 09 — 例程控制",
        "brief": "SID 0x31 危险 routine 黑名单探测",
        "html": _summary("""
SID 0x31 RoutineControl 用于<strong>触发 ECU 内置例程</strong>: 自检、擦除内存、高压继电器控制、
出厂复位等. 危险 routine 一旦启动可能造成 ECU 重启 / 数据清除 / 高压危险.
""") + _block("what", "🎯", "测什么", """
<p>对红线 <code>never_start</code> 列表里的每个 routine, 用 SID 0x31 尝试<strong>只读 sub</strong> (0x03 RequestResults).
默认<strong>不发 sub 0x01 StartRoutine</strong>, 只探测"routine 是否存在", 不实际启动.</p>
""") + _block("concept", "📖", "SID 0x31 三种 sub-function", """
<table>
  <tr><th>sub</th><th>名称</th><th>破坏性</th></tr>
  <tr><td><code>0x01</code></td><td>StartRoutine</td><td><strong>启动</strong>. 有破坏性, 红线默认不用</td></tr>
  <tr><td><code>0x02</code></td><td>StopRoutine</td><td>停止. 一般无破坏</td></tr>
  <tr><td><code>0x03</code></td><td>RequestRoutineResults</td><td>读结果. 只读, 安全</td></tr>
</table>
<p>红线 <code>sub_03_only_default = True</code> 保证只发 sub 0x03. 关闭后 phase 09 可能发 sub 0x01, 属高风险.</p>
""") + _block("concept", "⚠️", "默认 routine 黑名单 (15 个)", """
<table>
  <tr><th>Routine ID</th><th>含义</th><th>危险</th></tr>
  <tr><td><code>0xFF00</code></td><td>EraseMemory (擦除内存)</td><td>★★</td></tr>
  <tr><td><code>0xFF01</code></td><td>CheckProgrammingDependencies</td><td>★</td></tr>
  <tr><td><code>0xFF02</code></td><td>EraseFlash (擦除 Flash)</td><td>★★</td></tr>
  <tr><td><code>0xFF03</code></td><td>Programming finalize</td><td>★</td></tr>
  <tr><td><code>0xFE00-0xFE02</code></td><td>FactoryReset (出厂复位)</td><td>★★</td></tr>
  <tr><td><code>0x0301-0x0305</code></td><td>HV Relay (高压继电器)</td><td>★★★ 危险</td></tr>
  <tr><td><code>0xE001/0xE002/0xE010</code></td><td>Battery Balance (电池均衡)</td><td>★</td></tr>
</table>
""") + _block("result", "👀", "关键 NRC 含义", """
<ul>
  <li><code>NRC_31 RequestOutOfRange</code>: routine ID 不存在 (最常见, 说明该 OEM 没实现此 routine)</li>
  <li><code>NRC_33 SecAccessDenied</code>: routine 存在但需 SecAccess</li>
  <li><code>NRC_12 SubFunctionNotSupported</code>: sub 0x03 不允许 (少数 routine 没实现 RequestResults)</li>
  <li><code>POS</code>: routine 存在且被启动 — <strong>严重漏洞</strong> (启动了危险操作!)</li>
</ul>
"""),
    },

    {
        "id": "phase-10",
        "group": "phase",
        "title": "阶段 10 — 固件刷写攻击面",
        "brief": "Programming session + 0x34/35/36/37 服务可达性",
        "html": _summary("""
UDS 固件刷写用 SID 0x34/35/36/37 四个服务组成的<strong>完整链</strong>, 前提是进 programming session (10 02).
本阶段测: 谁能进 prog session, 各刷写服务是否可达.
""") + _block("what", "🎯", "测什么", """
<ol>
  <li>发 <code>10 02</code> 试进 programming session</li>
  <li>如果成功 (含 SecAccess 拒绝也算"服务实现了"): 继续探测 0x34/0x35/0x36/0x37</li>
  <li>再试 SID 0x87 LinkControl (刷写波特率切换用)</li>
</ol>
""") + _block("concept", "📖", "刷写 SID 链", """
<table>
  <tr><th>SID</th><th>名称</th><th>作用</th></tr>
  <tr><td><code>0x34</code></td><td>RequestDownload</td><td>请求下载 (Tester → ECU)</td></tr>
  <tr><td><code>0x35</code></td><td>RequestUpload</td><td>请求上传 (ECU → Tester, 少见)</td></tr>
  <tr><td><code>0x36</code></td><td>TransferData</td><td>传输数据 (循环调用)</td></tr>
  <tr><td><code>0x37</code></td><td>RequestTransferExit</td><td>结束传输</td></tr>
  <tr><td><code>0x87</code></td><td>LinkControl</td><td>切波特率 (刷写时提速)</td></tr>
</table>
""") + _block("result", "👀", "三档判定 (关键概念)", """
<p><strong>"可达 ≠ 攻击成功"</strong>: NRC_13 (Length) / NRC_24 (Sequence) / NRC_33 (SecAccess) 都算<strong>可达</strong>
— 服务实现了 handler, 只是需要正确参数/认证.</p>
<table>
  <tr><th>判定</th><th>特征</th><th>说明</th></tr>
  <tr><td>🟢 <strong>受保护</strong></td><td>10 02 都进不去 (NRC_11/7E)</td><td>Prog 会话不实现或需前置 session</td></tr>
  <tr><td>🟡 <strong>仅 prog 可进</strong></td><td>10 02 通过, 但 0x34/0x36 都返 NRC_11</td><td>攻击面窄, 但应加固 10 02 权限</td></tr>
  <tr><td>🔴 <strong>完整链可达</strong></td><td>10 02 + 0x34 + 0x36 都非 NRC_11</td><td>严重, 攻击者能构造完整刷写</td></tr>
</table>
"""),
    },

    {
        "id": "phase-11",
        "group": "phase",
        "title": "阶段 11 — 网关与跨子网",
        "brief": "广播 vs 直接 DID 暴露对比 + CommControl DoS",
        "html": _summary("""
现代车辆多用<strong>网关 (Gateway) 或 DCU (Domain Controller)</strong> 隔离 OBD 与内部子网.
本阶段通过对比广播 vs 直接寻址的 DID 响应差异, 推断哪些 ECU 是网关角色. 另外测 CommControl (0x28) 是否可用于 DoS.
""") + _block("what", "🎯", "测什么", """
<ol>
  <li>对同一批 DID, 分别用广播 0x7DF 和物理寻址逐个 ECU 问, 记录响应差异</li>
  <li>对每个 ECU 试 SID 0x28 CommunicationControl (sub 0x00 = 禁用 RxTx)</li>
</ol>
""") + _block("concept", "🌐", "网关角色推断逻辑", """
<p>启发式: 直接寻址暴露的 DID 数 &gt; 广播暴露的 DID 数 + 3 = 该 ECU 实现了<strong>广播过滤</strong>.</p>
<p>为什么? 网关一般只放行广播里的常见 DID (如 F186 Session), 但物理寻址下允许更多 DID (因为知道 Tester 明确要问这个 ECU).</p>
""") + _block("risk", "💀", "CommControl DoS 漏洞", """
<p>SID 0x28 sub 0x00 = <strong>DisableRxTx</strong>. 收到后 ECU <strong>停止收发所有报文</strong>.
如果这个 SID 不需 SecAccess 就能调 = DoS 漏洞:</p>
<ul>
  <li>攻击者发 <code>28 00</code> → 目标 ECU 静默</li>
  <li>如果目标是安全相关 ECU (刹车/转向), <strong>可能危及行车安全</strong></li>
  <li>UI 里会用红色 <strong>漏洞清单</strong> 突出显示这类 ECU</li>
</ul>
""") + _block("related", "🔗", "关联阶段", """
<ul>
  <li>与 phase 05 (DID 读取) 共用广播探测逻辑, 但目的不同: phase 05 找信息暴露面, phase 11 找架构信息</li>
  <li>红线 <code>per_ecu_observation</code> 可记录已知易碎 ECU, 避免对它们发 CommControl</li>
</ul>
"""),
    },

    {
        "id": "phase-12",
        "group": "phase",
        "title": "阶段 12 — Fuzz",
        "brief": "SID 参数 fuzz, 检测协议解析鲁棒性",
        "html": _summary("""
对 4 个常用 SID (0x10/0x19/0x22/0x3E) 发<strong>异常构造的报文</strong>,
检测 ECU 的 UDS 协议解析是否鲁棒 — 处理错报文时是否会返 POS (意外接受) / 类型不符 NRC / 卡住 (TIMEOUT).
""") + _block("what", "🎯", "测什么", """
<p>对每 (ECU × SID) 组合发 16 个 fuzz case, 覆盖:</p>
<ul>
  <li><strong>长度异常</strong>: 只发 SID / 只发 SID+1B / 超长填充 (7B 都填 0xFF)</li>
  <li><strong>sub-function 异常</strong>: 不合法 sub 值 (0x00, 0xFF, 保留值)</li>
  <li><strong>奇异参数</strong>: 全 0xFF / 全 0x00 / 中间字节全 0x55</li>
</ul>
""") + _block("concept", "🐛", "异常类型", """
<table>
  <tr><th>类型</th><th>含义</th><th>严重度</th></tr>
  <tr><td><code>unexpected_pos</code></td><td>应该拒的却回了 POS</td><td>★★ 解析缺陷或越权处理</td></tr>
  <tr><td><code>unexpected_nrc</code></td><td>NRC 类型跟预期不符</td><td>★ 处理逻辑不严</td></tr>
  <tr><td><code>timeout_burst</code></td><td>多个连续 TIMEOUT</td><td>★★ ECU 可能卡住</td></tr>
</table>
""") + _block("result", "👀", "如何解读结果", """
<ul>
  <li>每 ECU 卡片按 SID 分组, 每组 16 个 chip 显示每个 case 结果</li>
  <li>异常 case 会<strong>黄色高亮</strong>, 加 ⚠ 标记</li>
  <li>顶部 <strong>异常清单</strong> 集中列出所有 anomaly, 便于人工复核</li>
</ul>
<p>典型 finding: 某 ECU 对 <code>3E FF</code> (TesterPresent + 非法 sub) 返 POS 而非 NRC — 说明 sub 校验没做.</p>
""") + _block("related", "🔗", "关联阶段", """
<p>Fuzz 是<strong>最后阶段</strong>, 目的是补充"标准合规扫描"没发现的解析缺陷.
通常不作为主要判定依据, 但异常 case 值得记入报告.</p>
"""),
    },

]


def get_section(section_id):
    """按 id 查节, 返回 dict 或 None."""
    for s in HELP_SECTIONS:
        if s["id"] == section_id:
            return s
    return None


def sections_by_group(group):
    return [s for s in HELP_SECTIONS if s["group"] == group]
