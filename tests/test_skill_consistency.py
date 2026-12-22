"""Check the shared Claude/Codex routing contract without an installed project."""
from pathlib import Path
import re
import runpy
import unittest


PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
CORE = PLUGINS / "game-studio-core"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def skill(name: str) -> str:
    return read(CORE / "skills" / name / "SKILL.md")


class SkillConsistency(unittest.TestCase):
    def test_every_skill_has_a_handbook_entry(self):
        section = read(CORE / "docs/HANDBOOK.md").split("## 1.", 1)[1].split("\n## 2.", 1)[0]
        # Only table entries count, not changelogs or partial-name matches.
        entries = {
            entry.removeprefix("/").split()[0]
            for line in section.splitlines() if line.startswith("| ")
            for entry in re.findall(r"`([^`]+)`", line.split("|")[2])
        }
        for file in PLUGINS.glob("*/skills/*/SKILL.md"):
            with self.subTest(file=file):
                name = re.search(r"^name:\s*([\w-]+)\s*$", read(file), re.MULTILINE)
                self.assertIsNotNone(name)
                self.assertIn(name[1], entries)

    def test_current_status_routes_use_the_shared_contract(self):
        contract = read(CORE / "docs/task-execution.md")
        current = contract.split("### 统一读取步骤", 1)[1].split("\n### ", 1)[0]
        for token in ("__active", "nextOffset", "routeRevision", "读取时间", "离线", "分页未完成"):
            self.assertIn(token, current)
        for name in ("start", "how-to-do", "project-stage-detect", "sprint-plan",
                     "milestone-review", "scope-check", "estimate", "gate-check"):
            with self.subTest(name=name):
                self.assertIn("../../docs/task-execution.md#统一读取步骤", skill(name))
                self.assertIn("xgs_project_board", skill(name))
        self.assertNotIn("git mv", skill("start"))
        for token in ("nextOffset", "offline", "legacyClose", "pending_archive"):
            self.assertIn(token, skill("team-memo"))

    def test_acceptance_and_delegation_do_not_duplicate_work(self):
        for name in ("proposal-draft", "proposal-review", "sprint-plan"):
            self.assertIn("验收人", skill(name))
            self.assertNotRegex(skill(name), r"人工视觉审核必须拆开|最小任务分开")
        rules = read(CORE / "docs/agent-process-rules.md")
        self.assertNotRegex(rules, "本任务无匹配 skill|改用 skill 重做")
        for name in ("how-to-do", "explore-design"):
            self.assertNotRegex(skill(name), r"提示模板[由给]用户确认")
        self.assertIn("正式采纳", skill("sprint-plan"))
        self.assertIn("采纳回执", skill("sprint-plan"))
        contract = read(CORE / "docs/task-execution.md")
        for token in ("task.addEvidence", "task.confirm", "task.reject", "submitted",
                      "evidenceId", "taskRevision", "targetArtifactRevision"):
            self.assertIn(token, contract)
        self.assertIn("evidenceId: null", read(CORE / "docs/design-delivery.md"))
        self.assertIn("evidenceId: null", contract)
        self.assertIn("无需补交证据", contract)
        self.assertIn("没有证据也列入待验收", skill("start"))

    def test_sprint_relationships_use_one_shared_board_contract(self):
        for name in ("sprint-plan", "proposal-draft", "proposal-review"):
            with self.subTest(name=name):
                self.assertIn("../../docs/task-execution.md#子任务与任务关联", skill(name))
        contract = read(CORE / "docs/task-execution.md")
        section = contract.split("### 子任务与任务关联", 1)[1].split("\n### ", 1)[0]
        for token in ("supportsTaskLinks", "task.relations", "parentId", "sourceCommentId",
                      "task.link", "task.unlink", "task.reparent", "replaceLinkId", "linkId",
                      "子项 → 父项", "前置 → 后续", "recheckRequired", "waitReason", "普通关联"):
            self.assertIn(token, section)
        self.assertIn("task.relations", read(CORE / "agents/producer.md"))

    def test_sync_preview_and_asset_preflight_are_ordered(self):
        knowledge = skill("knowledge-curate")
        self.assertLess(knowledge.index("syncPreview"), knowledge.index("expectedPlan"))
        for token in ("create", "update", "remove", "skipped", "partial"):
            self.assertIn(token, knowledge)
        blender = read(PLUGINS / "blender-pack/skills/blender-workflow/SKILL.md")
        self.assertLess(blender.index("入库技能"), blender.index("先粗模"))
        self.assertIn("提交预览前回读实际导出物", blender)

    def test_ue_rule_matching_for_module_and_in_place_tests(self):
        hooks = runpy.run_path(str(CORE / "hooks/inject-rules.py"))
        rules = {
            file.stem: hooks["parse_frontmatter"](read(file))[0]
            for file in (PLUGINS / "unreal-pack/rules").glob("*.md")
        }

        def matching(path):
            return {name for name, patterns in rules.items()
                    if any(hooks["glob_match"](path, pattern) for pattern in patterns)}

        base = "client/Source/NineHundred/"
        for path in ("client/Source/GameTests/A.cpp", "tests/unit/A.cpp",
                     base+"Private/logic/tests/A.cpp", base+"Private/perform/tests/A.cpp",
                     base+"Private/UI/tests/A.cpp", base+"Private/UI/Tests/A.cpp"):
            with self.subTest(path=path):
                self.assertIn("test-standards", matching(path))
        for path in ("Public/UI/map/Map2DWidget.h", "Private/UI/panels/A.cpp"):
            self.assertIn("ui-code", matching(base+path))
            self.assertNotIn("gameplay-code", matching(base+path))
        self.assertIn("gameplay-code", matching(base+"Private/logic/data/A.cpp"))
        self.assertNotIn("test-standards", matching(base+"Private/logic/data/A.cpp"))


if __name__ == "__main__":
    unittest.main()
