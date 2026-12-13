# 可视化验收交付

从承诺的用户入口实际操作，保存能复核该次输入、反馈和最终结果的原件。每项验收从下表选适用的形式。能从单步结果看清承诺时交真实截图，证明发生变化时交前后对照。需要核对多个动作的顺序或中间反馈时，录到最终结果可见。保存要再读，导出要打开文件，发送要核对接收端。静态布局可提交实际截图。

| ID | 允许的形式 | 验收人打开后能核实什么 |
| --- | --- | --- |
| recording | 1. 真实操作录屏 | MP4、WebM 或实录 GIF 显示操作前、操作与完成后的业务结果。 |
| screenshot | 2. 真实截图、前后对照或连续截图 | 实际界面、相同条件下的布局或权限差异。 |
| terminal-session | 3. 真实终端录屏或可复跑的终端会话及原始日志 | 完整命令、参数、工作目录、标准输出、标准错误、退出码。 |
| http-exchange | 4. 真实请求与响应 | 方法、路径、关键参数、响应状态与正文，可用脱敏 HAR。 |
| automation-trace | 5. 可回放的自动化操作轨迹 | 用回放器检查真实操作及其页面、网络与错误。 |
| product-output | 6. 实际生成的交付物 | 打开本次产生的文件，按测试对象检查内容。 |
| state-readback | 7. 状态回读、前后快照或实际差异 | 同一对象的操作前后数据，持久化功能从新会话读取。 |
| event-chain | 8. 运行日志、事件链和第三方回执 | 用同一请求或任务 ID 追到最终落点。 |
| comparison | 9. 同一输入的前后、开关两态或成功失败对照 | 对照引用两份原始证据，并记录相同输入。 |
| performance | 10. 实测性能记录 | 原始样本、单位、负载与复跑方法。 |
| device-sample | 11. 真机、实物或音视频采样 | 设备、输入动作与现场响应或实际采样对应。 |
| live-environment | 12. 可亲自操作的验收环境 | 对应版本、真实可用的入口、测试数据、操作步骤及可观察的结果。 |

### 用 Computer Use 采集界面证据

验收界面时可以用 Computer Use 操作用户实际使用的应用。在对应版本、窗口和项目中，从用户入口执行任务，观察操作前的状态、用户动作以及可见结果。使用测试数据，只采集该窗口所需区域。截图能证明菜单中有哪些选项；要证明选中后生效，还要完成操作，必要时在下一轮或重新打开后读回结果。

沿用上表的证据类型。静态或单步结果保存原始截图（`screenshot`）。依赖操作过程的多步场景在操作前开始连续录屏（`recording`），在最终反馈出现后停止；Computer Use 只提供截图时，可配合真实录屏器。若保存了可回放的原生操作轨迹，可另外附 `automation-trace`。在 `proof.json` 的 `source` 记录 Computer Use、目标应用和本次运行标识，`recorder` 填实际截图或录屏工具，`entry`、`action`、`observed` 填写入口、操作和所见结果。能打开文件或调用底层函数，不能证明用户看到了预期界面。目标窗口不可访问、关键环节未拍到或结果不符时，如实保留失败原件或记为待验收。

### 选择证据与复用审查

日常修改完成后按场景执行增量验收。用户点名验收时，运行 `python tools/review_gates.py run --feature ID` 重测该功能所有场景。完整 docs-review 在有执行授权时运行 `python tools/review_gates.py run --full`，普通只读扫描不触发实测。展示本轮 `.harnessess/evidence/index.html` 和能直接核实结果的真实日志、请求、截图或录屏。让用户无需相信文字结论也能独立判断。禁止用绘图、离屏渲染、模拟界面、单独的通过标志或历史原件冒充本轮操作。每个场景只保留最新一组当前结果，待验、失败、中断如实报告。

日常开发先跑回归脚本。UI 功能登记中，单步结果写 `surface: ui`、`interaction: single-step`；静态布局仍可用 `static`。只验可见状态时可以交一张截图，验前后变化时两张在相同条件下采集。交付场景需要前后对照时，在规格场景或收据的 evidence 规则写 `comparison: true`。在该场景的 acceptance_artifacts 原件分别标记 `phase: before` 和 `phase: after`，并记录对应观察；两份原件的摘要须不同。若顺序、中间反馈或跨步骤状态是验收条件，用 `ui-flow` 或 `interaction: multi-step` 并录下完整过程。未分类的旧交互仍要求录屏。涉及开关时继续分别验证 on、off。轨迹中的环境准备和自动读回可分别标记为 role=setup 和 role=readback。两次实际用户操作仍须按多步登记。

候选需要对原件做确定性判断时，可在功能登记写 `artifact_assertion` 为项目验收脚本的相对路径。采集器用探针的同一解释器执行该脚本，依次传入功能 ID、on 或 off、附件目录。脚本须打开当态每份外部原件，按业务预期断言结果，输出单个 JSON 对象，包含 observed（登记的当态结果原文）和 files（当态附件文件名到 SHA-256 的映射）。脚本失败阻止交付。需要额外视觉判断时仍登记 model_check。没有独立脚本覆盖的原件继续待审。日常 docs-review 用脚本检查指纹、正式回执和判据，不重新派发已通过的同版、同目标、同方法及同一批原件的复核；变化、缺件、失败或待审均不能算通过。新的代码改动由回归脚本另行验证。

### 清理临时验收产物

正式证据仍在交付记录里保留。录屏帧、试截屏、日志和模型草稿可以写到工作流分配的临时文件。运行 `python tools/scan_docs.py --repo-root . --allocate-work TASK model-draft`，将输出写到返回的 file。支持 frame、screenshot、recording、log、model-draft 和 test-result。正式使用的附件先复制到正式证据目录并登记；未关闭的问题或外部工单仍需用到的材料应保留在正式目录，或让任务保持开放。任务真正结束后运行 `python tools/scan_docs.py --repo-root . --finish-work TASK` 封存临时文件摘要。工作流不会接管已存在的文件。

使用 `$docs-review cleanup` 或 `python tools/scan_docs.py --repo-root . --cleanup preview` 查看逐项决定；明确要求执行时用 `--cleanup apply`。执行会重新核对任务、文件身份、内容和项目内引用。未登记、未结束、已变化、仍有引用或无法核对的文件保留。临时文件使用独立的 Git 忽略目录，正式交付、测试夹具、历史文件和用户文件不进入清理范围。只读扫描和 CI 不删除文件。会检查 docs 内 ZIP 和 Office 文档中的文本引用。加密、嵌套、超限、无法解析的归档或链接文档可能隐藏引用，遇到这些情况时保留候选文件。

### 采集与审读

CLI 在功能登记里指定 entry_programs。采集器在产品子进程的 stdout/stderr 中检查两态各自的预期文本；当探针的总结与原始措辞不同时，在登记中提供 cli_contains.on 和 cli_contains.off。会话保留命令和两个输出流。HTTP 使用 http.server 和 on/off 的响应断言，采集器发请求并保留双方记录。Python 函数入口支持限定模块名的返回值回读。运行环境使用可公开的测试数据；请求凭据和私有业务内容应在测试准备阶段排除。

其他实物在每个开关状态的 HARNESS_EVIDENCE_DIR 下保存原件和 proof.json。该文件是数组，每项提供 kind、file（同目录文件名）、source（采集工具及运行标识）、entry（与登记入口一致）、action、observed。按类型另填录屏/截图的 recorder、终端的 command、请求的 request、操作轨迹的 replay、交付物的 open_with、回读的 object_id、事件的 correlation_id、对照的 input/before/after（指向两份原件）、性能的 workload/unit/replay、实物采样的 device、环境的 version/fixture/replay。可操作环境的原件可以是包含精确地址、步骤与测试数据的启动说明，验收人应实际进入该版本复跑。

~~~json
[{"kind":"recording","file":"save.webm","source":"浏览器验收会话 run-42","entry":"编辑页的保存按钮","action":"输入订单备注，点击保存并刷新","observed":"刷新后订单 42 显示同一备注","recorder":"浏览器录制器"}]
~~~

采集器为外部原件绑定开关状态、登记入口、版本和内容摘要。候选包给出 model_requests。独立复核者打开每一份原件，对照判据，在 model_review.inspected 中为每个附件文件名填写具体观察。无法确认的留在待审状态。文件能解码、画面发生变化或测试打印通过，都不足以确认业务语义。

### 交付和复跑

在项目根运行 `python tools/review_gates.py activate` 更新当前激活清单，`python tools/scan_docs.py --repo-root . --ci` 检查登记及证据。将本次变更的实际原件或可复查的会话一并交付。旧部署记录保留当时附件，历史摘要不得用于本次验收。将结果排成 SVG、逐帧绘制文字或只截取测试结论不符合以上任何一项。

命令会话可用 `python tools/verify_behavior.py replay-session <会话.json>` 查看每步命令、输出和退出码。公开会话将本机账户目录替换为 <HOME>。要重新执行验收，从功能清单使用对应的 capture 命令。

单次交付的 check_delivery.py verify 将本次执行的原始回归会话写入 .harnessess/deliveries。手工场景与交互功能在交付记录的 acceptance_artifacts 中按场景 ID 提供原件数组，file 使用仓库相对路径，entry 对应规格入口，另填 sha256、implementer（记录级）及 review.by、review.digest、review.observed。独立审查者核对同一份原件。脚本验收和手工原件均可按记录复验。


## 独立执行入口

普通 scan_docs 只读。已授权的动态审查在项目根运行 `python tools/review_gates.py run`。独立安装也可执行 `python scripts/review_gates.py --root <项目路径> run`。这一步会运行受审项目的代码，只用于可信项目。

常驻功能在功能登记中写 `"gate": false`，仅验证正常结果 on，不合成关闭状态。可切换功能分别核实开启和关闭的行为，检查所有入口及后台副作用。仅在证据对应同一版本、操作、配置和结果时复用。激活记录与实际发布分开保留。

在 `tools/feature-catalog.json` 的可切换条目登记 mutations，指定 file、唯一匹配的 find、各 cases 的 replace、state 和 diagnostic。仅在隔离副本执行。输入变化后自动检查，也可在发现疑点时用 `python tools/review_gates.py mutate --feature ID` 强制执行。新增入口时同步更新探针、inputs 和适用的绕过用例。检查工具只覆盖已登记且有断言的路径。
