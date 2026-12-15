#!/bin/bash
# Game-studio harness SessionEnd hook: Log session summary when the session ends
# (was Stop until 2026-07-09 — Stop fires after EVERY reply, causing one
#  pointer block per turn; SessionEnd fires once per session)
# Identity-aware: archives to per-developer session logs

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/resolve-identity.sh"

IDENTITY=$(resolve_identity) || exit 0
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# Per-developer log directory
SESSION_LOG_DIR=$(ensure_session_logs_dir "$IDENTITY") || exit 0

# Monthly-rotated log file (see .claude/docs/directory-structure.md § session-logs)
LOG_FILE="$SESSION_LOG_DIR/session-log-$(date +%Y-%m).md"

# Log recent git activity from this session (check up to 8 hours for long sessions).
# --author filter: without it, commits pulled in from teammates land in this log too.
# An EMPTY --author= matches every author, which is the opposite of the intent --
# so skip the commit section entirely when git has no user.name configured.
GIT_AUTHOR_NAME=$(git config user.name 2>/dev/null)
if [ -n "${XGS_STUDIO_PROJECT+x}${XGS_STUDIO_LOGIN+x}" ]; then
    # Never attribute another developer's commits to the signed-in member.
    AUTHOR_IDENTITY=$(unset XGS_STUDIO_PROJECT XGS_STUDIO_LOGIN; resolve_identity 2>/dev/null)
    if [ "$AUTHOR_IDENTITY" != "$IDENTITY" ]; then GIT_AUTHOR_NAME=""; fi
fi
if [ -n "$GIT_AUTHOR_NAME" ]; then
    RECENT_COMMITS=$(git log --oneline --since="8 hours ago" --author="$GIT_AUTHOR_NAME" 2>/dev/null)
else
    RECENT_COMMITS=""
fi
MODIFIED_FILES=$(git diff --name-only 2>/dev/null)

# --- Record a lightweight state pointer on shutdown ---
# The index can be local-only. Log a pointer without claiming it exists at HEAD.
STATE_FILE=$(get_session_state_file "$IDENTITY")
if [ -f "$STATE_FILE" ]; then
    STATE_LINES=$(wc -l < "$STATE_FILE" 2>/dev/null | tr -d ' ')
    HEAD_HASH=$(git rev-parse --short HEAD 2>/dev/null)
    {
        echo "## Session State Pointer: $TIMESTAMP"
        echo "active.md @ ${STATE_LINES} lines, HEAD ${HEAD_HASH}"
        echo "(working tree: $(get_session_state_file_rel "$IDENTITY"))"
        echo "---"
        echo ""
    } >> "$LOG_FILE" 2>/dev/null
    # active.md persists as living checkpoint (see ${CLAUDE_PLUGIN_ROOT}/docs/context-management.md)
fi

if [ -n "$RECENT_COMMITS" ] || [ -n "$MODIFIED_FILES" ]; then
    {
        echo "## Session End: $TIMESTAMP"
        if [ -n "$RECENT_COMMITS" ]; then
            echo "### Commits"
            echo "$RECENT_COMMITS"
        fi
        if [ -n "$MODIFIED_FILES" ]; then
            echo "### Uncommitted Changes"
            echo "$MODIFIED_FILES"
        fi
        echo "---"
        echo ""
    } >> "$LOG_FILE" 2>/dev/null
fi

exit 0
