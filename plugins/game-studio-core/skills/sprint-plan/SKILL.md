---
name: sprint-plan
description: "起草或更新 Sprint、创建和编辑项目任务、拆分子任务、关联前后置、调整人员与进度、记录验收或查询状态。新增任务时确认直接写入正式 Sprint 或提交任务评审，按开发者的选择执行。"
allowed-tools: Read, Glob, Grep, Write, Edit, Agent, AskUserQuestion, mcp__xgs_review__xgs_project_board, mcp__xgs_review__xgs_review, mcp__xgs_review__xgs_project_documents
---

起草或交付设计文档时，先按[设计交付与任务关联](../../docs/design-delivery.md)确认“评审草案 / 直接正式”的去向，沿用已明确的选择，并把实际原文、读本和候选版本关联回原任务。后续示例路径服从该选择；草案不写入正式 GDD/读本或正式系统索引。


仅修改看板时核对服务器任务结果。若另写了 Sprint 文件或设计文档，按[交付检查](../../docs/design-delivery.md#交付前核对文件和回执)分开报告本机保存、团队发布和未完成的交接。

参数：[new|update|status]


> **运行时适配**：先按需读取本插件 [`docs/codex-runtime.md`](../../docs/codex-runtime.md)。
> Codex 用 `$技能名` 或读取 SKILL.md；共享流程中的 Claude 工具名按宿主现有能力执行。
> `${CLAUDE_PLUGIN_ROOT}` 是本 SKILL.md 向上两级的插件根，不假定它在普通终端里存在。

When this skill is invoked:

## 执行类型与任务拆分（必须）

先读[任务执行规则](../../docs/task-execution.md)。新增任务按“新增任务由开发者选择去向”处理，选择评审的条目转交 `proposal-review`。按独立交付物计数。甲编写 GDD、乙签收时只建一张任务卡，甲为经办人、乙为验收人。需要正式采纳时附候选版本、正式路径和采纳回执。乙另行制作参考图或做独立前置决策时才另设人工任务。

按[子任务与任务关联](../../docs/task-execution.md#子任务与任务关联)区分独立子任务、前置依赖与普通关联。列出谁交付、谁在等、哪些验收受影响。草案中写清拟议关系，获准直接操作看板时优先复用已有卡。新增子任务用 `task.create` 带 `parentId`，已有任务用 `task.link`，按 UUID 核对两端。跨 Sprint 结转前检查受影响的任务，不自动改其他人的排期。

## 工作室实时看板

同一项目可同时进行多个 Sprint。查询“当前 Sprint”时列出所有进行中的 Sprint，按期分别汇总。写入前用明确的 Sprint 编号、名称或已定位任务的归属核对目标 ID。若仍有多个可能的目标，先请开发者指定，不默认选第一期。启动一期时保留其他期的状态。结束时只结转该期未完成的任务，确认去向为指定的未结束 Sprint 或未排期，不改变交付版本。

通过 `xgs_project_board` 按[统一读取步骤](../../docs/task-execution.md#统一读取步骤)核对目标 Sprint、服务器修订、任务编号、经办人、审批人和证据。对已迁或直接建在主看板的任务，使用工具执行用户要求的创建、编辑、改派、进度调整、证据提交、验收与关闭恢复；Sprint 和版本也使用对应 action 管理。保留当前身份权限、修订冲突和幂等重试约束，以服务器回执确认结果；不要改旧文档冒充看板写入。若宿主仍只提供 `list/get`、客户端离线或权限不足，说明哪些改动待处理。只知道旧文档里的编号时先查迁入映射。

创建或编辑看板任务时按[编号、标题与分类](../../docs/task-execution.md#编号标题与分类)提交纯任务名 `title`，分别设置 `kind`（AI/HUMAN）、`category`（feature/polish）和目标 `sprintId`。显示编号 `sprintCode` 由服务器分配，只在回执中读取；例如 `S3-001-P` 不进入标题，也不由 agent 计算。计划起止日期使用 `plannedStart` / `plannedEnd`；未知日期保持未知，不推造。类别与必要性分别判断，不能把可选任务自动当优化。

## 文件型 Sprint 的格式契约

- 新计划使用 `plan/sprints/sprint-[N].md`，保留 `## Sprint Goal`、`## Capacity`、
  `## Tasks`、`## Definition of Done`。优先级是 Tasks 内的三级标题，不能把
  `## Must Have` 当成 Tasks 的替代。正文可以中文，结构键沿用模板。
- 任务表保留 `ID | Task | Agent/Owner | Est. Days | Dependencies | Acceptance Criteria | Status`。
  ID 必须唯一且稳定（例如 `S2-001`），只写在 ID 列，不重复写进 Task 标题；拆分后保留父子关系，不重编号已执行的任务。保留 `S[N]-H01`、`-P` 等历史编号及引用，不把实时看板的自动编号规则批量套用到旧文件。
- 每项任务在 DoD 中至少有一条以完整 ID 开头的复选框，例如
  `- [ ] S2-001 验收条件与证据`。`[ ]` 未验收、`[~]` 部分完成、`[x]` 全部验收通过。
  整轮“所有任务完成”的复选框不能替代逐任务记录。Status 是说明，须与 DoD 一致；
  同一交付的视觉审核写在原任务的验收条件中，列明验收人、目标版本和证据，未通过前保留待验收状态。独立人工交付另列 ID。保留旧编号、历史引用和未完成项。不替用户批准，不把源码测试当引擎实测。
- 更新旧计划时先读原文件并保留文件名、ID、证据和未完成项。若需要规范化结构，
  原位调整标题/列名并保留引用；不能新建一份同内容的 sprint，不能凭叙述自动补 `[x]`。
  旧格式被 XGS 兼容读取不代表它是新计划的推荐格式。
- 写入后重新读取，核对文件名、Tasks 表、唯一 ID、每项 DoD 关联、状态与证据是否一致；
  有 XGS 源码时可用 `readSprints(projectDir)` 核对实际读取数量和 warnings。
  未运行看板解析时说明只做了格式检查，不宣称客户端已验证。

## 发布仍按文件管理的正式任务

给既有 Sprint 添加正式任务时，只修改指定计划的任务行和对应 DoD。核实现有 ID、任务状态和其他开发者改动，避免重复登记。仅要求本地登记或项目未接文档服务器时，核对正式文件后报告路径及新增 ID。

文档服务器管理的文件型 Sprint 在「发布改动」面板核对差异，由开发者确认发布。请核对服务器回执后报告正式任务 ID。

## 文件型计划编排

0. **List existing sprints** — Glob `plan/sprints/*` to see what is already
   planned. (This replaces a frontmatter `context:` block that never executed —
   `context:` is not a SKILL.md field.)


1. **Read the current milestone** from `plan/milestones/`.

2. **Read the previous sprint** (if any) from `plan/sprints/` to
   understand velocity and carryover.

3. **Scan design documents** in `design/gdd/` for features tagged as ready
   for implementation.

4. **Check the risk register** at `plan/risk-register/`.

For `new`:

5. **Generate a sprint plan** from the shipped template — Read
   `${CLAUDE_PLUGIN_ROOT}/docs/templates/sprint-plan.md` and fill it in. It is more
   complete than the outline below (Milestone Context, per-discipline capacity, task
   Status column, `S[N]-001` id convention). The outline below is only a fallback for
   when that template cannot be read:

```markdown
# Sprint [N] -- [Start Date] to [End Date]

## Sprint Goal
[One sentence describing what this sprint achieves toward the milestone]

## Capacity
- Total days: [X]
- Buffer (20%): [Y days reserved for unplanned work]
- Available: [Z days]

## Tasks

### Must Have (Critical Path)
| ID | Task | Agent/Owner | Est. Days | Dependencies | Acceptance Criteria | Status |
|----|------|-------------|-----------|-------------|-------------------|--------|

### Should Have
| ID | Task | Agent/Owner | Est. Days | Dependencies | Acceptance Criteria | Status |
|----|------|-------------|-----------|-------------|-------------------|--------|

### Nice to Have
| ID | Task | Agent/Owner | Est. Days | Dependencies | Acceptance Criteria | Status |
|----|------|-------------|-----------|-------------|-------------------|--------|

### Human Actions & Review
| ID | Task | Agent/Owner | Est. Days | Dependencies | Acceptance Criteria | Status |
|----|------|-------------|-----------|-------------|-------------------|--------|
| S[N]-H01 | [HUMAN] [独立人工交付，注明必要/可选] | 待指定 | 待估 | [实际前置依赖] | [交付物及人工操作记录] | Not Started |

## Carryover from Previous Sprint
| Task | Reason | New Estimate |
|------|--------|-------------|

## Risks
| Risk | Probability | Impact | Mitigation |
|------|------------|--------|------------|

## Dependencies on External Factors
- [List any external dependencies]

## Definition of Done
### AI Execution
- [ ] S[N]-001 [该任务的验收条件与证据；为每个真实任务生成对应项]
### Human Actions & Review
- [ ] S[N]-H01 [对应人工任务的操作/批准证据]

- [ ] All Must Have tasks completed
- [ ] All tasks pass acceptance criteria
- [ ] No S1 or S2 bugs in delivered features
- [ ] Design documents updated for any deviations
- [ ] Code reviewed and merged
```

6. **Write it to `plan/sprints/sprint-[N].md`** within the user's requested scope.
   Do not leave an explicitly requested plan only in the reply. Then perform the format checks above.

For `update`:

5. **Edit the existing sprint in place** — never regenerate it, that would discard
   completed status and carryover:
   1. Read the target sprint in `plan/sprints/`. Use the project's active sprint if no sprint was named and it is unambiguous.
   2. Match the requested changes to existing tasks and IDs. Ask only if the target sprint or scope remains unclear.
   3. Apply the changes with `Edit` (targeted row edits, not a rewrite).
   4. Move every removed-but-unfinished task into the Carryover table with a reason.
   5. Re-check the capacity total against the remaining days and flag any overflow.

For `status`:

5. **Generate a status report**:

```markdown
# Sprint [N] Status -- [Date]

## Progress
- AI: [完成/总数；无任务则不适用]
- Human: [完成/总数；待人工ID与负责人]
- Overall: [必要人工项未完成时不得报告Sprint全部完成]

### Completed
| Task | Completed By | Notes |
|------|-------------|-------|

### In Progress
| Task | Owner | % Done | Blockers |
|------|-------|--------|----------|

### Not Started
| Task | Owner | At Risk? | Notes |
|------|-------|----------|-------|

### Blocked
| Task | Blocker | Owner of Blocker | ETA |
|------|---------|-----------------|-----|

## Burndown Assessment
[On track / Behind / Ahead]
[If behind: What is being cut or deferred]

## Emerging Risks
- [Any new risks identified this sprint]
```

### Agent Consultation

For comprehensive sprint planning, consider consulting:
- `game-studio-core:producer` agent for capacity planning, risk assessment, and cross-department coordination
- `game-studio-core:game-designer` agent for feature prioritization and design readiness assessment
