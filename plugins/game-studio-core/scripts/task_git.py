"""Commit an approved set of regular files. Never infer consent from Git status.

The caller owns task attribution, approval and the per-worktree operation lock.
This module checks the bytes, candidate tree, real index, ref and upstream again.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile


def _git(root, *args, index=None, stdin=None, timeout=60):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0",
               GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1")
    if any(k in env for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                              "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")):
        raise ValueError("检测到 Git 目录或索引覆盖，请在普通工作副本中收尾。")
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    try:
        r = subprocess.run(["git", "-C", str(root), "--literal-pathspecs", *args],
                           env=env, input=stdin or b"", capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"Git {args[0]} 未完成，请核对实际仓库状态。") from e
    if r.returncode:
        # Git errors can contain credential-bearing URLs and raw hook output.
        command = "LFS 回读" if args[0] == "-c" else args[0]
        raise RuntimeError(f"Git {command} 失败，请核对仓库状态、权限或本机钩子。")
    return r.stdout


def _read(root, *args, **kwargs):
    return _git(root, *args, **kwargs).decode("utf-8").rstrip("\r\n")


def _upstream(root, branch):
    if not branch or branch.startswith("-") or _read(root, "symbolic-ref", "--short", "HEAD") != branch:
        raise ValueError("分支已切换，请重新比较。")
    remote = _read(root, "config", "--get-all", f"branch.{branch}.remote")
    ref = "refs/heads/" + branch
    if (not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", remote)
            or _read(root, "config", "--get-all", f"branch.{branch}.merge") != ref):
        raise ValueError("请确认已配置同名上游分支。")
    urls = _read(root, "remote", "get-url", "--all", remote).splitlines()
    if len(urls) != 1 or urls != _read(root, "remote", "get-url", "--push", "--all", remote).splitlines():
        raise ValueError("仓库存在多个地址或推送地址不同，请手动核对。")
    if _read(root, "config", "--type=bool", "--default=false", f"remote.{remote}.mirror") == "true":
        raise ValueError("任务交付不支持镜像推送。")
    # LFS can use a different endpoint from Git. Do not save either URL.
    h = hashlib.sha256("\0".join([remote, ref, urls[0]]).encode())
    for config in _git(root, "config", "--null", "--list").split(b"\0"):
        name = config.partition(b"\n")[0].lower()
        if name in (b"lfs.url", b"lfs.pushurl") or name.endswith((b".lfsurl", b".lfspushurl")):
            h.update(b"\0" + config)
    lfsconfig = root / ".lfsconfig"
    if lfsconfig.is_symlink():
        raise ValueError("请先核对 LFS 配置文件。")
    if lfsconfig.exists():
        if not lfsconfig.is_file():
            raise ValueError("无法核实 LFS 配置文件。")
        h.update(b"\0" + _digest(lfsconfig).encode())
    key = h.hexdigest()
    return remote, ref, key


def upstream_key(root: Path, branch: str) -> str:
    """Fingerprint the remote without persisting credentials or making a request."""
    return _upstream(root, branch)[2]


def _remote_tip(root, branch, key):
    remote, ref, actual = _upstream(root, branch)
    if actual != key:
        raise ValueError("上游已变化或尚未确认，不能推送。")
    result = _read(root, "ls-remote", "--refs", remote, ref).split("\t")
    if len(result) != 2 or result[1] != ref:
        raise ValueError("未能核实远端分支，不能推送。")
    return remote, ref, result[0]


def _digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _files(root, paths):
    if not paths or len(set(p.casefold() for p in paths)) != len(paths):
        raise ValueError("文件清单为空或存在重名路径。")
    for rel, expected in paths.items():
        parts = rel.split("/")
        if (re.search(r'[\x00-\x1f\\:"]', rel) or
                any(p.casefold() in ("", ".", "..", ".git") or p.endswith((" ", ".")) for p in parts)):
            raise ValueError("任务文件必须是安全的项目相对路径。")
        path = root
        try:
            for part in parts:
                path /= part
                st = path.lstat()
                if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & 0x400:
                    raise ValueError(f"请单独核对链接或目录联接：{rel}")
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or _digest(path) != expected:
                raise ValueError(f"任务文件已变化或不是独立的普通文件：{rel}")
        except OSError as e:
            raise ValueError(f"无法核实任务文件：{rel}") from e


def _position(root, branch, tip, gd):
    if (_read(root, "symbolic-ref", "HEAD") != "refs/heads/" + branch
            or _read(root, "rev-parse", "--verify", "HEAD") != tip):
        raise ValueError("分支或提交已变化，请重新比较。")
    if any((gd / name).exists() for name in ("MERGE_HEAD", "rebase-apply", "rebase-merge", "sequencer",
                                               "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_START")):
        raise ValueError("仓库正在执行合并、变基等操作，请先完成。")


def _check_index(root, paths):
    if _git(root, "ls-files", "--unmerged", "-z"):
        raise ValueError("暂存区仍有冲突。")
    staged = _git(root, "diff", "--cached", "--no-renames", "--name-only", "--ita-visible-in-index",
                  "-z", "HEAD").decode().split("\0")
    if {p.casefold() for p in paths}.intersection(p.casefold() for p in staged):
        raise ValueError("本次文件已在暂存区中，请先单独核对。")


def _staged(root, tree, index):
    return _git(root, "diff", "--cached", "--no-renames", "--no-abbrev", "--raw", "-z",
                "--ignore-submodules=none", "--ita-visible-in-index", tree, index=index)


def _candidate(root, paths, head, index):
    """Let Git handle ignore rules, clean filters, LFS and EOL conversion."""
    names = b"".join(p.encode() + b"\0" for p in paths)
    _git(root, "read-tree", head, index=index)
    _git(root, "add", "--pathspec-from-file=-", "--pathspec-file-nul", index=index, stdin=names)
    tree = _read(root, "write-tree", index=index)
    raw = _git(root, "diff-tree", "--no-renames", "--no-abbrev", "-r", "--raw", "-z", head, tree)
    records = raw.split(b"\0")[:-1]
    blobs = {}
    overlay = bytearray()
    for header, path in zip(records[::2], records[1::2], strict=True):
        base_mode, mode, _, oid, status = header.split()
        if (status not in (b"A", b"M") or mode not in (b"100644", b"100755")
                or (status == b"M" and base_mode[1:] != mode)):
            raise ValueError("目标树含删除、类型或权限变化，请另行核对。")
        blobs[path.decode()] = oid
        overlay.extend(mode + b" " + oid + b"\t" + path + b"\0")
    if blobs.keys() != paths.keys():
        raise ValueError("候选提交与确认清单不符，可能有文件已提交或没有改动。")
    # A fresh pass avoids relying on cached mtime or size after staging.
    hashed = _git(root, "hash-object", "--stdin-paths", index=index,
                  stdin=b"".join(p.encode() + b"\n" for p in blobs)).splitlines()
    if hashed != list(blobs.values()):
        raise ValueError("暂存内容与当前文件不符，请重新比较。")
    attrs = _git(root, "check-attr", "-z", "--stdin", "filter", index=index, stdin=names)
    if attrs != _git(root, "check-attr", "--cached", "-z", "--stdin", "filter", index=index, stdin=names):
        raise ValueError("本地过滤规则和将要提交的 .gitattributes 不一致，请先核对。")
    attrs = attrs.split(b"\0")
    lfs = {}
    for path, attr in zip(attrs[::3], attrs[2::3]):
        if attr in (b"unset", b"unspecified"):
            continue
        rel = path.decode()
        if attr != b"lfs" or any(c in rel for c in "*?[],!"):
            raise ValueError(f"此文件的过滤器或路径需要单独核实：{rel}")
        oid = blobs[rel].decode()
        if int(_read(root, "cat-file", "-s", oid)) > 1024:
            raise ValueError(f"文件未正确写入 Git LFS：{rel}")
        pointer = _read(root, "cat-file", "blob", oid).splitlines()
        if pointer != ["version https://git-lfs.github.com/spec/v1", f"oid sha256:{paths[rel]}",
                       f"size {(root / rel).stat().st_size}"]:
            raise ValueError(f"缺少本机原件或 LFS 指针不符：{rel}")
        lfs[rel] = paths[rel]
    return tree, bytes(overlay), lfs


def _commit(root, paths, head, branch, gd, tmp, tree, overlay, note, before):
    staged = tmp / "task"
    message = tmp / "message"
    message.write_text(note.strip() + "\n", encoding="utf-8")
    for hook, args in [("pre-commit", []), ("prepare-commit-msg", [str(message), "message"]),
                       ("commit-msg", [str(message)])]:
        _git(root, "hook", "run", "--ignore-missing", hook, "--", *args, index=staged)
    if _read(root, "write-tree", index=staged) != tree or not message.read_bytes().strip():
        raise ValueError("提交钩子修改了清单或清空了说明，请先核对。")
    sign = _read(root, "config", "--type=bool", "--default=false", "commit.gpgsign") == "true"
    commit = _read(root, "commit-tree", tree, "-p", head, "-F", str(message),
                   *(["-S"] if sign else []), index=staged)

    # Keep the real index (including unrelated staged edits) intact until the
    # reviewed commit has been built. Overlay only the exact approved entries.
    prepared = tmp / "prepared"
    prepared.write_bytes(before)
    previous = _staged(root, head, prepared)
    _git(root, "update-index", "-z", "--index-info", index=prepared, stdin=overlay)
    if _staged(root, tree, prepared) != previous:
        raise ValueError("提交可能影响其他暂存内容，已停止。")
    index = gd / "index"
    lock = gd / "index.lock"
    try:
        owned = lock.open("xb")
    except FileExistsError as e:
        raise ValueError("暂存区已被占用，稍后再试。") from e
    try:
        with owned:
            if index.read_bytes() != before:
                raise ValueError("暂存区已变化，请重新比较。")
            owned.write(prepared.read_bytes())
            owned.flush()
            os.fsync(owned.fileno())
        _files(root, paths)
        _position(root, branch, head, gd)
        _git(root, "update-ref", "-m", "commit: " + note.splitlines()[0],
             "refs/heads/" + branch, commit, head)
    except BaseException:
        lock.unlink(missing_ok=True)
        raise
    try:
        os.replace(lock, index)
        _git(root, "hook", "run", "--ignore-missing", "post-commit")
    except (OSError, RuntimeError):
        return commit, "已生成本地提交，但暂存区更新或提交后钩子失败，请核对本地提交与 index.lock。"
    return commit, None


def _check_lfs(root, lfs):
    """Never publish broken pointers merely because the LFS hook is absent."""
    if not lfs:
        return
    hook = root / _read(root, "rev-parse", "--git-path", "hooks/pre-push")
    if (not hook.is_file() or not os.access(hook, os.X_OK)
            or os.environ.get("GIT_LFS_SKIP_PUSH", "").lower() in ("1", "true", "yes")):
        raise ValueError("请先启用 Git LFS 的 pre-push 钩子。")
    media = next((line.partition("=")[2] for line in _read(root, "lfs", "env").splitlines()
                  if line.startswith("LocalMediaDir=")), "")
    for digest in set(lfs.values()):
        path = Path(media) / digest[:2] / digest[2:4] / digest
        if not path.is_absolute() or not path.is_file() or _digest(path) != digest:
            raise ValueError("本地 Git LFS 对象缺失或损坏，已停止推送。")


def _verify_lfs(root, remote, commit, lfs, tmp):
    if not lfs:
        return
    storage = tmp / "lfs"
    # The local-file transfer adapter inherits -c too. Scope the empty
    # verification store to this worktree so we read the actual remote store.
    config = tmp / "verify-lfs"
    config.write_text("[lfs]\n\tstorage = " + json.dumps(storage.as_posix(), ensure_ascii=False)
                      + "\n\tfetchrecentalways = false\n", encoding="utf-8")
    gitdir = tmp.parent.as_posix().replace("[", "[[]")
    _git(root, "-c", f"includeIf.gitdir:{gitdir}.path={config.as_posix()}",
         "lfs", "fetch", "--include=" + ",".join(lfs), "--exclude=", remote, commit, timeout=300)
    for digest in lfs.values():
        path = storage / "objects" / digest[:2] / digest[2:4] / digest
        if not path.is_file() or _digest(path) != digest:
            raise ValueError("未能读回所有 LFS 对象。")


def deliver(root: Path, paths: dict[str, str], head: str, branch: str, *,
            push: bool = False, resume: str | None = None, remote_key: str | None = None,
            note: str = "交付本次任务的已核对文件") -> dict:
    """A retry always verifies the original single-parent commit and never recommits."""
    root = Path(root).resolve()
    if (not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", head) or not note.strip()
            or Path(_read(root, "rev-parse", "--show-toplevel")).resolve() != root):
        raise ValueError("需要完整的基线提交、提交说明和项目仓库根目录。")
    gd = Path(_read(root, "rev-parse", "--absolute-git-dir"))
    index = gd / "index"
    if ((gd / "index.lock").exists() or not index.is_file() or index.is_symlink()
            or _read(root, "rev-parse", "--shared-index-path")
            or _read(root, "config", "--type=bool", "--default=false", "core.sparseCheckout") == "true"):
        raise ValueError("暂存区被占用、缺失或启用了稀疏检出或拆分索引，请手动核对。")
    _position(root, branch, resume or head, gd)
    before = index.read_bytes()
    _check_index(root, paths)
    _files(root, paths)
    if push:
        _, _, tip = _remote_tip(root, branch, remote_key)
        if tip != head and tip != resume:
            raise ValueError("本地和远端基线不同，不能顺带推送其他提交。")
    with tempfile.TemporaryDirectory(prefix="xgh-delivery-", dir=gd) as folder:
        tmp = Path(folder)
        tree, overlay, lfs = _candidate(root, paths, head, tmp / "task")
        if resume:
            commit = resume
        else:
            commit, warning = _commit(root, paths, head, branch, gd, tmp, tree, overlay, note, before)
            if warning:
                return {"commit": commit, "pushed": False, "warning": warning}
        receipt = {"commit": commit, "pushed": False, "warning": None}
        try:
            if _read(root, "show", "-s", "--format=%T %P", commit) != f"{tree} {head}":
                raise ValueError("提交内容或父提交不符。")
            _position(root, branch, commit, gd)
            _check_index(root, paths)
            _files(root, paths)
            if not push:
                return receipt
            remote, ref, tip = _remote_tip(root, branch, remote_key)
            if tip == head:
                _check_lfs(root, lfs)
                # Push a single verified object, never a moving local branch.
                try:
                    _git(root, "push", "--no-follow-tags", "--recurse-submodules=no",
                         remote, f"{commit}:{ref}", timeout=300)
                except RuntimeError:
                    pass  # The reply may have been lost. Read back before any retry.
                _, _, tip = _remote_tip(root, branch, remote_key)
            if tip != commit:
                raise ValueError("远端没有确认该提交。")
            _verify_lfs(root, remote, commit, lfs, tmp)
            _position(root, branch, commit, gd)
            _check_index(root, paths)
            _files(root, paths)
            receipt["pushed"] = True
        except (OSError, ValueError, RuntimeError) as error:
            receipt["warning"] = f"请先核对提交 {commit[:10]}，保留本次文件。{error}"
        return receipt
