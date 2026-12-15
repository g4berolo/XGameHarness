"""File-only task memory. Also distributed as team/session-state/index.py."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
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


def field(text, name):
    match = re.search(rf"^(?:- )?{name}[：:][ \t]*(.+)$", text.split("\n## ", 1)[0], re.M)
    return match[1].strip()[:100] if match else ""


def scan(home, cache):
    retired = checked(cache, "retired.md")
    excluded = set(retired.read_text("utf-8-sig").splitlines()) if retired.is_file() else set()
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
            if f"- {checksum} {rel}" in excluded:
                continue
            title = re.search(r"^# +(.+)$", text, re.M)
            status = field(text, "状态")
            yield (status if status in GROUPS else "待核对",
                   field(text, "更新"), rel, title[1].strip()[:100] if title else path.stem,
                   field(text, "任务"), field(text, "Sprint"), text)


def label(row):
    _, date, rel, title, task, sprint, _ = row
    name = " · ".join(filter(None, (title, task, sprint, date)))
    name = re.sub(r"([\\\[\]`*_<>])", r"\\\1", name)
    return f"- [{name}]({quote(rel)})"


def render(rows):
    lines = [BEGIN, "## 工作索引", "", "按任务打开摘要，先核对实际文件与 Git。此区自动更新。"]
    for group in GROUPS:
        entries = sorted((r for r in rows if r[0] == group), key=lambda r: (r[1], r[2]), reverse=True)
        if entries:
            lines.extend(["", f"### {group}（{len(entries)}）", ""])
            lines.extend(map(label, entries))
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
    home, cache = directories(root, who)
    index = checked(home, "active.md")
    cache.mkdir(parents=True, exist_ok=True)
    # Serialize the scan as well as the replace, so an older scan cannot win.
    with index_lock(cache):
        before = index.read_bytes() if index.exists() else None
        original = before.decode("utf-8") if before is not None else ""
        rows = list(scan(home, cache))
        block = render(rows)
        if BEGIN in original or END in original:
            if original.count(BEGIN) != 1 or original.count(END) != 1 or original.index(BEGIN) > original.index(END):
                raise ValueError("active.md 自动区标记不完整，已保留原文")
            body = original.split(BEGIN)[0] + block + original.split(END)[1]
        elif original and not rows:
            return original, rows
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
        return body, rows


def search(root, who, terms, history=False):
    for row in scan(*directories(root, who)):
        if row[0] in ("已归档", "已替代") and not history:
            continue
        source = (row[2] + "\n" + row[-1]).casefold()
        if all(t.casefold() in source for t in terms):
            print(f"{row[0]}  team/session-state/{who}/{row[2]}  {row[3]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["identity", "refresh", "search"])
    parser.add_argument("terms", nargs="*")
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    root = args.project.resolve()
    who = local_identity(root)
    if args.action == "identity":
        print(who)
    elif args.action == "refresh":
        refresh(root, who)
        print(f"team/session-state/{who}/active.md")
    else:
        search(root, who, args.terms, args.history)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"无法处理任务记忆：{exc}")
