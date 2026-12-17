---
name: session-checkpoint
description: "保存或恢复游戏项目任务摘要、验证证据和下一步；适用于跨会话交接、长任务与上下文压缩。"
---

# 任务检查点

遵循[项目工作记忆](../../docs/session-memory.md)，项目副本位于 `team/session-state/README.md`。两种运行时均采用以下流程。

1. 核对 `.claude/team.json`。XGS 工作室按当前项目登录名匹配名册键，独立使用时按 Git 署名匹配。未确认身份时跳过个人记录。不操作宿主个人记忆。
2. 优先使用 Hook 提供的插件脚本 `scripts/session_memory.py`，或已同步的 `team/session-state/index.py`。在项目根执行 `python team/session-state/index.py home`，读返回目录中的 `active.md`。同一脚本执行 `search 关键词` 查摘要。核验当前代码、Git、决策和实测证据。旧脚本缺少 `home` 或校验失败时不要猜测写入位置。
3. 保存时按模板写到该目录的 `sessions/<任务键>.md`。本机优先模式同时检索团队和本机摘要，只在本机续写，团队旧稿通过来源链接引用。保留失败、未验证项、下一步和被替代关系。并行任务各用独立文件。
4. 同一脚本执行 `refresh`，检查索引中的相对链接。不要手写自动区。未安装脚本时保留 Markdown，报告索引待刷新。
5. 任务收尾时把记忆和业务文件分开，询问「只留本机」「分享本任务摘要」或「暂不处理」。经同意才用 `enable-local` 切换后续保存位置。分享前用 `share-preview` 展示这一份的全文和路径，开发者明确同意后才用 `share-prepare` 准备副本。记忆不随业务提交，不自动推送。

输出实际读取或保存的路径、验证范围和下一步。
