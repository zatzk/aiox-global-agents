#!/usr/bin/env python3
"""Adapt an agent's `tools:` frontmatter (written with Antigravity names) to a target CLI.

usage: convert-agent.py <claude|opencode|passthrough> <src.md> <dst.md>

claude   -> `tools: Read, Grep, ...` (Claude Code tool names, comma separated)
opencode -> `tools:` as a mapping {read: true, ...} (a list fails config validation)
others   -> copied unchanged
Agents without a `tools:` key (= all tools) are copied unchanged.
"""
import re
import sys

CLAUDE = {"view_file": "Read", "edit_file": "Edit", "create_file": "Write",
          "search_directory": "Grep", "find_file": "Glob", "run_command": "Bash",
          "ask_question": "AskUserQuestion"}
OPENCODE = {"view_file": "read", "edit_file": "edit", "create_file": "write",
            "search_directory": "grep", "find_file": "glob", "run_command": "bash",
            "ask_question": "question"}


def convert(text, target):
    if target not in ("claude", "opencode") or not text.startswith("---\n"):
        return text
    end = text.find("\n---", 4)
    if end < 0:
        return text
    lines = text[4:end].split("\n")
    out, i, changed = [], 0, False
    while i < len(lines):
        if re.match(r"^tools:\s*$", lines[i]):
            names = []
            i += 1
            while i < len(lines) and re.match(r"^\s+-\s+\S+", lines[i]):
                names.append(re.sub(r"^\s+-\s+", "", lines[i]).strip())
                i += 1
            if target == "claude":
                mapped = [CLAUDE.get(n, n) for n in names]
                out.append("tools: " + ", ".join(dict.fromkeys(mapped)))
            else:
                out.append("tools:")
                for n in dict.fromkeys(OPENCODE.get(n, n) for n in names):
                    out.append(f"  {n}: true")
            changed = True
        else:
            out.append(lines[i])
            i += 1
    if not changed:
        return text
    return "---\n" + "\n".join(out) + text[end:]


if __name__ == "__main__":
    target, src, dst = sys.argv[1:4]
    with open(src, encoding="utf-8") as f:
        data = f.read()
    with open(dst, "w", encoding="utf-8") as f:
        f.write(convert(data, target))
