"""Behavioral integration tests with isolated Git projects; no model/API calls."""
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "plugins/game-studio-core"
CLI = CORE / "scripts/harness.py"
HOOK = CORE / "hooks/dispatch.py"
SHELL_SPEC = importlib.util.spec_from_file_location("hook_shell", CORE / "scripts/hook_shell.py")
hook_shell = importlib.util.module_from_spec(SHELL_SPEC)
SHELL_SPEC.loader.exec_module(hook_shell)


class CodexIntegration(unittest.TestCase):
    def setUp(self):
        # These are unrelated temporary projects, even when running tests inside XGS.
        self.env = {k: v for k, v in os.environ.items() if k not in ("XGS_STUDIO_PROJECT", "XGS_STUDIO_LOGIN")}
        self.temp = tempfile.TemporaryDirectory(prefix="xgh space 中文 ")
        self.project = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Harness Tester")
        self.git("config", "user.email", "tester@example.invalid")

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.project), *args], check=True, capture_output=True)

    def cli(self, *args, ok=True):
        proc = subprocess.run([sys.executable, str(CLI), *args, "--project", str(self.project)],
                              env=self.env, capture_output=True, encoding="utf-8")
        if ok:
            self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc

    def write_roster(self, key="tester", root: Path | None = None):
        """The roster is owned upstream; every runtime now receives it, never invents it."""
        path = (root or self.project) / ".claude/team.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 1, "identities": {key: {
            "git_users": ["Harness Tester"], "git_emails": ["tester@example.invalid"],
            "role": "developer"}}}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    def init(self):
        self.write_roster()
        self.cli("init", "--unreal-root", str(ROOT / "plugins/unreal-pack"))

    def hook(self, action, data=None, *, host="codex"):
        payload = {"cwd": str(self.project), "session_id": "thread-a", "model": "test"}
        payload.update(data or {})
        env = dict(self.env, PLUGIN_ROOT=str(CORE), PYTHONIOENCODING="utf-8")
        if host == "claude":
            env.pop("PLUGIN_ROOT")
            env.pop("CODEX_THREAD_ID", None)
            env.update(CLAUDE_PLUGIN_ROOT=str(CORE), CLAUDE_PROJECT_DIR=str(self.project))
        return subprocess.run([sys.executable, str(HOOK), action], input=json.dumps(payload),
                              env=env, capture_output=True, encoding="utf-8")

    def test_init_dry_run_and_idempotent_upgrade(self):
        self.write_roster()
        self.cli("init", "--dry-run")
        self.assertFalse((self.project / "AGENTS.md").exists())
        (self.project / "AGENTS.md").write_text("# Existing project\nKeep this.\n", encoding="utf-8")
        self.init()
        files = list((self.project / ".codex/agents").glob("*.toml"))
        self.assertEqual(len(files), 13)
        for path in files:
            agent = tomllib.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(agent["developer_instructions"])
            self.assertNotIn("model", agent)
            self.assertNotIn("memory", agent)
        before = {str(p): p.read_bytes() for p in self.project.rglob("*") if p.is_file() and ".git" not in p.parts}
        self.cli("sync")
        after = {str(p): p.read_bytes() for p in self.project.rglob("*") if p.is_file() and ".git" not in p.parts}
        self.assertEqual(before, after)
        self.assertIn("Keep this.", (self.project / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn(self.project.name, (self.project / "CLAUDE.md").read_text(encoding="utf-8"))
        self.assertNotIn("[日期]", (self.project / "plan/stage.md").read_text(encoding="utf-8"))
        self.cli("doctor")

    def test_xgs_settings_init_and_missing_upgrade(self):
        self.write_roster()
        settings = self.project / ".claude/settings.json"
        self.cli("init", "--dry-run")
        self.assertFalse(settings.exists())
        self.cli("init")
        self.assertEqual(json.loads(settings.read_text(encoding="utf-8"))["enabledPlugins"],
                         {"game-studio-core@XGameHarness": True})
        settings.unlink()
        self.cli("sync-rules")
        self.assertFalse(settings.exists())
        self.cli("sync", "--unreal-root", str(ROOT / "plugins/unreal-pack"))
        self.assertEqual(json.loads(settings.read_text(encoding="utf-8"))["enabledPlugins"],
                         {"game-studio-core@XGameHarness": True,
                          "unreal-pack@XGameHarness": True})

    def test_existing_xgs_settings_preserved(self):
        self.write_roster()
        settings = self.project / ".claude/settings.json"
        settings.parent.mkdir(exist_ok=True)
        original = b'{"enabledPlugins":{"game-studio-core@XGameHarness":false},"permissions":{"deny":["Bash"]}}'
        settings.write_bytes(original)
        for command in ("init", "sync"):
            self.cli(command, "--unreal-root", str(ROOT / "plugins/unreal-pack"))
            self.assertEqual(settings.read_bytes(), original)

    def test_doctor_detects_missing_generated_agent(self):
        self.init()
        (self.project / ".codex/agents/game-studio-core--producer.toml").unlink()
        result = self.cli("doctor", ok=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("MISSING managed file", result.stdout)

    def test_customized_rules_agents_and_block_preserved(self):
        self.init()
        rule = self.project / ".claude/rules/design-docs.md"
        rule.write_text("# Custom rule\n", encoding="utf-8")
        agent = self.project / ".codex/agents/game-studio-core--producer.toml"
        agent.write_text(agent.read_text(encoding="utf-8") + "\n# Local change\n", encoding="utf-8")
        entry = self.project / "AGENTS.md"
        entry.write_text(entry.read_text(encoding="utf-8").replace("默认中文", "默认英文"), encoding="utf-8")
        out = self.cli("sync").stdout
        self.assertIn("PRESERVE", out)
        self.assertEqual(rule.read_text(encoding="utf-8"), "# Custom rule\n")
        self.assertIn("Local change", agent.read_text(encoding="utf-8"))
        self.assertIn("默认英文", entry.read_text(encoding="utf-8"))

    def test_patch_rules_multiple_files_and_move(self):
        self.init()
        child = self.project / "client"
        child.mkdir()
        custom = self.project / ".claude/rules/custom.md"
        custom.write_text('---\npaths:\n  - "client/src/**"\n---\nCustom\n', encoding="utf-8")
        result = self.hook("rules", {"cwd": str(child), "hook_event_name": "PreToolUse", "tool_name": "apply_patch",
            "tool_input": {"input": "*** Begin Patch\n*** Update File: src/a.cpp\n*** Move to: src/b.cpp\n*** Add File: ../design/gdd/test.md\n*** End Patch"}})
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertIn("custom.md", output["additionalContext"])
        self.assertIn("design-docs.md", output["additionalContext"])

    def test_feature_scope_follows_design_simulation_and_ui_across_hosts(self):
        self.init()
        rule = "feature-scope.md"
        body = (CORE / "rules" / rule).read_text(encoding="utf-8").split("---", 2)[2].strip()
        for path, companion in (
            ("design/gdd/人口.md", "design-docs.md"),
            ("design/proposals/试验/gdd/人口.md", None),
            ("prototypes/transfer/index.html", "prototype-code.md"),
            ("Game/include/Battle/Transfer.h", None),
            ("Game/src/Battle/Transfer.cpp", None),
            ("Game/Tests/Transfer.cpp", None),
            ("client/Source/Game/Private/perform/data/TransferView.h", None),
            ("client/Source/Game/Private/Gameplay/Transfer.cpp", "gameplay-code.md"),
            ("client/Source/Game/Private/UI/TransferPanel.cpp", "ui-code.md"),
            ("Source/Game/Private/UI/Transfer.cpp", None),
        ):
            # Same session key on both hosts. One host's cache must not hide the other's rule.
            for host in ("codex", "claude"):
                with self.subTest(path=path, host=host):
                    event = {"hook_event_name": "PreToolUse", "session_id": path,
                             "tool_name": "apply_patch", "tool_input": {"input": "*** Update File: " + path}}
                    if host == "claude":
                        event.update(tool_name="Edit", tool_input={"file_path": str(self.project / path)})
                    result = self.hook("rules", event, host=host)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
                    self.assertIn(body, context)
                    if companion:
                        self.assertIn(companion, context)
                    if path.startswith("Game/"):
                        self.assertNotIn("gameplay-code.md", context)
                        self.assertNotIn("ui-code.md", context)
        for path in ("README.md", "art/icons/item.png", "client/Source/Game/Private/Audio/Sound.cpp"):
            result = self.hook("rules", {"hook_event_name": "PreToolUse", "tool_name": "Read",
                                         "tool_input": {"file_path": path}})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(rule, result.stdout)

    def test_feature_scope_upgrade_preserves_project_guidance(self):
        self.write_roster()
        for path in ("CLAUDE.md", "docs/architecture/feature-scope.md"):
            local = self.project / path
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_text("# 项目约定\n", encoding="utf-8")
        self.cli("sync-rules")
        rule = self.project / ".claude/rules/feature-scope.md"
        self.assertEqual(rule.read_text(encoding="utf-8"),
                         (CORE / "rules/feature-scope.md").read_text(encoding="utf-8"))
        self.assertFalse((self.project / "AGENTS.md").exists())
        custom = '---\npaths:\n  - "LocalGame/**"\n---\n仅检查项目指定目录\n'
        rule.write_text(custom, encoding="utf-8")
        out = self.cli("sync", "--unreal-root", str(ROOT / "plugins/unreal-pack")).stdout
        self.assertIn("PRESERVE customized .claude/rules/feature-scope.md", out)
        self.assertEqual(rule.read_text(encoding="utf-8"), custom)
        for path in ("CLAUDE.md", "docs/architecture/feature-scope.md"):
            self.assertEqual((self.project / path).read_text(encoding="utf-8"), "# 项目约定\n")
        pointer = ".claude/rules/feature-scope.md"
        self.assertIn(pointer, (self.project / "AGENTS.md").read_text(encoding="utf-8"))
        for name in ("game-studio-core--game-designer", "game-studio-core--systems-designer",
                     "game-studio-core--technical-director", "unreal-pack--unreal-specialist",
                     "unreal-pack--ue-umg-specialist"):
            agent = self.project / ".codex/agents" / (name + ".toml")
            instructions = tomllib.loads(agent.read_text(encoding="utf-8"))["developer_instructions"]
            self.assertIn(pointer, instructions, name)
        result = self.hook("rules", {"hook_event_name": "PreToolUse", "tool_name": "Read",
                                     "tool_input": {"file_path": "LocalGame/view.cpp"}})
        self.assertIn("仅检查项目指定目录", json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_gameplay_without_skills_or_tool_calls(self):
        self.init()
        def body(name):
            return (CORE / "rules" / name).read_text(encoding="utf-8").split("---", 2)[2].strip()
        brief = body("gameplay-intent.md")
        detail = body("feature-scope.md")
        self.assertLess(len(brief), 200)
        # The Codex entry is sufficient even when the host has no hooks or hidden-file access.
        self.assertIn(brief, (self.project / "AGENTS.md").read_text(encoding="utf-8"))
        start = self.hook("start")
        self.assertEqual(start.returncode, 0, start.stderr)
        self.assertNotIn(brief, start.stdout)
        self.assertNotIn(detail, json.loads(start.stdout)["hookSpecificOutput"]["additionalContext"])
        for host in ("claude", "codex"):
            with self.subTest(host=host):
                def prompt(text, **fields):
                    result = self.hook("language", {"prompt": text, "session_id": "no-skills",
                                                    "hook_event_name": "UserPromptSubmit", **fields}, host=host)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    data = json.loads(result.stdout)["hookSpecificOutput"]
                    self.assertEqual(data["hookEventName"], "UserPromptSubmit")
                    return data["additionalContext"]
                # Simulate entering mid-session without a SessionStart notification.
                first = prompt("按昨天说的继续")
                self.assertIn(brief, first)
                self.assertNotIn(detail, first)
                unrelated = prompt("看看 Git 状态")
                self.assertNotIn(brief, unrelated)
                self.assertNotIn(detail, unrelated)
                plan = prompt("先讨论玩法，不要写代码。测试私密字串 xyz123")
                self.assertIn(detail, plan)
                self.assertNotIn("xyz123", plan)
                self.assertNotIn(detail, prompt("继续检查玩法"))
                # A child can share a session ID but has its own context window.
                child = prompt("Review gameplay", agent_id="child-a")
                self.assertIn(brief, child)
                self.assertIn(detail, child)
                self.assertNotIn(detail, prompt("Review gameplay", agent_id="child-a"))
        for marker in (self.project / ".claude/state/rules-injected").glob("*.json"):
            self.assertNotIn("xyz123", marker.read_text(encoding="utf-8"))

    def test_gameplay_legacy_worktree_and_project_overrides(self):
        prompt = {"prompt": "先看一下游戏界面"}
        self.assertNotIn("玩法与界面自审", self.hook("language", prompt).stdout)
        self.write_roster()
        folder = self.project / ".claude/rules"
        for host in ("claude", "codex"):
            response = self.hook("language", prompt, host=host)
            self.assertIn("插件内置 rules/gameplay-intent.md", response.stdout)
            self.assertIn("插件内置 rules/feature-scope.md", response.stdout)
        self.assertFalse(folder.exists())
        old = self.hook("rules", {"tool_input": {"file_path": "Game/src/Transfer.cpp"},
                                  "session_id": "terminal-first"})
        self.assertIn("插件内置 rules/feature-scope.md", old.stdout)
        folder.mkdir()
        (folder / "gameplay-intent.md").write_text("项目自审摘要", encoding="utf-8")
        (folder / "project-workspace.md").write_text("项目工程目录约定", encoding="utf-8")
        (folder / "feature-scope.md").write_text(
            '---\npaths:\n  - "Special/**"\n---\n项目定制条件', encoding="utf-8")
        out = self.hook("language", prompt).stdout
        self.assertIn("项目自审摘要", out)
        self.assertIn("项目工程目录约定", out)
        self.assertNotIn("插件内置", out)
        self.assertNotIn("项目定制条件", out)
        self.assertNotIn("项目定制条件", self.hook("rules", {"tool_input":{"file_path":"Game/src/A.cpp"}}).stdout)
        self.assertIn("项目定制条件", self.hook("rules", {"tool_input":{"file_path":"Special/A.cpp"}}).stdout)
        self.cli("sync")
        entry = (self.project / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("项目定制", entry)
        self.assertNotIn("项目自审摘要", entry)
        self.assertNotIn("新增状态前", entry)

    def test_workspace_guard_requires_exact_one_time_consent(self):
        self.init()
        with tempfile.TemporaryDirectory() as home:
            self.env["LOCALAPPDATA"] = home
            for host in ("claude", "codex"):
                tool = "Bash" if host == "claude" else "exec_command"
                key = "command" if host == "claude" else "cmd"
                command = "git worktree add -b feature/UI --no-track ../NH-ui216 origin/main"
                def attempt(cmd=command, **extra):
                    return self.hook("git", {"tool_name": tool, "hook_event_name": "PreToolUse",
                                             "tool_input": {key: cmd}, **extra}, host=host)
                def authorize(result):
                    self.assertEqual(result.returncode, 2, result.stderr)
                    phrase = re.search("允许新建工程 [a-f0-9]{10}", result.stderr)[0]
                    response = self.hook("language", {"prompt": phrase}, host=host)
                    self.assertIn("重试原命令", response.stdout)
                first = attempt()
                self.assertEqual(first.returncode, 2, first.stderr)
                self.hook("language", {"prompt": "继续，直接推送就好"}, host=host)
                authorize(attempt())
                self.assertEqual(attempt(agent_id="other").returncode, 2)
                self.assertEqual(attempt(session_id="unrelated").returncode, 2)
                self.assertEqual(attempt().returncode, 0)
                authorize(attempt())
                self.assertEqual(attempt(command+" && git status").returncode, 2)
                self.assertEqual(attempt().returncode, 2)
                self.assertEqual(attempt(session_id="").returncode, 2)
            for grant in Path(home).rglob("*"):
                if grant.is_file():
                    self.assertNotIn("NH-ui216", grant.read_text(encoding="utf-8"))

    def test_workspace_guard_project_scope_and_common_commands(self):
        def run(text):
            return self.hook("git", {"tool_name": "PowerShell", "session_id": "",
                                     "tool_input": {"command": text}})
        self.assertEqual(run("git worktree add ../other").returncode, 0)
        self.init()
        self.git("remote", "add", "origin", "https://example.invalid/team/game.git")
        client = self.project / "client"
        client.mkdir()
        (client / "Sample.uproject").write_text("{}")
        for command in ['git -C "." worktree add --detach ../temp HEAD',
                        'git status; git.exe -c core.longpaths=true worktree add ../temp',
                        'git clone --local . ../copy', 'git clone https://example.invalid/team/game.git ../temp',
                        'Copy-Item -LiteralPath "." -Recurse -Destination ../temp',
                        'cp -a ./ ../temp', 'robocopy client ../client /E', 'xcopy . ../copy /S']:
            with self.subTest(command=command):
                self.assertEqual(run(command).returncode, 2)
        for command in ['git worktree list --porcelain', 'git worktree add --help',
                        'git clone https://example.invalid/lib ../lib', 'git status',
                        'echo "git worktree add ../temp"', 'rg "worktree add" .',
                        'Copy-Item -Recurse ./client/Content ./work', 'cp ./project.txt .',
                        'UnrealEditor.exe client/Sample.uproject -game']:
            with self.subTest(command=command):
                self.assertEqual(run(command).returncode, 0)
        self.assertEqual(self.hook("git", {"tool_name":"Agent", "session_id":"",
                                          "tool_input":{"isolation":"worktree"}}).returncode, 2)

    def test_workspace_rule_present_without_skill_or_hooks(self):
        self.write_roster()
        self.assertIn("副本验证单列", self.hook("language", {"prompt":"改下按钮"}).stdout)
        self.init()
        entry = self.project / "AGENTS.md"
        rule = self.project / ".claude/rules/project-workspace.md"
        self.assertIn("副本验证单列", rule.read_text(encoding="utf-8"))
        self.assertIn("副本验证单列", entry.read_text(encoding="utf-8"))
        rule.write_text("本项目自定义约定", encoding="utf-8")
        self.cli("sync")
        self.assertIn("project-workspace.md", entry.read_text(encoding="utf-8"))
        self.assertNotIn("副本验证单列", entry.read_text(encoding="utf-8"))

    def test_gameplay_recheck_after_compaction_and_partial_upgrade(self):
        self.init()
        brief = self.project / ".claude/rules/gameplay-intent.md"
        entry = self.project / "AGENTS.md"
        previous = entry.read_text(encoding="utf-8")
        entry.write_text("# 旧项目入口\n", encoding="utf-8")
        brief.unlink()
        partial = self.cli("doctor", ok=False)
        self.assertNotEqual(partial.returncode, 0)
        self.assertIn("MISSING .claude/rules/gameplay-intent.md", partial.stdout)
        self.cli("sync-rules")
        self.assertIn("REVIEW AGENTS.md", self.cli("doctor").stdout)
        self.assertIn("新增状态前", self.hook("start").stdout)
        self.assertIn("试着交换两个对象", self.hook("language", {"prompt":"调整战斗界面"}).stdout)
        self.hook("compact", {"hook_event_name":"PreCompact"})
        resumed = self.hook("language", {"prompt":"检查 UMG 布局"})
        self.assertIn("新增状态前", resumed.stdout)
        self.assertIn("试着交换两个对象", resumed.stdout)
        entry.write_text(previous, encoding="utf-8")
        self.assertNotIn("REVIEW AGENTS.md", self.cli("doctor").stdout)

    def test_gameplay_path_trigger_after_unrecognized_prompt(self):
        self.init()
        for host in ("codex", "claude"):
            note = self.hook("language", {"prompt":"按昨天的决定，把这页改好"}, host=host)
            self.assertNotIn("试着交换两个对象", note.stdout)
            event = {"hook_event_name":"PreToolUse", "tool_name":"Read",
                     "tool_input":{"file_path":"Game/src/Battle/Transfer.cpp"}}
            self.assertIn("试着交换两个对象", self.hook("rules", event, host=host).stdout)
            self.assertNotIn("试着交换两个对象", self.hook("language", {"prompt":"复查玩法"}, host=host).stdout)

    def test_ue_cpp_rule_matches_project_and_plugin_modules(self):
        self.init()
        for file, applies in (
            ("Source/Game/Public/Player.h", True),
            ("client/Source/Game/Private/Terrain.cpp", True),
            ("Plugins/Map/Source/Map/Private/Map.cpp", True),
            ("client/Source/Game/Game.Build.cs", False),
            ("Tools/Converter.cpp", False),
        ):
            with self.subTest(file=file):
                result = self.hook("rules", {"hook_event_name": "PreToolUse", "tool_name": "apply_patch",
                    "tool_input": {"input": "*** Update File: " + file}})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual("ue-cpp-readability.md" in result.stdout, applies)

    def test_crlf_patch_matches_exact_paths_and_file_suffixes(self):
        self.init()
        rules = self.project / ".claude/rules"
        for name in ("source", "destination", "added", "removed"):
            (rules / (name + ".md")).write_text(
                f'---\npaths:\n  - "test files/{name}.md"\n---\nBODY_{name}\n', encoding="utf-8")
        patch = "\r\n".join((
            "*** Begin Patch", "*** Update File: test files/source.md",
            "*** Move to: test files/destination.md", "*** Add File: test files/added.md",
            "*** Delete File: test files/removed.md",
            "*** Update File: client/Source/NineHundred/Private/UI/Test.cpp", "*** End Patch"))
        result = self.hook("rules", {"tool_name": "apply_patch", "hook_event_name": "PreToolUse",
                                     "tool_input": {"input": patch}})
        self.assertEqual(result.returncode, 0, result.stderr)
        for marker in ("BODY_source", "BODY_destination", "BODY_added", "BODY_removed", "ue-cpp-readability.md"):
            self.assertIn(marker, result.stdout)

    def test_unreadable_rule_keeps_other_rules_and_session_memory(self):
        self.init()
        rule = self.project / ".claude/rules/aaa.md"
        valid = '---\npaths:\n  - "design/gdd/**"\n---\nRESTORED_RULE\n'
        rule.write_bytes(b"\xff")
        start = self.hook("start")
        self.assertEqual(start.returncode, 0, start.stderr)
        for marker in ("aaa.md 无法读取", "design-docs.md", "team/session-state/tester/active.md"):
            self.assertIn(marker, start.stdout)
        self.assertTrue((self.project / "team/session-state/tester/active.md").is_file())
        inp = {"hook_event_name": "PreToolUse", "tool_input": {"file_path": "design/gdd/map.md"}}
        result = self.hook("rules", inp)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("aaa.md 无法读取", result.stdout)
        self.assertIn("## .claude/rules/design-docs.md", result.stdout)
        rule.write_text(valid, encoding="utf-8")
        self.assertIn("RESTORED_RULE", self.hook("rules", inp).stdout)
        rule.write_bytes(b"\xff")
        self.assertIn("aaa.md 无法读取", self.hook("rules", inp).stdout)
        rule.write_text(valid, encoding="utf-8")
        self.assertIn("RESTORED_RULE", self.hook("rules", inp).stdout)

    def test_checkpoint_uncommitted_and_session_isolation(self):
        self.init()
        active = self.project / "team/session-state/tester/active.md"
        active.parent.mkdir(parents=True)
        active.write_text("Uncommitted recovery\n", encoding="utf-8")
        for sid in ("one", "../../escape"):
            result = self.hook("checkpoint", {"session_id": sid})
            self.assertEqual(result.returncode, 0, result.stderr)
        snapshots = list((self.project / ".codex/state/sessions/tester").glob("*/active.snapshot.md"))
        self.assertEqual(len(snapshots), 2)
        self.assertTrue(all(p.read_text(encoding="utf-8") == "Uncommitted recovery\n" for p in snapshots))

    def test_shared_file_memory(self):
        self.init()
        directory = self.project / "team/session-state"
        home = directory / "tester"
        sessions = home / "sessions"
        sessions.mkdir(parents=True)
        index = home / "active.md"
        index.write_text("保留人工交接\n", encoding="utf-8")
        (home / "notes.md").write_text("# 个人备忘", encoding="utf-8")
        (sessions / "相机 调整.md").write_text("# 相机调整\n- 任务：NH-21\n- Sprint：S3\n- 状态：进行中\n缩放", encoding="utf-8")
        (sessions / "second.md").write_text("# 方案复核\n- Sprint：S4\n- 状态：待确认", encoding="utf-8")
        (sessions / "old.md").write_text("# 旧交付\n- 状态：已替代\n旧缩放", encoding="utf-8")
        other = directory / "someone"
        other.mkdir()
        (other / "memo.md").write_text("# 别人", encoding="utf-8")
        result = self.hook("start")
        self.assertEqual(result.returncode, 0, result.stderr)
        hint = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        for word in ("相机调整", "S4", "个人备忘", "保留人工交接", "NH-21"):
            self.assertIn(word, hint)
        self.assertNotIn("别人", hint)
        self.assertIn("%20", index.read_text(encoding="utf-8"))
        command = [sys.executable, str(directory / "index.py")]
        def run(*args):
            return subprocess.run([*command, *args], cwd=self.project, check=True,
                                  capture_output=True, encoding="utf-8").stdout
        self.assertIn("相机 调整.md", run("search", "nh-21", "缩放"))
        self.assertNotIn("旧交付", run("search", "缩放"))
        self.assertIn("旧交付", run("search", "缩放", "--history"))
        original = index.read_bytes()
        processes = [subprocess.Popen([*command, "refresh"], cwd=self.project,
                                       stdout=subprocess.DEVNULL) for _ in range(4)]
        self.assertEqual([p.wait(timeout=20) for p in processes], [0] * 4)
        self.assertEqual(index.read_bytes(), original)
        index.write_text("<!-- XGameHarness:memory:begin -->保留", encoding="utf-8")
        self.assertIn("未更新", self.hook("start").stderr)
        self.assertEqual(index.read_text(encoding="utf-8"), "<!-- XGameHarness:memory:begin -->保留")

    def test_retirement_is_content_scoped(self):
        import hashlib
        self.init()
        directory = self.project / "team/session-state/tester"
        task = directory / "sessions/legacy.md"
        task.parent.mkdir(parents=True)
        cache = self.project / ".claude/state/memory/tester"
        cache.mkdir(parents=True)
        checksum = hashlib.sha256(b"# old\n").hexdigest()
        (cache / "retired.md").write_text(f"- {checksum} sessions/legacy.md\n", encoding="utf-8")
        task.write_bytes(b"# old\r\n")
        self.assertNotIn("legacy.md", self.hook("start").stdout)
        task.write_text("# new", encoding="utf-8")
        self.assertIn("legacy.md", self.hook("start").stdout)
        self.assertEqual(task.read_text(encoding="utf-8"), "# new")

    def test_windows_bash_resolution(self):
        windows = self.project / "Windows"
        system = windows / "System32"
        git = self.project / "Program Files/Git"
        aliases = self.project / "WindowsApps"
        for path in (system / "bash.exe", aliases / "bash.exe", git / "cmd/git.exe",
                     git / "bin/bash.exe", git / "usr/bin/bash.exe"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        lookup = hook_shell.windows_bash
        dirs = [".", str(system), str(aliases)]
        self.assertIsNone(lookup(dirs, windows))
        self.assertEqual(lookup(dirs + [str(git / "cmd")], windows), str(git / "bin/bash.exe"))
        self.assertEqual(lookup(dirs + [str(git / "bin")], windows), str(git / "bin/bash.exe"))
        explicit = str(git / "usr/bin/bash.exe")
        self.assertEqual(lookup(dirs + [str(git / "cmd")], windows, explicit), explicit)
        with self.assertRaises(FileNotFoundError):
            lookup(dirs, windows, str(system / "bash.exe"))

    def test_claude_and_codex_discover_same_task(self):
        bash = hook_shell.find_bash()
        if not bash:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                self.fail("Git Bash is required for the CI handoff test")
            self.skipTest("Git Bash unavailable")
        self.init()
        if os.name == "nt":
            # A bare subprocess call would try this invalid executable before PATH.
            (self.project / "bash.exe").touch()
        env = dict(os.environ, PYTHONIOENCODING="utf-8", CLAUDE_PROJECT_DIR=str(self.project))
        for name in ("PLUGIN_ROOT", "CODEX_THREAD_ID"):
            env.pop(name, None)
        def claude(action):
            result = subprocess.run([sys.executable, str(HOOK), action], cwd=self.project,
                                    input=json.dumps({"cwd": str(self.project), "session_id": "c1"}),
                                    env=env, capture_output=True, encoding="utf-8", errors="replace",
                                    timeout=30)
            if result.returncode:
                # Include both streams. Some Windows shell launchers report failures on stdout.
                self.fail(f"Claude {action} exited {result.returncode}, bash={bash!r}\n"
                          f"stderr: {result.stderr[-1500:]!r}\nstdout: {result.stdout[-800:]!r}")
            return result
        task = self.project / "team/session-state/tester/sessions/20261201-handoff.md"
        task.parent.mkdir(parents=True)
        task.write_text("# 跨端交接\n- 状态：进行中", encoding="utf-8")
        claude("checkpoint")
        self.assertIn("跨端交接", self.hook("start").stdout)
        task.write_text("# 另一轮交接\n- 状态：已完成", encoding="utf-8")
        self.assertEqual(self.hook("checkpoint").returncode, 0)
        self.assertIn("另一轮交接", claude("start").stdout)
        self.assertIn("另一轮交接", claude("compact").stdout)
        for host in ("claude", "codex"):
            record = json.loads((self.project / f".claude/state/hook-{host}.json").read_text(encoding="utf8"))
            self.assertEqual(set(record), {"at", "version"})
            version = json.loads((CORE / f".{host}-plugin/plugin.json").read_text(encoding="utf8"))["version"]
            self.assertEqual(record["version"], version)
        self.assertNotIn("跨端交接", (task.parents[1] / "active.md").read_text(encoding="utf-8"))

    def test_unknown_identity_does_not_write_shared_memory(self):
        result = self.hook("end")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.project / "team").exists())
        self.assertFalse((self.project / ".codex/state").exists())

    def studio_project(self):
        self.init()
        roster = self.project / ".claude/team.json"
        doc = json.loads(roster.read_text(encoding="utf-8"))
        doc["identities"]["guest"] = {"display_name": "来宾", "role": "artist"}
        roster.write_text(json.dumps(doc), encoding="utf-8")
        self.env.update(XGS_STUDIO_PROJECT=str(self.project), XGS_STUDIO_LOGIN="guest")
        return self.project / "team/session-state"

    def test_studio_overrides_other_git_author_in_codex_and_project_index(self):
        folder = self.studio_project()
        (folder / "tester").mkdir()
        other = folder / "tester/active.md"
        other.write_text("其他开发者的记录", encoding="utf-8")
        self.assertIn("identity=guest", self.cli("doctor").stdout)
        start = self.hook("start", {"cwd": str(folder)})
        self.assertIn("identity=guest", start.stdout)
        self.assertIn("session_memory.py", start.stdout)
        self.assertNotIn("其他开发者", start.stdout)
        self.assertEqual(self.hook("checkpoint").returncode, 0)
        self.assertTrue((self.project / ".codex/state/sessions/guest").exists())
        self.assertFalse((self.project / ".codex/state/sessions/tester").exists())
        for binding in self.studio_paths():
            self.env["XGS_STUDIO_PROJECT"] = binding
            result = subprocess.run([sys.executable, str(folder / "index.py"), "refresh"],
                                    cwd=self.project, env=self.env, check=True, capture_output=True, encoding="utf-8")
            self.assertIn("team/session-state/guest/active.md", result.stdout)
        self.assertEqual(other.read_text(encoding="utf-8"), "其他开发者的记录")
        self.assertEqual(self.git("config", "user.name").stdout.strip(), b"Harness Tester")
        del self.env["XGS_STUDIO_LOGIN"], self.env["XGS_STUDIO_PROJECT"]
        self.assertIn("identity=tester", self.hook("start").stdout)

    def studio_paths(self):
        yield str(self.project)
        if os.name == "nt":
            yield self.project.as_posix()
            yield "/" + self.project.drive[0].lower() + self.project.as_posix()[2:]

    def test_studio_missing_or_wrong_binding_never_inherits_git_identity(self):
        folder = self.studio_project()
        for login, project in [("absent", self.project), ("-", self.project), ("guest", folder),
                               ("guest", "."), ("guest", ""), ("", self.project), ("../tester", self.project)]:
            with self.subTest(login=login, project=project):
                self.env.update(XGS_STUDIO_LOGIN=login, XGS_STUDIO_PROJECT=str(project))
                self.assertIn("identity=unresolved", self.hook("start").stdout)
                self.assertEqual(self.hook("end").returncode, 0)
                result = subprocess.run([sys.executable, str(folder / "index.py"), "refresh"],
                                        cwd=self.project, env=self.env, capture_output=True, encoding="utf-8")
                self.assertNotEqual(result.returncode, 0)
        self.assertIn("IDENTITY unresolved", self.cli("doctor", ok=False).stdout)
        self.assertFalse(list(folder.glob("*/active.md")))
        self.assertFalse((self.project / ".codex/state/sessions").exists())

    def test_studio_claude_skips_stale_project_script_and_wrong_author(self):
        if not hook_shell.find_bash():
            self.skipTest("Git Bash unavailable")
        folder = self.studio_project()
        for key in ("PLUGIN_ROOT", "CODEX_THREAD_ID"):
            self.env.pop(key, None)
        (folder / "index.py").write_text("raise ValueError('old project copy')", encoding="utf-8")
        self.git("add", ".claude/team.json")
        self.git("commit", "-qm", "wrong developer")
        def claude(action):
            return subprocess.run([sys.executable, str(HOOK), action], cwd=self.project, env=self.env, check=True,
                                  input=json.dumps({"cwd": str(self.project), "session_id": "c2"}),
                                  capture_output=True, encoding="utf-8", timeout=30).stdout
        for binding in self.studio_paths():
            self.env["XGS_STUDIO_PROJECT"] = binding
            self.assertIn("Developer: guest", claude("start"))
        claude("compact")
        claude("end")
        logs = self.project / "team/session-logs"
        self.assertTrue((logs / "guest/compaction-log.txt").exists())
        log = next((logs / "guest").glob("session-log-*.md")).read_text(encoding="utf-8")
        self.assertNotIn("wrong developer", log)
        self.env["XGS_STUDIO_LOGIN"] = "-"
        self.assertIn("身份未确认", claude("start"))
        claude("compact")
        claude("end")
        self.assertEqual([p.name for p in logs.iterdir()], ["guest"])
        self.assertEqual([p.parent.name for p in folder.glob("*/active.md")], ["guest"])

    def test_commit_selection_matches_intended_files(self):
        self.init()
        a, b = self.project / "a.json", self.project / "另一个文件.md"
        a.write_text("{}", encoding="utf-8")
        b.write_text("base", encoding="utf-8")
        self.git("add", "--", a.name, b.name)
        self.git("commit", "-qm", "fixture")
        a.write_text("{bad", encoding="utf-8")
        b.write_text("changed", encoding="utf-8")
        for cmd in ("git commit -am one", "git commit --all -m x", "git commit -m two -- a.json"):
            self.assertEqual(self.hook("git", {"tool_input":{"cmd":cmd}}).returncode, 2, cmd)
        self.git("add", "--", a.name)
        cmd = 'git commit -m "只提交文档" -- "另一个文件.md"'
        self.assertEqual(self.hook("git", {"tool_input":{"cmd":cmd}}).returncode, 0)
        # Exercise the native callback under Git's temporary partial index.
        hook = self.project / ".git/hooks/pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{HOOK.as_posix()}" index\n',encoding="utf-8")
        hook.chmod(0o755)
        self.git("-c", "core.hooksPath=.git/hooks", "commit", "-qm", "partial", "--", b.name)
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("-c", "core.hooksPath=.git/hooks", "commit", "-qm", "broken")

    def test_path_rule_lifecycle_across_hosts(self):
        self.init()
        file = self.project / ".claude/rules/extra.md"
        file.write_text('---\npaths:\n  - "design/gdd/**"\n  # reading\n  - "design/digest/**" # note\n---\nUNIQUE_BODY\n', encoding="utf-8")
        inp = {"hook_event_name":"PreToolUse","tool_input":{"file_path":"design/digest/map.md"}}
        self.assertNotIn("UNIQUE_BODY", self.hook("start").stdout)
        self.assertIn("UNIQUE_BODY", self.hook("rules", inp).stdout)
        self.assertNotIn("UNIQUE_BODY", self.hook("rules", inp).stdout)
        file.write_text(file.read_text(encoding="utf-8").replace("UNIQUE_BODY","BODY_V2"),encoding="utf-8")
        self.assertIn("BODY_V2", self.hook("rules",inp).stdout)
        self.hook("compact")
        self.assertIn("BODY_V2", self.hook("rules",inp).stdout)
        env = {k:v for k,v in os.environ.items() if k not in ("PLUGIN_ROOT","CODEX_THREAD_ID")}
        result = subprocess.run([sys.executable,str(HOOK),"rules"],cwd=self.project,env=env,
                                input=json.dumps({**inp,"session_id":"thread-a"}),capture_output=True,encoding="utf-8",check=True)
        self.assertIn("BODY_V2", result.stdout)

    def test_memory_lock_recovery_and_checkpoint_when_index_invalid(self):
        self.init()
        cache = self.project / ".claude/state/memory/tester"
        (cache / "index.lock").mkdir(parents=True)
        index = self.project / "team/session-state/tester/active.md"
        self.assertEqual(self.hook("start").returncode,0)
        self.assertTrue(index.is_file())
        holder = ("from pathlib import Path;import sys,os;sys.path.insert(0,sys.argv[1]);"
                  "import session_memory as m; lock=m.index_lock(Path(sys.argv[2]).resolve());lock.__enter__();os._exit(0)")
        subprocess.run([sys.executable,"-c",holder,str(CORE/"scripts"),str(cache)], check=True)
        self.assertNotIn("索引未更新", self.hook("start").stderr)
        index.write_text("<!-- XGameHarness:memory:begin -->保留",encoding="utf-8")
        result = self.hook("checkpoint")
        self.assertIn("索引未更新",result.stderr)
        self.assertTrue(list((self.project / ".codex/state/sessions/tester").glob("*/events.jsonl")))
        self.assertTrue(index.read_text(encoding="utf-8").endswith("保留"))

    def test_staged_json_not_worktree_and_delete(self):
        path = self.project / "data.json"
        path.write_text('{"ok":true}', encoding="utf-8")
        self.git("add", "data.json")
        path.write_text("{bad", encoding="utf-8")
        self.assertEqual(self.hook("git", {"tool_input": {"cmd": "git commit -m test"}}).returncode, 0)
        self.git("add", "data.json")
        path.write_text('{"ok":true}', encoding="utf-8")
        result = self.hook("git", {"tool_input": {"command": "git commit -m test"}})
        self.assertEqual(result.returncode, 2, result.stderr)

    def test_broken_worktree_roster_cannot_override_index_validation(self):
        roster = self.write_roster()
        path = self.project / "data.json"
        path.write_text("{}", encoding="utf-8")
        self.git("add", "data.json")

        def native_index():
            return subprocess.run([sys.executable, str(HOOK), "index"], cwd=self.project,
                                  capture_output=True, encoding="utf-8")

        command = {"tool_input": {"command": "git commit -m test"}}
        for bad in ('{"identities": []}', '{broken'):
            roster.write_text(bad, encoding="utf-8")
            result = native_index()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("未能读取 .claude/team.json", result.stderr)
            result = self.hook("git", command)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("未能读取 .claude/team.json", result.stdout)
        path.write_text("{bad", encoding="utf-8")
        self.git("add", "data.json", ".claude/team.json")
        for result in (native_index(), self.hook("git", command)):
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("data.json:", result.stderr)
            self.assertIn(".claude/team.json:", result.stderr)

    def test_malformed_payload_visible_failure(self):
        result = subprocess.run([sys.executable, str(HOOK), "start"], input="{invalid",
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 1)
        self.assertIn("check not completed", result.stderr)

    def test_start_from_subdirectory(self):
        self.init()
        child = self.project / "client/Source"
        child.mkdir(parents=True)
        result = self.hook("start", {"cwd": str(child)})
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("identity=tester", output)
        self.assertIn(str(self.project.resolve()), output)

    def test_identity_flag_removed_no_partial_writes(self):
        # Local self-registration is gone: a rejected flag must not half-configure a project.
        result = self.cli("init", "--identity", "tester", ok=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--identity", result.stderr)
        self.assertFalse((self.project / ".codex").exists())
        self.assertFalse((self.project / ".claude").exists())

    def test_init_without_roster_reports_needs_roster(self):
        result = self.cli("init", ok=False)
        self.assertEqual(result.returncode, 3)
        self.assertIn("NEEDS-ROSTER", result.stderr)
        self.assertFalse((self.project / ".claude/team.json").exists())
        # Everything else is still written; a half-configured project is worse.
        for rel in ("AGENTS.md", ".claude/settings.json", "plan/stage.md", ".codex/harness.json"):
            self.assertTrue((self.project / rel).is_file(), rel)
        self.assertEqual(len(list((self.project / ".codex/agents").glob("*.toml"))), 8)

    def test_settings_enables_only_installed_packs(self):
        self.write_roster()
        self.cli("init")
        data = json.loads((self.project / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(list(data["enabledPlugins"]), ["game-studio-core@XGameHarness"])
        self.assertIn("XGameHarness", data["extraKnownMarketplaces"])
        self.assertIn("Bash(git status*)", data["permissions"]["allow"])

    def test_settings_covers_unreal_and_is_never_overwritten(self):
        self.init()
        path = self.project / ".claude/settings.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(set(data["enabledPlugins"]),
                         {"game-studio-core@XGameHarness", "unreal-pack@XGameHarness"})
        data["permissions"]["allow"].append("Bash(team custom*)")
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        out = self.cli("sync").stdout
        self.assertNotIn("PRESERVE", out)
        self.assertNotIn("settings.json", out)
        self.assertIn("Bash(team custom*)",
                      json.loads(path.read_text(encoding="utf-8"))["permissions"]["allow"])

    def test_doctor_detects_missing_settings(self):
        self.init()
        (self.project / ".claude/settings.json").unlink()
        result = self.cli("doctor", ok=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("MISSING .claude/settings.json", result.stdout)

    def test_sources_keyed_by_pack_name_not_directory(self):
        # The installed cache directory is a version string, not the pack name.
        with tempfile.TemporaryDirectory(prefix="xgh cache ") as cache_root:
            cache = Path(cache_root) / "9.9.9"
            shutil.copytree(ROOT / "plugins/unreal-pack", cache)
            self.write_roster()
            self.cli("init", "--unreal-root", str(cache))
            # Install paths are machine-local: kept out of the committed harness.json.
            shared = (self.project / ".codex/harness.json").read_bytes()
            self.assertNotIn("sources", json.loads(shared))
            self.assertNotIn(b"\r\n", shared)
            local = json.loads((self.project / ".codex/state/sources.json").read_text(encoding="utf-8"))
            self.assertEqual(set(local), {"game-studio-core", "unreal-pack"})
            self.assertEqual(Path(local["unreal-pack"]).resolve(), cache.resolve())
            self.assertIn(".codex/state/", (self.project / ".gitignore").read_text(encoding="utf-8").splitlines())
            self.assertIn("unreal-pack@XGameHarness", json.loads(
                (self.project / ".claude/settings.json").read_text(encoding="utf-8"))["enabledPlugins"])
            # A later sync without --unreal-root must still find the recorded source.
            self.cli("sync")
            self.assertEqual(len(list((self.project / ".codex/agents").glob("*.toml"))), 13)
            self.cli("doctor")

    def test_legacy_shared_sources_migrate_to_local_state(self):
        self.init()
        state_path = self.project / ".codex/harness.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["sources"] = {"game-studio-core": str(CORE), "unreal-pack": str(ROOT / "plugins/unreal-pack")}
        state_path.write_text(json.dumps(state), encoding="utf-8")
        (self.project / ".codex/state/sources.json").unlink()
        self.assertIn("LEGACY", self.cli("doctor", ok=False).stdout)
        self.cli("sync")  # valid legacy path on this machine: reused, then moved out
        self.assertNotIn("sources", json.loads(state_path.read_text(encoding="utf-8")))
        self.assertIn("unreal-pack", json.loads(
            (self.project / ".codex/state/sources.json").read_text(encoding="utf-8")))
        self.cli("doctor")

    def test_fresh_clone_requires_explicit_pack_root(self):
        self.init()
        # Another machine: harness.json is committed, the local state is not.
        (self.project / ".codex/state/sources.json").unlink()
        failed = self.cli("sync", ok=False)
        self.assertEqual(failed.returncode, 1)
        self.assertIn("--unreal-root", failed.stderr)
        self.assertIn("unreal-pack", json.loads(
            (self.project / ".codex/harness.json").read_text(encoding="utf-8"))["versions"])
        self.cli("sync", "--unreal-root", str(ROOT / "plugins/unreal-pack"))

    def test_claude_identity_resolver_exact_match(self):
        bash = hook_shell.find_bash()
        if not bash:
            self.skipTest("bash not available")
        lib = (CORE / "hooks/resolve-identity.sh").as_posix()
        (self.project / ".claude").mkdir(exist_ok=True)
        (self.project / ".claude/team.json").write_text(json.dumps({"version": 1, "identities": {
            "alice": {"git_users": ["Alice Dev", "超级大星"], "git_emails": ["alice@example.invalid"],
                      "role": "developer"},
            "bob": {"role": "developer", "display_name": "Bobby"},
            "Boss": {"git_users": ["boss"]}}}, ensure_ascii=False), encoding="utf-8")

        def resolve(user, email="nobody@example.invalid"):
            self.git("config", "user.name", user)
            self.git("config", "user.email", email)
            env = dict(os.environ, CLAUDE_PROJECT_DIR=self.project.as_posix())
            return subprocess.run([bash, "-c", f'source "{lib}"; resolve_identity'], env=env,
                                  capture_output=True, encoding="utf-8").stdout.strip()

        self.assertEqual(resolve("Alice Dev"), "alice")
        self.assertEqual(resolve("超级大星"), "alice")
        self.assertEqual(resolve("someone", "alice@example.invalid"), "alice")
        # Keys, roles and display names are not accounts; the old grep path matched them.
        for value in ("alice", "developer", "Bobby"):
            self.assertEqual(resolve(value), "unknown", value)
        self.assertEqual(resolve("boss"), "unknown")  # same key rule as harness.py
        roster = self.project / ".claude/team.json"
        data = json.loads(roster.read_text(encoding="utf-8"))
        data["identities"]["bob"]["git_users"] = ["Alice Dev"]
        roster.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(resolve("Alice Dev", "alice@example.invalid"), "unknown")

    def test_roster_fetch_overwrites_cache_and_rejects_invalid_json(self):
        with tempfile.TemporaryDirectory(prefix="xgh docs ") as docs_dir:
            docs = Path(docs_dir)

            def docs_git(*args):
                subprocess.run(["git", "-C", str(docs), *args], check=True, capture_output=True)

            subprocess.run(["git", "init", "-q", str(docs)], check=True, capture_output=True)
            docs_git("config", "user.name", "Roster Owner")
            docs_git("config", "user.email", "owner@example.invalid")
            upstream = self.write_roster(root=docs)
            docs_git("add", "-A")
            docs_git("commit", "-qm", "roster")
            self.assertIn("CREATE .claude/team.json", self.cli("roster", "--from", str(docs)).stdout)
            state = json.loads((self.project / ".codex/harness.json").read_text(encoding="utf-8"))
            self.assertEqual(state["roster"]["remote"], str(docs))
            local = self.project / ".claude/team.json"
            self.assertIn("Roster already current", self.cli("roster").stdout)
            # Authority is upstream: a local edit is a stale cache, not a customization.
            local.write_text('{"version":1,"identities":{"tester":{"git_users":[],'
                             '"git_emails":[],"role":"lead"}}}\n', encoding="utf-8")
            self.assertIn("OVERWRITE", self.cli("roster").stdout)
            self.assertIn("Harness Tester", local.read_text(encoding="utf-8"))
            # Broken upstream JSON must not destroy a working local copy.
            upstream.write_text("{bad", encoding="utf-8")
            docs_git("commit", "-qam", "break")
            failed = self.cli("roster", ok=False)
            self.assertEqual(failed.returncode, 1)
            self.assertIn("not valid JSON", failed.stderr)
            self.assertIn("Harness Tester", local.read_text(encoding="utf-8"))

    def test_registered_windows_commands(self):
        if os.name != "nt":
            self.skipTest("Windows command override")
        self.init()
        hooks = json.loads((CORE / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
        for event, groups in hooks.items():
            for group in groups:
                for handler in group["hooks"]:
                    payload = {"cwd": str(self.project), "session_id": "windows-smoke", "hook_event_name": event,
                               "tool_input": {"input": "*** Add File: design/gdd/test.md"}, "prompt": "排期"}
                    result = subprocess.run(handler["commandWindows"], shell=True, input=json.dumps(payload),
                        env=dict(os.environ, PLUGIN_ROOT=str(CORE)), capture_output=True, encoding="utf-8", timeout=20)
                    self.assertEqual(result.returncode, 0, event + ": " + result.stderr)
                    if result.stdout:
                        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["hookEventName"], event)

    def test_suggestion_only_installed_roles_and_exclusions(self):
        self.write_roster()
        self.cli("init")
        self.assertEqual(self.hook("suggest", {"prompt": "Gameplay Ability System"}).stdout, "")
        self.assertIn("systems-designer", self.hook("suggest", {"prompt": "数值公式"}).stdout)
        (self.project / ".claude/harness-config.json").write_text(
            '{"excludedAgents":["game-studio-core:systems-designer"]}', encoding="utf-8")
        self.assertEqual(self.hook("suggest", {"prompt": "数值公式"}).stdout, "")
        self.assertEqual(self.hook("suggest", {"prompt": "explore grpc"}).stdout, "")

    def test_git_other_workdir_and_echo_not_a_commit(self):
        bad = self.project / "bad.json"
        bad.write_text("{bad", encoding="utf-8")
        self.git("add", "bad.json")
        self.assertEqual(self.hook("git", {"tool_input": {"command": 'echo "git commit"'}}).returncode, 0)
        other = self.project / "another repo"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], check=True, capture_output=True)
        self.assertEqual(self.hook("git", {"tool_input": {"cmd": "git commit -m test", "workdir": str(other)}}).returncode, 0)
        self.assertEqual(self.hook("git", {"tool_input": {"cmd": f'git -C "{other}" commit -m test'}}).returncode, 0)

    def test_ui_skill_guidance_is_project_and_prompt_scoped(self):
        def response(prompt, host):
            result = self.hook("language", {"prompt": prompt}, host=host)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]

        for host in ("codex", "claude"):
            self.assertNotIn("game-studio-core:unslop", response("设计一个界面", host))
        self.write_roster()
        for host in ("codex", "claude"):
            for prompt in ("优化看板面板的排版", "Review the HUD", "用 unslop 看一下"):
                hint = response(prompt, host)
                for skill in ("frontend-design", "unslop", "natural-chinese"):
                    self.assertIn("game-studio-core:" + skill, hint)
                self.assertIn("仅要求评审时不改文件", hint)
            for prompt in ("优化战斗数值", "build the guild", "面板在哪里打开？"):
                self.assertNotIn("game-studio-core:unslop", response(prompt, host))

    def test_vendored_ui_skill_references(self):
        skills = CORE / "skills"
        for name in ("frontend-design", "unslop"):
            path = skills / name
            entry = (path / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("name: " + name + "\n", entry)
            self.assertIn("../natural-chinese/SKILL.md", entry)
        self.assertTrue((skills / "frontend-design/LICENSE.md").is_file())
        self.assertIn("references/design-tokens.md", entry)
        self.assertTrue((skills / "unslop/references/design-tokens.md").is_file())
        for doc in (skills / "unslop").rglob("*.md"):
            self.assertNotIn("!`", doc.read_text(encoding="utf-8"), doc)

    def test_shared_language_reminder(self):
        env = dict(os.environ)
        env.pop("PLUGIN_ROOT", None)
        env.pop("CODEX_THREAD_ID", None)
        result = subprocess.run([sys.executable, str(HOOK), "language"], input='{}', env=env,
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        # Host-specific payload fields should not change the shared writing guidance.
        payload = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "hi", "model": "claude-x"})
        claude = subprocess.run([sys.executable, str(HOOK), "language"], input=payload, env=env,
                                capture_output=True, encoding="utf-8")
        self.assertEqual(claude.returncode, 0, claude.stderr)
        codex = self.hook("language", {"prompt": "请改写这段读本"})
        self.assertEqual(codex.returncode, 0, codex.stderr)
        self.assertEqual(json.loads(result.stdout), json.loads(claude.stdout))
        self.assertEqual(json.loads(claude.stdout), json.loads(codex.stdout))
        reminder = json.loads(codex.stdout)["hookSpecificOutput"]["additionalContext"]
        for term in ("R2", "中文", "条件", "例外", "标识符", "路径", "日志", "项目约定"):
            self.assertIn(term, reminder)
        self.assertLess(len(reminder), 120)
        self.assertNotIn("请改写这段读本", reminder)

    def test_chinese_writing_guidance(self):
        skill = CORE / "skills/natural-chinese/SKILL.md"
        for ref in ("game-design.md", "team-writing.md"):
            self.assertIn("references/" + ref, skill.read_text(encoding="utf-8"))
            self.assertTrue((skill.parent / "references" / ref).is_file())
        for path in ("rules/design-docs.md", "skills/design-system/SKILL.md",
                     "skills/write-digest/SKILL.md", "skills/proposal-draft/SKILL.md"):
            content = (CORE / path).read_text(encoding="utf-8")
            self.assertNotRegex(content, r"不超过\s*(?:30\s*字|四行)|句子那十条")
            if path.startswith("skills/"):
                self.assertIn("../natural-chinese/SKILL.md", content)

    def test_non_object_payload(self):
        result = subprocess.run([sys.executable, str(HOOK), "start"], input='[]',
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 1)
        self.assertIn("JSON object", result.stderr)


if __name__ == "__main__":
    unittest.main()
