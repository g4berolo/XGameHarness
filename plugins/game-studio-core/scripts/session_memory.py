"""File-only task memory. Also distributed as team/session-state/index.py."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

BEGIN = "<!-- XGameHarness:memory:begin -->"
END = "<!-- XGameHarness:memory:end -->"
GROUPS = ("进行中", "待确认", "受阻", "已完成", "待核对", "已归档", "已替代")
IDENTITY_KEY = r"[a-z][a-z0-9_-]*"


def studio_bound() -> bool:
    # Incomplete or expired XGS sessions must never inherit another Git author's memory.
    return "XGS_STUDIO_PROJECT" in os.environ or "XGS_STUDIO_LOGIN" in os.environ


def studio_identity(root: Path, roster: dict) -> str:
    login = os.environ.get("XGS_STUDIO_LOGIN", "")
    project = os.environ.get("XGS_STUDIO_PROJECT", "")
    if os.name == "nt" and re.match(r"^/[A-Za-z]/", project):
        project = project[1] + ":" + project[2:]  # Git Bash /e/work → E:/work
    binding = Path(project)
    if not binding.is_absolute() or binding.resolve() != root.resolve():
        raise ValueError("XGS 工作室身份与当前项目目录不匹配")
    if not re.fullmatch(IDENTITY_KEY, login) or login == "unknown":
        raise ValueError("请先确认 XGS 工作室登录账号")
    if not isinstance(roster.get(login), dict):
        raise ValueError("项目名册缺少当前 XGS 工作室账号，请核对 .claude/team.json")
    return login


def local_identity(root):
    roster = json.loads((root / ".claude/team.json").read_text("utf-8-sig"))["identities"]
    if not isinstance(roster, dict):
        raise ValueError("项目名册格式有误")
    if studio_bound():
        return studio_identity(root, roster)
    for field, setting in (("git_users", "user.name"), ("git_emails", "user.email")):
        value = subprocess.run(["git", "-C", str(root), "config", setting],
                               capture_output=True, encoding="utf-8", timeout=10).stdout.strip()
        hits = [name for name, entry in roster.items() if value and isinstance(entry, dict)
                and isinstance(entry.get(field), list) and value in entry[field]]
        if len(hits) > 1:
            raise ValueError("身份映射不唯一，请核对 .claude/team.json")
        if hits and hits[0] != "unknown" and re.fullmatch(IDENTITY_KEY, hits[0]):
            return hits[0]
        if hits:
            raise ValueError("项目身份键无效，请核对 .claude/team.json")
    raise ValueError("未找到当前 Git 身份的项目映射")


def checked(root, relative):
    path = root / relative
    if path.resolve() != path:
        raise ValueError(f"记忆路径不能重定向：{relative}")
    return path


def directories(root, who):
    if not re.fullmatch(IDENTITY_KEY, who) or who == "unknown":
        raise ValueError("无法确认记忆归属")
    return (checked(root, f"team/session-state/{who}"),
            checked(root, f".claude/state/memory/{who}"))


def git_read(root, *args):
    literal = [] if args[0] == "check-ignore" else ["--literal-pathspecs"]
    result = subprocess.run(["git", "--no-optional-locks", *literal, "-C", str(root), *args],
                            capture_output=True, timeout=10)
    if result.returncode == 1 and args[0] == "check-ignore":
        return b""
    if result.returncode:
        raise ValueError(f"无法核实项目的 Git 状态（{args[0]}），已停止写入")
    return result.stdout


def require_private(root, cache):
    # An ignored directory cannot have unignored descendants, but existing tracked
    # files (including staged deletions) require a separate check.
    rel = cache.relative_to(root).as_posix() + "/"
    if (git_read(root, "rev-parse", "--show-prefix").strip()
            or not git_read(root, "check-ignore", "--", rel)):
        raise ValueError(f"请先在项目根目录确认 {rel} 已被 Git 忽略")
    if (git_read(root, "ls-files", "-z", "--", rel)
            or git_read(root, "diff", "--cached", "--name-only", "-z", "--", rel)):
        raise ValueError(f"{rel} 中有 Git 跟踪或暂存的文件，已停止写入")


def memory_home(root, who):
    team, cache = directories(root, who)
    flag = checked(cache, "local-first")
    if not flag.exists():
        return team
    if flag.read_bytes() != b"v1\n":
        raise ValueError("本机记忆设置异常，已停止写入")
    require_private(root, cache)
    return checked(cache, "local")


def set_local(root, who, enabled):
    team, cache = directories(root, who)
    if enabled:
        require_private(root, cache)
    cache.mkdir(parents=True, exist_ok=True)
    with index_lock(cache):
        flag = checked(cache, "local-first")
        if enabled:
            checked(cache, "local/sessions").mkdir(parents=True, exist_ok=True)
            if not flag.exists():
                with flag.open("xb") as out:
                    out.write(b"v1\n")
        elif flag.exists():
            if flag.read_bytes() != b"v1\n":
                raise ValueError("本机记忆设置异常，保留原文件")
            flag.unlink()
        return memory_home(root, who) if enabled else team


def field(text, name):
    match = re.search(rf"^(?:- )?{name}[：:][ \t]*(.+)$", text.split("\n## ", 1)[0], re.M)
    return match[1].strip()[:100] if match else ""


def exclusions(cache):
    retired = checked(cache, "retired.md")
    return set(retired.read_text("utf-8-sig").splitlines()) if retired.is_file() else set()


def scan(home, cache, prefix=""):
    excluded = exclusions(cache)
    sessions = checked(home, "sessions")
    for folder in (home, sessions):
        for path in sorted(folder.glob("*.md")):
            if path.name in ("active.md", "README.md") and folder == home:
                continue
            if not path.is_file() or path.resolve() != path or path.name.startswith("."):
                continue
            rel = path.relative_to(home).as_posix()
            try:
                text = path.read_text("utf-8-sig")
            except (FileNotFoundError, UnicodeDecodeError) as exc:
                print(f"跳过无法读取的摘要 {rel}：{exc}", file=sys.stderr)
                continue
            checksum = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if f"- {checksum} {prefix}{rel}" in excluded:
                continue
            title = re.search(r"^# +(.+)$", text, re.M)
            status = field(text, "状态")
            yield (status if status in GROUPS else "待核对",
                   field(text, "更新"), rel, title[1].strip()[:100] if title else path.stem,
                   field(text, "任务"), field(text, "Sprint"), text)


def aggregate(team, home, cache):
    if home != team:
        yield from scan(home, cache, "local/")
    for status, date, rel, *rest in scan(team, cache):
        if home != team:
            rel = Path(os.path.relpath(team / rel, home)).as_posix()
        yield status, date, rel, *rest


def label(row, local=False):
    _, date, rel, title, task, sprint, _ = row
    name = " · ".join(filter(None, (title, task, sprint, date)))
    name = re.sub(r"([\\\[\]`*_<>])", r"\\\1", name)
    scope = ("团队 · " if rel.startswith("../") else "本机 · ") if local else ""
    return f"- {scope}[{name}]({quote(rel)})"


def render(rows, local=False, shared_index=None):
    lines = [BEGIN, "## 工作索引", "", "按任务打开摘要，先核对实际文件与 Git。此区自动更新。"]
    if shared_index:
        lines.extend(["", f"[查看团队索引与手写交接]({quote(shared_index)})"])
    for group in GROUPS:
        entries = sorted((r for r in rows if r[0] == group), key=lambda r: (r[1], r[2]), reverse=True)
        if entries:
            lines.extend(["", f"### {group}（{len(entries)}）", ""])
            lines.extend(label(row, local) for row in entries)
    if not rows:
        lines.extend(["", "暂无任务摘要。"])
    return "\n".join([*lines, END])


@contextmanager
def index_lock(cache):
    """Release on process exit, even if the worker crashes during refresh."""
    with checked(cache, "index.guard").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            acquire = lambda: msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            acquire = lambda: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for _ in range(50):
            try:
                acquire()
                break
            except OSError:
                time.sleep(.04)
        else:
            raise ValueError("索引正在更新，稍后重试")
        yield


def refresh(root, who):
    return refresh_context(root, who)[1:]


class InvalidIndex(ValueError):
    """Storage is valid, so a checkpoint may still preserve the original file."""
    def __init__(self, home):
        super().__init__("active.md 自动区标记不完整，已保留原文")
        self.home = home


def refresh_context(root, who):
    """Return the chosen directory with the exact index read under the lock."""
    team, cache = directories(root, who)
    cache.mkdir(parents=True, exist_ok=True)
    # Serialize the scan as well as the replace, so an older scan cannot win.
    with index_lock(cache):
        home = memory_home(root, who)
        index = checked(home, "active.md")
        before = index.read_bytes() if index.exists() else None
        original = before.decode("utf-8") if before is not None else ""
        rows = list(aggregate(team, home, cache))
        shared = checked(team, "active.md")
        link = Path(os.path.relpath(shared, home)).as_posix() if home != team and shared.is_file() else None
        block = render(rows, home != team, link)
        if BEGIN in original or END in original:
            if original.count(BEGIN) != 1 or original.count(END) != 1 or original.index(BEGIN) > original.index(END):
                raise InvalidIndex(home)
            body = original.split(BEGIN)[0] + block + original.split(END)[1]
        elif original and not rows and not link:
            return home, original, rows
        else:
            body = (original + "\n\n" if original else f"# {who} 的工作记忆\n\n") + block + "\n"
        if body != original:
            home.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=home, delete=False, suffix=".tmp") as tmp:
                tmp.write(body.encode("utf-8"))
            try:
                if (index.read_bytes() if index.exists() else None) != before:
                    raise ValueError("更新期间 active.md 已被编辑，请重新生成")
                os.replace(tmp.name, index)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
        return home, body, rows


def search(root, who, terms, history=False):
    team, cache = directories(root, who)
    home = memory_home(root, who)
    for row in aggregate(team, home, cache):
        if row[0] in ("已归档", "已替代") and not history:
            continue
        source = (row[2] + "\n" + row[-1]).casefold()
        if all(t.casefold() in source for t in terms):
            path = (home / row[2]).resolve().relative_to(root).as_posix()
            print(f"{row[0]}  {path}  {row[3]}")


def summary_path(home, name):
    reserved = ntpath.isreserved(name) if hasattr(ntpath, "isreserved") else PureWindowsPath(name).is_reserved()
    if (not name.endswith(".md") or name.startswith(".") or name != name.strip()
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or reserved):
        raise ValueError("只接受一个 sessions 下的 .md 文件名，不含目录")
    return checked(home, f"sessions/{name}")


def share(root, who, name, target=None, confirm=None):
    team, cache = directories(root, who)
    if not cache.is_dir():
        raise ValueError("分享前请先启用本机记忆")
    with index_lock(cache):
        home = memory_home(root, who)
        if home == team:
            raise ValueError("分享前请先启用本机记忆")
        source = summary_path(home, name)
        dest = summary_path(team, target or name)
        rel = dest.relative_to(root).as_posix()
        if not source.is_file() or source.stat().st_nlink != 1:
            raise ValueError("请选择独立的本机摘要文件")
        if (dest.exists() or git_read(root, "check-ignore", "--", rel)
                or git_read(root, "ls-files", "-z", "--", rel)
                or git_read(root, "diff", "--cached", "--name-only", "-z", "--", rel)):
            raise ValueError("团队目标已存在、已忽略或有 Git 记录，请用 --target 另取文件名并重新预览")
        raw = source.read_bytes()
        text = raw.decode("utf-8-sig")
        if "\x00" in text or not text.strip():
            raise ValueError("请选择有正文的 UTF-8 Markdown 摘要")
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        if f"- {digest} local/sessions/{name}" in exclusions(cache) or f"- {digest} sessions/{dest.name}" in exclusions(cache):
            raise ValueError("摘要已退役，不能分享")
        plan = {"source": source.relative_to(root).as_posix(), "target": rel,
                "sha256": hashlib.sha256(raw).hexdigest()}
        token = hashlib.sha256(json.dumps([str(root), plan]).encode("utf-8")).hexdigest()
        if confirm is None:
            return {**plan, "text": text, "confirm": token}
        if confirm != token:
            raise ValueError("摘要、目标或确认码已变更，请重新预览并确认")
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Link a complete temporary file. Never replace an existing team file,
        # even if someone created it after the preview or the Git checks.
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
            tmp.write(raw)
        try:
            os.link(tmp.name, checked(team, f"sessions/{dest.name}"))
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        return {**plan, "prepared": True, "message": "仅准备了这一份团队摘要，未暂存或提交。请与业务文件分开提交。"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["identity", "home", "enable-local", "disable-local",
                                           "refresh", "search", "share-preview", "share-prepare"])
    parser.add_argument("terms", nargs="*")
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--history", action="store_true")
    parser.add_argument("--target")
    parser.add_argument("--confirm")
    args = parser.parse_args()
    sharing = args.action in ("share-preview", "share-prepare")
    if sharing and len(args.terms) != 1:
        parser.error("每次只分享一份本机任务摘要")
    if (args.action == "share-prepare") != (args.confirm is not None):
        parser.error("只有 share-prepare 需要 --confirm 预览确认码")
    if (not sharing and args.target is not None) or (args.action != "search" and
            (args.history or (args.terms and not sharing))):
        parser.error("请检查操作及参数")
    root = args.project.resolve()
    who = local_identity(root)
    if args.action == "identity":
        print(who)
    elif args.action in ("enable-local", "disable-local"):
        home = set_local(root, who, args.action == "enable-local")
        print(home.relative_to(root).as_posix())
    elif args.action == "search":
        search(root, who, args.terms, args.history)
    elif sharing:
        print(json.dumps(share(root, who, args.terms[0], args.target, args.confirm), ensure_ascii=False))
    else:
        path = refresh_context(root, who)[0] / "active.md" if args.action == "refresh" else memory_home(root, who)
        print(path.relative_to(root).as_posix())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"无法处理任务记忆：{exc}")
