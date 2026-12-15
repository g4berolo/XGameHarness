#!/bin/bash
# Game-studio harness SessionStart hook: Load project context at session start
# Identity-aware: project-bound XGS member, or Git author in standalone sessions

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/resolve-identity.sh"

PROJECT_NAME="$(basename "${CLAUDE_PROJECT_DIR:-$PWD}")"
echo "=== ${PROJECT_NAME} — Session Context ==="

# Identity resolution
IDENTITY=$(resolve_identity)
ROLE=$(get_identity_role "$IDENTITY")
echo "Developer: $IDENTITY (role: $ROLE)"

# Current branch
BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null)
if [ -n "$BRANCH" ]; then
    echo "Branch: $BRANCH"

    # Recent commits
    echo ""
    echo "Recent commits:"
    git log --oneline -5 2>/dev/null | while read -r line; do
        echo "  $line"
    done
fi

# dispatch.py prints the rule index, matching rules and memory hints.
DOCS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../docs"
echo "默认中文，遵循项目约定。按需选用技能和独立复核，已有明确目标就直接执行。"
echo "仅在目标或权限未定时询问。验收和正式发布需真实回执。"
echo "按需查阅 $DOCS/agent-process-rules.md 和 $DOCS/HANDBOOK.md"
