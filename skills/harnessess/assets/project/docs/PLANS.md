# 执行计划

小改动可直接在任务中跟踪。涉及多个模块、重要取舍或需要跨会话交接时，在[进行中](exec-plans/active/)建立一份 Markdown 计划。用当前仓库和这份计划就能恢复工作。

开头写出用户能观察到的目标、前置上下文、范围与关键文件。按里程碑交代具体修改、工作目录、命令、预期输出、验收方法与失败后的重试或恢复步骤。每次决策和每次停工时更新计划。

链接[行为验收规范](ACCEPTANCE.md)和受影响的产品规格。Decision Log 记录新决定的来源、取代了哪项承诺及原因。Outcomes 中写入基线、场景 ID、实际验证结果、人工缺口及独立复核结论。简单改动直接维护规格和测试。

本工作流沿用 Cookbook 的四个动态章节标题，便于自动检查。每章使用二级标题。

- `Progress` 用复选框记录已完成工作和下一步，为已完成项写出时间和结果。
- `Surprises & Discoveries` 记录发现与观察证据，尚无发现时如实说明。
- `Decision Log` 写明决定、日期及其理由。
- `Outcomes & Retrospective` 写出验收结果、剩余差距和经验。进行中可说明尚待哪些验证。

验收后，将计划移至[已完成](exec-plans/completed/)，修复旧路径的引用。遗留项进入[技术债](exec-plans/tech-debt-tracker.md)。知识库巡检时核对近期变更是否推翻现有规格、生成数据、执行步骤或质量记录。

参见 [OpenAI ExecPlans](https://developers.openai.com/cookbook/articles/codex_exec_plans)。
