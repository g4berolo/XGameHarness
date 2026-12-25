---
name: unreal-workflow
description: "Unreal Engine 专家入口：C++、Blueprint、GAS、UMG、复制与项目 Codex 专家安装。"
---

# Unreal 工作流

先核对当前项目根、`.uproject` 绝对路径、分支、目标配置和正在运行的编辑器。开发、编译和 PIE 默认使用同一份工程。模块被占用时，说明受影响的验证步骤，优先做不冲突的检查。确需关闭编辑器先请开发者保存并确认，不自行结束进程、另开工作树或复制工程。遇到文件登记冲突先按 Core 的 task-finish 核对并接续原任务。

报告 PIE 结果时核对实际启动的工程、加载的模块和新改动。若仅在获准的临时副本中通过，明确原工程尚未验收及回迁条件。不要让开发者把临时目录当成日常验收入口。

涉及资源交付时，在写入前用 Core 的 task-finish 登记路径。材质预览优先不落盘。需要试验关卡时放在个人 Developers 下独立的 XGH_Tasks 执行号目录，禁止清空 Developers 或 Tests。

在有授权的 UE 编辑器 Python 环境中，可用 `runpy.run_path(插件内脚本的绝对路径)["audit"](["/Game/Art/MI_Snow"])` 调用[只读依赖检查](../../scripts/task_asset_audit.py)。按实际包名替换示例，查看 depends、usedBy 和 risks。遇到缺失、重定向、脏包或试验区引用时先核对。还要检查配置、数据表、动态路径、外部 Actor、源件、旧版烘焙脚本、评审链接和加载复测。检查器只覆盖注册表可见的内容。

确认必要输入和包齐全后才能标记已核对。测试关卡和 UE 包的清理要单独取得授权，确认不在使用且没有保留需求，通过编辑器处理并复查，禁止直接删文件或调用强制删除。

插件根目录为本 SKILL.md 向上两级。先读取项目引擎版本和实际代码，再按任务读取
本插件 `agents/` 内对应角色说明及 `rules/` 内适用规则，不一次读全。

玩法和界面任务另查当前工作树的 `.claude/rules/feature-scope.md`，尚未同步时可读已启用的 game-studio-core 中的 `rules/feature-scope.md`。
先核对谁维护生效状态、玩家操作前能看到什么，再决定是否需要新增 UObject、子系统或控件。独立模拟层沿用自身数据接口。委派时带上同一范围与边界例子。

编写或评审 UE C++ 前，读取项目里的 `.claude/rules/ue-cpp-readability.md`。
尚未同步该文件时使用[插件内的 C++ 排版规则](../../rules/ue-cpp-readability.md)，并遵循项目已有的格式配置。

| 任务 | 角色文件 |
|---|---|
| UE 架构、引擎边界、打包 | `agents/unreal-specialist.md` |
| Blueprint / C++ 边界 | `agents/ue-blueprint-specialist.md` |
| Gameplay Ability System | `agents/ue-gas-specialist.md` |
| UMG / CommonUI | `agents/ue-umg-specialist.md` |
| 网络复制 | `agents/ue-replication-specialist.md` |

Claude 使用 `unreal-pack:<role>`。Codex 使用项目 `.codex/agents/` 中已安装的
`unreal-pack--<role>`；不存在时主 agent 读取角色执行，不能调用不存在的类型。
需要安装时定位已启用的 game-studio-core，从其实际根目录执行：

```text
python <core-root>/scripts/harness.py init --project <project-root> --unreal-root <this-plugin-root>
```

仅在用户或适用指令授权时委派；模型和沙箱继承当前宿主。角色中 Claude 特有的
tools/memory/maxTurns 元数据在 Codex 不生效，任务实际授权优先于旧角色审批措辞。

二进制资产用可用的编辑器工具修改。每次交付分开报告：文本代码验证、引擎编译、
PIE/打包运行、目标机性能、真人体验。未执行的项标记未验证，不从代码推断运行通过。
