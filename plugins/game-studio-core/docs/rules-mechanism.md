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
- 缓存只记录规则摘要，按宿主和会话隔离。内容变化、重新开始或压缩后会重新匹配。缓存目录为 .claude/state/rules-injected，七天后清理过期摘要。无会话编号时不跨调用缓存。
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
| `paths` | 必填 | YAML 列表 of POSIX glob patterns（仓库相对路径） |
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
