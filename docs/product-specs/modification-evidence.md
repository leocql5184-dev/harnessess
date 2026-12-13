# 修改任务的交付证据

<!-- harness-status: grounded -->

依据：本页所引用户委托，以及 2026-12-09 对以下范围的确认。

确认 608678631785302b

2026-12-09，用户在讨论新功能的可视化交付约束后提出以下要求。

> 那我们做修改的时候也是一样的做法吧，必须要有可视化的，截屏，录屏，日志等等进行交付

> 修问题，我希望他也能这样啊，你觉得怎么样

2026-12-10，用户要求把 Computer Use 加入验收取证手段。项目可以用它操作真实窗口并采集截图或配合录屏器录下交互。沿用[12 种既有证据类别](../ACCEPTANCE_EVIDENCE.md#用-computer-use-采集界面证据)。[聊天菜单实例](chat-switch.md)分别给出旧窗口的失败截图、新窗口的实际菜单，以及点选后的连续录屏。

本次拟增强已有的交付检查。用户应能从交付报告打开证据，看到自己提出的那个问题或改动。按实际入口选择附件。更改静态界面时给同一场景的前后截图；多步界面操作给覆盖关键步骤及结果的录屏；命令、接口、后台任务给真实输入、输出和前后结果。仅改文档、配置或重构且预期行为不变时，给对应的差异预览、配置实测或回归实录。旧环境确实不可用时写明原因与验证范围，仍须交当前实测。涉及多种入口时覆盖受影响的行为。

```harness-acceptance
[
  {
    "id": "modification-evidence-by-surface",
    "kind": "change",
    "basis": "用户要求修复和修改也有能打开并核对当次结果的可视化交付",
    "expect": "静态界面可对照前后截图，多步交互可看到过程录屏，命令、接口和后台可读实际输入输出；缺附件、拿无关附件充数或用单帧代替流程录屏均会失败。缺基线须说明原因并保留当前实测。",
    "test": "tests/test_modification_evidence.py",
    "command": ["python", "tests/test_modification_evidence.py", "ModificationEvidenceTest.test_evidence_by_surface"],
    "old_failure": "repair passed without work-specific evidence"
  },
  {
    "id": "modification-evidence-delivery",
    "kind": "change",
    "basis": "用户要求修改也按同样约束交付，交付者须把证据提供给使用者",
    "expect": "普通修复、已有功能修改及文档、配置或重构均须有对应证据；行为不变可提交差异预览或实测记录。本地交付与 CI 拦截缺证据的修改，报告可打开合格证据，历史已完成记录可回放。",
    "test": "tests/test_modification_evidence.py",
    "command": ["python", "tests/test_modification_evidence.py", "ModificationEvidenceTest.test_delivery_and_ci"],
    "old_failure": "delivery omitted evidence for the modification"
  }
]
```
