# 质量与证据

<!-- harness-status: grounded -->

在仓库根目录执行下列命令。要复跑本仓的截图、GIF、MP4 和 WebM 正例，先在测试环境执行 `python -m pip install Pillow imageio-ffmpeg`。在 Windows PowerShell 复跑 docs-review 原测试时，先执行 `$env:PYTHONUTF8='1'`，让整个子进程链使用与 CI 相同的编码。基于 Git 的对照需要对应的提交历史；推送和 PR 的 CI 使用完整历史。

| 命令 | 能回答的问题 |
| --- | --- |
| `python tools/check_harness.py --ready` | 知识库是否有真实依据，能否从根导航找到权威页面？ |
| `python tools/review_gates.py run --feature desktop-indicator` | 核心事件、真实退出码和圆点协议是否一致？打开本机的 `.harnessess/evidence/indicator.html` 查看。 |
| `python tools/indicator_report.py --windows` | 只读观察 Windows 当前可见圆点的窗口、文字和一个圆心像素。无法观察时保留缺口。 |
| `python -X utf8 tools/scan_docs.py --repo-root . --ci` | 是否出现可由脚本识别的文档回归？ |
| `python tools/verify_behavior.py list`、`python tools/verify_behavior.py run` | 哪些承诺由哪个用户入口验证？项目套件和登记的自动场景是否通过？ |
| `python tools/check_delivery.py ci --base <提交> --require bugfix` | 本次修复是否有匹配记录并能重演？ |
| `python tools/check_history.py` | 历史补录里的原交付提交是否真的通过当时的测试？CI 带 `--base` 只回放本次新增或改动的补录。 |
| `python tools/verify_behavior.py review --base <提交>` | 哪些规格或测试变化需要复核，有没有撤销已有保护？ |
| `python tools/review_gates.py run`、`run --feature grill-me`、`run --full` | [按场景实测](RELEASES.md#按场景实测)是否提供当轮真实原件，失败和中断是否失效？ |
| `python tools/review_gates.py mutate --feature grill-me` | 分派测试能否发现常开、常关、大改绕过三种故障？ |
| `python -B -X utf8 -m unittest discover -s skills/docs-review/scripts/tests` | 审查、分片合并和跨会话恢复是否通过回归？ |

2026-12-08，自用接入前在 `d29aee8` 运行就绪检查报告 39 项问题，接入后为 0。16 条自动入口验收通过，6 个新登记场景均已重现旧版失败。详见[执行记录](exec-plans/completed/self-host-wiring.md)与[技术债记录](exec-plans/tech-debt-tracker.md)。自然语言意图和人工审批原文仍需人判断。

2026-12-09，九项上线能力均接入发布配置。两态测试有十八次真实入口观察，普通及 CI 文档扫描可核对上线声明。升级存量项目须完成盘点。验证证据见[开关执行记录](exec-plans/completed/feature-gates.md)。

2026-12-09，当前页接入成功发布回执、真实入口两态验证与逐项视觉证据。九个专项黑盒用例覆盖断接、伪证据、下线和回滚；九项当前功能的实录已独立审读。[执行记录](exec-plans/completed/release-evidence.md) · [当前上线清单](FEATURES.md)。

现有九项功能的单项命令均登记在清单第三栏。模型补验路径用隔离报表项目实测，旧候选、判据变动和缺失证据都各有发布拒绝用例。[脚本与模型验收记录](exec-plans/completed/script-first-acceptance.md)。

2026-12-09，新功能的计划确认与独立审查、交付后的发布状态均在 978db64 基线观察到预期缺口；新版通过两条真实 CLI 场景。额外验证了两份收据可以同时通过、首次推分支能列出收据、原登记功能升级可延续，以及下线和回滚后的清单状态。[执行计划与验证范围](exec-plans/completed/alignment-review.md)。

当前工作流的 10 项激活功能各有开关两态的入口实录。公开承诺、HTTP 请求、无标签修复和退役后的历史部署均有独立反例。[真实验收会话与 HTTP 回包](evidence/workflow-activation/) · [当前激活清单](FEATURES.md) · [最近一次已确认部署](DEPLOYED_FEATURES.md)。

依据：[行为规格](product-specs/behavior-verification.md)、[三条 CI 路径](design-docs/wiring.md)。

历史部署页保留当时的归档字节。其中旧版 terminal.svg 和逐帧绘字 GIF 仅供查阅历史，当前验收使用激活清单链接的原件。
