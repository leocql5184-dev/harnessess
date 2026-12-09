# 当次验收原件

以下会话来自隔离测试项目。命令会话保留真实 argv、stdout、stderr 和退出码。可在项目根执行 `python tools/verify_behavior.py replay-session docs/evidence/workflow-activation/test_summary_evidence.json`，依次查看拒绝摘要图及采集真实 HTTP 原件的操作。

| 打开哪个原件 | 检查什么 |
| --- | --- |
| [摘要图被拒绝的实际命令行](test_summary_evidence.json) | 第一次 capture 因未声明的 summary.svg 退出 1，移除摘要图后成功采集。 |
| [开关开时的回包](on-http-exchange.json) · [开关关时的回包](off-http-exchange.json) | 同一路径 GET /download 分别返回 200 和 409，正文随状态变化。 |
| [公开承诺与文档 CI](test_public_claim.json) | 读取扫描器在漏登记、完成登记及新增未登记承诺后的实际输出。 |
| [错误路由和错误方法](test_http_entry.json) | 读取真实入口、错误路径与请求方法的验收结果。 |
| [未标记修复的提交与 CI](test_unmarked_fix.json) | 检查实际 Git 提交及交付检查的退出码和诊断。 |
| [激活与退役的操作](test_activation.json) · [两份清单的实际回读](activation-readbacks.json) | 退役后查看激活清单中 export 的移除，同时对照部署清单原文。 |

重采集命令为 `python tests/test_workflow_activation.py --evidence docs/evidence/workflow-activation`。测试数据使用临时项目的 export 功能，公网服务不在该次验证范围内。

### 交互功能的验收样例

这是用于检验交付方式的桌面测试窗口。两次都给同一订单点击 Retry save，然后关闭、重新打开窗口，从文件读取保存的记录。旧实现错误地写入两条，新实现写入一条。

| 打开录像 | 查看重新打开后的窗口 |
| --- | --- |
| [修复前的操作实录 GIF](desktop-before.gif) | [订单 42 保存了两条](desktop-before.png) |
| [修复后的操作实录 GIF](desktop-after.gif) | [订单 42 保存了一条](desktop-after.png) |

录像直接取自正在运行的 WinForms 窗口和原生按钮。复跑使用 Windows .NET Framework 和 Pillow，执行 `python tests/record_desktop_fixture.py --out docs/evidence/workflow-activation`。
