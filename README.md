# harnessess

harnessess 是一个可跨项目使用的 Codex 技能。它按 OpenAI 公开的 Harness Engineering 目录组织项目知识，把需求、设计取舍、执行计划和验收依据留在代码仓库里。初始化和检查脚本只依赖 Python 3.9+ 标准库。[OpenAI 原文](https://openai.com/zh-Hans-CN/index/harness-engineering/)

## 在 Codex 中使用

将本仓库的 `skills/harnessess` 目录复制到个人技能目录 `~/.agents/skills/`。在目标项目中打开 Codex，输入：

> 使用 $harnessess 启动这个项目。服务对象是……，要解决的问题是……，成功条件是……。读取现有资料，建立项目知识库并运行检查。

接入现有仓库时，初始化器会保留同名文件，技能会比对并整合导航。交接时可以说“使用 $harnessess 巡检知识库，核对近期变更、规格和执行计划”。

## 直接运行

在本仓库根目录执行以下命令，把 `../my-project` 换成目标项目路径。

```shell
python -B skills/harnessess/scripts/init.py "../my-project"
python "../my-project/tools/check_harness.py"
python "../my-project/tools/check_harness.py" --ready
```

第一条生成根导航、架构地图、`docs/` 知识库和独立检查器。第二条核对结构、索引、链接与执行计划。第三条要求写清项目事实、适用性及依据，刚初始化的空模板会提示待补全项。项目行为另由项目自己的测试或验收步骤验证。

使用 GitHub Actions 的项目可在初始化命令末尾加 `--github-ci`。其他 CI 可以直接执行 `python tools/check_harness.py --ready`。

## 开发验证

```shell
python -B -X utf8 tests/test_harnessess.py -v
```

模板保留原文章中的示例路径，数据库、前端和具体工具链按项目填写适用性。文档状态、来源指纹及检查脚本属于 harnessess 的实现。[技能说明](skills/harnessess/SKILL.md) · [执行计划参考](https://developers.openai.com/cookbook/articles/codex_exec_plans)
