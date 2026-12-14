"""Find the shell for the Claude shell hooks without invoking the Windows WSL shim."""
import os
from pathlib import Path
import shutil


def windows_bash(directories, system_root, configured=None):
    # CreateProcess("bash", ...) checks the current and system directories before PATH.
    # Resolve the executable ourselves, including on Python 3.11 where which can add cwd.
    def usable(path):
        return (path.is_absolute() and not path.is_relative_to(system_root)
                and path.parent.name.lower() != "windowsapps" and path.is_file())

    if configured:
        explicit = Path(configured.strip('"'))
        if not usable(explicit):
            raise FileNotFoundError("请检查 CLAUDE_CODE_GIT_BASH_PATH，填写 Git Bash 的完整路径。")
        return str(explicit)

    for entry in directories:
        directory = Path(entry.strip('"'))
        if not directory.is_absolute():
            continue
        bash = directory / "bash.exe"
        if usable(bash):
            return str(bash)
        # Git for Windows normally adds only Git/cmd to PATH.
        if directory.name.lower() == "cmd" and (directory / "git.exe").is_file():
            bash = directory.parent / "bin" / "bash.exe"
            if usable(bash):
                return str(bash)
    return None


def find_bash():
    if os.name != "nt":
        return shutil.which("bash")
    return windows_bash(os.get_exec_path(), Path(os.environ["SystemRoot"]),
                        os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"))
