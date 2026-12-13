# 开关验收移交 docs-review

<!-- harness-status: grounded -->

依据：[用户确认与验收场景](../../product-specs/behavior-verification.md)及[范围记录](../changes/docs-review-gates.json)。

研发侧根据用户需求判断功能是否需要开关，保留业务回归、change 和 preserve。docs-review 负责入口原件、开关两态和按需变异。普通扫描仅核对已有材料。

## Progress

- [x] 对照原始需求，核对旧版命令、CI 调度和升级路径。
- [x] 拆开行为回归与入口验收，补齐常驻功能、兼容入口和故障拦截的测试。
- [x] 使用混合项目和本仓库的功能清单复核调用次数。

## Surprises & Discoveries

本地清单过期时，先刷新再采集会重复运行同一入口。复用仅限本次刷新取得且定义和输入仍匹配的观察结果。旧项目还可能只定制过某一个工具，升级时要避免新命令缺少依赖。

## Decision Log

用户确认范围 `f6eb4bb5ffe547ad`。现有开关继续保留。只有需要独立关闭、灰度或回退时才建议新开关。常驻功能显式登记 `gate: false`，只观察正常入口。CI 将两项验收分开调用，旧命令保留组合执行。

## Outcomes & Retrospective

独立入口在旧版缺失，在新版通过。原有自定义 CI 两版均保留。混合项目常驻入口执行一次，可切换入口分别执行开和关。Grill Me 的常开、常关和仅大改绕过均被检出。普通扫描与仅行为回归都没有额外触发这些入口。
