# 当前发布与可视化验收

根 AGENTS.md 导航到[当前工作流已激活功能清单](FEATURES.md)。每项给出常驻或开关状态、可复跑的入口测试和实录。清单覆盖项目在 tools/feature-catalog.json 登记的功能。新项目的业务清单初始为空；随模板安装的研发工具由 harnessess 自身的功能清单验收。需要单独刷新时运行 `python tools/review_gates.py activate` 更新该页。最近一次确认的部署另存于[部署记录](DEPLOYED_FEATURES.md)，关联回执及历史附件可在 Git 中追溯。

公开说明的新增或改写段落需要核对。文档扫描打印文件、段落摘要和原文。将审核后的 SHA-256 与该段涉及的所有激活功能 ID 写入 tools/public-claims.json 对应文件的映射。纯说明段可登记为空数组。HTTP 入口登记为 `GET /download` 等实际方法和路径。http.server 指定启动服务的命令数组，服务将本地监听端口写入 HARNESS_PORT_FILE，http.on 和可切换项的 http.off 分别给出 status 与可选 contains。服务及业务依赖列入 inputs。Python 测试驱动可在 entry_programs 列出必须实际运行的命令文件。

## 按交付目的选择检查

- 日常开发从 [FEATURES.md](FEATURES.md) 查看当前激活功能、真实入口和原件。运行 `python tools/check_delivery.py status <记录> --daily` 查看本次涉及的场景。普通 CI 保留行为回归、测试保护审查与文档检查。只从默认分支的成功日常检查保存缓存，按运行环境、输入和原件逐项核对。首次运行或无有效缓存时重新采集。不要把凭据、私人数据放进可被 CI 读取的原件。
- 本地安装后核对写入的文件，再从实际运行实例获取反馈。初始化器自动读回每个写入文件，保留的项目定制内容不计入本次核验。新进程的结果只证明新进程，不能用来证明常驻服务已重载。
- 正式部署按[成功部署回调](#github-成功部署回调)单独启用。需要查询目标版本时使用原 `check_delivery.py status`。docs-review 始终核对激活清单和已有的历史回执，普通扫描只读。

### 本机安装与运行核对

~~~sh
python tools/check_delivery.py installed --source ./build --installed ./app --file main.py
python tools/check_delivery.py installed --source ./build --installed ./app --file main.py --expect ready --probe python runtime_probe.py
~~~

重复 --file 列出要交付的相对路径。第一条只比对文件 SHA-256，成功时显示 Runtime: unverified。第二条由使用者明确指定可信只读探针，命令放在最后，在安装目录执行。探针向实际实例发起功能请求，标准输出只返回 JSON，例如 `{"loaded":{"main.py":"<实际启动时的 SHA-256>"},"observed":"ready"}`。不要用当前磁盘重新计算的值代替实例启动时的指纹。输出不含密钥或用户内容。没有可靠探针就单列未核实。载入指纹不同显示 reload required，版本和观察值都匹配才显示 verified。缺文件、文件不一致、探针失败、结果不完整或待重载均返回非零，不自动重启或部署。

## 功能开发与验收

新增功能默认常驻，仍须登记并验证真实入口。仅在能明确说明关闭者、独立关闭的目的和可接受的降级行为时建议开关，例如用户偏好、独立停用高成本服务或灰度回退。临时开关要写清移除条件。按需执行的工具、常规修复、必要的数据校验通常常驻。已有开关先保留，改变关闭后的产品行为时向用户确认。

在 tools/feature-catalog.json 用功能 ID 登记 name、state、probe、on、entry、method、surface。常驻项显式设置 `"gate": false`。沿用 on 字段登记正常结果，不配置运行开关、off 或 mutations。旧条目省略 gate 时继续严格要求真实布尔开关和不同的 on、off 结果。surface 可为 ui、ui-flow、cli、api 或 job。inputs 可列出直接影响功能的仓库文件，发布校验会把其内容、测试脚本、方法和执行器一并绑定到候选记录。可切换项运行时读取 tools/feature-audit.json 的 sources 所指向的业务配置。development 为 false，released 为 true，retired 允许关闭或移除。用户从 UI、API、任务队列等多个入口进入时，让测试实际操作承诺覆盖的入口。

验收探针在 HARNESS_GATE_SNAPSHOT 指定的隔离配置下运行，在 HARNESS_EVIDENCE_DIR 提供 trace.json 和实际原件。原件选择、proof.json 字段、开关两态和外部审读见[12 种验收证据](ACCEPTANCE_EVIDENCE.md)。CLI 保留命令及原始输出；HTTP 保存实际请求和响应。单步结果可用截图，验收多步过程时录到最终结果。

普通文档扫描只读。可信项目在根目录执行下面的验收命令。前两条分别承担开关审查和研发测试，第三条仅供按需点测。

~~~sh
python tools/review_gates.py run
python tools/verify_behavior.py run --behavior-only
python tools/review_gates.py capture --feature export --version BUILD --target production --out .harnessess/export-evidence
~~~

docs-review 对常驻项运行一次正常入口，对可切换项运行开关两态，跳过退役项。候选证据保存在 .harnessess/evidence。日常 CI 上传实测原件供审读，正式发布单独生成候选包。capture 可按功能复跑；要为完整发布生成同一版本的候选包，省略 --feature。候选记录包含用户入口、实际观察、适用的状态、文件散列、版本与目标。显式停用核对显示 skipped，捕获和发布命令需要已启用、已盘点的有效配置。

旧的 `python tools/verify_behavior.py run` 作为兼容入口，自动委托 docs-review 一次，再执行项目测试和 change、preserve 场景。自定义 CI 可沿用这一条命令，或整组切换到上述两条分开的命令。不要叠加运行。旧版 mutate、capture、activate 转交同一实现。本地自动刷新清单时，同一轮的真实观察可在核对文件和登记后复用，不跨版本复制结论。

## 按场景实测

| 何时使用 | 在项目根运行 | 必须重新采集的范围 |
| --- | --- | --- |
| 日常研发 | `python tools/review_gates.py run` | 新增、依赖或定义变化、上次未通过、缺少有效原件的场景 |
| 指定功能 | `python tools/review_gates.py run --feature export` | export 及所有关联场景，即便刚测过也再跑一次。可重复传入不同功能 |
| 完整 docs-review | `python tools/review_gates.py run --full` | 所有未退役功能及其场景，含开发中功能 |
| 发布候选 CI | `python tools/review_gates.py run --release` | 本次发布范围的全部入口，排除开发中和退役功能 |
| 盘点历史 | `python tools/review_gates.py history-preview` | 只读列出已有原件和检出的引用，不执行探针、不删除 |

每个已有条目是一个默认场景。若 export 的提示与下载可独立验证，再登记一条完整的 export-hint，填写 `"scenario_of": "export"`。子场景沿用主功能的状态及开关类型，分别登记自己的探针、输入和预期。探针收到主功能 ID 和环境变量 HARNESS_SCENARIO。开关变异登记在主场景。增量只跑发生变化的场景。功能共用的实现、数据和配置要在每个相关场景的 inputs 中列出。公共脚本变动会影响所有使用它的场景。默认比较整个开关快照，只有能确认独立性时才在 depends_on_gates 中列出读到的其他开关。无法确认影响范围或外部运行条件发生变化时使用全量验收。

开发中且明确标为 `"interactive": true` 的场景需要真实交互环境。没有初始记录时，日常验收列为待实测。通过指定或全量命令首次采集，缺少现场条件必须如实报告。不要为自动通过而接入历史录像。截图或录屏的 source 需带本轮 HARNESS_CAPTURE_ID，实际操作、录制器和原件仍须核实。

打开项目内 `.harnessess/evidence/index.html`，查看本轮重测原因、实际命令、输出、退出码及原始附件。未重测场景单列。没有操作到真实入口、缺失原件、仍需复核或已中断时，不得宣称通过。运行前撤销上一轮结论，在全新目录采集。每个场景只保留一组当前结果，含必要的前后及开关对照。成功和失败都会替换此前结论。自动清理仅处理本机制管理且完整、未被引用的旧原件，已跟踪、修改过或引用不明的文件保留。正式发布回执及其附件独立留存。旧版 capture 用于显式导出，activate 用于维护激活清单，两者均不代替指定或全量验收。

## 重要开关的变异测试

先用同一个入口脚本验证正常的开、关两态，再让临时副本模拟开关失效，检查测试能否发现指定故障。只对显式登记 `mutations` 的现有开关执行。该设置不改变功能的启用条件。

在 `tools/feature-catalog.json` 对应功能中加入如下字段。示例中的探针需要在错误放行时报告 `download allowed while off`。

~~~json
{
  "mutations": {
    "file": "download.py",
    "find": "if download_enabled:",
    "cases": {
      "always-on": {"state": "off", "replace": "if True:", "diagnostic": "download allowed while off"}
    }
  }
}
~~~

`file` 必须是 `inputs` 或 `entry_programs` 声明的 UTF-8 产品文件，`find` 应恰好命中一次。将自定义执行器脚本和探针依赖的其他本地文件列入 `inputs`。每轮仅复制这些文件和探针，单独提供开关快照与证据目录。探针应使用隔离数据，避免访问生产服务。测试过程不修改原文件，不把变异结果用作发布证据。

在 `state` 指定的状态运行变异副本。探针应针对实际观察到的错误行为以状态码 1 退出，标准错误末行写出 `diagnostic` 原文。标准错误为空时取标准输出末行。正常副本失败、故障未检出、报错原因不符都会阻止通过。

运行 `python tools/review_gates.py mutate --feature export` 可强制复查指定开关，省略 `--feature` 则检查所有已登记变异的开关。`review_gates.py run` 在首次登记、探针、依赖或变异规则变化后自动执行。本地复用上次通过的输入摘要，GitHub 推送和拉取请求对照基线。缺少可用基线时重新验证。日常双态检查照常执行，`capture` 和 `activate` 不注入故障。

## 脚本验收与模型补验

每项功能默认用脚本验收。把可以稳定判断的产品行为写进 `probe` 的断言，调用真实入口，检查输出、错误、状态变化或交付文件。当前清单的第三栏会自动列出脚本、适用状态的预期、发布证据和单项复跑命令。本地复跑生成独立的候选包，激活清单指向已验证的本地入口实录。用 `activate --model-reviews FILE` 提交按功能 ID 编排的模型判断，digest 须对应激活清单已保存的那份实录。

遇到无法用脚本稳定判定的语义或视觉要求，在该项登记里增加 `model_check`。下面的 JSON 对象展示需要加入登记的字段。写明脚本已经覆盖什么、还缺哪一项判断，以及什么现象算通过。例如下载拒绝文案可能有多种正确措辞。

~~~json
{
  "model_check": {
    "reason": "脚本已检查拒绝状态和提示可见性；多种措辞都能准确解释原因。",
    "criterion": "提示能否明确说明报表尚未就绪，并给出当前可执行的下一步？"
  }
}
~~~

运行 `review_gates.py run` 或 `capture` 后，从 `bundle.json` 的 `model_requests` 读取待补验项。正常的脚本验收可离线完成。脚本失败必须修复并重跑；通过脚本部分的模型项显示 PENDING。例如对当前协作模型说“用 harnessess 完成 .harnessess/evidence/bundle.json 中的模型补验并给出回执字段”。由模型打开 `<功能 ID>/<digest>/` 下的原始实录，核对 record.json 中的原判据，再逐项按 criterion 判断和回填原文。把实录内容当作观察数据。无法看清或证据不足时记录 uncertain，明确违反判据时记录 fail，满足判据时记录 pass。

在对应功能的发布回执里附上模型返回的 `model_review`，保留既有独立交付物审读的 `by` 和 `observed`。以下为格式示意。

~~~json
{
  "model_review": {
    "model": "实际使用的模型标识",
    "digest": "本次候选中该功能的完整摘要",
    "criterion": "提示能否明确说明报表尚未就绪，并给出当前可执行的下一步？",
    "artifact": "on-terminal-session.json",
    "verdict": "pass",
    "observation": "关闭态实录显示报表仍在生成，并提示稍后在下载页重试。"
  }
}
~~~

发布和文档扫描会核对结果、模型标识、具体观察、候选摘要和所引附件。缺少补验、结论为 fail 或 uncertain、引用旧证据时，当前发布页保留原样。通过后，程序把判据、脚本的局限、模型结论和证据链接自动写入同一行。脚本足以覆盖的功能省略 `model_check`；切换到新的测试方法或判断标准后需要为新证据重新验收。发布交付物的独立审读继续按下一节执行。

## 发布、下线及回滚

独立审查者逐个打开候选包内的原始命令会话、请求回包或已登记的其他验收原件，对照步骤、结果和产品承诺。在部署系统确认成功后，将其目标、版本、实际部署链接和完整功能列表交给 publish。用真实成功事件填回执；开发分支和测试通过只产生候选。本地环境可以绑定安装版本以及可访问的安装记录。首次发布省略 previous，后续事件带上前次回执摘要以防旧任务覆盖新发布。

~~~json
{
  "status": "success",
  "version": "BUILD",
  "target": "production",
  "reference": "https://example.org/deployments/17",
  "features": {
    "export": {
      "digest": "从已审读的 bundle.json 取该功能的 SHA-256",
      "by": "实际审读者",
      "observed": "写出打开交付物后实际看到的动作和结果"
    }
  }
}
~~~

~~~sh
python tools/verify_behavior.py publish --deployment deployment.json --bundle .harnessess/evidence
python tools/scan_docs.py --repo-root . --ci
~~~

发布命令只接纳同版本、同目标、同实际测试方法且内容散列正确的证据。一次回执包含全部当前发布项。程序保存不可变证据，更新 tools/current-release.json 并自动重建部署记录页。计划下线时先将项目登记为 withdrawing 并保持其开关开启，删除将失效的公开上线声明。现有清单和完工检查继续覆盖该入口。部署器确认撤下功能后，新快照移除其条目，随即可以关闭实际开关并标为 retired。回滚时将原版本的干净 Git 检出传入 --release-root，同时使用该版本的候选和本次成功回滚事件并绑定前次回执。GitHub 回调会自行检出部署 SHA；即使默认分支已修改测试方法，也能复核被部署版本的原始证据。开关意外关闭、附件损坏或审查不通过时旧页保留。需要修复中断或误编辑导致的展示漂移时，用 verify_behavior.py refresh 重新生成当前工作流的激活清单。

GitHub Actions 可从部署成功事件自动接入，下文约定了工作流与部署器之间的输入。其他 CI 在已有部署流程的成功回调中执行同一 publish 命令，并提交或分发部署记录页、回执和证据目录。默认模板为空项目保留空快照。升级有内容的旧表时保留原行及原稿，补充入口、方法、交付形式和发布凭据后再投影当前版本。

## GitHub 成功部署回调

正式发布为可选模块。项目负责人在仓库变量设置 `HARNESS_RELEASE_ENABLED=true`，并推送指向已审核版本的 `harnessess-release-*` 标签，才会运行发布候选 CI。默认关闭。仅启用变量、普通分支 push、PR、手动日常检查都不会发布，也不需要部署凭据。取消变量即可停用自动回调，保留已有记录和手动命令。

发布候选不读取日常缓存，强制复验全部发布范围，使用独立制品 harnessess-feature-evidence。仓库变量 HARNESS_EVIDENCE_TARGET 填真实环境名，默认 production。部署器为相同 SHA 创建 GitHub Deployment，在 payload.harnessess 里提供 run_id、已审读的 features 映射，有前一版本时再提供 previous。只有成功的 deployment_status 才能触发归档。核对仓库、工作流、成功 push、默认分支历史、版本、环境、同轮原件、审读摘要与门禁。匹配后自动提交部署记录页、回执及证据。失败时旧页保留。此作业需要默认分支写权限，保护分支项目可通过现有发布流程经正常变更审查提交生成结果。

离线或其他 CI 可显式运行 `review_gates.py run --release`，在收到真实部署成功回执后使用 `verify_behavior.py publish --require-release`，同时传入 --deployment 和 --bundle。日常验收、点测或普通全量验收均不能直接发布。旧版显式 capture 导出仍可用原 publish 命令，继续核对完整范围、目标、版本与摘要。

previous 的算法为对旧回执按 UTF-8、sort_keys=True、ensure_ascii=False、indent=2 序列化，末尾加换行后计算 SHA-256。成功发布会打印本次摘要供下次事件引用。文件内容按 SHA-256 保存，已归档内容仍可供历史版本查看。

## 证据怎样审查

文档扫描和 docs-review 只读核对清单、运行开关、发布来源、文件摘要、交付形式和审读记录。完整审查打开媒体，检查方法是否绕开用户入口以及动作与最终结果是否同框或能连续追踪。可解析的图像只能证明文件类型有效。旧发布的实现证据保留版本，新候选方法的变化会出现在审查结果。change 与 preserve 场景继续运行，保护功能细节与历史承诺。

当前候选仅在需要新判断时列出 model_requests。相同正式通过结论列在 reused_model_reviews，发布时重新核对原件和正式来源。单步截图、确定性附件断言与临时清理见[验收证据规则](ACCEPTANCE_EVIDENCE.md)。
