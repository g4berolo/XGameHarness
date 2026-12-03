# <ProjectName> — Game Development Project

> harness（skills / agents / hooks / 流程规则）由 `XGameHarness` 插件市场提供
> （`g4berolo/XGameHarness` — `game-studio-core` + `unreal-pack`），随该仓库
> 发布新版本后显式更新。R2 中文输出规则由插件 UserPromptSubmit hook 逐条注入。
> 通用流程文档（agent-process-rules / context-management / team-memo-protocol /
> rules-mechanism）见插件 docs/ 目录，需要时按需 Read。

## Technology Stack

- **Engine**: <engine + version>（UE 项目跑 `/setup-engine` 生成 engine-reference）
- **Language**: <languages>
- **Version Control**: Git

## Engine Version Reference

<!-- UE 项目: @docs/engine-reference/unreal/VERSION.md -->

> 首次使用？运行 `/start` 查看项目状态并开始工作。

## Project Structure

<!-- 写项目自己的 directory-structure 后引入: @.claude/docs/directory-structure.md -->

harness 项目契约（hooks / skills 依赖的目录约定）：`design/gdd/`（GDD）、
`plan/`（sprint / milestone）、`plan/stage.md`（阶段 SoT：frontmatter
`current_stage` + sub-phase 矩阵）、`team/session-state/{identity}/`、
`team/session-logs/{identity}/`、`team/memo/{recipient}/{open,closed}/`、
`docs/architecture/`（ADR）。目录按需 lazy 创建，缺失时 hooks 静默降级。

## Technical Preferences

<!-- @.claude/docs/technical-preferences.md -->

## Coding Standards

编辑源码前，按文件路径读取 `.claude/rules/` 中匹配的规则。UE C++ 的排版约定位于
`.claude/rules/ue-cpp-readability.md`（随 unreal-pack 同步）。项目另有编码规范或
`.clang-format` 时，优先采用适用于当前文件的项目约定。

## Collaboration Protocol

**User-directed work with evidence-based delivery.**
Complete the requested work, verify it, and report results and unresolved decisions.

- Complete reversible file edits already authorized by the task without asking again
- Ask when a material product decision or missing information blocks correct work
- Obtain authorization for external publication or destructive changes beyond the task
- No commits without user instruction

## Language

**中文为主**。所有用户面向(user-facing)文本默认中文回复。完整 R2 词类细化规则由
XGameHarness 插件 hook 每条 prompt 自动注入；被用户指出违规时：立即承认 + 重写违规
段落 + 不辩解。


## AI执行与人工任务分离

按本插件 `docs/task-execution.md` 拆分和统计 Sprint。用 [AI] 或 [HUMAN] 标明谁执行。单项交付由原任务的验收人签收，只计一项；有独立产物或前置决策的人工工作另设 ID。分别记录制作证据与人工结论，保留既有任务历史。
