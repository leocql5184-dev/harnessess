# 命令与反馈

<!-- harness-status: grounded -->

重构默认打印 JSON 预览，`--apply --expect <指纹>` 执行对应改动。验收入口展示场景、实际命令、观察结果和人工缺口。脚本以退出码向 CI 传递结果，例子见[行为规格](product-specs/behavior-verification.md)。

依据：[重构命令](../skills/harnessess/scripts/restructure.py)和[行为检查器](../skills/harnessess/assets/project/tools/verify_behavior.py)。
