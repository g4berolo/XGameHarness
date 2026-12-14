---
managed-by: XGameHarness/unreal-pack
paths:
  - "client/Source/*Tests/**"
  - "client/Source/**/tests/**"
  - "client/Source/**/Tests/**"
  - "tests/**"
---

# Test Standards

适用于本项目自动化测试代码（`UAutomationTest` 模块）。

项目可按模块建立 `<项目>Tests/`，也可将用例就近放在所属层的 `tests/` 或 `Tests/`。沿用项目现有结构，不因规则匹配不到就移动源码。使用其他布局时按项目补充路径，保留定制规则。

- 测试命名: `Test_[System]_[Scenario]_[ExpectedResult]` 模式
- 每个测试明确 **Arrange / Act / Assert** 三段
- Unit test 不依赖外部状态（文件系统 / 网络 / DB / Editor）
- Integration test 自清理（teardown 还原所有副作用）
- Performance test 指定可接受阈值 + 超阈 fail
- 测试数据写在测试内或专门 fixture，**不共享 mutable state**
- Mock 外部依赖 — 测试必须快 + 确定性
- 每个 bug fix 必有 regression test（能在 fix 前 catch 该 bug）

## Examples

**Correct** (UE5 `UAutomationTest` with Arrange/Act/Assert):

```cpp
IMPLEMENT_SIMPLE_AUTOMATION_TEST(
    FTest_HealthSystem_TakeDamage_ReducesHealth,
    "<Project>.Combat.Health.TakeDamage_ReducesHealth",
    EAutomationTestFlags::ApplicationContextMask | EAutomationTestFlags::SmokeFilter)

bool FTest_HealthSystem_TakeDamage_ReducesHealth::RunTest(const FString& Parameters)
{
    // Arrange
    UHealthComponent* Health = NewObject<UHealthComponent>();
    Health->SetMaxHealth(100.f);
    Health->SetCurrentHealth(100.f);

    // Act
    Health->TakeDamage(25.f);

    // Assert
    TestEqual(TEXT("Health reduced by 25"), Health->GetCurrentHealth(), 75.f);
    return true;
}
```

**Incorrect** (no descriptive name / no AAA / imprecise assertion):

```cpp
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FTest1, "Test1", EAutomationTestFlags::SmokeFilter)
bool FTest1::RunTest(const FString&)
{
    UHealthComponent* H = NewObject<UHealthComponent>();
    H->TakeDamage(25.f);                                       // VIOLATION: 无 Arrange
    TestTrue(TEXT("less than 100"), H->GetCurrentHealth() < 100.f);  // VIOLATION: 命名 + 不精确断言
    return true;
}
```
