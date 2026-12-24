---
managed-by: XGameHarness/unreal-pack
paths:
  - "client/Source/**/UI/**"
---

# UI Code Rules

适用于本项目 UMG / Common UI C++ 代码（默认 `client/Source/**/UI/**`，按项目结构
调整 frontmatter 的 `paths:`）。

界面实现可直接使用 UMG、Common UI、Slate 和 Widget。保持业务逻辑独立，面板通过项目约定的接口读取状态或提交变更。

- 面板可保留选择和未确认的草稿。取消或返回时检查资源未变，确认后按实际生效结果刷新。切换对象、复用控件时清除过期预览，避免重复绑定导致多次提交。
- 只在需要时展开候选或解释。确认前直接呈现损失和不可逆后果，用最拥挤的数据检查小屏、大屏及焦点返回路径。
- UI **从不持有或直接修改游戏状态** — display only；通过 GameplayMessage / Delegate / `UGameStateSubsystem` 请求变更
- 所有 user-facing 文本通过 `FText::FromStringTable()` / 本地化系统 — 禁止硬编码 `FString` 给玩家看
- 所有交互元素同时支持键鼠 + 手柄（`Common UI` input routing；`UCommonUserWidget` 优先）
- 所有动画 / VFX 可 skip + 尊重 motion / accessibility 偏好
- UI 音效通过 audio event 系统触发，不直接 `UGameplayStatics::PlaySound2D`
- UI 不得 block game thread — 复杂逻辑用 `AsyncTask` / `FAsyncWorker`
- 可缩放字体 + 色盲模式必须实现 — 不是 optional
- 所有 screen 在最小 + 最大支持分辨率下截图测试
