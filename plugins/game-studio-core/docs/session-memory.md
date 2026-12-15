# 项目工作记忆

Claude 和 Codex 共用这份目录。只查当前开发者、当前项目和任务需要的记录。记忆是历史材料，不能替代本人指令、当前文件、Git 或正式验收。

## 从哪里开始

1. 在 XGS 工作室，会话的 `XGS_STUDIO_PROJECT` 必须与项目根目录一致。用 `XGS_STUDIO_LOGIN` 精确匹配 `.claude/team.json` 中的成员键。登录失效、项目不符或名册缺项时跳过个人记忆，不能改用机器的 Git 署名。在线工具的同项目 `actor` 可供核对。此绑定只用于个人记录归属，线上操作仍由服务端鉴权。
   独立使用时依次匹配项目的 Git 用户名和邮箱。身份未确认时不读写个人目录，尤其不能写到 `unknown/`。
2. 续作、切换模型、压缩恢复或交接时，打开 `team/session-state/{identity}/active.md`，按任务编号、Sprint、标题、文件路径查找。不同 Sprint 可以并行，不默认续接第一条。
3. 在项目根目录运行以下命令。XGS 工作室优先使用 Hook 指出的插件脚本 `scripts/session_memory.py`。项目旧版 `index.py` 缺少 `XGS_STUDIO_LOGIN` 支持时不要运行它，避免误读其他成员的记录。搜索直接读 Markdown，多个关键词取交集。未安装脚本时按目录用文件搜索，先查退役清单，按需打开命中的摘要。无匹配时明确说明，不捏造进度。

```sh
python team/session-state/index.py identity
python team/session-state/index.py search 任务编号
python team/session-state/index.py search 相机 缩放
python team/session-state/index.py search 相机 --history
python team/session-state/index.py refresh
```

4. 核验相关文件、当前分支和提交、验收结果。旧方案冲突时列出来源，不能擅自裁决。多个可能的任务无法区分时先询问。向用户说明实际采用的记录及其验证边界。

## 文件归属

- `{identity}/sessions/<任务键>.md` 存放工作摘要。既有中文名、日期名、会话哈希名均可检索，不批量改名。
- `{identity}/active.md` 是个人工作索引。自动区按状态聚合任务，手写交接放在标记外。旧文件无标记时保留原文。不直接手改自动区。
- `{identity}/*.md` 兼容旧的个人备忘。无明确状态时一律标为「待核对」。阶段查 `plan/stage.md`，设计查 `design/gdd/`，架构决策查 `docs/architecture/`。
- `team/session-logs/`、`.codex/state/sessions/` 保存运行痕迹，不作为任务结论。宿主的个人自动记忆由各自管理。
- 本机退役清单在 `.claude/state/memory/{identity}/retired.md`，两端共用。每行 `- <SHA256> sessions/<文件名>.md`，相对个人目录。按 UTF-8 去 BOM、统一 LF 后计算。路径和内容都匹配才排除，包括历史搜索。不要从快照或其他分支自动恢复退役内容。

## 如何保存

在有实质进展、任务交接、重要决定、验证、失败或打回时更新摘要。纯问答和无痕探索不记录。延续已有任务时更新对应文件。并行工作各自使用不同的任务键，如任务号加子任务名或 Hook 提供的会话键。修改同一摘要前重读原文，出现并发变化时另存一份并保留来源。

```markdown
# 任务标题
- 任务：实际任务号或稳定标识
- Sprint：已确认的编号或名称
- 状态：进行中
- 更新：YYYY-MM-DD

## 目标与决定
记录约束、采用理由、失败过程、被替代关系及来源。
## 修改与验证
列出相对路径、提交、实际验证和未验证项。
## 阻碍与下一步
说明待确认的事项与继续工作的入口。
```

状态可用「进行中、待确认、受阻、已完成、待核对、已归档、已替代」。已归档和已替代只在历史检索中返回。未知字段留空，不推断结论。保留历史版本和失败证据，不存密码、凭据、完整聊天或个人私密信息。

写完执行 `refresh`。新版插件的启动、停止、压缩前和结束 Hook 也会刷新索引。Hook 不代写任务结论。没有 Hook 时仍可用文件和上述命令。禁止自动暂存、提交、推送或外发。
