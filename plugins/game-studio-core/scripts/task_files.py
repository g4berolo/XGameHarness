"""Shared task receipts for Claude Code, Codex and XGS. No ambient Git changes."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import ntpath
import shutil
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import session_memory as memory
import task_git

ID = re.compile("[0-9a-f]{24}")
UE = {".uasset", ".umap", ".uexp", ".ubulk", ".uptnl"}
DISPOSABLE = {".log", ".txt", ".tmp", ".png", ".jpg", ".jpeg", ".webp", ".csv",
              ".json", ".py", ".ps1", ".bat", ".sh", ".html", ".bmp", ".cache", ".bin"}
SENSITIVE = re.compile(r"(^|/)(\.git[^/]*|\.env[^/]*|\.claude|\.codex|\.ssh|\.aws|\.agents|"
                       r"credentials?[^/]*|secrets?[^/]*|id_rsa|id_ed25519|[^/]*\.(pem|pfx|key|p12))(/|$)", re.I)
MAX_FILES = 20000


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def relative(name):
    check(isinstance(name, str) and 0 < len(name) <= 2048
          and not re.search(r'[\\:<>"|?*\x00-\x1f]', name)
          and all(part not in ("", ".", "..") and not part.endswith((" ", "."))
                  and not (ntpath.isreserved(part) if hasattr(ntpath, "isreserved") else PureWindowsPath(part).is_reserved()) for part in name.split("/")),
          "仅支持项目内普通相对路径，请使用 / 分隔")
    return name


def checked(base, name):
    path = base
    for part in relative(name).split("/"):
        path /= part
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        check(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 1024
              and (stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)),
              f"跳过链接、联接或特殊文件 {name}")
    check(path.resolve() == path.absolute(), "路径发生重定向")
    return path


def fingerprint(file):
    if not file.exists():
        return None
    check(file.is_file(), "请逐个登记文件")
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(root, *args):
    return memory.git_read(root, *args).decode("utf-8").rstrip("\n")


def current(root):
    return git(root, "rev-parse", "--verify", "HEAD"), git(root, "symbolic-ref", "--short", "HEAD")


def changes(root):
    raw = git(root, "status", "--porcelain=v1", "-z", "--no-renames", "-uall")
    rows = {r[3:]: r[:2] for r in raw.split("\0") if r}
    check(len(rows) <= MAX_FILES, "项目变化超过 2 万项，请先缩小范围")
    return rows


def private(root, owner):
    # Keep the authority for a task outside the checkout, even on a new branch.
    home = Path(os.environ.get("LOCALAPPDATA") or Path.home()).resolve()
    key = digest([str(root), git(root, "rev-parse", "--absolute-git-dir")])[:24]
    path = checked(home, f".xgameharness/task-files/{key}/{owner}")
    check(not path.is_relative_to(root), "任务收据不能放入项目")
    return path


@contextmanager
def locked(home):
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    with checked(home, "lock").open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise ValueError("其他窗口正在处理这项任务，请稍后重试") from e
        yield


def save(folder, data):
    target = checked(folder, "task.json")
    with tempfile.NamedTemporaryFile(dir=folder, delete=False, mode="w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, target)


def load(folder):
    task = json.loads(checked(folder, "task.json").read_text("utf-8"))
    check(task["id"] == folder.name and task["owner"] == folder.parent.name, "任务归属不匹配")
    return task


def scratch(root, folder, external):
    if external:
        return checked(folder, "scratch")
    path = checked(root, f"work/xgh/{folder.name}")
    memory.require_private(root, path)
    return path


def summary(t):
    info = {k: t.get(k) for k in ("id", "title", "session", "status", "commit", "pushed", "created")}
    return dict(info, hasRemote=bool(t["remote"]), pushPending=bool(t.get("pushPending")),
                registered=len(t["claims"]))


def remote(root, branch):
    try:
        return task_git.upstream_key(root, branch)
    except (ValueError, RuntimeError, subprocess.SubprocessError):
        return None


def begin(root, home, req, server):
    head, branch = current(root)
    title = req.get("title", "").strip()
    check(0 < len(title) <= 160 and title.isprintable(), "请填写简短的任务名称")
    session = req.get("session") or ""
    check(isinstance(session, str) and session.isprintable() and len(session) <= 256, "会话标识不合法")
    task_id = secrets.token_hex(12)
    folder = checked(home, task_id)
    folder.mkdir()
    try:
        work = scratch(root, folder, False)
    except ValueError:
        work = scratch(root, folder, True)
    work.mkdir(parents=True, exist_ok=False)
    task = dict(id=task_id, session=session, owner=home.name, title=title, status="active",
                created=time.time_ns(), branch=branch, head=head, remote=remote(root, branch),
                server=server, external=work.parent == folder, baseline=changes(root),
                localMemory=local_notes(root, home.name),
                claims={}, temp={}, recycled={}, restored=[], commit=None, pushed=False)
    save(folder, task)
    return {**summary(task), "scratch": str(work)}


def local_notes(root, owner):
    home = memory.memory_home(root, owner)
    if home == root / "team/session-state" / owner:
        return {}
    notes = checked(home, "sessions")
    return {p.name: fingerprint(checked(notes, p.name)) for p in notes.glob("*.md") if p.is_file()}


def category(path, owner, server):
    lower = path.lower()
    if SENSITIVE.search(path) or lower.startswith(("work/xgh/", "team/session-logs/", "design/proposals/")):
        return "protected", "私有文件、评审候选或过程文件"
    if lower.startswith("team/session-state/"):
        if lower.startswith(f"team/session-state/{owner}/sessions/") and lower.endswith(".md"):
            return "memory", "本人的任务摘要，分享需单独确认"
        return "protected", "个人索引或其他成员的记录"
    if server and lower.startswith(("design/", "plan/", "team/", ".xgh/workflows/")):
        return "protected", "请通过 XGS 文档发布或对应工作流处理"
    return "ask", "尚未确认用途，先保留"


def originals(task):
    return {p.casefold() for p in task["baseline"]}


def active_tasks(home, task_id=None):
    # Internal only. Do not disclose another member's task metadata.
    for member in home.parent.iterdir():
        if not re.fullmatch(memory.IDENTITY_KEY, member.name) or not member.is_dir():
            continue
        for folder in checked(home.parent, member.name).iterdir():
            if not ID.fullmatch(folder.name) or folder.name == task_id or not (folder / "task.json").exists():
                continue
            other = load(checked(member, folder.name))
            if other["status"] in ("active", "planned"):
                yield other


def active_paths(home, task_id):
    occupied, inputs = set(), set()
    for other in active_tasks(home, task_id):
        occupied.update(p.casefold() for p in other["claims"])
        for rec in other["claims"].values():
            inputs.update(p.casefold() for p in rec.get("deps", {}))
    return occupied, inputs


def unchanged(root, path):
    if git(root, "ls-files", "-v", "-z", "--", path) != "H " + path + "\0":
        return False
    return git(root, "hash-object", "--", path) == git(root, "rev-parse", "--verify", "HEAD:" + path)


def conflicts(root, home, req):
    """Find the original execution before creating another one. No writes or remote requests."""
    head, branch = current(root)
    rows = {p.casefold(): status for p, status in changes(root).items()}
    files = {}
    for path in req["paths"]:
        checked(root, path)
        files[path.casefold()] = dict(path=path, git=rows.get(path.casefold()), claims=[], dependencies=[])
    for task in active_tasks(home):
        own = task["owner"] == home.name
        info = dict(id=task["id"], title=task["title"],
                    sameSession=bool(req.get("session") and req["session"] == task["session"]),
                    sameBase=(branch, head) == (task["branch"], task["head"]),
                    interrupted=bool(task.get("pending") or task.get("moving"))) if own else dict(otherOwner=True)
        for name, rec in task["claims"].items():
            item = files.get(name.casefold())
            if item is not None:
                item["claims"].append(dict(info, recorded=bool(rec.get("after"))) if own else info)
            for dep in rec.get("deps", {}):
                item = files.get(dep.casefold())
                if item is not None and info not in item["dependencies"]:
                    item["dependencies"].append(info)
    return dict(head=head, branch=branch, files=list(files.values()))


def recorded_revision(root, base, tip, path, expected):
    """Bounded proof of a superseded file. No checkout, filters or worktree mutation."""
    commits = git(root, "log", "-16", "--format=%H", "--ancestry-path", base + ".." + tip, "--", path)
    for revision in commits.splitlines():
        entry = git(root, "ls-tree", "--long", "-z", revision, "--", path)
        fields = entry.partition("\t")[0].split()
        if len(fields) != 4 or fields[0] not in ("100644", "100755") or fields[1] != "blob":
            continue
        if int(fields[3]) > 4 * 1024 * 1024:
            continue
        blob = memory.git_read(root, "cat-file", "blob", fields[2])
        if hashlib.sha256(blob).hexdigest() == expected:
            return revision
    return None


def check_history_source(root):
    check(not os.environ.get("GIT_REPLACE_REF_BASE")
          and not git(root, "for-each-ref", "--count=1", "--format=%(refname)", "refs/replace/"),
          "仓库有 Git 对象替换，无法核实原始提交")


def check_untouched(root, base, tip, paths, *, allow_inherited=False):
    """A final tree diff misses edits that were subsequently reverted."""
    if base == tip:
        return
    names = git(root, "log", "--format=", "--full-history", "-m", "--no-renames", "--name-only",
                "-z", base + ".." + tip).split("\0")
    protected = {p.casefold() for p in paths}
    overlap = sorted({p for p in names if p.casefold() in protected})
    if not overlap:
        return
    if allow_inherited:
        # A later merge can carry the original file unchanged from its second parent.
        # Inspect every relevant descendant tree, including intervening edits later reverted.
        revisions = git(root, "rev-list", "--full-history", "--ancestry-path",
                        base + ".." + tip, "--", *overlap).splitlines()
        if all(not git(root, "diff", "--no-renames", "--name-only", "-z", base, rev, "--", *overlap)
               for rev in revisions):
            return
    raise ValueError("期间有提交涉及本任务的文件或依赖，保留原登记")


def external_proof(root, task, tip, req, rows):
    """Only a single, exact additions-only commit can document previously unrecorded work."""
    check_history_source(root)
    commit = req["commit"]
    check(len(commit) == len(tip) and re.fullmatch("[0-9a-f]+", commit), "请提供完整的提交号")
    parents = git(root, "rev-list", "--parents", "-1", commit).split()
    base = task["head"]
    check(len(parents) == 2 and parents[0] == commit
          and git(root, "merge-base", base, parents[1]) == base
          and git(root, "merge-base", commit, tip) == commit,
          "仅支持原基线之后、当前分支可达的单父提交")
    raw = git(root, "diff-tree", "-r", "--raw", "--no-abbrev", "--no-renames", "-z",
              parents[1], commit).split("\0")[:-1]
    blobs = {}
    for header, path in zip(raw[::2], raw[1::2], strict=True):
        _, mode, _, oid, op = header.split()
        claim = task["claims"].get(path)
        check(op == "A" and mode in ("100644", "100755") and claim and claim["before"] is None
              and not claim.get("after") and Path(path).suffix.lower() not in UE,
              f"提交必须只含原执行号预留、尚未记录的新普通文件，需另行核对 {path}")
        blobs[path] = oid
    check(blobs, "提交没有可补登记的文件")
    historical = req.get("historyOnly") is True
    deps, sources = {}, {}
    dirty = rows | originals(task)
    for dep in req.get("depends", []):
        file = checked(root, dep)
        check(dep.casefold() not in dirty and unchanged(root, dep), f"依赖需核对 {dep}")
        fields = git(root, "ls-tree", "-z", commit, "--", dep).partition("\t")[0].split()
        check(len(fields) == 3 and fields[0] in ("100644", "100755"), f"原提交缺少普通依赖文件 {dep}")
        sources[dep] = fields[2]
        deps[dep] = fingerprint(file)
    protected = blobs.keys() | deps.keys()
    check_untouched(root, base, parents[1], protected)
    check_untouched(root, commit, tip, blobs if historical else protected, allow_inherited=True)
    check(not {p.casefold() for p in blobs}.intersection(d.casefold() for d in deps),
          "补登记的新增文件不能同时作为原有依赖")
    return dict(externalCommit=commit, base=base, depends=deps, sourceBlobs=sources,
                blobs=blobs, historyOnly=historical)


def reconcile_claims(root, home, folder, task, req, server):
    """Review local reservations. Only explicit backfill can attach an external delivery."""
    tip, branch = current(root)
    check(task["status"] == "active" and not task["commit"] and not task.get("pending")
          and not task.get("moving"), "仅可核对未交付且没有中断操作的活动任务")
    check(branch == task["branch"] and tip != task["head"]
          and remote(root, branch) == task["remote"]
          and git(root, "merge-base", tip, task["head"]) == task["head"],
          "需在原分支和上游核对后续提交，不能按登记时间释放")
    rows = {p.casefold() for p in changes(root)}
    proof = external_proof(root, task, tip, req, rows) if req["action"] == "backfill" else None
    paths = sorted(proof["blobs"] if proof else set(req["paths"]))
    check(paths and all(p in task["claims"] for p in paths), "请指定原执行号下已登记的文件")
    occupied, inputs = active_paths(home, task["id"])
    for p, rec in task["claims"].items():
        if p not in paths:
            inputs.update(key.casefold() for key in rec.get("deps", {}))
    files = []
    for p in paths:
        rec = task["claims"][p]
        check(category(p, home.name, server)[0] == "ask" and p.casefold() not in occupied | inputs,
              f"受保护或仍有其他登记、依赖 {p}")
        sha = fingerprint(checked(root, p))
        check(sha and sha != rec["before"] and p.casefold() not in rows and unchanged(root, p),
              f"请核对文件、暂存区和当前提交，保留原登记 {p}")
        check(git(root, "diff", "--no-renames", "--name-only", "-z", task["head"], tip, "--", p) == p + "\0",
              f"原基线之后没有此文件的提交变化 {p}")
        revision = None
        if proof:
            file = checked(root, p)
            with file.open("rb") as stream:
                check(file.stat().st_size <= 4 * 1024 * 1024
                      and not stream.read(64).startswith(b"version https://git-lfs.github.com/spec/"),
                      f"大文件或 LFS 指针需另行核对 {p}")
            check(git(root, "hash-object", "--no-filters", "--", p) == proof["blobs"][p],
                  f"文件与指定提交的原始字节不一致 {p}")
            evidence = "external"
        elif rec.get("after"):
            check(rec["kind"] == "deliver", f"用途待确认，保留原登记 {p}")
            if sha != rec["after"]:
                revision = recorded_revision(root, task["head"], tip, p, rec["after"])
                check(revision, f"与登记成果不一致，保留原登记 {p}")
            check(Path(p).suffix.lower() not in UE or rec.get("ue"), f"UE 资源未核对 {p}")
            for dep, expected in rec.get("deps", {}).items():
                check(dep.casefold() not in rows and fingerprint(checked(root, dep)) == expected
                      and unchanged(root, dep), f"依赖发生变化 {dep}")
            evidence = "superseded" if revision else "recorded"
        else:
            # A changed HEAD alone does not prove delivery or that a producer stopped.
            evidence = "handoff"
        files.append(dict(path=p, sha=sha, evidence=evidence, recordedCommit=revision))
    check(current(root) == (tip, branch), "核对期间版本已变化，请重试")
    token = digest([str(root), task, tip, files, server] + ([proof] if proof else []))
    handoff = any(f["evidence"] in ("handoff", "superseded") for f in files)
    if not req.get("confirm"):
        if proof:
            note = ("仅附原提交与当时的依赖证据，不认定当前交付、不解除占用。" if proof["historyOnly"] else
                    "请逐项确认原任务已停写、文件归属及来源依赖。确认后补记外部提交并解除对应占用，不确认推送或验收。")
            return dict(id=task["id"], head=tip, files=files, plan=token, **proof,
                        note=note)
        return dict(id=task["id"], head=tip, files=files, requiresHandoff=handoff, plan=token,
                    note="仅解除本机登记，不认定交付。无完成记录或成果已被更新时，需开发者确认原任务已停止并同意交接。")
    check(req["confirm"] == token, "核对内容已变化，请重新预览")
    check(not handoff or req.get("handoff") is True, "需明确交接授权 --handoff")
    check(all(fingerprint(checked(root, f["path"])) == f["sha"] for f in files)
          and current(root) == (tip, branch) and not git(root, "diff", "--cached", "--name-only", "--", *paths),
          "文件、暂存区或分支发生变化，请重新预览")
    if proof:
        check(all(fingerprint(checked(root, dep)) == sha and unchanged(root, dep)
                  for dep, sha in proof["depends"].items()), "依赖发生变化，请重新预览")
        check(current(root) == (tip, branch) and remote(root, branch) == task["remote"], "分支或上游发生变化")
        # Do not set commit/pushed or create a pending operation: this is never a retryable push.
        receipt = dict(head=tip, time=time.time_ns(), plan=token, files=files, **proof)
        if proof["historyOnly"]:
            history = task.setdefault("historicalEvidence", [])
            check(not any(item["externalCommit"] == proof["externalCommit"] for item in history),
                  "此提交已保留历史证据，请用 plan 回读")
            history.append(receipt)
            save(folder, task)
            return dict(summary(task), historicalCommit=proof["externalCommit"], released=[])
        task.setdefault("externalDeliveries", []).append(receipt)
    task.setdefault("released", []).append(dict(head=tip, time=time.time_ns(), plan=token, files=files,
                                               claims={p: task["claims"].pop(p) for p in paths}))
    if not task["claims"]:
        task["status"] = "closed"
    save(folder, task)
    result = dict(summary(task), released=paths)
    if proof:
        result["externalCommit"] = proof["externalCommit"]
    return result


def reserve(root, home, t, paths, rows, server):
    active, _ = active_paths(home, t["id"])
    occupied = originals(t) | {p.casefold() for p in rows}
    for p in paths:
        file = checked(root, p)
        check(category(p, home.name, server)[0] == "ask", f"此路径需单独处理 {p}")
        check(p.casefold() not in active,
              f"其他执行号已登记 {p}。先用 task-finish 的 conflicts 核对原任务，勿另开工程。")
        if p in t["claims"]:
            rec = t["claims"][p]
            # A repeated reservation cannot erase evidence or adopt concurrent edits.
            if rec.get("after"):
                check(rows.get(p) in (" M", "??") and fingerprint(file) == rec["after"],
                      f"原任务登记后的文件已变动，先核对 {p}")
            else:
                check(p.casefold() not in occupied and fingerprint(file) == rec["before"]
                      and (rec["before"] is None or unchanged(root, p)), f"原登记内容已变动，先核对 {p}")
            continue
        check(p.casefold() not in occupied | {q.casefold() for q in t["claims"]},
              f"原有修改或已登记路径 {p}")
        check(not git(root, "check-ignore", "--", p), f"不能交付被忽略的文件 {p}")
        tracked = git(root, "ls-files", "-z", "--", p)
        check((tracked == p + "\0" and file.is_file()) or (not tracked and not file.exists()),
              f"不能认领已存在的非跟踪文件、目录或缺失文件 {p}")
        check(not tracked or unchanged(root, p), f"路径与基线不符，请检查 Git 忽略标记或现有改动 {p}")
        t["claims"][p] = dict(before=fingerprint(file), kind="ask", reason="尚未确认写入结果")


def record(root, t, req, rows):
    kind = req["kind"]
    check(kind in ("ask", "deliver"), "只允许记录成果或待定项")
    deps = {relative(d): fingerprint(checked(root, d)) for d in req.get("depends", [])}
    check(all(deps.values()), "依赖文件缺失")
    for p in req["paths"]:
        check(p in t["claims"], f"请在动手前登记路径，不能事后认领 {p}")
        file = checked(root, p)
        after = fingerprint(file)
        check(after and p in rows and rows[p] in (" M", "??"), f"请检查暂存区或文件，尚无可交付变化 {p}")
        t["claims"][p].update(kind=kind, after=after, deps=deps,
                              ue=req.get("ueVerified") is True, reason="本次任务登记的成果" if kind == "deliver" else "用途待确认")


def inventory(work):
    files = {}
    for base, dirs, names in os.walk(work, onerror=lambda err: (_ for _ in ()).throw(err)):
        for name in dirs + names:
            rel = (Path(base) / name).relative_to(work).as_posix()
            path = checked(work, rel)
            if path.is_file():
                check(len(files) < MAX_FILES, "过程文件过多，请分批核对")
                files[rel] = fingerprint(path)
    return files


def can_recycle(p):
    return not SENSITIVE.search(p) and Path(p).suffix.lower() in DISPOSABLE


def stale(root, path, rec, claims, rows):
    if rows.get(path) not in (" M", "??") or rec.get("after") != fingerprint(checked(root, path)):
        return "登记后文件或暂存状态变了，请重新核对"
    if Path(path).suffix.lower() in UE and not rec.get("ue"):
        return "请在 UE 核对依赖、外部包和加载结果"
    for dep, sha in rec.get("deps", {}).items():
        if fingerprint(checked(root, dep)) != sha:
            return f"依赖有变动 {dep}"
        if dep in rows:
            if claims.get(dep, {}).get("kind") != "deliver":
                return f"依赖未包含在交付中 {dep}"
        elif not unchanged(root, dep):
            return f"依赖尚未入库 {dep}"
    return ""

def preview(root, home, t, rows, server):
    head, branch = current(root)
    result = dict(title="当前项目变化", branch=branch, head=head, files=[], blocked=[],
                  recycled=0, server=False)
    claims = {}
    if t:
        result.update(summary(t), recycled=len(t["recycled"]))
        if t.get("externalDeliveries"):
            result["externalDeliveries"] = t["externalDeliveries"]
        if t.get("historicalEvidence"):
            result["historicalEvidence"] = t["historicalEvidence"]
        claims = t["claims"]
        if branch != t["branch"] or head != (t["commit"] or t["head"]):
            result["blocked"].append("分支或提交已变动。请让 Agent 核对任务基线，确认文件没有重叠后再继续")
        if t["status"] == "closed":
            result["blocked"].append("本任务已关闭")
        if t["remote"] != remote(root, branch):
            result["blocked"].append("上游发生变动，请重新核对")
        if t["commit"] and not t["pushed"]:
            for p, rec in claims.items():
                if rec["kind"] != "deliver":
                    continue
                for dep, sha in rec.get("deps", {}).items():
                    if dep in rows or fingerprint(checked(root, dep)) != sha or not unchanged(root, dep):
                        result["blocked"].append(f"续推前请核实已变化的依赖 {dep}")
        if t.get("pending"):
            result["blocked"].append("上次交付中断，请先核对实际提交和远端回执")
        folder = home / t["id"]
        work = scratch(root, folder, t["external"])
        result["scratch"] = str(work)
        if t["commit"] and server and any(category(p, home.name, True)[0] != "ask"
                                           for p, rec in claims.items() if rec["kind"] == "deliver"):
            result["blocked"].append("本机提交含工作室管理的文件，请手动核对发布渠道")
        for key, sha in sorted(local_notes(root, home.name).items()):
            if sha != t.get("localMemory", {}).get(key):
                result["files"].append(dict(path="本机记忆/sessions/" + key, kind="memory",
                                            reason="开工后有变化，分享前先核对归属", sha=sha))
        occupied, inputs = active_paths(home, t["id"])
        if occupied.intersection(p.casefold() for p in claims):
            result["blocked"].append("其他任务也登记了同一文件，请先核对")
        for rec in claims.values():
            inputs.update(d.casefold() for d in rec.get("deps", {}))
        for key, sha in sorted(inventory(work).items()):
            in_use = (work.is_relative_to(root) and (work / key).relative_to(root).as_posix().casefold() in inputs)
            ok = not in_use and can_recycle(key) and t["temp"].get(key) == sha and key not in t["restored"]
            result["files"].append(dict(path="scratch/" + key, kind="temp" if ok else "ask",
                                        reason="仍有任务引用此文件" if in_use else "已核对的一次性文件" if ok else "未登记、发生变化或已还原",
                                        size=(work / key).stat().st_size, sha=sha))
    before = originals(t) if t else set()
    for p in sorted(set(rows) | (set(claims) if t and not t["commit"] else set())):
        kind, reason = category(p, home.name, server)
        if reason.startswith("请通过 XGS"):
            result["server"] = True
        item = dict(path=p, state=rows.get(p))
        intended = claims.get(p, {}).get("kind") == "deliver" and not t["commit"]
        if p.casefold() in before or rows.get(p) not in (" M", "??"):
            kind, reason = "protected", "开工前已有改动、已暂存、删除或状态异常"
        elif kind == "ask":
            try:
                file = checked(root, p)
                check(file.is_file(), "目录或特殊路径")
                item["size"] = file.stat().st_size
                if intended:
                    warning = stale(root, p, claims[p], claims, rows)
                    if warning:
                        kind, reason = "protected", warning
                    else:
                        kind, reason = "deliver", claims[p]["reason"]
                        item["sha"] = claims[p]["after"]
            except (OSError, ValueError) as exc:
                kind, reason = "protected", str(exc)
        if intended and kind != "deliver":
            result["blocked"].append(f"{p} · {reason}")
        result["files"].append(dict(item, kind=kind, reason=reason))
    if t:
        # A literal reference is enough to stop cleanup. Absence never proves disposability.
        references = []
        for name, rec in claims.items():
            if rec["kind"] != "deliver" or Path(name).suffix.lower() not in {
                    ".json", ".py", ".md", ".ini", ".cpp", ".h", ".txt", ".html", ".yaml", ".js", ".ts", ".ps1"}:
                continue
            file = checked(root, name)
            if file.is_file():
                with file.open("rb") as stream:
                    for line in stream:
                        if t["id"].encode() in line.lower() and (b"xgh" in line.lower() or b"scratch" in line.lower()):
                            references.append(name)
                            break
        if references:
            result["blocked"].append("成果仍引用本次临时目录 " + "、".join(references))
    result["plan"] = digest([home.name, str(root), server, result, t])
    return result


def install(source, target):
    # Only called on unique private staging paths. Never overwrite a new producer's file.
    if os.name == "nt":
        os.rename(source, target)
    else:
        os.link(source, target)
        source.unlink()


def transfer(src, dest, sha, held):
    check(fingerprint(src) == sha and not dest.exists(), "回收或还原时文件发生变化，已停止")
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Copy to a separate file before touching the source, even across drives.
    # A short write / ENOSPC leaves the original and the final destination intact.
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as stream:
        part = Path(stream.name)
    try:
        with src.open("rb") as source, part.open("wb") as target:
            shutil.copyfileobj(source, target)
            target.flush()
            os.fsync(target.fileno())
        check(fingerprint(part) == sha, "回收区副本校验失败，已保留原件")
        # Isolate the original by rename, then verify what actually moved. Never unlink src.
        check(not held.exists(), "中转路径已被占用")
        src.rename(held)
        try:
            check(held.is_file() and not held.is_symlink() and held.stat().st_nlink == 1
                  and fingerprint(held) == sha, "文件在回收过程中被修改，已停止")
            install(part, dest)
            check(fingerprint(held) == sha == fingerprint(dest), "副本与原文件不一致，已保留原件")
            held.unlink()
        except BaseException:
            if held.exists() and not src.exists():
                install(held, src)
            raise
    finally:
        part.unlink(missing_ok=True)


def mark_moved(t):
    pending = t.pop("moving")
    key = pending["key"]
    if pending["restore"]:
        t["recycled"].pop(key)
        t["restored"].append(key)
    else:
        t["recycled"][key] = time.time()


def reconcile_move(root, folder, t, *, resume=False):
    pending = t["moving"]
    key = pending["key"]
    work = scratch(root, folder, t["external"])
    src, dest = checked(work, key), checked(folder, "recycle/" + key)
    if pending["restore"]:
        src, dest = dest, src
    held = checked(src.parent, pending["name"])
    if held.exists():
        check(resume and not src.exists(), "有未完成的文件移动，请先核对后使用 resume。中转文件 " + str(held))
        install(held, src)
    if dest.exists() and fingerprint(dest) == t["temp"][key] and not src.exists():
        mark_moved(t)
    elif src.exists():
        t.pop("moving")
    else:
        raise ValueError("文件移动状态不清楚，请手动核对 " + key)
    save(folder, t)


def move_files(root, folder, t, keys, restore=False):
    work = scratch(root, folder, t["external"])
    bin_dir = checked(folder, "recycle")
    check(keys, "没有可还原或回收的文件")
    pairs = []
    for key in keys:
        check(can_recycle(key) and key in t["temp"], "跳过未登记或特殊文件")
        a, b = checked(work, key), checked(bin_dir, key)
        src, dest = (b, a) if restore else (a, b)
        check(not dest.exists() and fingerprint(src) == t["temp"][key], f"内容改变或同名文件已存在 {key}")
        pairs.append((key, src, dest))
    for key, src, dest in pairs:
        name = ".xgh-transfer-" + secrets.token_hex(16)
        t["moving"] = dict(key=key, restore=restore, name=name)
        save(folder, t)
        try:
            transfer(src, dest, t["temp"][key], checked(src.parent, name))
        except (OSError, ValueError):
            reconcile_move(root, folder, t)
            raise
        mark_moved(t)
        save(folder, t)
    return {**summary(t), "recycled": len(t["recycled"]), "restored": len(pairs) if restore else 0}


def apply_plan(root, folder, t, req, plan):
    check(req.get("plan") == plan["plan"], "预览已经变化，请重新核对")
    check(not plan["blocked"], "有文件需要重新核对")
    mode = req.get("mode")
    check(mode in ("commit", "push", "keep"), "请选择交付方式")
    scope = {p: rec["after"] for p, rec in t["claims"].items() if rec["kind"] == "deliver"}
    paths = req.get("paths", [])
    needed = sorted(scope) if not t["commit"] and mode != "keep" else []
    check(isinstance(paths, list) and sorted(paths) == needed, "请选择完整的成果清单")
    keys = [r["path"][8:] for r in plan["files"] if r["kind"] == "temp"] if req.get("recycle") is True else []
    if mode == "keep":
        check(not scope or (t["commit"] and not t.get("pushPending")), "交付前请保留临时文件")
    else:
        check(scope and not t["pushed"] and (not t["commit"] or mode == "push"), "没有待交付的成果")
        check(mode != "push" or t["remote"], "未设置上游，请先核对远端或仅提交")
        t["pending"] = dict(plan=plan["plan"], mode=mode, files=sorted(scope), recycle=keys)
        save(folder, t)
        try:
            receipt = task_git.deliver(root, scope, t["head"], t["branch"], push=mode == "push",
                                       resume=t["commit"], remote_key=t["remote"], note=t["title"])
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError):
            if current(root) == (t["commit"] or t["head"], t["branch"]):
                t.pop("pending")
                save(folder, t)
            raise
        t.update(commit=receipt["commit"], pushed=receipt["pushed"],
                 status="pushed" if receipt["pushed"] else "committed",
                 pushPending=mode == "push" and not receipt["pushed"])
        t["receipt"] = t.pop("pending")
        save(folder, t)
        if receipt.get("warning") or t["pushPending"]:
            return {**summary(t), "warning": receipt.get("warning") or "推送未确认，临时文件已保留",
                    "recycled": len(t["recycled"])}
    if keys:
        return move_files(root, folder, t, keys)
    return {**summary(t), "recycled": len(t["recycled"])}


def advance(root, folder, t, expected, *, recovery=None, server=False):
    """Explicitly acknowledge intervening commits. Never rewrite history or adopt unrelated changes."""
    tip, branch = current(root)
    check(t["status"] == "active" and not t["commit"] and not t.get("pending"), "只能核对未交付的活动任务")
    check(branch == t["branch"] and expected == tip and tip != t["head"], "请先确认当前分支和完整提交号")
    check(remote(root, branch) == t["remote"] and git(root, "merge-base", tip, t["head"]) == t["head"],
          "上游变化或分支历史不同，不能更新基线")
    rows = changes(root)
    if recovery:
        # Prepare only the named, initially reserved writes. Nothing is saved until both checks pass.
        check_history_source(root)
        paths = recovery["paths"]
        check(paths and recovery["kind"] == "deliver", "快进补登记只支持已核对的成果")
        check(not originals(t).intersection(d.casefold() for d in recovery.get("depends", [])),
              "依赖在开工时已有改动，无法核实原始内容")
        occupied, _ = active_paths(folder.parent, t["id"])
        for p in paths:
            rec = t["claims"].get(p)
            check(rec and not rec.get("after") and category(p, t["owner"], server)[0] == "ask"
                  and p.casefold() not in occupied, f"仅可核对本任务已预留且尚未记录的文件 {p}")
            check(rows.get(p) == ("??" if rec["before"] is None else " M"),
                  f"文件状态或暂存区需核对 {p}")
        record(root, t, recovery, rows)
    protected = set(t["claims"])
    for rec in t["claims"].values():
        protected.update(rec.get("deps", {}))
    check_untouched(root, t["head"], tip, protected)
    for p, rec in t["claims"].items():
        check(fingerprint(checked(root, p)) == rec.get("after", rec["before"]), f"任务文件需核对 {p}")
        if rec.get("kind") == "deliver":
            problem = stale(root, p, rec, t["claims"], rows)
            check(not problem, problem)
    check(current(root) == (tip, branch) and remote(root, branch) == t["remote"], "核对期间分支或上游发生变化")
    if recovery:
        files = {p: t["claims"][p]["after"] for p in paths}
        token = digest(["record", str(root), t, tip, files, server])
        if not recovery.get("confirm"):
            return dict(id=t["id"], base=t["head"], head=tip, files=files, plan=token,
                        depends=t["claims"][paths[0]]["deps"],
                        note="请核对变更、来源依赖和写入归属。确认后同时更新基线并登记成果，不提交文件。")
        check(recovery["confirm"] == token, "核对内容已变化，请重新预览")
        fresh = changes(root)
        check(all(not stale(root, p, t["claims"][p], t["claims"], fresh) for p in paths)
              and current(root) == (tip, branch), "文件或分支发生变化，请重新预览")
    t.setdefault("previousHeads", []).append(t["head"])
    t["head"] = tip
    save(folder, t)
    return dict(summary(t), head=tip)


def recover(root, folder, t):
    """Resolve a lost local reply without creating any new commit or pushing."""
    check(t.get("pending"), "没有中断的交付，请重新核对清单")
    tip, branch = current(root)
    check(branch == t["branch"], "请回到原分支核对")
    if tip != t["head"]:
        files = {p: rec["after"] for p, rec in t["claims"].items() if rec["kind"] == "deliver"}
        check(not t["commit"] or tip == t["commit"], "当前提交与上次交付不一致")
        receipt = task_git.deliver(root, files, t["head"], branch, resume=tip)
        check(not receipt.get("warning"), "提交或暂存区与交付记录不一致，请先手动核对")
        t.update(commit=tip, status="committed", pushPending=t["pending"]["mode"] == "push")
    else:
        check(not t["commit"], "提交已不在当前分支，请手动核对")
    t["interrupted"] = t.pop("pending")
    save(folder, t)
    return summary(t)


def purge(folder, t, confirm):
    """Optional separate retention decision. Never scan for unregistered files."""
    cutoff = time.time() - 7 * 86400
    vault = checked(folder, "recycle")
    files = {p: t["temp"][p] for p, at in sorted(t["recycled"].items()) if at <= cutoff}
    for p, sha in files.items():
        check(can_recycle(p) and fingerprint(checked(vault, p)) == sha, f"回收区有异常 {p}")
    token = digest([str(folder), t["recycled"], files])
    if not confirm:
        return dict(files=list(files), plan=token)
    check(token == confirm, "请重新预览到期回收清单")
    for p, sha in files.items():
        item = checked(vault, p)
        check(fingerprint(item) == sha, "回收文件发生变动")
        item.unlink()
        del t["recycled"][p]
        t["temp"].pop(p)
        save(folder, t)
    return dict(purged=len(files))


def run(root, req, server=False):
    root = Path(root).resolve(strict=True)
    check(Path(git(root, "rev-parse", "--show-toplevel")).resolve() == root, "请在 Git 项目根目录使用")
    home = private(root, memory.local_identity(root))
    action = req["action"]
    task_id = req.get("id")
    if action == "list":
        tasks = [summary(load(checked(home, d.name))) for d in home.iterdir()
                 if ID.fullmatch(d.name) and (d / "task.json").is_file()] if home.exists() else []
        return dict(available=True, tasks=sorted(tasks, key=lambda t: t["created"], reverse=True))
    if not task_id and action == "plan":
        return preview(root, home, None, changes(root), server)
    with locked(home.parent):
        home.mkdir(exist_ok=True, mode=0o700)
        if action == "conflicts":
            return conflicts(root, home, req)
        if action == "begin":
            return begin(root, home, req, server)
        check(isinstance(task_id, str) and ID.fullmatch(task_id), "请选择已登记的任务")
        folder = checked(home, task_id)
        t = load(folder)
        server = server or t["server"]
        if action in ("reconcile", "backfill"):
            return reconcile_claims(root, home, folder, t, req, server)
        if t.get("moving"):
            reconcile_move(root, folder, t, resume=action == "resume")
            if action == "resume":
                return summary(t)
        if action == "restore":
            return move_files(root, folder, t, list(t["recycled"]), True)
        if action in ("plan", "apply"):
            plan = preview(root, home, t, changes(root), server)
            return plan if action == "plan" else apply_plan(root, folder, t, req, plan)
        if action == "advance":
            return advance(root, folder, t, req["head"])
        if action == "resume":
            return recover(root, folder, t)
        if action == "purge":
            return purge(folder, t, req.get("confirm"))
        if action == "close" and not t.get("pending") and not t["commit"]:
            if "plan" in req:
                check(req["plan"] == preview(root, home, t, changes(root), server)["plan"], "任务有变化，请重新预览")
            t["status"] = "closed"
            save(folder, t)
            return summary(t)
        check(not t["commit"] and not t.get("pending") and t["status"] == "active", "交付已开始或任务已关闭")
        if action == "record" and req.get("advanceHead") is not None:
            return advance(root, folder, t, req["advanceHead"], recovery=req, server=server)
        check(action != "record" or req.get("confirm") is None, "record --confirm 需配合 --advance-head 使用")
        check(current(root) == (t["head"], t["branch"]), "分支或版本已变化")
        if action == "reserve":
            reserve(root, home, t, req["paths"], changes(root), server)
        elif action == "record":
            record(root, t, req, changes(root))
        elif action == "seal":
            # Explicit attestation that these scratch files can be rebuilt and have no consumers.
            for p, sha in inventory(scratch(root, folder, t["external"])).items():
                if can_recycle(p) and p not in t["restored"]:
                    t["temp"].setdefault(p, sha)
        else:
            raise ValueError("不支持的操作")
        save(folder, t)
        return {**summary(t), "registered": len(t["claims"]), "temp": len(t["temp"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=".")
    subs = parser.add_subparsers(dest="action", required=True)
    for name in ("rpc", "list", "begin", "conflicts", "reconcile", "backfill", "reserve", "record",
                 "seal", "plan", "apply", "restore", "close", "resume", "purge", "advance"):
        cmd = subs.add_parser(name)
        if name == "begin":
            cmd.add_argument("--title", required=True)
        if name in ("begin", "conflicts"):
            cmd.add_argument("--session", default=os.getenv("CODEX_THREAD_ID", ""))
        elif name not in ("rpc", "list"):
            cmd.add_argument("id", nargs="?" if name == "plan" else None)
        if name in ("reserve", "record", "conflicts", "reconcile"):
            cmd.add_argument("paths", nargs="+")
        if name == "record":
            cmd.add_argument("--kind", choices=["deliver", "ask"], required=True)
            cmd.add_argument("--advance-head", dest="advanceHead")
            cmd.add_argument("--ue-verified", dest="ueVerified", action="store_true")
        if name == "backfill":
            cmd.add_argument("--commit", required=True)
            cmd.add_argument("--history-only", dest="historyOnly", action="store_true")
        if name in ("record", "backfill"):
            cmd.add_argument("--depends", nargs="+", default=[])
        if name == "apply":
            cmd.add_argument("--plan", required=True)
            cmd.add_argument("--paths", nargs="*", default=[])
            cmd.add_argument("--mode", choices=["keep", "commit", "push"], required=True)
            cmd.add_argument("--recycle", action="store_true")
        if name == "advance":
            cmd.add_argument("--head", required=True)
        if name == "reconcile":
            cmd.add_argument("--handoff", action="store_true")
        if name in ("purge", "reconcile", "backfill", "record"):
            cmd.add_argument("--confirm")
        if name in ("apply", "seal", "restore", "close", "resume", "advance"):
            cmd.add_argument("--confirm", action="store_true", required=True)
    req = vars(parser.parse_args())
    root = req.pop("project")
    if req["action"] == "rpc":
        req = json.load(sys.stdin)
        check(req["action"] in ("list", "begin", "plan", "apply", "restore", "close"), "不支持的操作")
    print(json.dumps(run(root, req, memory.studio_bound()), ensure_ascii=False))


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
