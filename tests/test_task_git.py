"""All remotes below live under TemporaryDirectory. Network Git transports are disabled."""
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


module = Path(__file__).resolve().parents[1] / "plugins/game-studio-core/scripts/task_git.py"
spec = importlib.util.spec_from_file_location("task_git", module)
task_git = importlib.util.module_from_spec(spec)
spec.loader.exec_module(task_git)


class TaskGitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="xgh git 测试 ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "repo"
        self.root.mkdir()
        self.remote = self.root.parent / "origin.git"
        env = patch.object(os, "environ", dict(os.environ, GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_NOSYSTEM="1",
                                            GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", HOME=temp.name))
        env.start()
        self.addCleanup(env.stop)
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"):
            os.environ.pop(key, None)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "core.autocrlf", "true")
        self.write("tracked.md", b"old\n")
        self.write("other.md", b"base\n")
        self.write(".gitignore", b"ignored\n")
        self.write(".gitattributes", b"*.uasset filter=lfs diff=lfs merge=lfs -text\n")
        self.git("add", "--", "tracked.md", "other.md", ".gitignore", ".gitattributes")
        self.git("commit", "-qm", "base")
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git("remote", "add", "origin", self.remote.as_posix())
        self.git("push", "-qu", "origin", "main")
        self.base = self.git("rev-parse", "HEAD")
        self.key = task_git.upstream_key(self.root, "main")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       env=os.environ, stderr=subprocess.PIPE).decode().rstrip("\r\n")

    def write(self, path, data=b"new\r\n"):
        (self.root / path).write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def hook(self, name, body):
        hook = self.root / ".git/hooks" / name
        hook.parent.mkdir(exist_ok=True)
        hook.write_bytes(("#!/bin/sh\n" + body + "\n").encode())
        hook.chmod(0o755)
        return hook

    def deliver(self, files, **kwargs):
        return task_git.deliver(self.root, files, self.base, "main", remote_key=self.key, **kwargs)

    def remote_head(self):
        return self.git("--git-dir", str(self.remote), "rev-parse", "refs/heads/main")

    def test_only_literal_approved_files_and_preserve_partial_staging(self):
        self.write("other.md", b"partial\n")
        self.git("add", "other.md")
        self.write("other.md", b"unstaged\n")
        self.write("素材 x.md")
        files = {p: self.write(p) for p in ("素材 [x].md", "tracked.md")}
        receipt = self.deliver(files, push=True, note="交付材质")
        sha = self.remote_head()
        self.assertEqual(receipt, {"commit": sha, "pushed": True, "warning": None})
        self.assertEqual(self.git("show", "-s", "--format=%P %s", sha), self.base + " 交付材质")
        self.assertEqual(set(self.git("diff", "--name-only", "-z", self.base, sha).split("\0")[:-1]), files.keys())
        self.assertEqual(self.git("show", ":other.md"), "partial")
        self.assertEqual(self.git("show", "HEAD:other.md"), "base")
        self.assertEqual((self.root / "other.md").read_bytes(), b"unstaged\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "other.md")
        self.assertEqual(self.git("diff", "--name-only"), "other.md")

    def test_reject_unsafe_stale_ignored_staged_and_unchanged(self):
        old = self.write("tracked.md")
        self.write("tracked.md", b"changed")
        os.link(self.root / "tracked.md", self.root / "hardlink")
        for name in ("hardlink", "../escape", ".git/config", "foo\\bar", ".", "a:b", "deleted"):
            with self.subTest(path=name), self.assertRaises(ValueError):
                self.deliver({name: old})
        (self.root / "hardlink").unlink()
        with self.assertRaises(ValueError):
            self.deliver({"tracked.md": old})
        with self.assertRaises(RuntimeError):
            self.deliver({"ignored": self.write("ignored")})
        with self.assertRaises(ValueError):
            self.deliver({"other.md": self.write("other.md", b"base\n")})
        self.write(".gitattributes", b"*.uasset -filter -text\n")
        with self.assertRaisesRegex(ValueError, "gitattributes"):
            self.deliver({"test.uasset": self.write("test.uasset")})
        self.git("add", "tracked.md")
        with self.assertRaises(ValueError):
            self.deliver({"tracked.md": self.write("tracked.md")})
        self.assertEqual(self.git("show", ":tracked.md"), "changed")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_stop_if_commit_hook_adds_other_file(self):
        self.write("other.md")
        self.hook("pre-commit", "git add -- other.md")
        with self.assertRaisesRegex(ValueError, "钩子"):
            self.deliver({"tracked.md": self.write("tracked.md")})
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_missing_remote_local_only_and_stop_on_changed_destination(self):
        files = {"tracked.md": self.write("tracked.md")}
        self.git("config", "lfs.url", "file:///test.invalid")
        with self.assertRaisesRegex(ValueError, "上游"):
            self.deliver(files, push=True)
        self.git("config", "--unset", "lfs.url")
        self.git("remote", "set-url", "origin", (self.root.parent / "other.git").as_posix())
        with self.assertRaisesRegex(ValueError, "上游"):
            self.deliver(files, push=True)
        self.git("remote", "remove", "origin")
        with self.assertRaises((RuntimeError, ValueError)):
            task_git.upstream_key(self.root, "main")
        self.assertFalse(self.deliver(files)["pushed"])
        self.assertEqual(self.remote_head(), self.base)

    def test_no_push_of_preexisting_commit_or_drifted_branch(self):
        self.git("commit", "--allow-empty", "-qm", "not approved")
        files = {"tracked.md": self.write("tracked.md")}
        with self.assertRaisesRegex(ValueError, "变化"):
            self.deliver(files, push=True)
        self.base = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "基线"):
            self.deliver(files, push=True)
        self.git("switch", "-qc", "other")
        with self.assertRaisesRegex(ValueError, "变化"):
            self.deliver(files)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_real_pre_push_hook_failure_can_resume_only_same_file_and_commit(self):
        hook = self.hook("pre-push", "exit 1")
        files = {"tracked.md": self.write("tracked.md")}
        receipt = self.deliver(files, push=True)
        sha = receipt["commit"]
        self.assertFalse(receipt["pushed"])
        self.assertTrue(receipt["warning"])
        self.assertEqual(self.remote_head(), self.base)
        self.assertEqual(self.git("rev-parse", "HEAD"), sha)
        hook.unlink()
        self.write("tracked.md", b"changed")
        with self.assertRaises(ValueError):
            self.deliver(files, push=True, resume=sha)
        self.write("tracked.md")
        for _ in range(2):
            retry = self.deliver(files, push=True, resume=sha)
            self.assertEqual(retry, {"commit": sha, "pushed": True, "warning": None})
            self.assertEqual(self.remote_head(), sha)

    def test_remote_confirmation_after_interrupted_reply(self):
        files = {"tracked.md": self.write("tracked.md")}
        execute = task_git._git

        def interrupt(root, *args, **kwargs):
            result = execute(root, *args, **kwargs)
            if args[0] == "push":
                raise RuntimeError("reply lost")
            return result

        with patch.object(task_git, "_git", side_effect=interrupt):
            receipt = self.deliver(files, push=True)
        self.assertEqual(receipt, {"commit": self.remote_head(), "pushed": True, "warning": None})

    def test_lfs_real_local_upload_readback_and_missing_source(self):
        if subprocess.run(["git", "lfs", "version"], cwd=self.root, capture_output=True).returncode:
            self.skipTest("git-lfs not installed")
        self.git("lfs", "install", "--local")
        pointer = b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"1"*64 + b"\nsize 8\n"
        with self.assertRaisesRegex(ValueError, "LFS"):
            self.deliver({"test.uasset": self.write("test.uasset", pointer)})
        files = {"test.uasset": self.write("test.uasset", b"\0binary\xff")}
        # Some versions of git-lfs repair a missing hook during git add.
        with patch.dict(os.environ, GIT_LFS_SKIP_PUSH="1"):
            pending = self.deliver(files, push=True)
        self.assertFalse(pending["pushed"])
        self.assertIn("pre-push", pending["warning"])
        self.assertEqual(self.remote_head(), self.base)
        receipt = self.deliver(files, push=True, resume=pending["commit"])
        self.assertTrue(receipt["pushed"], receipt)
        self.assertIn("oid sha256:" + files["test.uasset"], self.git("show", "HEAD:test.uasset"))
        oid = files["test.uasset"]
        (self.remote / "lfs/objects" / oid[:2] / oid[2:4] / oid).unlink()
        retry = self.deliver(files, push=True, resume=receipt["commit"])
        self.assertFalse(retry["pushed"])
        self.assertTrue(retry["warning"])


if __name__ == "__main__":
    unittest.main()
