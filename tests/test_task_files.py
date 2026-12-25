import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/game-studio-core/scripts"))
import task_files as tf


class TaskFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        env = patch.object(os, "environ", dict(os.environ, LOCALAPPDATA=str(self.base),
                                              GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                                              GIT_ALLOW_PROTOCOL="file"))
        env.start()
        self.addCleanup(env.stop)
        for key in ("XGS_STUDIO_PROJECT", "XGS_STUDIO_LOGIN", "GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
            os.environ.pop(key, None)
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Ann")
        self.git("config", "user.email", "ann@example.com")
        self.write(".claude/team.json", json.dumps({"identities": {"ann": {"git_users": ["Ann"]}, "bob": {}}}))
        self.write(".gitignore", "/work/\n/.claude/state/\n")
        self.write("file.txt")
        self.write("input.txt")
        self.git("add", ".")
        self.git("commit", "-m", "base")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args]).decode().strip()

    def write(self, name, content="v1"):
        p = self.root / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_text(content, encoding="utf-8")
        return p

    def cmd(self, action, **kwargs):
        return tf.run(self.root, {"action": action, "id": getattr(self, "key", None), **kwargs})

    def begin(self):
        got = self.cmd("begin", title="材质试验", session="my-chat")
        self.key = got["id"]
        return Path(got["scratch"])

    def test_delivery(self):
        self.write("old.txt")
        self.git("add", "old.txt")
        self.write("草稿.md")
        scratch = self.begin()
        self.cmd("reserve", paths=["file.txt", "图 集.txt"])
        self.write("file.txt", "v2")
        self.write("图 集.txt")
        self.cmd("record", paths=["file.txt", "图 集.txt"], kind="deliver", depends=["input.txt"])
        self.write("team/session-state/ann/sessions/t.md")
        self.write("team/session-state/bob/sessions/t.md")
        self.write("extra.tmp")
        (scratch / "demo.log").write_bytes(b"cached")
        (scratch / "test.umap").write_bytes(b"map")
        self.cmd("seal")
        plan = self.cmd("plan")
        self.assertEqual({f["kind"] for f in plan["files"]}, {"temp", "ask", "deliver", "protected", "memory"})
        self.assertEqual([f["path"] for f in plan["files"] if f["kind"] == "temp"], ["scratch/demo.log"])
        with self.assertRaises(ValueError):
            self.cmd("apply", mode="commit", paths=["file.txt"], plan=plan["plan"])
        got = self.cmd("apply", mode="commit", paths=["file.txt", "图 集.txt"], plan=plan["plan"], recycle=True)
        self.assertEqual(got["status"], "committed")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "old.txt")
        self.assertEqual(self.git("-c", "core.quotePath=false", "diff", "--name-only", "HEAD^", "HEAD").splitlines(),
                         ["file.txt", "图 集.txt"])
        self.assertTrue((scratch / "test.umap").exists())
        self.assertFalse((scratch / "demo.log").exists())
        (scratch / "demo.log").write_bytes(b"mine")
        with self.assertRaises(ValueError):
            self.cmd("restore")
        self.assertEqual((scratch / "demo.log").read_bytes(), b"mine")
        (scratch / "demo.log").unlink()
        self.cmd("restore")
        self.assertEqual((scratch / "demo.log").read_bytes(), b"cached")
        self.assertFalse(any(f["kind"] == "temp" for f in self.cmd("plan")["files"]))

    def test_no_guessing_or_drift(self):
        self.write("pending.md")
        self.assertNotIn("id", self.cmd("plan"))
        self.assertFalse((self.base / ".xgameharness").exists())
        scratch = self.begin()
        for p in ("pending.md", "../test", "a:b", ".git/HEAD", ".env", "C:/x", "work/tmp.txt", "team/session-state/ann/active.md"):
            with self.subTest(p=p), self.assertRaises(ValueError):
                self.cmd("reserve", paths=[p])
        self.cmd("reserve", paths=["new.txt"])
        self.write("new.txt")
        self.cmd("record", paths=["new.txt"], kind="deliver")
        (scratch / "preview.png").write_bytes(b"old")
        self.cmd("seal")
        old = self.cmd("plan")
        (scratch / "preview.png").write_bytes(b"new")
        with self.assertRaises(ValueError):
            self.cmd("apply", mode="commit", paths=["new.txt"], plan=old["plan"], recycle=True)
        self.write("new.txt", "drift")
        self.assertTrue(self.cmd("plan")["blocked"])
        self.assertFalse(any(f["kind"] == "temp" for f in self.cmd("plan")["files"]))
        self.assertEqual(self.git("log", "-1", "--format=%s"), "base")

    def test_dependency_and_ue(self):
        self.begin()
        self.cmd("reserve", paths=["sample.uasset"])
        self.write("sample.uasset")
        self.cmd("record", paths=["sample.uasset"], kind="deliver", depends=["input.txt"])
        self.assertTrue(self.cmd("plan")["blocked"])
        self.cmd("record", paths=["sample.uasset"], kind="deliver", depends=["input.txt"], ueVerified=True)
        self.assertFalse(self.cmd("plan")["blocked"])
        self.write("input.txt", "new")
        self.assertTrue(self.cmd("plan")["blocked"])

    def test_local_notes_and_referenced_work(self):
        tf.memory.set_local(self.root, "ann", True)
        scratch = self.begin()
        self.write(".claude/state/memory/ann/local/sessions/n.md")
        self.cmd("reserve", paths=["bake.py"])
        self.write("bake.py", f"data = 'work/xgh/{self.key}/in.png'")
        self.cmd("record", paths=["bake.py"], kind="deliver")
        (scratch / "in.png").write_bytes(b"img")
        self.cmd("seal")
        plan = self.cmd("plan")
        self.assertTrue(any(r["kind"] == "memory" for r in plan["files"]))
        self.assertIn("临时目录", plan["blocked"][0])

    def test_interrupted_commit(self):
        self.begin()
        self.cmd("reserve", paths=["new.txt"])
        self.write("new.txt")
        self.cmd("record", paths=["new.txt"], kind="deliver")
        original = tf.task_git.deliver

        def interrupted(*args, **kwargs):
            original(*args, **kwargs)
            raise KeyboardInterrupt()

        with patch.object(tf.task_git, "deliver", interrupted), self.assertRaises(KeyboardInterrupt):
            self.cmd("apply", mode="commit", paths=["new.txt"], plan=self.cmd("plan")["plan"])
        self.assertTrue(self.cmd("plan")["blocked"])
        tip = self.git("rev-parse", "HEAD")
        self.assertEqual(self.cmd("resume")["commit"], tip)
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)
        self.assertFalse(self.cmd("plan")["blocked"])

    def test_other_task_uses_scratch(self):
        work = self.begin()
        key = self.key
        (work / "source.png").write_bytes(b"source")
        self.cmd("seal")
        old = self.cmd("plan")
        self.begin()
        self.cmd("reserve", paths=["other.txt"])
        self.write("other.txt")
        self.cmd("record", paths=["other.txt"], kind="ask", depends=[(work / "source.png").relative_to(self.root).as_posix()])
        self.assertFalse(any(r["kind"] == "temp" for r in self.cmd("plan", id=key)["files"]))
        with self.assertRaises(ValueError):
            self.cmd("apply", id=key, mode="keep", recycle=True, plan=old["plan"])
        self.assertTrue((work / "source.png").exists())

    def test_move_failure_and_concurrent_replacement(self):
        work = self.begin()
        for p in ["a.log", "b.log"]:
            (work / p).write_bytes(b"old")
        self.cmd("seal")
        real = tf.shutil.copyfileobj

        def disk_full(src, dst):
            if src.name.endswith("b.log"):
                dst.write(b"short")
                raise OSError("disk full")
            real(src, dst)

        with patch.object(tf.shutil, "copyfileobj", disk_full), self.assertRaises(OSError):
            self.cmd("apply", mode="keep", recycle=True, plan=self.cmd("plan")["plan"])
        self.assertEqual(self.cmd("plan")["recycled"], 1)
        self.cmd("restore")
        self.assertEqual((work / "a.log").read_bytes(), b"old")
        self.assertEqual((work / "b.log").read_bytes(), b"old")
        real_install = tf.install

        def other_writer(src, dst):
            (work / "b.log").write_bytes(b"new")
            real_install(src, dst)

        with patch.object(tf, "install", other_writer):
            self.cmd("apply", mode="keep", recycle=True, plan=self.cmd("plan")["plan"])
        self.assertEqual((work / "b.log").read_bytes(), b"new")

    def test_advance_and_hidden_change(self):
        self.begin()
        self.git("update-index", "--assume-unchanged", "input.txt")
        self.write("input.txt", "dirty")
        with self.assertRaises(ValueError):
            self.cmd("reserve", paths=["input.txt"])
        self.cmd("reserve", paths=["new.txt"])
        self.write("new.txt")
        self.cmd("record", paths=["new.txt"], kind="deliver", depends=["input.txt"])
        self.assertTrue(self.cmd("plan")["blocked"])
        self.cmd("record", paths=["new.txt"], kind="deliver", depends=["file.txt"])
        self.write("other.txt")
        self.git("add", "other.txt")
        self.git("commit", "-m", "unrelated")
        self.assertTrue(self.cmd("plan")["blocked"])
        self.cmd("advance", head=self.git("rev-parse", "HEAD"))
        self.assertFalse(self.cmd("plan")["blocked"])
        self.write("file.txt", "changed")
        self.git("add", "file.txt")
        self.git("commit", "-m", "overlap")
        with self.assertRaises(ValueError):
            self.cmd("advance", head=self.git("rev-parse", "HEAD"))

    def test_retention(self):
        scratch = self.begin()
        (scratch / "a.log").write_bytes(b"cached")
        self.cmd("seal")
        self.cmd("apply", mode="keep", recycle=True, plan=self.cmd("plan")["plan"])
        self.assertEqual(self.cmd("purge")["files"], [])
        with patch.object(tf.time, "time", return_value=tf.time.time() + 8 * 86400):
            plan = self.cmd("purge")
            self.assertEqual(plan["files"], ["a.log"])
            with self.assertRaises(ValueError):
                self.cmd("purge", confirm="wrong")
            self.assertEqual(self.cmd("purge", confirm=plan["plan"])["purged"], 1)

    def test_conflicts_continue_original_and_hide_other_owners(self):
        self.begin()
        self.cmd("reserve", paths=["file.txt"])
        self.write("file.txt", "new UI")
        self.cmd("record", paths=["file.txt"], kind="deliver", depends=["input.txt"])
        details = self.cmd("conflicts", paths=["file.txt", "input.txt"], session="my-chat")
        claim = details["files"][0]["claims"][0]
        self.assertTrue(claim["sameSession"] and claim["sameBase"] and claim["recorded"])
        self.assertEqual(details["files"][1]["dependencies"][0]["id"], self.key)
        self.assertFalse(self.cmd("conflicts", paths=["file.txt"], session="other")["files"][0]["claims"][0]["sameSession"])
        self.assertEqual(self.cmd("reserve", paths=["file.txt", "more.cpp"])["registered"], 2)
        self.assertTrue(any(f["kind"] == "deliver" for f in self.cmd("plan")["files"]))
        with patch.dict(os.environ, XGS_STUDIO_PROJECT=str(self.root), XGS_STUDIO_LOGIN="bob"):
            other = self.cmd("conflicts", paths=["file.txt", "input.txt"], session="my-chat")
            self.assertEqual(other["files"][0]["claims"], [{"otherOwner": True}])
            self.assertNotIn(self.key, json.dumps(other))
        self.write("file.txt", "concurrent edits")
        with self.assertRaises(ValueError):
            self.cmd("reserve", paths=["file.txt"])

    def test_external_commit_releases_only_verified_files(self):
        scratch = self.begin()
        original = self.key
        self.cmd("reserve", paths=["file.txt", "input.txt"])
        self.write("file.txt", "delivered via git")
        self.cmd("record", paths=["file.txt"], kind="deliver")
        (scratch / "evidence.log").write_text("keep")
        self.git("add", "file.txt")
        self.git("commit", "-m", "external commit")
        self.write("unrelated.txt", "keep staged")
        self.git("add", "unrelated.txt")
        plan = self.cmd("reconcile", paths=["file.txt"])
        self.assertFalse(plan["requiresHandoff"])
        with self.assertRaises(ValueError):
            self.cmd("reconcile", paths=["file.txt"], confirm="stale")
        self.begin()
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.cmd("reserve", paths=["file.txt"])
        got = self.cmd("reconcile", id=original, paths=["file.txt"], confirm=plan["plan"])
        self.assertEqual((got["registered"], got["status"], got["commit"]), (1, "active", None))
        self.cmd("reserve", paths=["file.txt"])
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.cmd("reserve", paths=["input.txt"])
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "unrelated.txt")
        self.assertEqual((scratch / "evidence.log").read_text(), "keep")
        self.assertEqual(self.git("rev-parse", "HEAD"), plan["head"])

    def test_unrecorded_legacy_claim_needs_handoff_and_fresh_plan(self):
        self.begin()
        self.cmd("reserve", paths=["file.txt"])
        self.git("commit", "--allow-empty", "-m", "unrelated")
        with self.assertRaises(ValueError):
            self.cmd("reconcile", paths=["file.txt"], handoff=True)
        self.write("file.txt", "new")
        self.git("commit", "-am", "other work")
        plan = self.cmd("reconcile", paths=["file.txt"])
        self.assertTrue(plan["requiresHandoff"])
        with self.assertRaisesRegex(ValueError, "交接"):
            self.cmd("reconcile", paths=["file.txt"], confirm=plan["plan"])
        self.git("commit", "--allow-empty", "-m", "new base")
        with self.assertRaises(ValueError):
            self.cmd("reconcile", paths=["file.txt"], confirm=plan["plan"], handoff=True)
        token = self.cmd("reconcile", paths=["file.txt"])["plan"]
        self.write("file.txt", "local")
        with self.assertRaises(ValueError):
            self.cmd("reconcile", paths=["file.txt"], confirm=token, handoff=True)
        self.write("file.txt", "new")
        done = self.cmd("reconcile", paths=["file.txt"], confirm=token, handoff=True)
        self.assertEqual((done["status"], done["pushed"]), ("closed", False))
        self.assertEqual(self.cmd("conflicts", paths=["file.txt"])["files"][0]["claims"], [])

    def test_reconcile_rejects_conflicts_dependency_drift_and_wrong_branch(self):
        self.begin()
        self.cmd("reserve", paths=["file.txt"])
        self.write("file.txt", "done")
        self.cmd("record", paths=["file.txt"], kind="deliver", depends=["input.txt"])
        self.git("commit", "-am", "external")
        self.git("switch", "-q", "-c", "unrelated")
        with self.assertRaises(ValueError):
            self.cmd("reconcile", paths=["file.txt"])
        self.git("switch", "-q", "main")
        self.write("input.txt", "changed")
        with self.assertRaisesRegex(ValueError, "依赖"):
            self.cmd("reconcile", paths=["file.txt"])
        self.write("file.txt", "other work")
        self.git("commit", "-am", "superseded")
        with self.assertRaisesRegex(ValueError, "依赖"):
            self.cmd("reconcile", paths=["file.txt"], handoff=True)

    def test_reconcile_superseded_requires_historical_proof_and_handoff(self):
        self.begin()
        self.cmd("reserve", paths=["file.txt", "input.txt"])
        self.write("file.txt", "verified")
        self.write("input.txt", "never committed")
        self.cmd("record", paths=["file.txt", "input.txt"], kind="deliver")
        self.git("commit", "-m", "first delivery", "--", "file.txt")
        historical = self.git("rev-parse", "HEAD")
        self.write("file.txt", "other work")
        self.write("input.txt", "different")
        self.git("commit", "-am", "superseded")
        with self.assertRaisesRegex(ValueError, "不一致"):
            self.cmd("reconcile", paths=["input.txt"], handoff=True)
        plan = self.cmd("reconcile", paths=["file.txt"])
        self.assertEqual(plan["files"][0]["recordedCommit"], historical)
        self.assertEqual(plan["files"][0]["evidence"], "superseded")
        with self.assertRaisesRegex(ValueError, "交接"):
            self.cmd("reconcile", paths=["file.txt"], confirm=plan["plan"])
        self.cmd("reconcile", paths=["file.txt"], confirm=plan["plan"], handoff=True)
        self.assertEqual(self.git("show", "HEAD:file.txt"), "other work")
        self.assertTrue(self.cmd("conflicts", paths=["input.txt"])["files"][0]["claims"])

    def test_cross_task_and_user(self):
        self.begin()
        self.cmd("reserve", paths=["file.txt"])
        self.begin()
        with self.assertRaises(ValueError):
            self.cmd("reserve", paths=["file.txt"])
        with patch.dict(os.environ, XGS_STUDIO_PROJECT=str(self.root), XGS_STUDIO_LOGIN="bob"):
            self.assertEqual(self.cmd("list")["tasks"], [])
            bob = self.cmd("begin", title="bob")
            with self.assertRaises(ValueError):
                self.cmd("reserve", id=bob["id"], paths=["file.txt"])
            with self.assertRaises(FileNotFoundError):
                self.cmd("plan")

    def test_scratch_hardlink_and_standalone_cleanup(self):
        work = self.begin()
        os.link(self.root / "file.txt", work / "alias.tmp")
        with self.assertRaises(ValueError):
            self.cmd("seal")
        (work / "alias.tmp").unlink()
        (work / "output.tmp").write_bytes(b"cache")
        self.cmd("seal")
        got = self.cmd("apply", mode="keep", plan=self.cmd("plan")["plan"], recycle=True)
        self.assertEqual(got["recycled"], 1)
        self.assertFalse((work / "output.tmp").exists())
        self.cmd("restore")
        self.assertTrue((work / "output.tmp").exists())
