# Path-Scoped Rules Mechanism

> **Codex / Claude 共用说明（1.2.0）**：Codex 先读 [运行时约定](codex-runtime.md)。
> 下文 Claude 的 Skill/Agent 工具、`/命令`、缓存与 settings 安装步骤仅适用 Claude；
> Codex 的调用、项目级 agents、hook 信任和任务记忆按运行时约定执行。`.claude/team.json`
> 与 `.claude/rules/` 保持为共享项目数据；已有的 `CLAUDE.md` 是项目知识文件，Codex 按需读，
> 不是另一个运行时的工具授权。已授权的日常修改不因旧模板审批措辞再次停下。

本机制在编辑指定 path 的文件时自动向 agent 注入对应规则。基于 Claude Code hooks 实现，**非官方 API**（属 XGameHarness 自定义 convention）。

---

## 工作原理

Claude 和 Codex 共用 hooks/dispatch.py。SessionStart 只列路径索引与无路径限制的共用规则。按需看流程手册，不在启动时扫描整个源码树。

- 编辑前按项目相对路径核对索引。Read、Edit、Write、MultiEdit 和 apply_patch 的 PreToolUse 返回命中正文，PostToolUse 为补充。多文件补丁和移动同时检查新旧路径。
- 触发时机和上下文交付由宿主决定。没有 Hook、使用终端写文件或首次工具结果尚未返回时，主动读取适用规则。文件存在不等于宿主已信任和运行插件。
- 缓存只记录规则路径和内容指纹，按宿主、会话及宿主提供的 `agent_id` 隔离，不记用户提问。内容变化、重新开始或压缩后会重新匹配。缓存目录为 .claude/state/rules-injected，七天后清理过期摘要。无会话编号时不跨调用缓存。
- 正文允许项目定制，按下列约定管理来源。

## Rule 文件 schema

`.claude/rules/{rule-name}.md`：

```markdown
---
paths:
  - "design/gdd/**"
  - "design/_drafts/**"
---

# {Rule Title}

- 规则 1
- 规则 2
- ...
```

### Frontmatter

| 字段 | 必填 | 说明 |
|---|---|---|
| `paths` | 按路径触发时必填 | 项目相对路径的 glob 列表。省略时作为常驻规则，仅用于简短、带适用条件的共用要点 |
| `managed-by` | 可选 | 形如 `XGameHarness/<pack>`。带此标记的文件由 `/sync-rules` 跟随插件更新覆盖；项目定制后删掉该行即固定为项目版 |

### Glob 语法

| Pattern | 含义 | 示例匹配 |
|---|---|---|
| `foo/**` | foo 目录及任意深度子内容 | `foo/a.md`, `foo/x/y.md` |
| `foo/*.md` | foo 一级 `.md` 文件 | `foo/a.md`（不含 `foo/x/a.md`） |
| `**/foo.md` | 任意位置的 `foo.md` | `a/foo.md`, `b/c/foo.md` |
| `*.md` | 仓库根 `.md` 文件 | `README.md`（不含 `src/x.md`） |

由 `inject-rules.py` 内置 regex 转换实现（不依赖系统 glob）；语义参照 gitignore-style，**Windows 路径自动规范化**为 POSIX 比较。

---

## 开发和验收目录

[工程目录约定](../rules/project-workspace.md) 随完整同步进入 Codex 的 `AGENTS.md` 与 Claude 的常驻规则。已启用新版插件的旧项目在 Hook 触发时也会获得提醒。文件占用先查[任务收尾](../skills/task-finish/SKILL.md)的 `conflicts`，同一会话可能同时有多个任务，不自动接管、解锁或覆盖文件。

对于接入 Harness 的项目，启用的 `PreToolUse` 会检查可识别的 `git worktree add`、克隆当前仓库、递归复制项目根或 UE 工程目录，以及显式要求工作树的代理调用。创建前向开发者说明为什么需要副本、位置、预计占用、回迁与清理安排。被拦时仅对确实要执行的单次操作展示提示中的确认短语。开发者在原会话单独回复后重试原命令。有效期从拦截起算十分钟，换命令、换会话、转给子代理或重放均不能沿用。只在本机用户目录保存短期确认所需的摘要和随机码，不保存命令和对话正文。

检查依赖宿主启用并信任 Hook，且实际送达工具调用和用户输入。只注册技能目录时由项目入口和 XGS 提醒。间接脚本、变量展开、外部终端和未报告的工具调用无法保证拦截。普通分支查询、素材拷贝和在原工程运行 PIE 无需新建工程授权。副本许可不包含合并、推送和删除。

## 玩法与界面自审

开发者不必输入技能名。同步后 Claude 从项目规则加载 [简短要点](../rules/gameplay-intent.md)，Codex 从 `AGENTS.md` 直接读取同一段。只讨论方案、通过终端改文件、宿主未启用 Hook 时也有基础约束。终端命令本身不作路径推断。

启用 Hook 后，提到玩法、游戏界面、GDD 等内容时，已有的 `UserPromptSubmit` 会提前提供标准版详细规则。未命中关键词时仍有常驻要点和按路径检查。对已接入的旧项目，缺少这两份规则时临时使用插件副本，不写回项目。若项目定制了详细规则，仅按项目的路径约定加载。宿主没有加载入口或插件时，任何提示都无法保证送达。

Core 的 [feature-scope.md](../rules/feature-scope.md) 覆盖 GDD、玩法原型、独立 `Game/` 模拟代码和约定的 UE 玩法、界面目录。其他目录按任务主动读取，按需调整项目版 `paths`。独立模拟层无需引入 UMG。项目原有的 `docs/architecture/feature-scope.md` 等补充约定继续保留，重合部分核对一次即可。

升级插件后，在对应项目运行 Core 的 `scripts/harness.py sync`，UE 项目带上启用的 `--unreal-root`。先用 `--dry-run` 看清改动。只做 `sync-rules` 能更新规则文件，完整同步还会更新 Codex 受管入口和专家。已有 `CLAUDE.md` 保持原样。用 `doctor` 查看缺失和需核对项，再开新会话用普通请求检验，例如“设计一个寄售面板，成交后手续费不退，允许取消草稿”。检查是否区分草稿与生效状态、在确认前显示损失。Hook 只提供上下文，不拦截实现或判定玩法通过。

## 加新 rule 的步骤

1. **写规则文件** — `.claude/rules/{name}.md`，含 frontmatter `paths:`
2. **确认目标目录存在** — 若 `paths` 指向不存在目录，hook 不会出错但永远不触发
3. **下一个 session 自动生效** — 无需修改 hooks 或 settings.json
4. **可选：在受影响 GDD/doc 加 prose cite**，方便人类 reviewer 追溯规则来源

### 删除 rule

直接 `git rm .claude/rules/{name}.md`。已注入过的 session 中残留的 marker 文件可不清理（无害）。

---

## 验证

在隔离项目中分别运行 Claude 与 Codex 的 Hook。检查首次读取读本能命中设计规则，注释不截断路径列表。再次编辑同一文件只返回规则名。修改规则、压缩后再次读取，应获得新正文。发布前还需在实际宿主确认事件已触发。

## 提交范围核验

两端共用 Git 检查器。普通提交读暂存区，-a 和指定路径提交使用对应的工作区内容。动态命令、交互式暂存和复合命令无法可靠预判时给出提示。需要在真实提交时核验的仓库可在已有 pre-commit 链中调用 `python <插件目录>/hooks/dispatch.py index`，沿用 Git 提供的 GIT_INDEX_FILE。安装与升级不改项目 Git 配置；CI 校验检出的 JSON。
