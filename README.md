# harnessess

开发本工具时从[项目协作入口](AGENTS.md)进入。可查看[功能接线](docs/design-docs/wiring.md)、[当前计划](docs/exec-plans/active/README.md)和[本地验收命令](docs/QUALITY_SCORE.md)。

harnessess 是一个可跨项目使用的 Codex 技能。它按 OpenAI 公开的 Harness Engineering 目录组织项目知识，把需求、设计取舍、执行计划和验收依据留在代码仓库里。初始化和检查脚本只依赖 Python 3.9+ 标准库。[OpenAI 原文](https://openai.com/zh-Hans-CN/index/harness-engineering/)

## 在 Codex 中使用

要在输入框菜单里开启或结束当前聊天的工作流，将 harnessess 自带的两个提示文件放入个人 Codex 的 `prompts` 目录。也可以安装 `h`、`he` 两个技能，通过技能选择器操作。[聊天开关的安装与用法](skills/harnessess/references/chat-switch.md)

将本仓库的 `skills/harnessess` 和 `skills/docs-review` 两个目录复制到个人技能目录 `~/.agents/skills/`。harnessess 自带可分发的扫描器，docs-review 提供完整人工审查和检查点恢复。在目标项目中打开 Codex，输入：

> 使用 $harnessess 启动这个项目。服务对象是……，要解决的问题是……，成功条件是……。读取现有资料，建立项目知识库并运行检查。

接入现有仓库时，初始化器会保留同名文件，技能会比对并整合导航。交接时可以说“使用 $harnessess 巡检知识库，核对近期变更、规格和执行计划”。

**已有项目要统一整理时，在项目根目录打开对话，说「用 harnessess 重构这个项目」。** 技能会从原有需求、设计和执行计划建立迁移清单，迁移内容并修好入口与引用，保留业务源码的框架布局。随后对接原项目的测试和 CI，并验证下次开发可以从 `AGENTS.md` 接手。可单独运行 `python -B -X utf8 skills/harnessess/scripts/restructure.py "../my-project"` 只读查看迁移预览。[重构与验收步骤](skills/harnessess/references/restructure.md)

## 直接运行

在本仓库根目录执行以下命令，把 `../my-project` 换成目标项目路径。

```shell
python -B skills/harnessess/scripts/init.py "../my-project"
python "../my-project/tools/check_harness.py"
python "../my-project/tools/check_harness.py" --ready
```

第一条生成根导航、架构地图、`docs/` 知识库和独立检查器。第二条核对结构、索引、链接与执行计划。第三条要求写清项目事实、适用性及依据，刚初始化的空模板会提示待补全项。项目行为另由项目自己的测试或验收步骤验证。

使用 GitHub Actions 的项目可在初始化命令末尾加 `--github-ci`。首次执行前按项目已有做法安装依赖并配置测试命令。已有项目可运行初始化器并指定 `--upgrade`，启用 GitHub 作业时同时加 `--github-ci`。升级仅替换与已知发布版本匹配的模板。对标记为 `keep (compare existing)` 的定制入口和 CI，将新版的导航、交付检查、测试和差异审查步骤合并到现有文件。

## 从需求对齐到回归保护

Grill Me、范围确认与独立评审共用同一次分级。小改照常自检和回归，中改在实现后由一位独立评审者核对，大改由两位不同的独立评审者分别核对计划和实现。中大改动都要确认范围，访谈最终卡可以复用。交付报告列出涉及的功能和当前发布状态。[操作与记录格式](skills/harnessess/assets/project/docs/ACCEPTANCE.md#新功能和重要行为变更)

说“先看看怎么改”时，工作流先复述本轮交付范围，给出只读分析。后续说“可以，按这个方案改”，即可接着实施。关键功能在原规格登记用户的真实入口和预期结果。已有项目升级后，在测试套件启用 `require_entry`，通过 `verify_behavior.py list` 查看入口，通过原有 `run` 命令在本地或 CI 验收。可用项目自己的浏览器、HTTP 或文件测试驱动，详见[用户入口示例](skills/harnessess/assets/project/docs/ACCEPTANCE.md#登记核心功能的用户入口)。

你可以说「用 Grill Me 帮我过一下这个方案」。多项改动或单项影响大时，harnessess 会主动启动 Matt Pocock 的原版访谈。改一处文案、修局部样式等小改动跳过访谈。启动后正常回答会进入下一轮，插话会重新触发访谈，保留仍然有效的答案。你已委托实施时，访谈末尾选择“确认方案并实施”就完成范围授权。[触发示例与项目入口](skills/harnessess/assets/project/docs/ACCEPTANCE.md#什么时候追问)

已明确委托且只影响一个局部目标、保留原规则、容易撤回并有明确验法的小改动直接执行。新增功能、跨模块和拿不准的改动确认一次。权限、数据迁移、公共接口兼容等高风险操作即使只改一行也要确认。每次修复仍需回归验证。[如何判断改动大小](skills/harnessess/references/chat-switch.md#分级规则)

```mermaid
flowchart TD
  A["一句想法或 bug 报告"] --> B["查原始要求、现行规格与已有测试"]
  B --> C{"用户点名、多项改动或单项影响大？"}
  C -->|是| D["Grill Me 访谈"]
  C -->|否| E["写明预期改变和需保护的结果"]
  D -->|插话后重启，保留有效答案| D
  D -->|达成共识| E
  E --> F{"需确认且还没有同范围授权？"}
  F -->|是| G["普通确认卡或 Grill Me 最终实施卡"]
  G -->|用户纠正| E
  G -->|已确认| H{"本次是 bugfix？"}
  F -->|否| H
  H -->|是| I["关联回归场景，复现故障，再修复"]
  H -->|否| J["按规格实现"]
  I --> K["核对本次证据，运行完整套件，审查测试变化"]
  J --> K
  K -->|失败| H
  K -->|通过| L["归档决定和结果，长期保留验收场景"]
```

在目标项目根目录执行以下命令。各项配置、人工验证和没有历史基线时的处理见[行为验收规范](skills/harnessess/assets/project/docs/ACCEPTANCE.md)。

| 命令 | 作用 |
| --- | --- |
| `python tools/verify_behavior.py list` | 检查和列出决定、规格、预期行为到测试的追溯关系 |
| `python tools/review_gates.py run` | 增量采集真实原件。追加 `--feature ID` 重测指定功能全部场景，追加 `--full` 重测全部未退役场景 |
| `python tools/verify_behavior.py run --behavior-only` | 运行项目测试及 change、preserve 行为验收 |
| `python tools/verify_behavior.py run` | 旧命令兼容执行以上两步，任选一种调用方式 |
| `python tools/verify_behavior.py compare --base <提交> <场景ID> ...` | 验证本次 change 旧红新绿、preserve 两端都绿 |
| `python tools/verify_behavior.py review --base <提交>` | 指出测试删除、疑似跳过、断言或已登记承诺变化；高风险项进入独立复核 |
| `python tools/check_delivery.py preview <记录>` / `plan <记录>` | 展示高影响范围，并核对决策人对这份范围的确认 |
| `python tools/check_delivery.py verify <记录> --base <提交>` | 重放指定工作项的验收，区分自动、人工及只有当前版本的证据 |
| `python tools/check_delivery.py ci --base <提交> --require bugfix` | 即使日常测试已全绿，仍要求本次修复关联实际回归证据 |

生成的 CI 运行知识库就绪检查、纯 Python 文档回归、行为测试及有基线的差异审查。文档检查也可在目标项目运行 `python -X utf8 tools/scan_docs.py --repo-root . --ci`。已登记保护被撤销时默认要求明确确认，GitHub 作业读取与当前范围对应的真人评论。一般测试差异记录为提示，`review --strict` 可阻断全部提示。确认步骤见[行为验收规范](skills/harnessess/assets/project/docs/ACCEPTANCE.md#确认撤销已有保护)。

## 独立的文档审查技能

本仓库还提供可独立安装的 `$docs-review`。它复用 gdl1605 的原版技能，增加跨对话恢复和纯脚本文档 CI。完整审查由使用者显式触发。将 `skills/docs-review` 放入个人技能目录即可使用。[来源与版本](skills/docs-review/UPSTREAM.md) · [交接与 CI 用法](skills/docs-review/references/handoff-and-ci.md)

## 开发验证

贡献者使用与生成项目相同的根检查命令。知识库就绪、行为与交付、文档审查分别有 CI 入口。Linux 和 Windows 上的回归会实跑[已登记的项目行为](docs/product-specs/behavior-verification.md)。历史补录可通过 `python tools/check_history.py` 在原交付提交上单独回放。

```shell
python -B -X utf8 tools/check_harness.py --ready
python -B -X utf8 tools/verify_behavior.py run
python -B -X utf8 -m unittest discover -s skills/docs-review/scripts/tests -v
```

Windows 本地运行上游测试前，先在 PowerShell 中设置 `$env:PYTHONUTF8="1"`，让测试启动的子进程也使用 UTF-8。

模板保留原文章中的示例路径，数据库、前端和具体工具链按项目填写适用性。文档状态、来源指纹及检查脚本属于 harnessess 的实现。[技能说明](skills/harnessess/SKILL.md) · [执行计划参考](https://developers.openai.com/cookbook/articles/codex_exec_plans)

从根 [AGENTS.md](AGENTS.md) 可打开[当前工作流已激活功能清单](docs/FEATURES.md)，查看每项功能的常驻或开关状态、入口测试及可视化实录。

运行 `python tools/review_gates.py activate` 更新清单。成功部署另有[部署记录](docs/DEPLOYED_FEATURES.md)，验收命令和证据格式见[发布与证据](docs/RELEASES.md)。
