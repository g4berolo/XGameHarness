---
name: project-stage-detect
description: "Automatically analyze project state, detect stage, identify gaps, and recommend next steps based on existing artifacts."
allowed-tools: Read, Glob, Grep, Bash, Write
---

参数：[optional: role filter like 'programmer' or 'designer']


> **运行时适配**：先按需读取本插件 [`docs/codex-runtime.md`](../../docs/codex-runtime.md)。
> Codex 用 `$技能名` 或读取 SKILL.md；共享流程中的 Claude 工具名按宿主现有能力执行。
> `${CLAUDE_PLUGIN_ROOT}` 是本 SKILL.md 向上两级的插件根，不假定它在普通终端里存在。

# Project Stage Detection

This skill scans your project to determine its current development stage, completeness
of artifacts, and gaps that need attention. It's especially useful when:
- Starting with an existing project
- Onboarding to a codebase
- Checking what's missing before a milestone
- Understanding "where are we?"

---

## Workflow

### 1. Scan Key Directories

Analyze project structure and content:

**Design Documentation** (`design/`):
- Count GDD files in `design/gdd/*.md`
- Check for game-concept.md, game-pillars.md, systems-index.md
- If systems-index.md exists, count total systems vs. designed systems
- Analyze completeness (Overview, Detailed Design, Edge Cases, etc.)
- Count narrative docs in `design/narrative/`
- Count level designs in `design/levels/`

**Source Code** (`client/Source/`):
- Count `*.cpp`/`*.h` files in UE5 project
- Identify major modules (subdirectories with 5+ files)
- Check for Player/, Gameplay/, AI/, UI/ subdirectories
- Estimate lines of code (rough scale)

**Planning Artifacts** (`plan/`):
- Read `plan/stage.md` — `current_stage` from its frontmatter, sub-phase status
  from its matrix. (There is no `plan/stage.txt`; it was merged into the
  frontmatter so the two could not drift.)
- 按[统一读取步骤](../../docs/task-execution.md#统一读取步骤)从 `xgs_project_board` 核对所有进行中的 Sprint。已迁计划不以 `plan/sprints/` 推断当前进度。明确标出阶段表与看板差异，无法读取时保留未知。
- Look for milestone definitions in `plan/milestones/`
- Find risk register in `plan/risk-register/`

**Prototypes** (`prototypes/`):
- Count prototype directories
- Check for READMEs (documented vs undocumented)
- Assess if prototypes are archived or active

**Architecture Docs** (`docs/architecture/`):
- Count ADRs (Architecture Decision Records)
- Check for overview/index documents

**测试** 检查项目约定的测试模块、源码下就近的 `tests/` 和仓库根 `tests/`。区分测试文件数量、实际执行结果与覆盖率。

### 2. Classify Project Stage

Stage SoT is `plan/stage.md`: `current_stage` in the frontmatter plus the
sub-phase matrix. **Always prefer reading it directly.** The heuristic below is
a fallback for projects that have no `plan/stage.md` yet — when you fall back,
say so in the report and offer to create one from
`${CLAUDE_PLUGIN_ROOT}/docs/templates/stage.md`.

| Stage | Indicators (fallback heuristic) |
|-------|----------------------------------|
| **Concept** | No game concept doc, brainstorming phase |
| **Pre-Production** | Concept exists; engine pinned, first ADR, MVP GDDs, thinnest end-to-end path, first sprint plan |
| **First Playable** | Core loop runs start to finish, placeholder art acceptable |
| **Vertical Slice** | One slice of the game is feature-complete at ship-quality |
| **Alpha** | Feature & content complete; every asset slot filled (placeholders allowed) |
| **Beta** | Content lock + perf pass + bug fix + localization in progress |
| **Release** | Explicit only (set by `/gate-check` Beta → Release gate) |

> 后续 stage（First Playable / Vertical Slice / Alpha / Beta / Release）通常显式经
> `/gate-check` 切换，不依赖 heuristic 自动检测。Sub-phase 详见 `plan/stage.md`。

### 3. Collaborative Gap Identification

**DO NOT** just list missing files. Instead, **ask clarifying questions**:

- "I see combat code (`client/Source/client/Gameplay/Combat/`) but no `design/gdd/combat-system.md`. Was this prototyped first, or should we reverse-document?"
- "You have 15 ADRs but no architecture overview. Should I create one to help new contributors?"
- "No sprint plans in `plan/`. Are you tracking work elsewhere (Jira, Trello, etc.)?"
- "I found a game concept but no systems index. Have you decomposed the concept into individual systems yet, or should we run `/map-systems`?"
- "Prototypes directory has 3 projects with no READMEs. Were these experiments, or do they need documentation?"

### 4. Generate Stage Report

Use template: `${CLAUDE_PLUGIN_ROOT}/docs/templates/project-stage-report.md` (bundled with this plugin)

**Report structure**:
```markdown
# Project Stage Analysis

**Date**: [date]
**Stage**: [Concept | Pre-Production | First Playable | Vertical Slice | Alpha | Beta | Release]

## Completeness Overview
- Design: [X%] ([N] docs, [gaps])
- Code: [X%] ([N] files, [systems])
- Architecture: [X%] ([N] ADRs, [gaps])
- Production: [X%] ([status])
- Tests: [X%] ([coverage estimate])

## Gaps Identified
1. [Gap description + clarifying question]
2. [Gap description + clarifying question]

## Recommended Next Steps
[Priority-ordered list based on stage and role]
```

### 5. Role-Filtered Recommendations (Optional)

If user provided a role argument (e.g., `/project-stage-detect programmer`):

**Programmer**:
- Focus on architecture docs, test coverage, missing ADRs
- Code-to-docs gaps

**Designer**:
- Focus on GDD completeness, missing design sections
- Prototype documentation

**Producer**:
- Focus on sprint plans, milestone tracking, roadmap
- Cross-team coordination docs

**General** (no role):
- Holistic view of all gaps
- Highest-priority items across domains

### 6. Request Approval Before Writing

**Collaborative protocol**:
```
I've analyzed your project. Here's what I found:

[Show summary]

Gaps identified:
1. [Gap 1 + question]
2. [Gap 2 + question]

Recommended next steps:
- [Priority 1]
- [Priority 2]
- [Priority 3]

May I write the full stage analysis to plan/project-stage-report.md?
```

Wait for user approval before creating the file.

---

## Example Usage

```bash
# General project analysis
/project-stage-detect

# Programmer-focused analysis
/project-stage-detect programmer

# Designer-focused analysis
/project-stage-detect designer
```

---

## Follow-Up Actions

After generating the report, suggest relevant next steps:

- **Concept exists but no systems index?** → `/map-systems` to decompose into systems
- **Missing design docs?** → `/reverse-document design client/Source/client/[Module]`
- **Missing architecture docs?** → `/reverse-document architecture`, or write an ADR from `${CLAUDE_PLUGIN_ROOT}/docs/templates/architecture-decision-record.md` (optionally via `game-studio-core:technical-director`)
- **Prototypes need documentation?** → `/reverse-document concept prototypes/[name]`
- **No sprint plan?** → `/sprint-plan`
- **Approaching milestone?** → `/milestone-review`

---

## Collaborative Protocol

This skill follows the collaborative design principle:

1. **Question First**: Ask about gaps, don't assume
2. **Present Options**: "Should I create X, or is it tracked elsewhere?"
3. **User Decides**: Wait for direction
4. **Show Draft**: Display report summary
5. **Get Approval**: "May I write to plan/project-stage-report.md?"

**Never** silently write files. **Always** show findings and ask before creating artifacts.
