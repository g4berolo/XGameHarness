---
managed-by: XGameHarness/unreal-pack
paths:
  - "client/Source/**/logic/**"
  - "client/Source/**/Logic/**"
  - "client/Source/**/Gameplay/**"
  - "client/Source/**/gameplay/**"
---

# Gameplay Code Rules

适用于 UE 游戏业务逻辑。目录约定不同时，在项目规则中映射实际逻辑模块。界面实现按 `ui-code.md`，测试另查 `test-standards.md`。

- 所有 gameplay 数值必须来自外部 config / data asset（DataTable / `UPrimaryDataAsset`，或项目 ADR 约定的等价方案），**禁止硬编码**
- 所有 time-dependent 计算使用 `DeltaSeconds`（`Tick(float DeltaSeconds)`）— frame-rate independent
- 业务逻辑层 **不得反向依赖 UMG / Widget**，界面层可正常引用控件 — 通过 Delegate / Multicast / GameplayMessage Subsystem 等事件机制做跨系统通信
- 明确系统边界，复用项目已有接口。存在多实现、替身测试或跨层依赖时再考虑 `UInterface` 或抽象基类。
- 状态机使用 `UStateTreeComponent` 或显式 transition table 文档化 states + transitions
- 所有 gameplay 逻辑必须可单元测试 — 用 `UAutomationTest` 把逻辑与表现分离（见 `tests/` 规则）
- 代码注释标注本特性实现的 design doc（如 `// Implements: design/gdd/permadeath.md §3.2`）
- **禁止 static singleton 持有游戏状态** — 用 `UGameInstanceSubsystem` / `UWorldSubsystem` + 构造时注入

## Examples

**Correct** (data-driven + DeltaSeconds + Subsystem):

```cpp
void APlayerCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	const FStatsRow* Stats = StatsTable->FindRow<FStatsRow>(StatRowName, TEXT("Tick"));
	if (!Stats)
	{
		return;
	}

	const float Speed = Stats->MovementSpeed * DeltaSeconds;
	AddMovementInput(GetActorForwardVector(), Speed);
}
```

**Incorrect** (hardcoded + no delta + direct UI ref):

```cpp
void APlayerCharacter::Tick(float DeltaSeconds)
{
    const float Speed = 5.0f;  // VIOLATION: 硬编码 gameplay 数值
    AddMovementInput(GetActorForwardVector(), Speed);  // VIOLATION: 未使用 DeltaSeconds
    HUD_Widget->UpdateHealth(Health);  // VIOLATION: 直接引用 UI
}
```
