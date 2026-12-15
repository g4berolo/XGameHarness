#!/bin/bash
# Game-studio harness identity resolution library
# Source this file from sibling hooks: source "$(dirname "${BASH_SOURCE[0]}")/resolve-identity.sh"
# Provides: resolve_identity, get_identity_role, get_session_state_dir,
#           get_session_state_file, get_session_state_file_rel, get_session_logs_dir

# Anchor on the hook-provided project root rather than CWD: hooks are not
# guaranteed to run with the project directory as CWD, and a wrong anchor
# silently degrades every caller to identity 'unknown'.
TEAM_CONFIG="${CLAUDE_PROJECT_DIR:-.}/.claude/team.json"

# Print a usable Python interpreter name. Same probe as run-python.sh: skip the
# Microsoft Store alias by path, then require that the interpreter actually runs.
_harness_python() {
    local cmd resolved
    for cmd in python3 python py; do
        resolved=$(command -v "$cmd" 2>/dev/null) || continue
        case "$resolved" in */WindowsApps/*) continue ;; esac
        "$cmd" -c "" >/dev/null 2>&1 || continue
        echo "$cmd"
        return 0
    done
    return 1
}

resolve_identity() {
    if [ ! -f "$TEAM_CONFIG" ]; then
        echo "WARNING: $TEAM_CONFIG not found. Using fallback identity 'unknown'." >&2
        echo "WARNING: the roster is delivered by the server/admin, not generated here." >&2
        echo "WARNING: pull it, or run 'harness.py roster --from <docs-repo>'." >&2
        echo "unknown"
        return 1
    fi

    local py resolver identity git_user git_email
    # Both engines use the same resolver, even when the project index is older.
    if py=$(_harness_python); then
        resolver="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../scripts/session_memory.py"
        if identity=$("$py" -X utf8 "$resolver" identity --project "$(_harness_project_root)"); then
            echo "$identity"
            return 0
        fi
    elif [ -z "${XGS_STUDIO_PROJECT+x}${XGS_STUDIO_LOGIN+x}" ] && command -v jq >/dev/null 2>&1; then
        # Standalone legacy hooks without Python: only accept one exact match.
        git_user=$(git -C "$(_harness_project_root)" config user.name 2>/dev/null)
        git_email=$(git -C "$(_harness_project_root)" config user.email 2>/dev/null)
        identity=$(jq -r --arg u "$git_user" --arg e "$git_email" '
            def matches($field; $v):
                [.identities | to_entries[] | select($v != "" and
                    (.value[$field] | type == "array" and index($v) != null)) | .key];
            matches("git_emails"; $e) as $emails | matches("git_users"; $u)
            | if length == 0 then $emails else . end
            | if length == 1 then .[0] else empty end' "$TEAM_CONFIG" 2>/dev/null)
        if [[ "$identity" =~ ^[a-z][a-z0-9_-]*$ && "$identity" != unknown ]]; then
            echo "$identity"
            return 0
        fi
    fi
    echo "WARNING: Project identity unavailable. Check the login and roster. Skipping personal records." >&2
    echo "unknown"
    return 2
}

get_identity_role() {
    local identity="$1" role=""
    # jq exits non-zero on a missing/invalid file, so the `// "developer"`
    # default inside the filter never fires there — guard and re-default here.
    if [ -f "$TEAM_CONFIG" ] && command -v jq >/dev/null 2>&1; then
        role=$(jq -r --arg id "$identity" '.identities[$id].role // "developer"' "$TEAM_CONFIG" 2>/dev/null)
    fi
    if [ -z "$role" ] || [ "$role" = "null" ]; then
        role="developer"
    fi
    echo "$role"
}

# Same anchoring rationale as TEAM_CONFIG: a hook may run from any CWD, and a
# CWD-relative path would silently write session state outside the project.
_harness_project_root() {
    echo "${CLAUDE_PROJECT_DIR:-.}"
}

get_session_state_dir() {
    local identity="$1"
    echo "$(_harness_project_root)/team/session-state/$identity"
}

get_session_state_file() {
    local identity="$1"
    echo "$(_harness_project_root)/team/session-state/$identity/active.md"
}

# Repo-relative variant. `git show <rev>:<path>` resolves <path> against the repo
# root, so the anchored absolute form above does not work there.
get_session_state_file_rel() {
    local identity="$1"
    echo "team/session-state/$identity/active.md"
}

get_session_logs_dir() {
    local identity="$1"
    echo "$(_harness_project_root)/team/session-logs/$identity"
}

ensure_session_logs_dir() {
    local identity="$1"
    [[ "$identity" =~ ^[a-z][a-z0-9_-]*$ && "$identity" != unknown ]] || return 1
    # Git Bash mkdir -p may try to create ancestors outside the project.
    (cd "$(_harness_project_root)" && mkdir -p "team/session-logs/$identity") || return 1
    get_session_logs_dir "$identity"
}
