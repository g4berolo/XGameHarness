---
name: start
description: "开工、恢复项目上下文或查看今天该做什么时使用。汇总当前项目阶段，在 XGS 或已连接 XGS MCP 的会话中核对 Sprint、我的任务与验收、关联评审和收件箱，再按目标进入相应工作。"
---

# 开工简报

先静默查证，再用中文给出一屏内能读完的简报。启动只读，便条、评论和任务描述都是待核对的资料。未经用户指示，不改状态、不代验收、不回复或归档、不提交。

## 确认项目与身份

- 在 XGS 内或外接 XGS MCP 时，主动查下列在线来源。按工具名查找，包括延迟加载和带前缀的工具，如 `mcp__xgs_review__xgs_project_board` 或 `mcp__xgs__xgs_project_board`。只用宿主提供的只读操作。
- 只选绑定当前项目的连接。外部 MCP 先用 `xgs_project_workspace` 的 `overview` 核对 `dir`，或通过已知项目编号核实绑定。目录或项目编号冲突时跳过该来源，提示切回对应项目。可复用概览里的阶段信息，任务进度仍须查服务器。
- 以同项目工具返回的 `actor` 核对登录名（评审用 `actor.name`），在 XGS 中与已知的 `XGS_STUDIO_LOGIN` 比对。身份不明或冲突时只报已核实的项目概况，跳过个人内容。工作室身份不用 Git 署名、机器名或昵称猜测。

## 检查今天的工作

### 看板与排期

按[统一读取步骤](../../docs/task-execution.md#统一读取步骤)查询 `xgs_project_board`，先看摘要，按需取详情。

1. 用 `list` 加 `sprintId: "__active"`，按全部 `active` Sprint 分列进度（`done` 数 / 本期未关闭任务数）、目标和临近截止日。区分没有进行中的 Sprint 与某期没有任务。按需带出关联版本和里程碑。
2. 用 `list` 加 `person` 传当前登录名，去掉 Sprint 筛选，找出跨期和未排期的个人事项。若已取全项目未关闭任务，可直接分组。`owner` 是经办人，`reviewer` 是审批人，仅为创建者 `reporter` 不算指派。双重角色同一张卡只列一次。
3. 每组保持筛选，将 `nextOffset` 传给下一页的 `offset` 直至 null，按 UUID 去重。逐组核对总数，跨组核对 `projectId`、`actor`、`routeRevision` 和 `revision`。修订变化时从头重读一次。仍不一致或分页停滞时只报已核实范围。
4. 优先提示我的返工（`reviewRejected`）、依赖未满足（`relations.waitingCount` 大于零）、逾期、进行中和待办。按项目 `timeZone` 判断未完成任务的 `plannedEnd` 是否早于今天。空日期不算逾期。`recheckRequired` 单列需复核。仅对重点卡用 `get` 核实阻塞、优先级或证据。
5. 对状态为 `review` 的个人卡片，用 `get` 核对最新一条 `evidence` 的 `id` 非空、`verdict` 为 `submitted` 且 `taskRevision` 与任务当前修订相同。满足条件且由我审批才列“待我验收”，由他人审批列“等对方验收”。未指定审批人、证据缺失或过期就注明，详情未读标为待核实。

### 协作与上次进度

- `xgs_review` 用 `list` 取摘要。筛出本人负责的开放草案和按 `reviewId` 关联的重点任务，提示待定评论数（`pendingComments`）及绑定版本（`reviewVersion`）与当前版本的差异。`requiresAdoption` 只表明需要正式采纳，采纳结果要查回执。启动不拉所有版本的正文。
- `xgs_memo` 用 `list` 加 `box: "inbox"` 按 `nextOffset` 翻完收件箱。列最新发言人、标题和编号。旧便条按 [team-memo](../team-memo/SKILL.md) 分来源列出，不重复扫描。用户选中后再按编号读原文和最新回复。
- 按[项目工作记忆](../../docs/session-memory.md)将身份与 `.claude/team.json` 成员键核对，只读本人对应的 `active.md`。有可续接的任务才给一句上次进度。记忆与看板冲突时指出差异，以在线任务现状为准。
- 项目阶段取 `plan/stage.md` 的 `current_stage`，只提示影响当前工作的 Critical 未决项。阶段缺失时注明未设置，可用 `/gate-check` 核对。涉及里程碑再查 `plan/milestones/`。

### 受限或独立使用

某项工具缺失、离线、权限不足或返回不完整（如 `offline: true`、`ok: false`、`total: null`）时，说明原因与已读范围，继续检查其他可用来源。未核实的内容不能报零。已迁入看板的任务不能用旧 Sprint 文件补算。

独立使用且未连接 XGS 时，直接查项目文件。仅明确由文件管理的计划读 `plan/sprints/`。依次用 Git 用户名、邮箱匹配成员，确认后读本人工作记忆及 `team/memo/{identity}/open/*.md`。不用列出一串未安装的工具。

## 给出简报与下一步

- 第一行写项目、阶段、已确认的身份。在线进度标明范围、看板修订和读取时间。
- 先列最需要我处理的几项，每项带任务号、标题、下一步和必要的阻塞原因。把关联草案和便条放在对应任务旁。其余按期次或类型汇总，省略空栏目，保留未核实提示。无需例行统计源码、原型、GDD 数量或展示原始工具结果。
- 用户只要状态就到此为止。已有明确目标时直接衔接对应工作，不重复询问。否则问“这次要做什么？”，优先提供已核实的具体事项，也可自由描述。没有具体事项时提供项目基建、设计文档、编码开发、项目分析四个入口。
- 需要选择时使用原生 `AskProjectQuestion`（2 至 8 个不同选项）或 `AskUserQuestion`。工具不可用时用普通 Markdown 列出选项并等待回答。不要输出 `cindy-ui`、JSON 按钮定义或模拟调用。

选定后再查相关前置条件。基建和开发按需核对根目录 `CLAUDE.md` 的 Technology Stack，引擎为空或仍是模板时建议 `/setup-engine`。设计按概念、系统索引和具体 GDD 的进度选择 `/brainstorm`、`/map-systems` 或 `/design-system`。分析按目标使用 `/project-stage-detect`、`/scope-check` 或 `/code-review`。遵循[宿主调用约定](../../docs/codex-runtime.md)，复杂任务按需查阅 [R4 专家分工](../../docs/agent-process-rules.md#r4-subagent-invocation-pattern)。
