---
name: code-review
description: "Performs an architectural and quality code review on a specified file or set of files. Checks for coding standard compliance, architectural pattern adherence, SOLID principles, testability, and performance concerns."
allowed-tools: Read, Glob, Grep, Bash
---

参数：[path-to-file-or-directory]


> **运行时适配**：先按需读取本插件 [`docs/codex-runtime.md`](../../docs/codex-runtime.md)。
> Codex 用 `$技能名` 或读取 SKILL.md；共享流程中的 Claude 工具名按宿主现有能力执行。
> `${CLAUDE_PLUGIN_ROOT}` 是本 SKILL.md 向上两级的插件根，不假定它在普通终端里存在。

When this skill is invoked:

1. **Read the target file(s)** in full.

2. **Locate the project's coding standards.** Read the applicable project instructions and the
   rules in `.claude/rules/` whose `paths` match the reviewed files. For UE C++, use the project's
   `ue-cpp-readability.md` and applicable formatter configuration. If the rule has not been synced,
   consult `rules/ue-cpp-readability.md` in the enabled unreal-pack. In a change review, report
   formatting findings on added or modified code.

3. **Identify the system category** (engine, gameplay, AI, networking, UI, tools)
   and apply category-specific standards.
   玩法、原型和界面按项目 `.claude/rules/feature-scope.md` 核对，缺失时用[插件自审规则](../../rules/feature-scope.md)。
   查新增状态的必要性，也查合并后会丢失的差异。用具体输入、预期和实际后果说明问题。
   核对确认前的风险提示、取消与重复提交。缺少运行证据时注明未验证，勿把推断当实测。

4. **Evaluate against coding standards**:
   - [ ] Public methods and classes have doc comments
   - [ ] At cyclomatic complexity 10 or above, check for missing cases and tangled responsibilities
   - [ ] Each method has a clear responsibility. Beyond roughly 40 lines of logic, check whether
         the steps belong together. Cite the specific responsibilities if a split would help.
   - [ ] Changed code makes independent operations and control flow easy to follow. For UE C++,
         check short branches, intermediate names, and the layout of reflection macros against
         the applicable rule. Flag compressed statements even in short methods.
   - [ ] State ownership and dependency lifetimes are explicit. Flag hidden global
         state when it breaks isolation between worlds, players or tests.
   - [ ] Tunable values follow the project's configuration conventions

5. **Check architectural compliance**:
   - [ ] Correct dependency direction (engine <- gameplay, not reverse)
   - [ ] No circular dependencies between modules
   - [ ] UI drafts and derived displays cannot drift into a second writable game state
   - [ ] Cross-system updates have clear ordering and happen once
   - [ ] Consistent with established patterns in the codebase

6. **Check design against current requirements**:
   - [ ] Single Responsibility: Each class has one reason to change
   - [ ] Existing variation points cover the variants actually required
   - [ ] Liskov Substitution: Subtypes substitutable for base types
   - [ ] Interface Segregation: No fat interfaces
   - [ ] Recommend new abstractions only for a concrete boundary, substitution,
         test need or project requirement. Name the failing case or requirement.

7. **Check for common game development issues**:
   - [ ] Frame-rate independence (delta time usage)
   - [ ] No allocations in hot paths (update loops)
   - [ ] Proper null/empty state handling
   - [ ] Thread safety where required
   - [ ] Resource cleanup (no leaks)

8. **Output the review** in this format:

```
## Code Review: [File/System Name]

### Standards Compliance: [passed / applicable checks]
[List failures with line references]

### Architecture: [CLEAN / MINOR ISSUES / VIOLATIONS FOUND]
[List specific architectural concerns]

### SOLID: [COMPLIANT / ISSUES FOUND / NOT APPLICABLE]
[Identify the current requirement affected by each issue]

### Game-Specific Concerns
[List game development specific issues]

### Positive Observations
[What is done well -- always include this section]

### Required Changes
[Must-fix items before approval]

### Suggestions
[Nice-to-have improvements]

### Verdict: [APPROVED / APPROVED WITH SUGGESTIONS / CHANGES REQUIRED]
```
