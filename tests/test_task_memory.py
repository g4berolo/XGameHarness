"""A disposable project, never a real member's session state."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "plugins/game-studio-core/scripts/session_memory.py"
TEAM = "team/session-state/alice"
LOCAL = ".claude/state/memory/alice/local"


class TaskMemory(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "项目 A"
        self.root.mkdir()
        self.team = self.root / TEAM
        self.local = self.root / LOCAL
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XGS_", "GIT_"))}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", PYTHONUTF8="1")
        self.git("init", "-q")
        self.git("config", "user.name", "Alice")
        self.git("config", "user.email", "alice@example.com")
        self.write(".gitignore", ".claude/state/\n")
        self.write(".claude/team.json", json.dumps({"identities": {"alice": {"git_users": ["Alice"]}, "bob": {}}}))
        self.write(f"{TEAM}/active.md", "手写交接\n")
        self.write(f"{TEAM}/sessions/旧 摘要.md", "# 旧任务\n- 状态：进行中\n相机")
        self.index = self.root / "team/session-state/index.py"
        shutil.copyfile(SCRIPT, self.index)
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, check=True, env=self.env,
                              capture_output=True).stdout

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def cli(self, *args, login=None, ok=True):
        env = self.env.copy()
        if login is not None:
            env.update(XGS_STUDIO_LOGIN=login, XGS_STUDIO_PROJECT=str(self.root))
        proc = subprocess.run([sys.executable, str(SCRIPT if login else self.index), *args],
                              cwd=self.root, capture_output=True, encoding="utf-8", env=env, timeout=25)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(proc.returncode == 0, ok, (args, proc.stdout, proc.stderr))
        return proc.stdout.strip()

    def hook(self, host, action):
        env = dict(self.env, XGS_STUDIO_LOGIN="alice", XGS_STUDIO_PROJECT=str(self.root))
        env.pop("CODEX_THREAD_ID", None)
        env.pop("PLUGIN_ROOT", None)
        if host == "codex":
            env["PLUGIN_ROOT"] = str(SCRIPT.parents[1])
        proc = subprocess.run([sys.executable, str(SCRIPT.parents[1] / "hooks/dispatch.py"), action],
                              cwd=self.root, input=json.dumps({"cwd": str(self.root), "session_id": "thread"}),
                              capture_output=True, encoding="utf-8", env=env, timeout=30)
        self.assertEqual(proc.returncode, 0, (proc.stderr, proc.stdout))
        return proc.stdout

    def test_dispatch_both_hosts_see_shared_and_local_without_team_writes(self):
        self.cli("enable-local")
        key = hashlib.sha256(b"thread").hexdigest()[:24]
        self.write(f"{LOCAL}/sessions/{key}.md", "# 个人任务\n仅本机内容")
        for host in ("claude", "codex"):
            hint = self.hook(host, "compact")
            for item in ("session_memory.py", "旧任务", "仅本机内容", f"{LOCAL}/active.md"):
                self.assertIn(item, hint)
            self.hook(host, "checkpoint")
            self.hook(host, "end")
            snapshots = self.local.parent / "snapshots" / host / key
            self.assertIn("仅本机内容", (snapshots / "task.snapshot.md").read_text("utf-8"))
            self.assertIn("旧任务", (snapshots / "active.snapshot.md").read_text("utf-8"))
        self.assertIn(f"{LOCAL}/active.md", self.hook("codex", "start"))
        self.assertFalse((self.root / "team/session-logs").exists())
        self.assertEqual(self.git("status", "--porcelain", "--", "team"), b"")
        self.write(".gitignore", "")
        for host in ("claude", "codex"):
            self.assertIn("索引暂时不可用", self.hook(host, "compact"))
            self.hook(host, "end")
        self.assertFalse((self.root / ".codex/state/sessions").exists())
        self.assertEqual(self.git("status", "--porcelain", "--", "team"), b"")

    def test_opt_in_combines_reads_and_does_not_refresh_shared_index(self):
        original = (self.team / "active.md").read_bytes()
        self.assertEqual(self.cli("home"), TEAM)
        self.assertEqual(self.cli("enable-local"), LOCAL)
        self.assertEqual(self.cli("home", login="alice"), LOCAL)
        self.assertEqual(self.cli("home", login="bob"), "team/session-state/bob")
        self.write(f"{LOCAL}/sessions/旧 摘要.md", "# 本机续作\n- 状态：待确认\n相机")
        self.write(f"{LOCAL}/sessions/arch.md", "# 归档\n- 状态：已归档\n相机")
        index = self.write(f"{LOCAL}/active.md", "个人交接\n")
        self.assertEqual(self.cli("refresh", login="alice"), LOCAL + "/active.md")
        text = index.read_text("utf-8")
        for item in ("个人交接", "团队 · [旧任务", "本机 · [本机续作", "%20", f"{TEAM}/active.md"):
            self.assertIn(item, text)
        self.assertEqual(self.cli("search", "相机"), self.cli("search", "相机", login="alice"))
        hits = self.cli("search", "相机")
        self.assertIn(f"{TEAM}/sessions/旧 摘要.md", hits)
        self.assertIn(f"{LOCAL}/sessions/旧 摘要.md", hits)
        self.assertNotIn("归档", hits)
        self.assertIn("归档", self.cli("search", "相机", "--history"))
        self.assertNotIn("本机续作", self.cli("search", "相机", login="bob"))
        self.assertEqual((self.team / "active.md").read_bytes(), original)
        self.assertEqual(self.git("status", "--porcelain"), b"")
        self.assertEqual(self.cli("disable-local"), TEAM)
        self.assertIn("本机续作", index.read_text("utf-8"))
        self.assertNotIn("本机续作", self.cli("search", "相机"))
        self.assertEqual(self.cli("refresh"), f"{TEAM}/active.md")
        self.assertNotIn("本机续作", (self.team / "active.md").read_text("utf-8"))

    def test_ignore_or_identity_failure_cannot_switch_to_team_writes(self):
        self.write(".gitignore", "")
        self.cli("enable-local", ok=False)
        self.write(".gitignore", ".claude/state/\n")
        self.cli("enable-local")
        self.cli("refresh", login="missing", ok=False)
        self.write(".gitignore", "")
        self.cli("refresh", ok=False)
        self.write(".gitignore", ".claude/state/\n")
        self.write(f"{LOCAL}/sessions/tracked.md", "# tracked")
        self.git("add", "-f", f"{LOCAL}/sessions/tracked.md")
        self.cli("refresh", ok=False)
        self.assertEqual(self.git("diff", "--", TEAM), b"")

    def test_preview_and_confirmation_are_for_one_exact_file_and_destination(self):
        self.cli("enable-local")
        path = self.write(f"{LOCAL}/sessions/a.md", "\ufeff# 相机\r\n")
        self.write(f"{LOCAL}/sessions/b.md", "另一个任务")
        self.write("material.txt", "business")
        self.git("add", "material.txt")
        staged = self.git("diff", "--cached")
        args = ("a.md", "--target", "团队摘要.md")
        preview = json.loads(self.cli("share-preview", *args, login="alice"))
        token = preview["confirm"]
        self.assertEqual(preview["text"], "# 相机\r\n")
        self.assertEqual(preview["target"], TEAM + "/sessions/团队摘要.md")
        self.assertFalse((self.root / preview["target"]).exists())
        self.cli("share-prepare", *args, ok=False)
        self.cli("share-prepare", "a.md", "--confirm", token, ok=False)
        self.cli("share-prepare", "b.md", "--confirm", token, ok=False)
        self.cli("share-prepare", *args, "--confirm", token, login="bob", ok=False)
        path.write_bytes(b"# changed")
        self.cli("share-prepare", *args, "--confirm", token, ok=False)
        self.assertFalse((self.root / preview["target"]).exists())
        current = json.loads(self.cli("share-preview", *args))
        result = json.loads(self.cli("share-prepare", *args, "--confirm", current["confirm"]))
        self.assertTrue(result["prepared"])
        self.assertEqual((self.root / result["target"]).read_bytes(), path.read_bytes())
        self.cli("share-prepare", *args, "--confirm", current["confirm"], ok=False)
        self.assertEqual(self.git("diff", "--cached"), staged)
        self.assertEqual(self.git("diff", "--", TEAM), b"")
        self.assertEqual(self.git("ls-files", "-o", "--exclude-standard", "-z"), result["target"].encode() + b"\0")

    def test_no_path_escape_overwrite_deleted_ignored_or_retired_share(self):
        self.cli("enable-local")
        path = self.write(f"{LOCAL}/sessions/a.md", "# A\r\n")
        for name in ("../active.md", r"..\x.md", "C:/x.md", "CON.md", ".hidden.md", "a.exe", "旧 摘要.md"):
            self.cli("share-preview", "a.md", "--target", name, ok=False)
        self.cli("share-preview", "../active.md", ok=False)
        self.cli("share-preview", "a.md", "b.md", ok=False)
        self.git("rm", "-q", TEAM + "/sessions/旧 摘要.md")
        self.cli("share-preview", "a.md", "--target", "旧 摘要.md", ok=False)
        self.write(".gitignore", ".claude/state/\nignore.md\n")
        self.cli("share-preview", "a.md", "--target", "ignore.md", ok=False)
        os.link(path, path.with_name("link.md"))
        self.cli("share-preview", "link.md", ok=False)
        path.with_name("link.md").unlink()
        digest = hashlib.sha256(b"# A\n").hexdigest()
        self.write(self.local.parent / "retired.md", f"- {digest} local/sessions/a.md\n")
        self.assertNotIn("a.md", self.cli("search", "--history"))
        self.cli("share-preview", "a.md", ok=False)
