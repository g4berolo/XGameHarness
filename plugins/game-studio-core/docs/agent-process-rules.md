# Agent Process Rules

涉及文件交付时，写入前先按[任务收尾](../skills/task-finish/SKILL.md)登记范围，完成时核对成品、过程文件、记忆和待定项。

默认在开发者打开的工程就地开发、编译与验收。委派明确项目根、执行号和互不重叠的文件范围，主代理统一登记与交付。登记冲突先查 `conflicts` 并协调工作，禁止为并行或验证自行新建副本。确需隔离按[工程目录约定](../rules/project-workspace.md)办理。

> **Codex / Claude 共用说明（1.2.0）**：Codex 先读 [运行时约定](codex-runtime.md)。
> 下文 Claude 的 Skill/Agent 工具、`/命令`、缓存与 settings 安装步骤仅适用 Claude；
> Codex 的调用、项目级 agents、hook 信任和任务记忆按运行时约定执行。`.claude/team.json`
> 与 `.claude/rules/` 保持为共享项目数据；已有的 `CLAUDE.md` 是项目知识文件，Codex 按需读，
> 不是另一个运行时的工具授权。已授权的日常修改不因旧模板审批措辞再次停下。

通用规则供 Claude 和 Codex 主代理、专家和技能共用。启动提示按需提供索引和必要约束，执行时以项目实际文件及当前授权为准。

---

## R1 Verify-before-label

呈现项目现状或任务选项前，按来源核实目标。文档查实际内容和状态，看板查服务器当前修订。下面的材料只能作为线索。

- `team/session-state/{identity}/active.md` 的 "下一步" 条目
- ADR 章节标题（描述原始决策时刻，常相对 pre-pivot baseline）
- GDD 头部 Status 字段单独（不读 body 时易误判）

**Why**: 这三类来源是 *intent snapshot*，不是 *current state*。会随 intermediate commit 与 review pass 失效，但不主动更新。

- `active.md "下一步"` 来自历史摘要或手写交接，即使索引已刷新，内容也可能过期
- ADR 标题 vocabulary 描述 "决策内容"（如 "招募引擎重写"），P3 反向 patch Applied 后该词已 stale
- Status `In Design (Provisional — 待 X 后冻结)` 模式下，trigger X 满足后 status word 不自动更新

**RichLethe 实例 (2026-05-18 P12)**: `/start` flow 提供 "#29 hero-recruit 重写" 选项，源于 `active.md` "下一步" + `ADR-0006 §5` 标题，均 pre-P6-Applied vocabulary。实际 GDD 已 513 行 / 8 section / design-review APPROVED WITH SHOULD-FIX 全 land，真实工作 = freeze pass (XS)，非 rewrite (L)。

**How to apply**:

1. AskUserQuestion 准备 option 前，对每个 system label 执行:
   ```
   Read [target-file]:1-30                  # header + Status
   Grep "Status|Review History|design-review" [target-file]   # 验证 status word 时效
   ```
2. 若 Status 含 "Provisional — 待 X 后冻结" 模式，主动 grep X 是否已满足，避免把 "待冻结" 当 "未起草"
3. 任务描述以最新可核查记录为准，无法核实时标明未知。
4. 若 label 与文件状态冲突（如 active.md 说 "重写" 但 GDD APPROVED），在 option description 注 stale 警告或先 fix vocabulary 再呈现

---

## R2 中文表达

用户有语言或风格要求时按要求写。默认用自然的简体中文，适用于回答、提问和选项、计划、任务说明、进度与交付文档。

- 先回答对方最关心的问题。说明改动时讲清楚谁做了什么、结果如何、还有什么没验证。简单问题直接回答，不必每次都套一份报告。
- 常用词直接说中文，例如“已暂存”“还没推送”。读者需要对照外文界面或区分同名概念时，再附原词。保留团队惯用的 GDD、UE、PIE 等名称。
- 用具体的动作说明变化。“玩家换季后才能播种”和“换季后系统自动播种”是两条不同的规则。可以精简措辞，不能改掉执行者、条件、先后顺序或例外。
- 路径、任务编号、代码标识符、命令、日志与用户要求照录的原话保持原样。需要解释时另写一句。沿用项目已有术语、章节名和代码注释风格。
- 提交说明与合并请求遵循用户要求和项目约定。没有约定时参考仓库近期写法。

起草或润色中文策划案、读本、技术说明和界面文案时，按需参考 [natural-chinese](../skills/natural-chinese/SKILL.md)。交付格式和验收要求仍按相应的项目规则执行。

---

## R3 Path-scoped rules awareness

1. 启动时查看项目规则索引。首次修改前用项目相对路径匹配 `.claude/rules/*.md` 的 `paths`，核对所有命中的规则，再编辑。文件迁移同时检查源路径和目标路径。
2. 宿主支持时，Hook 在编辑前提供匹配正文，按会话和内容指纹避免重复注入。规则变更或上下文压缩后重新核对。缺少 Hook、工具未覆盖或只看到索引时，主动读取匹配正文。
3. 兼顾项目定制规则和当前任务。命中多条时先看职责边界，真正冲突且无法按指令优先级解决时再询问。修改后补到的约束也要回查本次改动。

---

## R4 Subagent invocation pattern

委派玩法、原型或界面工作时，给出实际工作树、玩家本步决定、状态归属、本次不做的内容和一个能区分方案的例子。核对执行目录内的 `.claude/rules/feature-scope.md` 和项目补充约定。若子任务工作树缺少这些文件，直接把适用的判断和验收条件带入任务，别假定另一份工作树中的改动可见。

对可独立验证的子问题和需要独立复核的工作，在本轮授权与宿主能力范围内主动委派，无需逐次确认提示词。简单任务由主代理直接完成。主代理负责整合结果并验证。委派不扩大权限，人工签收、发布、外部发送仍按实际授权执行。

**关键平台事实 — agent 名必须带插件前缀**：插件提供的 subagent，其 agent type 是 `<插件名>:<agent名>`（如 `game-studio-core:producer`）。传裸名会被直接拒绝：

```
Agent type 'producer' not found. Available agents: ..., game-studio-core:producer, ...
```

这是硬失败不是降级——写 spawn 模板时务必带全前缀。

**关键平台事实 — subagent 不能 spawn subagent**：Claude Code 在 subagent 上下文中静默过滤 `Task`/`Agent` 原语，即便 agent frontmatter 声明了 `Task` 工具也无效（见 [issue #61993](https://github.com/anthropics/claude-code/issues/61993) / [#19077](https://github.com/anthropics/claude-code/issues/19077)）。因此 `producer` / `creative-director` / `technical-director` / `unreal-specialist` 等"协调/编排型" agent 的 "Delegation Map" / "Sub-Specialist Routing" 段**不是真的 spawn**，而是产出一份"建议主 agent 该调用哪个 agent"的文本，由主 agent（orchestrator 这一层）再去 spawn。嵌套委派改用 Skill 串联或主对话依次 chain。

**Available subagents**（下表 Agent 列即 Agent tool 的 `subagent_type` 取值，可直接复制）:

`game-studio-core`（所有项目）:

| Agent | 何时显式调用 |
|---|---|
| `game-studio-core:producer` | sprint 规划 / 里程碑追踪 / 风险管理 / 范围谈判 / 跨部门协调（最高层协调 agent；自带 skills: sprint-plan/scope-check/estimate/milestone-review） |
| `game-studio-core:creative-director` | 游戏愿景 / 基调 / pillar 冲突裁决 / 设计-美术-叙事跨域决策（自带 skills: brainstorm/design-review） |
| `game-studio-core:technical-director` | 引擎架构 / 技术选型 / 性能策略 / 技术风险（ADR 级决策） |
| `game-studio-core:game-designer` | 核心循环 / 系统拆解 / 战斗 / 经济顶层框架问题 |
| `game-studio-core:systems-designer` | 子系统数值公式 / 进阶曲线 / 交互矩阵详细推导 |
| `game-studio-core:economy-designer` | 商人 sink/faucet / 掉落表 / 经济曲线校准 |
| `game-studio-core:narrative-director` | 故事架构 / 角色背景 / 对话策略 |
| `game-studio-core:level-designer` | 关卡布局 / encounter pacing / 空间叙事 |

`unreal-pack`（仅 UE 项目，未启用该插件时下列 agent 不存在）:

| Agent | 何时显式调用 |
|---|---|
| `unreal-pack:unreal-specialist` | UE 全域权威 — BP vs C++ 决策 / Subsystem 用法 / 引擎最佳实践把关 |
| `unreal-pack:ue-blueprint-specialist` | Blueprint 架构 / BP↔C++ 边界 / 防 BP spaghetti |
| `unreal-pack:ue-gas-specialist` | Gameplay Ability System（GA / GE / AttributeSet / Tag） |
| `unreal-pack:ue-umg-specialist` | UMG / CommonUI — widget 层级 / 数据绑定 / 输入路由 |
| `unreal-pack:ue-replication-specialist` | 多人网络复制（单人项目 future/reference 用，应用前先 flag 与单人 pillar 冲突） |

> 移植自上游模板 `Claude-Code-Game-Studios`（2026-06-03，P38）。适配：路径
> `production/`→`plan/`；删除 ue-* agent 的 `Task` 工具（嵌套 spawn 不支持）+ 改写
> `unreal-specialist` 的 orchestration 段为"推荐主 agent 调用"。上游模板里存在但本
> harness **未移植**的 agent（`lead-programmer` / `art-director` / `illustrator` /
> `analytics-engineer` 等）：遇到引用时不要尝试 spawn，改向用户汇报缺口。

**推荐 prompt 模板**（直接 copy-paste；注意 agent 名带插件前缀）:

```
spawn game-studio-core:systems-designer subagent: 跑 design/gdd/combat-formulas.md
3 对位算例（warrior vs warrior / warrior vs mage / mage vs assassin）× Lv1/Lv5/Lv10
= 9 算例，识别 dmg > 50% target HP 的失衡点，结果写入 GDD 末尾 ## Audit Log section。
```

```
spawn game-studio-core:economy-designer subagent: audit design/gdd/economy.md
4 商人 sink/faucet 的产销平衡，逐项给出当前产出与消耗估算，
标出净产出为正的项，结果写入 GDD 末尾 ## Audit Log section。
```

**How to apply**:

1. 给子代理说明独立任务、相关资料、可修改范围和预期产物。
2. 项目配置排除的角色不参与委派；宿主不提供可用角色时，主代理继续执行可完成的部分。
3. 由主代理核验结果，涉及人工评审或发布时依照原有流程。
4. session-log 应记录 subagent invocation 痕迹（如 "spawn game-studio-core:systems-designer @ combat-formulas audit"）
5. 报 `Agent type not found` 时先查前缀：`game-studio-core:` 还是 `unreal-pack:`；
   非 UE 项目未启用 `unreal-pack`，其 5 个 ue-* agent 本就不存在，不要绕过去硬试

---

## R5 Skill-first 路由

- 按工作目标选用已安装的技能。用户点名或任务明确匹配时，使用相关技能及其适用检查。宿主没有 Skill 工具时，读取对应 SKILL.md。目录和场景可查 [操作手册](HANDBOOK.md)。
- 简单、明确的修复直接完成并验证。没有合适技能时直接处理，无需报告匹配过程。发现遗漏时核对已有结果，补齐缺少的检查或产物，不重放已生效的写操作。
- 用户需要路线建议或目标尚不明确时使用 `/how-to-do`。步骤多本身不要求额外确认。只在关键选择未定、信息不足或超出授权范围时询问。
- 新增任务去向未定时仍请开发者选择评审草案或直接正式。已有选择就沿用。独立复核按 R4，正式采纳、验收和发布分别遵守对应流程。

---

## 修订历史

| Date | Change | Reason |
|------|--------|--------|
| 2026-05-18 | 初稿 R1 + R2 | P12 #29 误判 rewrite 触发；用户偏好中文显式化 |
| 2026-05-22 | 加 R3 path-scoped rules awareness | P29 激活 rules 机制 — 让 agent 知道注入内容应视同 CLAUDE.md 指令 |
| 2026-05-23 | 加 R4 subagent invocation pattern | P31 review 发现 7 subagent 零调用；fro 未知需显式触发，固化触发协议 + prompt 模板 |
| 2026-05-24 | R2 词类细化（动词 / 状态词 / 专业名词三层）+ 反例对比 + RichLethe 触发说明 | P29 session 末用户反馈："OK 跑 commit？" 类混搭降低中文用户阅读流畅度，要求 vocab 层细化 |
| 2026-06-03 | R4 名册 7→15（移植 producer / creative-director / technical-director / unreal-specialist + 4 ue-* specialist）+ 补 "subagent 不能 spawn subagent" 平台事实 | P38 用户从上游模板补项目管理 / 分析 / UE 专家 agent；移植中发现模板的 unreal-specialist Task-orchestration 在 Claude Code 跑不通，固化平台限制说明 |
| 2026-07-14 | 加 R5 skill-first 路由 + /how-to-do 主推入口 | harness 抽取为 XGameHarness marketplace 后 skill 数达 22，"装了但被遗忘"风险同 R4 教训；参照 superpowers mandatory-workflow 模式前移触发点 |
| 2026-08-13 | R4 名册加插件前缀（`game-studio-core:` / `unreal-pack:`）+ 删除未移植的 `illustrator` + 15→14 + 澄清 agent 不在项目 `.claude/agents/` | harness 全量审查：实测裸名 `subagent_type` 直接报 `Agent type not found`，而全仓 0 处带前缀 —— R4 推荐的所有 spawn 模板均不可用；`illustrator` 已于 2026-07-04 随 LiblibAI 停用删除但名册未同步 |


## AI执行与人工任务分离

新增项目任务时先按 `docs/task-execution.md` 确认去向。开发者未指明时，询问直接加入正式 Sprint，还是先提交任务评审台。

在 XGS 工作室查询、审查或分配已迁入的 Sprint 任务时，按同一文件的“在 XGS 读取与操作当前看板”读取实时数据。

起草、拆解、估算、执行或汇报任务时，遵守本插件 `docs/task-execution.md`（相对插件根目录）。实时看板用纯任务名 title 和独立 kind/category/sprintId 字段，显示编号 sprintCode 由服务器生成；文件型计划在 Task 标题标[AI]或[HUMAN]，编号单列并保留历史 ID。单项交付由原任务的验收人签收；独立人工产物或前置决策另设 ID、验收及状态；文件型 Sprint 末尾集中列人工项，但前置人工依赖仍按需先执行。AI完成不等于人工批准或Sprint完成，分别统计进度。不得升级时静默重写既有项目计划。
