#!/usr/bin/env python3
"""Small language reminder shared with project-specific conventions."""
from __future__ import annotations

import json
import sys

REMINDER = (
    "R2 默认用自然的简体中文，常用词不必附英文。说清谁做了什么，保留关键条件和例外。"
    "标识符、路径和日志照录。提交和 PR 遵循项目约定。"
)


def main() -> int:
    output = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": REMINDER,
        }
    }
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
