# 审查交接与 CI

## 在新对话接手同一轮审查

在决策、暂停或交接时保存原版 v3 计划的实际 JSON 和进度。检查点写到被审仓库之外，默认在用户主目录的 `.docs-review`，按项目和审查名称存放。对同一项目运行以下命令；脚本路径相对已安装的 skill。

```sh
python scripts/review_checkpoint.py --repo-root /project list
python scripts/review_checkpoint.py --repo-root /project resume release-docs
```

先读输出的阶段、下一步、待裁决项、原审批和批准文件。打开 `plan_file` 查看完整决定与证据；读取原人工消息核对授权。脚本可验证字节、范围、出处字段及原版 pre-apply 门禁，人工身份和答复语义仍按原审批来源核对。原始来源不可核对时，停在待确认状态。

- `awaiting-plan-approval` 或 `planning` 继续规划。`verify-original-approval-before-apply` 表示可以核对原批准，进入原版 Default Mode 的 pre-apply 流程。
- `re-review` 时先看 `changed_paths`、`affected_claims` 和 `unmapped_changes`。保留无关决定，逐条重开受影响的范围。未映射变动需要对照整个读取范围判断。范围、结论或原审批失效时回到原审批节点。
- `wait-for-human-correction-approval` 保留独立审查的停止条件。呈现原始报告并等待对具体修正范围的真实批准。接手、换人、证据变化、CI 通过都不会放行。
- `applying` 或 `closure-review` 先在现有工作树核对已完成的写入和原始快照，再从相应原版门禁继续。若换机器后独立报告中的绝对路径、角色摘要或复用键失效，按原规则重做受影响的核验。完成态仍需原始综合复核通过报告。

进度中的 `changed_files` 仅列原批准范围内已实际写过的路径，用于核对中途停工时的工作树。交接时继承上个版本的证据基线、附件和待裁决缺陷。另一次交接不会清除已观察到的证据变化。后续轮次如果同名报告内容变化，应使用新的相对路径，例如 `round-2/shard-1.json`。记录 `complete` 时，`synthesis` 必须指定附件目录中的合并清单 `manifest` 和原始综合报告 `report`；工具会调用原版综合报告验证器。

## 保存进度

同一份计划下反复保存进度会保留先前已写文件的证据基线。他人又修改这些文件时，恢复会列出差异。核对差异并按原批准范围完成第二次写入后，可在保存时附加 `--updated-writes <本轮文件.json>`。JSON 按仓库相对路径记录 `{"before": "上次已登记内容的 SHA-256", "after": "核对并写入后内容的 SHA-256"}`，文件缺失对应 `null`。每项都必须位于本轮 `changed_files` 和原批准文件清单中；范围变化仍需重新取得批准。

将进度写成外部 JSON；`next` 指出下一位要做的具体动作，`pending` 列出待办。每份计划中已记录的 `human_resolution` 都用其原 `resolution_id` 在 `decisions` 中保留真实作者、出处和原话。下面是尚待批准的例子。

```json
{
  "stage": "awaiting-plan-approval",
  "next": "请发布负责人确认是否将生产状态保留为未核验。",
  "pending": ["确认本轮文档修改范围"],
  "decisions": {
    "USER-17": {"by": "发布负责人", "source": "工作项 17，第 4 条回复", "quote": "只确认了测试环境。"}
  }
}
```

```sh
python scripts/review_checkpoint.py --repo-root /project save release-docs --plan /shared/plan.json --progress /shared/progress.json
```

对已获批准的阶段，另附 `approval` 对象，含 `by`、`source`、`quote` 和原计划文件字节的 `plan_sha256`。例如用 PowerShell 计算 `(Get-FileHash /shared/plan.json).Hash.ToLower()`。AI 只记录真实答复。把执行快照、原始审查报告、分派清单等放入专用外部目录，以 `--artifacts /shared/review-artifacts` 随检查点原样保存，保留目录结构。只包含本次获准交接的材料。后续修订用 `--after <上次版本号>`。在批准修正时，新的 `approval` 还需 `corrects_revision` 指向停在待批准状态的版本。

跨人或跨机器时，将已获准分享的检查点目录交给接手者。两端用同一 `--store <外部目录>` 下的数据和相同的项目识别方式；默认根据 Git origin 和仓库子目录定位，缺少 origin 时按本机路径定位。不同 origin 或无 Git 的项目可从首次保存起显式使用相同的 `--project-id <名称>`。脚本不会上传资料。字节变化会触发复核，包括不同检出策略导致的变化。

## 纯脚本 CI

```sh
python skills/docs-review/scripts/scan_docs.py --repo-root . --docs-root docs --ci
```

在 harnessess 生成的目标项目运行 `python -X utf8 tools/scan_docs.py --repo-root . --ci`。该扫描器随项目和 MIT 许可证一起分发，日常 CI 可离线运行。

退出码 0 表示没有确定性阻断项，1 表示命中阻断规则，2 表示扫描未成功。JSON 的 `blocking` 和 `advisory` 分列，未知类别默认进入提示。日常 CI 只运行 Python，无需调用 AI。原版完整审查沿用普通扫描模式与全部候选项。

阻断规则关注范围明确的事实，例如活跃计划缺少索引或从索引遗漏、独立列表项指向不存在的本地文件、活动计划清单把已归档计划列为当前任务。两种计划目录 `docs/plans/` 和 `docs/exec-plans/` 分别核对自己的活动索引。手动扫描、计划复核和 CI 共享同一组带稳定编号的发现。最后一项在各目录 `active/README.md` 的明确二级或更深标题（如“当前计划”“进行中的计划”或“Active plans”）下识别单行 Markdown 列表链接。历史章节、辅助引用、示例和自然语言中的状态判断保留各自语义。实际项目可用 `--docs-root` 指定知识库位置。

审查发现可重复的问题时，先在 `scripts/tests/` 写一对最小样例，一条复现错误，一条保留看似相似的合法情况。确认能用文件、显式结构或索引作出判定后，再把该规则纳入阻断；依赖意图或外部状态的发现保留为提示和人工审查材料。
