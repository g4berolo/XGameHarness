# 项目契约 —— 一个「当前版本」的项目该有什么

> **Codex / Claude 共用说明（1.2.0）**：Codex 先读 [运行时约定](codex-runtime.md)。
> 下文 Claude 的 Skill/Agent 工具、`/命令`、缓存与 settings 安装步骤仅适用 Claude；
> Codex 的调用、项目级 agents、hook 信任和任务记忆按运行时约定执行。`.claude/team.json`
> 与 `.claude/rules/` 保持为共享项目数据；已有的 `CLAUDE.md` 是项目知识文件，Codex 按需读，
> 不是另一个运行时的工具授权。已授权的日常修改不因旧模板审批措辞再次停下。

## Codex 项目必需项（1.2.0）

| 路径 | 来源／作用 |
|---|---|
| `AGENTS.md` 管理块 | `harness.py init/sync` 合并，保留项目其它内容 |
| `.codex/xgameharness.md` | 运行时与记忆规则，定制后保留 |
| `.codex/agents/<pack>--<role>.toml` | 从共享角色生成；core 8 个，UE 按需 5 个 |
| `.codex/harness.json` | 来源、版本和生成文件哈希；不代表引擎验证通过 |
| `.claude/team.json` | 共享身份；**由服务器／管理员下发，脚本不生成**，缺失时 `init/sync` 退 3 |
| `.claude/settings.json` | Codex 运行时不读，但 `init/sync` 在缺失时按已装 pack 写入（已存在不覆盖）；不写它 Claude 侧整个 harness 不加载 |
| `.claude/rules/*.md` | 共享规则；删除 managed-by 固定项目定制 |
| `plan/stage.md` | 与 Claude 相同的阶段事实源 |
| `CLAUDE.md` | 缺失时补共享 Technology Stack 模板；已有项目内容保留 |
| `.gitignore` 中 `.codex/state/` | 本地 hook 日志与摘要快照不提交 |

Codex 运行时自己不读 `.claude/settings.json`，也不需要把 Bash hook 复制进项目；但那个
文件仍是项目必需项，由 `harness.py` 写 —— 否则同一个仓库在 Claude 里是没接入状态。
XGS 的两个引擎也读取这份插件声明。报未启用插件时，先核对实际项目路径与本机项目关联，
见 [XGS 目录排查记录](xgs-project-path-troubleshooting.md)，不要从当前 Codex 工作区推断 XGS 目录。
团队目录与 GDD/ADR 路径保持下表不变。任务摘要使用
`team/session-state/{identity}/sessions/{session-key}.md`；按[项目工作记忆](session-memory.md)生成个人 active.md 索引，手写交接保留在自动区外。


本文件是**唯一真相源**，回答一个问题：一个接入了 XGameHarness 的项目，在当前
harness 版本下必须有哪些文件和目录。

> **它不回答「这些文件放在哪个仓里」。** 接了工作室服务器的项目是**两个仓**
> （游戏工程仓 + 只装 `plan/ design/ team/` 的文档仓），服务器上还要配名册和
> 写入令牌 —— 那件事在 [`repo-and-deploy.md`](repo-and-deploy.md)。
> **两份分开是有意的**：这一份说「该有什么」，那一份说「摆在哪儿、怎么部署」，
> 合成一份的话，不接服务器的项目会以为自己也得建两个仓。

两个消费方：

- `/project-init` —— 新项目按此清单建全
- `/harness-upgrade` —— 老项目按此清单查缺，补上 harness 后来新增的东西

**改动 harness 时新增了任何项目侧必需文件，必须同时在这里加一行**，否则老项目
永远不会知道它的存在。这条规则的存在本身就是因为踩过：`plan/stage.md` 在
2026-08-17 成为必需项，而所有已接入项目都没有补上的路径。

---

## 分发方式：三档

理解这三档，才能理解为什么需要 `/harness-upgrade`。

| 档 | 内容 | 怎么更新 |
|---|---|---|
| **A. 插件本体** | skills / agents / hooks / docs / templates | `claude plugin marketplace update XGameHarness` + `claude plugin update <plugin>@XGameHarness` + **重启**。缓存按 commit SHA 分目录钉版本，**不要假设它会自己更新** |
| **B. rules 实例** | `.claude/rules/*.md` | `/sync-rules`（带 `managed-by` 标记的跟随更新，删了标记的固定为项目版） |
| **C. 项目文件** | 下面的清单 | `/harness-upgrade`（本文件驱动） |

A 档是插件缓存，B / C 档是项目仓库里的真实文件。**C 档没有任何自动机制** —— 这
正是本文件存在的理由。

---

## 必需项清单

`{identity}` = `.claude/team.json` 里的 identity key。多人项目每人一份。

| # | 路径 | 来源 | 缺了会怎样 | 引入版本 |
|---|---|---|---|---|
| 1 | `.claude/team.json` | **由服务器／管理员下发，本地不生成、不问询**：单仓项目由管理员提交进本仓，拆了文档仓的用 `harness.py roster --from <docs-repo>` 取回（本地副本是缓存，会被覆盖）。不接服务器的项目才按 `project-template/.claude/team.json.template` 手写，`git_users` 与 `git_emails` 两个字段都要填 | `resolve-identity.sh` 映射不上 git 账号，全流程退化成 `unknown`，多人协作互相踩目录；`harness.py init/sync` 以 **exit 3** 打印 `NEEDS-ROSTER`（其余文件照常写完） | 初始；下发化 **1.3.0** |
| 2 | `.claude/settings.json` | `harness.py init/sync` 缺失时按已装 pack 写入（模板 `project-template/.claude/settings.json`，已存在不覆盖）；Claude 分支 `/project-init` 核对即可 | 插件市场订阅和 `enabledPlugins` 缺失，harness 在 Claude 侧整个不加载 —— 而 `.claude/rules/` 与 `.claude/team.json` 照样在，看起来像已接入 | 初始；脚本写入 **1.3.0** |
| 3 | `.claude/harness-config.json` | `project-template/.claude/harness-config.json` | `suggest-subagent` 钩子无法读 `excludedAgents`；`syncedHarnessCommit` 水位丢失 | 初始 |
| 4 | `.claude/rules/*.md` | `/sync-rules` | path-scoped 规则不注入 | 初始 |
| 5 | `CLAUDE.md` | `project-template/CLAUDE.md` | 项目上下文、协作协议、语言规则缺失 | 初始 |
| 6 | `.gitignore` 含 `.claude/state/` 与 `.claude/settings.local.json` | `project-template/.gitignore` | 钩子运行时状态和本机私有配置被提交 | 初始 |
| 7 | **`plan/stage.md`** | `docs/templates/stage.md` | `/gate-check`、`/project-stage-detect`、`/start`、`/how-to-do` 四个消费方失去阶段真相源，只能退化为启发式猜测 | **2026-08-17** |
| 8 | `design/gdd/` | 目录 | GDD 类 skill 无处落盘 | 初始 |
| 9 | `plan/` | 目录 | sprint / milestone 无处落盘 | 初始 |
| 10 | `docs/architecture/` | 目录 | ADR 无处落盘 | 初始 |
| 11 | `team/session-state/{identity}/` | 目录 | 会话状态恢复失效 | 初始 |
| 12 | `team/session-logs/{identity}/` | 目录 | `session-stop` / `pre-compact` 钩子无处写 | 初始 |
| 13 | `team/memo/{identity}/open/` 与 `closed/` | 目录（**必须两层**） | `/start` 扫不到任何 memo。平铺一层 `team/memo/` 不符合契约 | 初始 |

### 可选项（按项目类型）

| 路径 | 条件 | 来源 |
|---|---|---|
| `docs/engine-reference/unreal/` | UE 项目 | `/setup-engine` |
| `.claude/docs/technical-preferences.md` | 定过技术偏好的项目 | `docs/templates/technical-preferences.md`，`/setup-engine` 首建 |
| `team/memo/harness/{open,closed}/` | 把本项目当 harness 试验田时 | 目录。用来收「harness 该改什么」的反馈，`/start` 会自动浮出 |

---

## 同步水位

`.claude/harness-config.json` 里的 `syncedHarnessCommit` 记录**上一次 C 档项目文件
同步到的 harness commit**。

```json
{
  "excludedAgents": [],
  "syncedHarnessCommit": "4a6c3f0"
}
```

- `/project-init` 写入初始值
- `/harness-upgrade` 读它决定要看哪一段区间的变化，完成后写回
- 字段缺失 = 该项目早于本机制（2026-08-18 之前接入），按「全量核对本清单」处理

**它只描述 C 档。** A 档插件版本以
`~/.claude/plugins/installed_plugins.json` 里的 `gitCommitSha` 为准，B 档 rules 以
文件内容比对为准 —— 三档各有各的判据，不要用一个水位号去代表另外两档。


## 美术资产总览（1.2.2）

有美术资产的项目采用 [美术资产契约](art-assets.md)（插件 docs/art-assets.md）：`design/art/assets.json`、`design/art/reviews/` 与实际源文件/导出物/引擎路径。旧项目先映射不搬迁；模板 docs/templates/art-assets.json，空表不等于全项目无资产。
