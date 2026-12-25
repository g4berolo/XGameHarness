"""Guard common extra checkouts. Not a shell parser or a security boundary."""
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time

from harness import digest, git


# Keep Windows backslashes intact. Never evaluate shell expressions.
TOKENS = re.compile(r'''(?:"[^"]*"|'[^']*'|[^\s;|&"'])+|[;&|\n]''')
ANSWER = re.compile(r"允许新建工程\s+([0-9a-f]{10})")


def commands(text):
    argv = []
    for match in TOKENS.finditer(text):
        word = match.group()
        if word in (";", "|", "&", "\n"):
            if argv:
                yield argv
            argv = []
        else:
            argv.append(word.strip("'\""))
    if argv:
        yield argv


def project_source(root, cwd, name):
    name = name.replace("\\", "/").removesuffix("/*")
    if name.lower() in ("$pwd", "%cd%"):
        name = "."
    if not name or "://" in name or name.startswith(("//", "$")):
        return False
    source = Path(os.path.abspath(cwd / name))
    if source in (root, root / ".git"):
        return True
    # A UE checkout often has a repository above the actual client project.
    return source.is_relative_to(root) and any(source.glob("*.uproject"))


def recognizes(root, data):
    tool = data.get("tool_name", "")
    value = data.get("tool_input") or {}
    if not isinstance(value, dict):
        return False
    if tool == "EnterWorktree" or (tool in ("Agent", "Task") and value.get("isolation") == "worktree"):
        return True
    command = value.get("command") or value.get("cmd")
    if not isinstance(command, str) or not re.search(
            r"worktree|clone|copy-item|(?:^|\W)(?:cp|rsync|robocopy|xcopy)(?=\W|$)", command, re.I):
        return False
    # Windows hosts may report the same project using a short (8.3) cwd.
    cwd = (Path(data.get("cwd") or root) / (value.get("workdir") or ".")).resolve()
    for args in commands(command):
        while args and (re.match(r"^[a-zA-Z_]\w*=", args[0]) or args[0] in ("env", "command", "sudo")):
            args = args[1:]
        if not args:
            continue
        exe = args[0].replace("\\", "/").split("/")[-1].lower().removesuffix(".exe")
        rest = args[1:]
        if exe == "git":
            base = cwd
            while rest and rest[0].startswith("-"):
                flag, *rest = rest
                if flag in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") and rest:
                    if flag == "-C":
                        base /= rest[0]
                    rest = rest[1:]
            if not rest:
                continue
            if rest[:2] == ["worktree", "add"] and "--help" not in rest and "-h" not in rest:
                return True
            if rest[0] == "clone":
                origin = git(root, "remote", "get-url", "origin")
                options = iter(rest[1:])
                for word in options:
                    if word in ("-b", "--branch", "--depth", "-o", "--origin", "--reference", "--filter",
                                "-c", "--config", "--separate-git-dir", "--reference-if-able"):
                        next(options, None)
                        continue
                    if word.startswith("-"):
                        continue
                    if (origin and word.rstrip("/") == origin.rstrip("/")) or project_source(root, base, word):
                        return True
                    break
        elif exe in ("copy-item", "cp", "robocopy", "xcopy", "rsync"):
            if exe in ("robocopy", "xcopy") and not any(a.lower() in ("/mir", "/e", "/s") for a in rest):
                continue
            if exe in ("cp", "copy-item") and not any(
                    re.fullmatch(r"-recurse|--recursive|--archive|-[rfpaiv]*[ra][rfpaiv]*", a, re.I)
                    for a in rest):
                continue
            # Check the source, never a destination that happens to be the project.
            for i, word in enumerate(rest):
                if word.startswith("-") or (i and rest[i - 1].lower() == "-destination"):
                    continue
                if project_source(root, cwd, word):
                    return True
                break
    return False


def scope(root, data, host):
    if not data.get("session_id"):
        return None
    home = Path(os.environ.get("LOCALAPPDATA") or Path.home()).resolve()
    directory = home / ".xgameharness/workspace-approvals"
    if directory.resolve() != directory or directory.is_relative_to(root):
        return None
    key = digest(json.dumps([str(root), host, data["session_id"], data.get("agent_id")]))
    return directory / key[:32]


def save(path, record):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False, encoding="utf-8") as f:
        json.dump(record, f)
    os.replace(f.name, path)


def take(path):
    # Claim by atomic rename. Two simultaneous retries cannot both consume a grant.
    tmp = path.with_name("consume-" + secrets.token_hex(12))
    try:
        path.rename(tmp)
    except FileNotFoundError:
        return {}
    try:
        if tmp.is_symlink() or not tmp.is_file() or tmp.stat().st_size > 1024:
            return {}
        record = json.loads(tmp.read_text("utf-8"))
        return record if isinstance(record, dict) and record.get("expires", 0) > time.time() else {}
    except (ValueError, TypeError):
        return {}
    finally:
        tmp.unlink()


def on_prompt(root, data, host):
    path = scope(root, data, host)
    if not path or not path.is_file():
        return ""
    record = take(path)
    match = ANSWER.fullmatch(data["prompt"].strip())
    if match and not record.get("approved") and match[1] == record.get("code"):
        save(path, dict(record, approved=True))
        return "开发者已允许刚才这一次工程创建。仅重试原命令，验收仍回到原工程。"
    return ""


def check(root, data, host):
    if not recognizes(root, data):
        return ""
    warning = ("请在当前工程开发并验收。先用 task-finish 的 conflicts 核对占用，"
               "不要用副本绕过登记或编辑器占用。确需另建工程时，单独说明理由、目标目录、"
               "预计占用、回迁和清理安排。")
    try:
        path = scope(root, data, host)
        if path:
            value = data.get("tool_input") or {}
            operation = digest(json.dumps([data.get("tool_name"), data.get("cwd"), value.get("workdir"),
                                           value.get("cmd"), value.get("command"), value.get("name"),
                                           value.get("isolation"), value.get("prompt")], sort_keys=True))
            record = take(path)
            if record.get("approved") is True and record.get("operation") == operation:
                return ""
            code = secrets.token_hex(5)
            save(path, dict(code=code, operation=operation, expires=time.time() + 600))
            return warning + f"请开发者在本会话 10 分钟内单独回复「允许新建工程 {code}」，只放行一次原操作。"
    except OSError:
        pass
    return warning + "当前无法记录单次授权，请保留原工程并在会话中说明阻塞。"
