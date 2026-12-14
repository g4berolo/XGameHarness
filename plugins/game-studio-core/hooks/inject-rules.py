#!/usr/bin/env python3
"""Rule parser shared by the two hook adapters. Dispatch handles session state."""
import re


def parse_frontmatter(text: str) -> tuple[list[str], str]:
    """Extract `paths:` list from YAML frontmatter; return (paths, body)."""
    m = re.match(r"^---\s*\n(.*?\n)---\s*\n?(.*)$", text, re.DOTALL)
    if not m:
        return [], text
    fm, body = m.group(1), m.group(2)
    paths: list[str] = []
    in_paths = False
    for line in fm.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if stripped.startswith("- "):
            value = stripped[2:].strip()
            if value.startswith(('"', "'")):
                value = value[1:].split(value[0], 1)[0]
            else:
                value = re.split(r"\s+#", value, 1)[0]
            stripped = "- " + value
        if stripped.startswith("paths:"):
            inline = stripped[len("paths:"):].strip()
            if inline.startswith("["):
                items = re.findall(r'"([^"]+)"|\'([^\']+)\'', inline)
                paths.extend(a or b for a, b in items)
                in_paths = False
            else:
                in_paths = True
            continue
        if in_paths:
            if stripped.startswith("- "):
                paths.append(stripped[2:].strip().strip('"').strip("'"))
            elif not stripped or stripped.startswith("#"):
                continue
            else:
                in_paths = False
    return paths, body


def glob_match(rel_path: str, pattern: str) -> bool:
    """Match repo-relative POSIX path against glob with `**` recursive support.

    gitignore-style semantics:
      - `foo/**`        → foo/anything (any depth)
      - `**/foo`        → foo at any depth
      - `foo/**/bar`    → foo/bar, foo/x/bar, foo/x/y/bar, ...
      - `foo/**/bar/**` → foo/bar/..., foo/x/bar/...
      - `*`             → one path segment (no `/`)
      - `?`             → one char (no `/`)
    """
    regex_parts: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern[i:i + 3] == "**/":
            regex_parts.append("(?:.*/)?")
            i += 3
        elif pattern[i:i + 2] == "**":
            regex_parts.append(".*")
            i += 2
        elif pattern[i] == "*":
            regex_parts.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            regex_parts.append("[^/]")
            i += 1
        else:
            regex_parts.append(re.escape(pattern[i]))
            i += 1
    return re.match("^" + "".join(regex_parts) + "$", rel_path) is not None


if __name__ == "__main__":
    # Legacy direct hook installations use the same implementation.
    import sys
    from dispatch import main
    sys.argv[1:] = ["rules"]
    sys.exit(main())
