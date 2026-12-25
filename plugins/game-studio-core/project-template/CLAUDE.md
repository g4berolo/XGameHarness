# <ProjectName> — Game Development Project

> harness（skills / agents / hooks / 流程规则）由 `XGameHarness` 插件市场提供
> （`g4berolo/XGameHarness` — `game-studio-core` + `unreal-pack`），随该仓库
> 发布新版本后显式更新。默认中文回复，保留标识符和日志原文。提交说明与合并请求按本项目约定。
> 通用流程文档（agent-process-rules / context-management / team-memo-protocol /
> rules-mechanism）见插件 docs/ 目录，需要时按需 Read。

涉及文件交付时，先用 `game-studio-core:task-finish` 登记，结束时预览清单。一次性输出放本次专属临时目录。记忆和杂项单独询问，未经授权不提交、不推送、不清理。

开发、委派和验收默认使用当前工程。先查旧登记，额外工程须明确授权，详见 `.claude/rules/project-workspace.md`。

## Technology Stack

- **Engine**: <engine + version>（UE 项目跑 `/setup-engine` 生成 engine-reference）
- **Language**: <languages>
- **Version Control**: Git

## Engine Version Reference

<!-- UE 项目: @docs/engine-reference/unreal/VERSION.md -->

> 首次使用？运行 `/start` 查看项目状态并开始工作。

## Project Structure

跨会话工作先读 [项目工作记忆](team/session-state/README.md)，检索个人索引与任务摘要。

<!-- 写项目自己的 directory-structure 后引入: @.claude/docs/directory-structure.md -->

harness 项目契约（hooks / skills 依赖的目录约定）：`design/gdd/`（GDD）、
`plan/`（sprint / milestone）、`plan/stage.md`（阶段 SoT：frontmatter
`current_stage` + sub-phase 矩阵）、`team/session-state/{identity}/`、
`team/session-logs/{identity}/`、`team/memo/{recipient}/{open,closed}/`、
`docs/architecture/`（ADR）。目录按需 lazy 创建，缺失时 hooks 静默降级。

## Technical Preferences

<!-- @.claude/docs/technical-preferences.md -->

## Coding Standards

玩法、原型或界面任务先读 `.claude/rules/feature-scope.md`，结合项目约定核对玩家决定、状态归属和验收场景。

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

默认用自然的简体中文，常用词不必附英文。把动作、条件和结果说清楚。
起草或润色中文内容时按需参考 `natural-chinese`。技术原文和设计者原话照录。
提交说明与合并请求沿用项目约定。详见插件 `docs/agent-process-rules.md` 的 R2。

## 任务与验收

当前 Sprint 和工作室便条分别核对在线项目看板与收件箱，未读完或离线时标明未知。旧文件仅用于追溯，独立文件型项目按实际约定维护。

起草、拆解、估算、执行或汇报任务时，遵守本插件 `docs/task-execution.md`（相对插件根目录）。实时看板用纯任务名 title 和独立 kind/category/sprintId 字段，显示编号 sprintCode 由服务器生成；文件型计划在 Task 标题标[AI]或[HUMAN]，编号单列并保留历史 ID。单项交付由原任务的验收人签收；独立人工产物或前置决策另设 ID、验收及状态；文件型 Sprint 末尾集中列人工项，但前置人工依赖仍按需先执行。AI完成不等于人工批准或Sprint完成，分别统计进度。不得升级时静默重写既有项目计划。
