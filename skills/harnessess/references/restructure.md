# 从已有仓库接入持续研发

首次盘点会收集项目根目录中已识别的 Node、Go、Rust 和 Python 测试。嵌套模块及其他框架按项目实际命令补入映射。对已有套件显式提供 `commands` 时，保留已有命令顺序，追加经核实的新命令；先检查预览，再通过项目的 `verify_behavior.py run` 实跑。已发布的导航区块可自动升级，团队修改过的区块在 `compare_existing` 中提示比对。

基线盘点时挑出项目实际承诺的核心用户旅程，记下正式入口和可观察的结果。在第 5 步把它们写入原规格的 `entry`，在第 6 步用生成项目的行为检查实跑。已有定制测试套件时合并 `"require_entry": true`。仅能人工操作的入口记录步骤、实际观察和自动化缺口。

“用 harnessess 重构”授权在当前项目中整理知识与接入开发检查。根据已有证据自行归类和执行常规迁移。涉及公开文档 URL、外部消费者、互相冲突的产品承诺时，保留兼容入口或仅向用户核对会改变承诺的决定。

1. **确定基线。** 读仓库协作规则、README、目录、已有测试命令、CI 和锁文件。记录初始 Git 状态，保留未提交内容。先运行已有项目实际采用的测试、构建或最能说明当前行为的检查。记录已存在的失败和缺失依赖。
2. **盘点。** 在已安装的 harnessess 技能目录执行以下只读命令。路径可以包含空格。已有 GitHub 工作流或 GitHub origin 会自动识别；已确定新仓库使用 GitHub 时可指定 `--ci github`。

   ```shell
   python -B -X utf8 scripts/restructure.py "<项目根目录>"
   ```

3. **定归属。** 核对 JSON 的 `moves`，逐项阅读 `review` 中的旧资料。将真实需求归到 `docs/product-specs/`，技术取舍归到 `docs/design-docs/`，执行计划归到 `docs/exec-plans/active/` 或 `completed/`，外部材料归到 `docs/references/`。遇到同名文件，按主题或所属模块取名。已有权威页面时，把仍有效的内容和来源整合进去，并逐项核对旧页面的消费者。仓库首页、框架约定入口、内部链接已发布的文档、非 Markdown 资料和本应伴随源码的说明可留在原位，从标准入口链接。查阅项目自己的忽略规则、嵌套项目边界和未纳入自动盘点的格式；必要时用其原生方式整合。
4. **执行迁移。** 有修订时由代理在项目外写临时 UTF-8 JSON。用 `moves` 提供补充或修正归类，`keep` 列出需留在原地的候选文档，`commands` 使用项目已经验证的真实命令。例如：

   ```json
   {"moves":{"notes/login.md":"docs/product-specs/login.md"},"keep":["notes/demo.md"],"commands":[["python","-m","pytest"]]}
   ```

   带 `--map "<外部 JSON>"` 和 CI 参数重新预览。源代码、配置中的路径可能也是稳定业务 ID。代理逐处阅读 `path_literals`，将预览的文件名及位置对象复制到映射中的同名字段，为每个位置添加 `"action":"move"`（真实文件访问）或 `"action":"keep"`（协议值、历史数据、与本项目根无关的路径）。同一行的不同字面量按列区分。再用完全相同的参数预览并加 `--apply --expect <preview值>` 执行。无需补充时省略 `--map`。出现预览变化时重读受影响的差异。

   脚本会补导航、索引，重定位文档链接与资源路径。核对 `files`、`references_to_check` 和 `compare_existing`；用 Git 搜索旧路径、文件名和路径拼接，实际修好脚本、配置、发布站点和测试中的消费者，包括非 UTF-8 资料。保留有依据的历史引用和示例。对已有工具、CI、知识页有定制的，逐项合并缺失能力并运行。
5. **让下一次开发能接着做。** 沿新 `AGENTS.md` 补全架构入口、产品规格、技术依据和计划，迁入的旧稿核实后按项目规则填写状态与依据。用已有事实完成适用性标记。为已承诺且可自动验证的行为在规格里登记真实测试，将 `tools/harness-suite.json` 对接实际工程测试，覆盖多语言仓库里的各个相关模块。测试暂缺时记录具体缺口，只有确属立项阶段才声明 planning。让已有 CI 在正确的工作目录和依赖环境运行以下检查；GitHub 作业补齐项目自己的运行时、锁文件和服务，其他平台使用现有流水线的原生语法。子项目对接最外层的实际 CI 入口。无托管 CI 时把同一组命令接入项目本地开发入口与质量页。
重构预览报告中的 feature_inventory 表示上线功能盘点进度。对于已有代码的项目，按根 AGENTS.md 导航打开上线清单，逐一追踪已发布的页面、接口、后台任务或命令。将已有发布态接入真实布尔值并补齐开关两态的验收。核实零项也须留下依据。更新项目比对设置的 inventory 为 reviewed，复跑下面的检查。

6. **验收。** 运行 `python tools/check_harness.py --ready`、`python -X utf8 tools/scan_docs.py --repo-root . --ci`、`python tools/verify_behavior.py run`。有基线时再运行 `python tools/check_delivery.py ci --base <基线提交>` 和 `python tools/verify_behavior.py review --base <基线提交>`。复跑迁移前的真实测试或构建，核对结果、文件差异和保留的旧入口。再次预览，确认没有重复搬迁或重复写入。记录迁移结果、验证证据、无法验证的项目及交接入口。已有授权覆盖发布时再验证实际远端 CI。
