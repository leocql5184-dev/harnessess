# 当前上线功能清单

<!-- harness-current-release -->

| 当前上线功能和用户入口 | 发布开关 | 验证测试和可视化交付 |
| --- | --- | --- |

当前发布记录中有 0 项已上线功能。

登记开发和退役功能、复跑开关两态的方法见[功能登记](../tools/feature-catalog.json)。

复跑单项时，在项目根执行以下命令，将 ID、版本、目标替换为本项目值。

```shell
python tools/verify_behavior.py capture --feature ID --version VERSION --target TARGET --out .harnessess/evidence
```
