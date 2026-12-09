# 当前发布清单与可视化验收

目标是从根导航打开当前发布清单，查到每个真实入口、运行开关、可复跑方法和实际可看的交付物。实现沿用[行为验收规范](../../ACCEPTANCE.md)和[产品规格](../../product-specs/behavior-verification.md)。起点为 `a31fcda2c66bb7cb6e15d8734a811b978e32233a`。

## Progress

- [x] 核对原有九项能力、旧格式、发布入口和用户已确认的交付方式。
- [x] 接入发布事实、实际证据、当前清单和审查。
- [x] 在新项目及旧表迁移上运行黑盒自测，独立审读本仓九项入口的两态证据。
- [x] 接通日常验收、CI、文档审查和发布回调，并从实际分发版本重建本仓清单。

## Surprises & Discoveries

旧表混合了生命周期登记与上线状态。交接探针只列空检查点，无法展示保存后恢复的结果。生成项目与独立 docs-review 都需要读同一份规则。

## Decision Log

用户确认当前列表只显示已发布项，暂停和回滚由发布事实驱动。开关漂移必须保留原条目并报错。CLI 的交付采用真实终端过程和可读报告，界面功能使用截图或录屏。复用已有登记格式，保留原数据和历史收据。

## Outcomes & Retrospective

验收包括新建、旧项目接入、真实交接、开关关闭、证据失效、发布失败和回滚。按用户要求分别记录黑盒自测、独立复核与仓库验收结果。

2026-12-09。技能版本 [d7beb4e](https://github.com/leocql5184-dev/harnessess/commit/d7beb4e3201be33cd07cf15fa663547f410fc118) 已推送至 GitHub main。独立复核者逐项打开九张终端图和交接动图，核对 18 次入口观察与文件摘要。每项各自的观察保存在[发布回执](../../../tools/current-release.json)，当前结果可从[上线清单](../../FEATURES.md)复跑。

黑盒自测覆盖保持 gate=true 却断开入口、部署失败、开关漂移、撤下并回滚、测试方法已经更新时回滚旧提交、伪造媒体、静态截图替代多步录屏、旧表迁移，以及实际 MP4 与 WebM 解码。原先 Windows runner 的临时目录短路径会使有效的 trace.json 被拒绝，已在捕获前解析真实目录。独立复核发现的空壳媒体和跨版本校验问题已纳入回归。

本仓交付物是可从 GitHub 获取的两个技能包。首次收据以可访问的版本提交为发布依据。下游服务通过部署平台的成功回执更新各自的当前页；GitHub 部署事件路径由演练项目覆盖。

版本 d7beb4e 的 GitHub [Windows 与 Linux 行为回归](https://github.com/leocql5184-dev/harnessess/actions/runs/48258027160)、[文档审查](https://github.com/leocql5184-dev/harnessess/actions/runs/48258027051)与[就绪检查](https://github.com/leocql5184-dev/harnessess/actions/runs/48258027071)均通过。两态预期加强、测试断言改写和回执配置均产生差异审查信号；原 preserve-custom-ci 场景在基线与当前版本均通过。将真实 project-init 的开关保持开启、移去入口实现后，验收从开启态报错，已发布的九行清单保持完整。
