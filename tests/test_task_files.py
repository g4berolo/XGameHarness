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

    def test_record_after_fast_forward_requires_exact_review(self):
        self.begin()
        paths = ["output/修订稿.md", "file.txt"]
        self.cmd("reserve", paths=paths)
        for p in paths:
            self.write(p, "my draft")
        self.write("art.txt")
        self.git("add", "art.txt")
        self.git("commit", "-m", "unrelated")
        tip = self.git("rev-parse", "HEAD")
        args = dict(paths=paths, kind="deliver", depends=["input.txt"])
        with self.assertRaisesRegex(ValueError, "版本已变化"):
            self.cmd("record", **args)
        with self.assertRaisesRegex(ValueError, "任务文件需核对"):
            self.cmd("advance", head=tip)
        args["advanceHead"] = tip
        plan = self.cmd("record", **args)
        self.assertEqual(set(plan["files"]), set(paths))
        self.assertTrue(self.cmd("plan")["blocked"])
        self.write(paths[0], "other writer")
        with self.assertRaisesRegex(ValueError, "预览"):
            self.cmd("record", **args, confirm=plan["plan"])
        self.assertFalse(self.cmd("conflicts", paths=paths)["files"][0]["claims"][0]["recorded"])
        self.write(paths[0], "my draft")
        self.cmd("record", **args, confirm=plan["plan"])
        result = self.cmd("plan")
        self.assertFalse(result["blocked"])
        self.assertEqual({f["path"] for f in result["files"] if f["kind"] == "deliver"}, set(paths))
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_fast_forward_checks_new_dependencies_and_reverted_edits(self):
        self.write("file.txt", "already dirty")
        self.begin()
        self.cmd("reserve", paths=["new.md"])
        self.write("new.md")
        self.git("commit", "--allow-empty", "-m", "unrelated")
        args = dict(paths=["new.md"], kind="deliver", advanceHead=self.git("rev-parse", "HEAD"))
        self.write("file.txt")
        with self.assertRaisesRegex(ValueError, "开工时"):
            self.cmd("record", **args, depends=["file.txt"])
        self.git("add", "new.md")
        with self.assertRaises(ValueError):
            self.cmd("record", **args)
        self.git("restore", "--staged", "new.md")
        self.write("input.txt", "local edit")
        with self.assertRaisesRegex(ValueError, "依赖"):
            self.cmd("record", **args, depends=["input.txt"])
        self.git("commit", "-am", "input change")
        self.write("input.txt")
        self.git("commit", "-am", "revert")
        args["advanceHead"] = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "期间"):
            self.cmd("record", **args, depends=["input.txt"])
        self.git("add", "new.md")
        self.git("commit", "-m", "same path")
        self.git("rm", "--quiet", "--cached", "new.md")
        self.git("commit", "-m", "untrack")
        args["advanceHead"] = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "期间"):
            self.cmd("record", **args)
        self.assertTrue(self.cmd("plan")["blocked"])

    def test_backfill_single_external_commit_is_separate_from_push(self):
        self.begin()
        paths = [f"output/{group}/修订{n}.md" for n in range(13) for group in ("gdd", "digest")]
        self.cmd("reserve", paths=paths)
        for p in paths:
            self.write(p, p)
        self.git("commit", "--allow-empty", "-m", "unrelated")
        self.git("switch", "-q", "-c", "drafts")
        self.git("add", "output")
        self.git("commit", "-m", "external")
        commit = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.git("commit", "--allow-empty", "-m", "parallel")
        self.git("merge", "-q", "--no-ff", "drafts", "-m", "carry from second parent")
        self.write("separate.txt")
        self.git("add", "separate.txt")
        args = dict(commit=commit, depends=["input.txt"])
        plan = self.cmd("backfill", **args)
        self.assertEqual({f["path"] for f in plan["files"]}, set(paths))
        self.assertEqual(plan["externalCommit"], commit)
        self.assertEqual(self.cmd("plan")["registered"], 26)
        done = self.cmd("backfill", **args, confirm=plan["plan"])
        self.assertEqual((done["registered"], done["status"], done["commit"], done["pushed"]),
                         (0, "closed", None, False))
        receipt = self.cmd("plan")["externalDeliveries"][0]
        self.assertEqual(receipt["externalCommit"], commit)
        self.assertEqual(len(receipt["files"]), 26)
        self.assertIn("input.txt", receipt["depends"])
        self.assertEqual(self.git("rev-parse", "HEAD"), plan["head"])
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "separate.txt")
        with self.assertRaises(ValueError):
            self.cmd("backfill", **args, confirm=plan["plan"])

    def test_backfill_rejects_unrelated_files_stale_proof_and_dependency_changes(self):
        self.begin()
        self.cmd("reserve", paths=["new.md", "other.md"])
        self.write("new.md")
        self.git("add", "new.md")
        self.git("commit", "-m", "external")
        commit = self.git("rev-parse", "HEAD")
        plan = self.cmd("backfill", commit=commit, depends=["input.txt"])
        self.write("other.md")
        self.write("foreign.txt")
        self.git("add", "other.md", "foreign.txt")
        self.git("commit", "-m", "mixed")
        with self.assertRaises(ValueError):
            self.cmd("backfill", commit=self.git("rev-parse", "HEAD"))
        with self.assertRaisesRegex(ValueError, "预览"):
            self.cmd("backfill", commit=commit, depends=["input.txt"], confirm=plan["plan"])
        self.write("input.txt", "changed")
        with self.assertRaisesRegex(ValueError, "依赖"):
            self.cmd("backfill", commit=commit, depends=["input.txt"])
        self.git("commit", "-am", "dependency changed")
        with self.assertRaisesRegex(ValueError, "依赖"):
            self.cmd("backfill", commit=commit, depends=["input.txt"])
        args = dict(commit=commit, depends=["input.txt"], historyOnly=True)
        history = self.cmd("backfill", **args)
        self.assertEqual(history["sourceBlobs"]["input.txt"], self.git("rev-parse", commit + ":input.txt"))
        with self.assertRaises(ValueError):
            self.cmd("backfill", **args, confirm=plan["plan"])
        result = self.cmd("backfill", **args, confirm=history["plan"])
        self.assertEqual((result["registered"], result["status"], result["released"]), (2, "active", []))
        self.assertEqual(self.cmd("plan")["historicalEvidence"][0]["externalCommit"], commit)
        self.assertNotIn("externalDeliveries", self.cmd("plan"))
        self.write("new.md", "changed")
        self.git("commit", "-am", "superseded")
        self.write("new.md")
        self.git("commit", "-am", "revert")
        with self.assertRaisesRegex(ValueError, "期间"):
            self.cmd("backfill", commit=commit)
        with self.assertRaisesRegex(ValueError, "期间"):
            self.cmd("backfill", **args)
        self.assertEqual(self.cmd("plan")["registered"], 2)

    def test_backfill_never_accepts_changed_source_before_delivery_or_replaced_objects(self):
        self.begin()
        self.cmd("reserve", paths=["new.md"])
        self.write("input.txt", "different source")
        self.git("commit", "-am", "changed while writing")
        self.write("new.md")
        self.git("add", "new.md")
        self.git("commit", "-m", "external")
        commit = self.git("rev-parse", "HEAD")
        for historical in (False, True):
            with self.assertRaisesRegex(ValueError, "期间"):
                self.cmd("backfill", commit=commit, depends=["input.txt"], historyOnly=historical)
        self.git("replace", self.git("rev-parse", "HEAD:input.txt"), self.git("rev-parse", "HEAD:new.md"))
        with self.assertRaisesRegex(ValueError, "对象替换"):
            self.cmd("backfill", commit=commit)
        self.assertEqual(self.cmd("plan")["registered"], 1)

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
