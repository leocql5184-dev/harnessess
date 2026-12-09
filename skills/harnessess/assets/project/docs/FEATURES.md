# 上线功能清单

每个可以独立交付的功能占一行。按 ID 查询当前承诺、真实开关和验收入口。

<!-- harness-features -->
| ID | 功能 | 状态 | 验收脚本 | 开启时的结果 | 关闭时的结果 |
| --- | --- | --- | --- | --- | --- |
<!-- /harness-features -->

功能交付记录的 features 数组列出本次功能 ID。使用 feature 或 enhancement 标签的 PR 或关联 issue 在 CI 中须有关联的功能交付记录。流水线也可显式运行 `python tools/check_delivery.py ci --base <提交> --require feature`。

其他文档需要明确声明“这个功能当前已上线”时，在 README 或 docs 下的 Markdown 正文单独写一行 `<!-- released-feature: export -->`，将 export 换成功能 ID。范围审查也会核对这些显式声明。示例代码围栏中的标记不会触发核对。

开发时登记为 `development`，发布用配置设为 false，在应用的真实入口读取同名布尔值。上线时在同一次变更把状态改为 `released`、将发布配置设为 true。暂停上线时同步改回开发状态，永久下线标记 `retired` 并关闭或移除开关。保存原行为验收与修复记录。

配置见[比对设置](../tools/feature-audit.json)。sources 指向应用实际使用的布尔值文件，默认读取[项目功能开关](../config/feature-gates.json)。已有原生配置可将布尔映射单独导出为共享配置，并让应用与检查器读取同一来源。enabled 使用 JSON 布尔值，关闭后检查结果显示 skipped。重构时盘点已有页面、命令、API、任务和发布记录，接好开关后将 inventory 从 pending 改为 reviewed。确实没有已发布功能时可以保留空表。

Python 项目可使用随项目安装的 feature_registry.gate_values 读发布配置，按功能 ID 分支。其他语言直接用本项目的配置加载器读取同一 JSON。页面、API 和后台任务都接到同一判断。开发配置可局部开启，清单比对使用准备发布的配置。

验收脚本使用仓库相对路径。行为测试用配置中的 runner 启动同一个脚本，传入功能 ID，工作目录为项目根。环境变量 `HARNESS_GATE_SNAPSHOT` 指向临时 JSON 配置，只调整被测功能。脚本把该配置注入隔离的应用实例，调用与用户相同的入口并输出观察结果。两种状态的预期各占一整行，必须不同。脚本直接读取布尔值并打印开关状态无法证明功能已接通。

提交前运行 `python tools/verify_behavior.py run`。文档审查和 CI 通过 `python tools/scan_docs.py --repo-root . --ci` 核对上线清单，文档扫描不会执行项目的验收脚本。
