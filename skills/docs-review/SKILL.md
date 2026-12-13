---
name: docs-review
description: >-
  Use only when the user explicitly invokes $docs-review, says "运行 docs-review",
  or explicitly requests global project-fact reconciliation across docs. Reconcile
  duplicated, stale, contradictory, or weakly evidenced project claims against current
  repository evidence and human-confirmed business facts. Do not use for ordinary docs
  edits or the per-turn docs impact check.
---

# Docs Review

验收材料只采用[12 种真实证据](references/acceptance-evidence.md)。审查 Computer Use 采集的截图、录屏或可回放轨迹时，核对目标窗口、实际入口、动作和最终反馈。单步结果核对截图或前后对照，需要观察多步反馈时核对连续录屏。看到结果与预期冲突就记录验收失败并保留原件。缺失关键画面或只运行了底层函数时，界面保留待验收。


Run the manually triggered fact-reconciliation macro loop that complements incremental
`docs impact`. Keep business facts, audit protocol, and implementation evidence separate.


接入 harnessess 的项目从根 AGENTS.md 导航到当前工作流的激活清单。逐项查看登记的入口、开关、实际验证方法与可视化结果，并按需核对部署记录。每次扫描（含局部范围）都只读核对项目发布配置。feature_audit.status 为 failed 时，先处理上线清单与布尔值的冲突，再完成审查。skipped 表示本次显式停用自动核对。修改应用的行为或发布状态需按原授权处理。

### 功能入口与开关控制审查

普通扫描、局部审查及只读任务只核对登记、配置与已有证据。不要因此运行项目代码。开发验收或明确获准执行时，使用 `python tools/review_gates.py run`，也可从本技能目录执行 `python scripts/review_gates.py --root <可信项目路径> run`。同一轮选择一个入口。详见[验收证据](references/acceptance-evidence.md)。

逐项对照需求、调用路径及实录。判断开关有无独立关闭需求和合理的降级行为，临时开关是否到期。常驻项只验正常入口。可切换项在相同输入下只改变目标开关，核对每条关键路径和最终副作用，包括快捷键、API、队列、后台调用、写入和计费。发现未覆盖的入口时补充回归场景。仅有开关值、界面变化或测试通过字样不足以确认控制关系。没有可靠证据时注明缺口。

日常修改完成后按场景执行增量验收。用户点名验收时，运行 `python tools/review_gates.py run --feature ID` 重测该功能所有场景。完整 docs-review 在有执行授权时运行 `python tools/review_gates.py run --full`，普通只读扫描不触发实测。展示本轮 `.harnessess/evidence/index.html` 和能直接核实结果的真实日志、请求、截图或录屏。让用户无需相信文字结论也能独立判断。禁止用绘图、离屏渲染、模拟界面、单独的通过标志或历史原件冒充本轮操作。每个场景只保留最新一组当前结果，待验、失败、中断如实报告。

已登记的重要开关在输入变化后自动做变异测试。怀疑存在绕过时用 `python tools/review_gates.py mutate --feature <ID>` 强制点测。测试必须在正常副本通过并以预期原因检出故障。发现漏检或正常状态异常时阻止通过。

## 逐项审查当前发布证据

日常只核对激活清单、受影响的验收原件及已有回执的一致性，无需等待发布。安装内容与实例运行证据分别核实。正式发布需显式启用，复验发布范围全部入口，成功回执与本轮原件的版本和环境一致后才能更新部署记录。

在已接入项目读取扫描结果的 `feature_audit.evidence_reviews`。先用脚本验证当前页、验收脚本及正式证据的版本和指纹。无变化且已有正式通过结论的项复用观察，只为有新判断的项打开原件，按发布目标、版本、功能 ID 和内容摘要核对同一次交付。在每个功能上回答三件事：用户从哪里进入，哪个操作真正调用了该入口，画面或结果里的哪一个细节证明承诺已兑现。多步恢复要看到保存及恢复出的原待办；页面功能从用户界面触发。只出现按钮、绿色测试图标、布尔打印或空列表时，把未被证明的承诺列为待修。截图通过格式检查仍需打开看内容。

先看 evidence_reviews 中的 acceptance_mode。script 的功能验收来自可复跑断言；独立审读继续核对实录能否证明入口已接通。script-plus-model 需对照 model_check 的原因和判据、model_review 的模型标识与具体观察。正式回执及所引原件均匹配时复用结论，无需再次调用模型。候选包列出的 model_requests 只分派脚本无法稳定断言的部分。脚本报错要先修脚本或实现。模型独立判断 pass、fail 或 uncertain 并准确引用实际候选摘要，证据不足时保留待审。

候选审查可以直接读取 `capture` 生成的 bundle.json 和对应 record.json。独立审读通过后按实际摘要填写发布回执的 digest、by、observed；结果需指出画面或终端里具体出现的事实。失败意见随功能 ID 返回，保留旧的已发布记录。遇到 candidate_method_changed，分别报告在用版本的证据和候选方法的变更。确定性扫描运行在每次研发 CI，完整技能审查沿下方既有调用、批准与交接流程执行。

## 清理临时验收产物

收到 `$docs-review cleanup` 时运行 `scripts/scan_docs.py --repo-root <project> --cleanup preview`，报告可清、保留及原因。收到明确的执行请求（如 `$docs-review cleanup apply`）时运行同一入口的 `--cleanup apply`，返回实际清理清单。普通扫描和 CI 只读。仅处理验收指南中已登记、已完成且没有引用的临时工作文件。

## Invocation and mode gate

Accept `$docs-review`, `$docs-review scope=<domain-or-docs-path>`, `$docs-review list`, `$docs-review resume <name>`, and `$docs-review apply`.
For `list`, run `scripts/review_checkpoint.py --repo-root <project> list` and return the saved review names.
Never infer this skill from routine documentation maintenance. Omitted scope means all docs;
resolve a domain through the docs index and keep a path scope inside the repository docs root.

Run audit and arbitration in Plan Mode without writes. Outside Plan Mode, a normal review may
scan read-only, then must ask the user to switch to Plan Mode. Run `apply` only in Default
Mode with a human-approved, decision-complete schema-v3 plan. Continue in the original
chat or restore its exact plan, evidence and approval using [review handoff](references/handoff-and-ci.md).
In Plan Mode,
`apply` may refine the plan only. Missing approval, old schemas, or drift restart the audit.

When a review will span chats, save a named checkpoint at handoff and at every independent
failure gate. In a fresh chat list or resume the named review before rescanning or asking
questions. Recheck affected claims and any unmapped scope changes. Read the recorded human
source before relying on its exact authorization. The recorded next action never grants
permission. A saved deficiency still waits for explicit human approval of a correction plan.
For unattended checks use the scanner's `--ci` mode described in the same reference.

## Required references

Read these files completely when their stage is reached:

1. [fact-model.md](references/fact-model.md) before extracting claims.
2. [reconciliation-rules.md](references/reconciliation-rules.md) before resolving conflicts
   or defining edit scope.
3. [interaction-and-output.md](references/interaction-and-output.md) before questions,
   plan output, or apply output.
4. [independent-closure-auditor.md](references/independent-closure-auditor.md) before creating
   shard clauses or dispatching shard auditors.
5. [independent-closure-synthesizer.md](references/independent-closure-synthesizer.md) before
   merging shards or dispatching the fresh synthesis auditor.

The role files are executable contracts. The main Agent must never paraphrase, supplement,
or orally override them in a subagent package.

## Plan Mode audit

1. Read the repository agent entry, docs index and maintenance rules, current-state, latest
   handoff, scoped canonical docs, active/completed plans, tests, schema, and existing
   evidence. Follow only direct dependencies of the approved scope.
2. Run:

   ```bash
   python3 scripts/scan_docs.py --repo-root <repo> --docs-root docs [--scope <path>]
   ```

   Scanner schema 5 emits an exact `finding_key`, `source_fingerprint`, file, line, local
   section, and evidence for each deterministic candidate. Exit `1` is expected when it
   finds candidates. Exit `2` stops the review. Pin its complete `scanner_manifest`.
   A global scan also reconciles every file in `plans/active/` with its README index,
   validates singleton claims such as “唯一 active”, checks explicit repository path/glob
   prefixes, and reports machine-specific absolute paths.
3. Build temporary Claim, Resolution, Canonical Coverage, Active Plan, and Finding
   Disposition Ledgers in task context only. Never write these ledgers or their `DR-*`,
   audit, or batch IDs into project docs.
4. Reconcile descriptive facts against current code, types, schema, migration contents,
   focused tests, and existing evidence. A migration file proves content, never apply,
   deploy, runtime, or release state. Do not probe an external environment without separate
   authorization.
5. Ask about business intent, historical acceptance, legal meaning, and externally
   unverifiable state. Use native `request_user_input` in batches of one to three. Before
   offering choices, test maintenance omission, manual removal/override, supersession or
   revert, partial completion, lost evidence, and genuine non-occurrence. Always permit a
   bounded unresolved result.
6. Bind every human decision exactly through `claim_type`, `authority.kind`,
   `authority.resolution_id`, and scope fields for platforms, environments, subjects,
   lifecycle axes, and effective date. Never expand one slice, environment, platform, or
   lifecycle confirmation to another.
7. Give every scanner finding one structured disposition. A `resolution_group` may serve
   several findings only when they share the same bounded claim, intended post-edit
   semantics, authority/evidence, and approved target docs. Do not use a free-text
   “handle this occurrence/type” rationale.
8. Split canonical coverage into:
   - `required_identifiers`: literal route, field, RPC, migration, or doc-path identifiers;
   - `semantic_claims`: natural-language meaning that independent auditors must judge.

   Never create validator-only prose anchors. Project docs may contain business-readable
   unresolved language such as `legal_accepted=externally_unverified`, but never Claim IDs,
   stable-anchor labels, audit IDs, or batch IDs.
9. Separate the complete audit read set from the closed write set. Put every Markdown file
   seen by the baseline scanner in `audit_scope_manifest` with explicit `baseline_state` and
   `post_state`; put only authorized edit/move paths in `approved_files`. For every approved
   change add a structured `edit_contract` binding source files, target files, resolution
   groups, and executable postconditions. `claim_transfer` requires a destination
   `semantic_claim` plus literal subject markers; `path_rewrite` requires the obsolete
   literal absent; `lifecycle_move` requires the destination present and source absent.
10. Materialize the temporary plan outside the target repository and run before calling it
   decision-complete:

   ```bash
   python3 scripts/validate_docs_review.py \
     --repo-root <repo> --docs-root docs --phase plan \
     --plan-file <temporary-plan-v3.json>
   ```

   Exit `0` is the plan gate. Exit `1` means the plan remains incomplete. Exit `2` means the
   gate itself failed. Any older scanner or plan schema is incompatible; rerun from Plan
   Mode.
11. Output the self-contained `<proposed_plan>` contract from
    `interaction-and-output.md`, including plan schema 3, exact edit list, audit scope
    manifest, edit contracts, all disposition bindings, resolution groups, authority scope,
    coverage, baseline SHA-256 values, neutral closure clauses, code follow-ups, unresolved
    gaps, and verdict.

Keep `planned`, `implemented`, `validated`, `evaluator_passed`, `migration_applied`,
`deployed`, `runtime_smoked`, `human_accepted`, `legal_accepted`, and `released` independent.
Agent agreement is not evidence.

## Apply and deterministic validation

1. Confirm Default Mode, original or verified restored approval, `plan_schema_version: 3`,
   `decision_complete: true`, and an exact approved docs list.
2. Run the pre-apply gate before the first write:

   ```bash
   python3 scripts/validate_docs_review.py \
     --repo-root <repo> --docs-root docs --phase pre-apply \
     --plan-file <temporary-plan-v3.json>
   ```

   Stop on any baseline, scanner, authority, fingerprint, evidence, coverage, or plan
   finding. Re-review only affected claims and obtain renewed approval. Snapshot approved
   docs and named semantic neighbors outside the repository before editing.
3. Modify only approved Markdown docs. Never modify business code, schema, migrations,
   tests, deployment state, or external systems. Replace stale facts instead of appending
   corrections; keep one canonical owner and short references elsewhere. Scope history at
   its nearest dated heading or sentence, not with a file-wide disclaimer.
4. When confirmed business intent differs from code, correct only the contract and report
   `code_followup_required`. Keep high-risk unresolved facts explicit in business language
   and use `partially_consistent` or `blocked`.
5. Run post-apply validation with every actual changed path:

   ```bash
   python3 scripts/validate_docs_review.py \
     --repo-root <repo> --docs-root docs --phase post-apply \
     --plan-file <temporary-plan-v3.json> \
     --changed-file <doc> [--changed-file <doc> ...]
   ```

   Do not continue on exit `1` or `2`. This gate must prove every declared edit contract,
   including canonical-transfer subject markers, obsolete path absence, and move path state.

## Sharded independent closure audit

1. Build neutral verification clauses from the approved plan. Each clause must carry every
   changed file, baseline snapshot, evidence source, consumer, and semantic neighbor it
   depends on. Add one `kind: global` clause whose coverage exactly enumerates every
   `post_state: present` path in `audit_scope_manifest`, not merely approved write paths.
   Mark changed docs and moved completed plans `full_read`; mark all remaining files at least
   `targeted_search`. Dependencies omitted from coverage make a shard non-reusable.
2. Prepare deterministic shards:

   ```bash
   python3 scripts/prepare_closure_audit.py \
     --repo-root <repo> --clauses-file <clauses.json> \
     --plan-file <temporary-plan-v3.json> \
     --shard-role-file <absolute independent-closure-auditor.md> \
     --synthesis-role-file <absolute independent-closure-synthesizer.md> \
     --max-batch-bytes 120000 --max-batch-lines 2000
   ```

   Stop on `oversized_full_read_file`; do not split one file automatically. A full-read file
   belongs to exactly one shard. Keep the emitted manifest and dispatches unchanged.
3. Spawn fresh, context-isolated shard auditors in waves of at most three. Three is only the
   concurrency ceiling, never a ceiling on total batches: run as many waves as the complete
   coverage manifest requires while each completed wave passes. Never multiply the per-batch
   budget by three, shrink coverage, restore approved edits, or turn repairable debt into
   unresolved merely to fit one wave.
   Send each batch's `dispatch` verbatim. It must contain exactly two top-level fields:

   ```yaml
   role_file: <absolute packaged shard role>
   verification_clauses: [<complete batch clauses>]
   ```

   The main Agent must not add role instructions. Save each subagent's exact raw JSON
   response without reconstruction, summarization, field insertion, or conversion. If the
   raw response cannot be obtained losslessly, stop as report-validation exit `2`.
4. Validate each raw report:

   ```bash
   python3 scripts/validate_closure_audit.py \
     --stage shard --audit-manifest <audit-manifest.json> \
     --batch-id <batch-id> --report-file <raw-report.json>
   ```

   Exit `0` is a structurally valid shard pass. Exit `1` is a complete deficiency/blocked
   report. Exit `2` is truncation, missing fields, binding mismatch, false coverage, omitted
   required support evidence, an examined path outside the dispatched scope, or an otherwise
   unverifiable report. Coverage arrays stay exact to Markdown obligations; the report's
   `paths_examined` must also enumerate all dispatch-authorized evidence, snapshots, code, and
   raw reports actually read; it may also list the dispatched role file itself.
   Validate every response already returned by the current wave. If any report exits `1` or
   `2`, do not schedule another wave: preserve the reports, present the exact deficiency,
   blocked, or protocol-error objects, list undispatched batches as not run, and wait for user
   approval. Do not fabricate missing batch reports merely to invoke the merger.
5. Only after every batch has one structurally valid raw report, merge them:

   ```bash
   python3 scripts/merge_closure_audits.py \
     --audit-manifest <audit-manifest.json> \
     --report-file <raw-shard-1.json> [--report-file <raw-shard-N.json> ...]
   ```

   Any shard non-pass already present in a complete report set yields exit `1`, a lossless
   unified human gate, and no synthesis dispatch. Report every deficiency and blocked check
   to the user, preserve current files, and stop.
   Do not repair in the same audit-failure turn. Structural failure exits `2` and also stops.
6. When all shards pass, send the merge output's `synthesis_dispatch` verbatim to one new,
   context-isolated synthesis auditor. It also contains only `role_file` and
   `verification_clauses`. Shard reports prove coverage only; they never become fact
   authority. Save the synthesis auditor's exact raw JSON and run:

   ```bash
   python3 scripts/validate_closure_audit.py \
     --stage synthesis --audit-manifest <merge-output.json> \
     --report-file <raw-synthesis-report.json>
   ```

   Only exit `0` permits the final apply verdict. On exit `1`, present the synthesis
   deficiencies through the same human gate and stop. On exit `2`, report that independent
   closure is unavailable and stop.

## Correction rounds and reuse

After user approval, define the exact correction scope and post-apply baseline, edit only
that scope, regenerate clauses, and rerun the preparation step. A previously passed shard
may be reused only when its emitted `reuse_key` proves its role, files, evidence, consumers,
and unbound clause semantics are unchanged. Pass the previous manifest and raw reports to
the merger:

```bash
python3 scripts/merge_closure_audits.py \
  --audit-manifest <new-manifest.json> --report-file <fresh-changed-shard.json> \
  --previous-audit-manifest <old-manifest.json> \
  --previous-report-file <old-pass-report.json>
```

Never reuse a failed, blocked, structurally invalid, or ambiguous shard. Always run a new
synthesis auditor, even when every shard report was safely reused.

## Final and failure behavior

- Baseline/scope drift: stop before writes and re-review affected claims.
- Missing external evidence: retain `externally_unverified`; never infer deploy, legal,
  acceptance, or release state.
- Required path outside scope: request explicit scope expansion before reading or editing.
- Independent auditor unavailable or non-isolated: do not claim semantic closure.
- Auditor deficiency: report the main Agent's error honestly and wait for user approval.
- Final output may say `consistent`, `partially_consistent`, or `blocked`, but must separately
  list unresolved axes, code follow-ups, deterministic gates, shard/synthesis results, and
  confirm that no business code or external state changed.
