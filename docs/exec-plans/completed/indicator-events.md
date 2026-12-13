# 圆点状态与只读系统观察

<!-- harness-status: grounded -->

依据：[用户选择和原规格](../../product-specs/desktop-indicator.md)及[交付记录](../changes/indicator-events.json)。基线 978db64fd9，本次开始时桌面组件已经在未提交工作区内，额外对照原有桌面与授权测试。

## Progress

- [x] 分离核心状态、状态读取和旧命令适配。
- [x] 按开关、授权和子进程事件记录有限的本机数据，保留原命令和退出状态。
- [x] 运行开关双态验收，以真实记录生成报告。Windows 只读检查没有移动指针、录屏或切换聊天。
- [x] 复核旧命令、历史文件、同步和兼容性。

## Decision Log

只在 Windows 已有窗口可见时读取状态，不伪造截图。程序协议、Windows 观察和未实测项分别报告。保留原有的真实桌面历史。

## Surprises & Discoveries

原工作流的开关路径和授权读取依赖 desktop/activity.py。旧工作区不应因缺少桌面目录而无法使用核心脚本。

## Outcomes & Retrospective

2026-12-13 开启与关闭分别实测 9 步。故意返回 7 的命令保留原退出码，收尾手动标记单列。没有桌面目录和无聊天索引的用例通过。Windows 只读观察得到 24 × 24 的窗口，未启用说明与圆心灰色 #A0A5A9 一致。未在真实桌面验证其他颜色、悬停或遮挡。原有 4 项桌面与 6 项授权用例在更改前后均通过。见[复跑方法](../../QUALITY_SCORE.md)。
