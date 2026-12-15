---
name: session-checkpoint
description: "保存或恢复游戏项目任务摘要、验证证据和下一步；适用于跨会话交接、长任务与上下文压缩。"
---

# 任务检查点

遵循[项目工作记忆](../../docs/session-memory.md)，项目副本位于 `team/session-state/README.md`。两种运行时均采用以下流程。

1. 核对 `.claude/team.json`。XGS 工作室按当前项目登录名匹配名册键，独立使用时按 Git 署名匹配。未确认身份时跳过个人记录。不操作宿主个人记忆。
2. XGS 中优先使用 Hook 提供的插件脚本，旧项目脚本缺少 `XGS_STUDIO_LOGIN` 支持时跳过下列项目脚本命令。恢复时读 `team/session-state/{identity}/active.md`。在项目根执行 `python team/session-state/index.py search 关键词` 或按目录查文件。核验匹配任务的当前代码、Git、决策和实测证据。
3. 保存时按模板写 `team/session-state/{identity}/sessions/<任务键>.md`，续作沿用原文件。保留失败、未验证项、下一步和被替代关系。并行任务各用独立文件。
4. 执行 `python team/session-state/index.py refresh`，检查索引中的相对链接。不要手写自动区。未安装脚本时保留 Markdown，报告索引待刷新。未经授权不提交。

输出实际读取或保存的路径、验证范围和下一步。
