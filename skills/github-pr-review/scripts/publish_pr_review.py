#!/usr/bin/env python3
"""Validate and publish GitHub PR reviews with inline replyable comment threads.

Parses the live PR diff via `gh pr diff` to verify which inline comments target
actual diff hunk lines. Any comment targeting a line outside the diff is moved
into an "Out-of-Diff / Global Findings" section of the top-level review body so
GitHub never rejects the review with 422 Unprocessable Entity.

Usage:
    python3 publish_pr_review.py --repo owner/repo --pr 50 --input review.json --dry-run
    python3 publish_pr_review.py --repo owner/repo --pr 50 --input review.json --publish
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_diff_hunk_lines(diff_text: str) -> dict[str, dict[str, set[int]]]:
    """Return valid line numbers per file and side ('LEFT' / 'RIGHT') from a unified diff."""
    valid: dict[str, dict[str, set[int]]] = {}
    current_file: str | None = None
    left_line = 0
    right_line = 0
    in_hunk = False

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("diff --git "):
            current_file = None
            in_hunk = False
            continue

        if raw_line.startswith("+++ "):
            target = raw_line[4:].strip()
            if target == "/dev/null":
                current_file = None
            else:
                current_file = target[2:] if target.startswith("b/") else target
                valid.setdefault(current_file, {"LEFT": set(), "RIGHT": set()})
            in_hunk = False
            continue

        if raw_line.startswith("--- "):
            continue

        hunk_match = HUNK_HEADER_RE.match(raw_line)
        if hunk_match and current_file is not None:
            left_line = int(hunk_match.group(1))
            right_line = int(hunk_match.group(3))
            in_hunk = True
            continue

        if not in_hunk or current_file is None:
            continue

        if raw_line.startswith("\\ No newline at end of file"):
            continue

        if raw_line.startswith("+"):
            valid[current_file]["RIGHT"].add(right_line)
            right_line += 1
        elif raw_line.startswith("-"):
            valid[current_file]["LEFT"].add(left_line)
            left_line += 1
        else:
            valid[current_file]["LEFT"].add(left_line)
            valid[current_file]["RIGHT"].add(right_line)
            left_line += 1
            right_line += 1

    return valid


def is_comment_in_diff(
    comment: dict[str, Any],
    valid_lines: dict[str, dict[str, set[int]]],
) -> bool:
    """Return True if the inline comment's target line(s) exist inside the PR diff."""
    path = comment.get("path")
    line = comment.get("line")
    if not isinstance(path, str) or not isinstance(line, int):
        return False

    side = str(comment.get("side") or "RIGHT").upper()
    if side not in {"LEFT", "RIGHT"}:
        return False

    file_sides = valid_lines.get(path)
    if not file_sides or line not in file_sides[side]:
        return False

    start_line = comment.get("start_line")
    if start_line is not None:
        if not isinstance(start_line, int) or start_line >= line:
            return False
        start_side = str(comment.get("start_side") or side).upper()
        if start_side not in {"LEFT", "RIGHT"} or start_line not in file_sides[start_side]:
            return False

    return True


def _normalize_inline_comment(comment: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {
        "path": comment["path"],
        "line": comment["line"],
        "side": str(comment.get("side") or "RIGHT").upper(),
        "body": comment["body"],
    }
    if comment.get("start_line") is not None:
        normalized["start_line"] = comment["start_line"]
        normalized["start_side"] = str(comment.get("start_side") or normalized["side"]).upper()
    return normalized


def prepare_review_payload(
    raw_payload: dict[str, Any],
    diff_text: str,
    head_sha: str | None = None,
) -> tuple[dict[str, Any], dict[str, int]]:
    """Split comments into valid inline diff threads vs. out-of-diff fallback notes."""
    valid_lines = parse_diff_hunk_lines(diff_text)
    raw_comments = raw_payload.get("comments") or []

    inline_comments: list[dict[str, Any]] = []
    out_of_diff: list[dict[str, Any]] = []

    for comment in raw_comments:
        if not isinstance(comment, dict) or not comment.get("body"):
            continue
        if is_comment_in_diff(comment, valid_lines):
            inline_comments.append(_normalize_inline_comment(comment))
        else:
            out_of_diff.append(comment)

    body = str(raw_payload.get("body") or "").rstrip()
    if out_of_diff:
        fallback_lines = ["", "---", "", "### 📌 Out-of-Diff & Cross-File Findings", ""]
        for item in out_of_diff:
            path = item.get("path") or "<global>"
            line = item.get("line")
            loc = f"`{path}:{line}`" if line is not None else f"`{path}`"
            fallback_lines.append(f"- **{loc}**\n\n{item['body'].strip()}\n")
        body = (body + "\n" + "\n".join(fallback_lines)).strip()

    commit_id = raw_payload.get("commit_id") or head_sha
    event = str(raw_payload.get("event") or "COMMENT").upper()
    if event not in {"COMMENT", "APPROVE", "REQUEST_CHANGES"}:
        raise ValueError(f"Unsupported review event: {event}")

    payload: dict[str, Any] = {
        "event": event,
        "body": body,
    }
    if commit_id:
        payload["commit_id"] = commit_id
    if inline_comments:
        payload["comments"] = inline_comments

    stats = {
        "inline_count": len(inline_comments),
        "fallback_count": len(out_of_diff),
    }
    return payload, stats


def _run_gh(args: list[str], stdin_text: str | None = None) -> str:
    result = subprocess.run(
        ["gh", *args],
        input=stdin_text,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate and optionally publish a GitHub PR review with inline comment threads."
    )
    parser.add_argument("--repo", required=True, help="GitHub repo in owner/name format")
    parser.add_argument("--pr", required=True, help="Pull Request number")
    parser.add_argument("--input", required=True, help="Path to review JSON payload")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Print validated payload without posting (default)")
    mode.add_argument("--publish", action="store_true", help="Publish review to GitHub via gh api")

    parsed = parser.parse_args(argv)
    raw_payload = json.loads(Path(parsed.input).read_text(encoding="utf-8"))

    diff_text = _run_gh(["pr", "diff", str(parsed.pr), "--repo", parsed.repo, "--color=never"])
    head_sha = raw_payload.get("commit_id")
    if not head_sha:
        pr_meta = json.loads(_run_gh(["pr", "view", str(parsed.pr), "--repo", parsed.repo, "--json", "headRefOid"]))
        head_sha = pr_meta.get("headRefOid")

    payload, stats = prepare_review_payload(raw_payload, diff_text, head_sha=head_sha)
    print(
        f"[publish_pr_review] inline_comments={stats['inline_count']}, "
        f"out_of_diff_fallback={stats['fallback_count']}",
        file=sys.stderr,
    )

    if parsed.publish:
        response = _run_gh(
            [
                "api",
                f"repos/{parsed.repo}/pulls/{parsed.pr}/reviews",
                "--method",
                "POST",
                "--input",
                "-",
            ],
            stdin_text=json.dumps(payload, ensure_ascii=False),
        )
        print(response)
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
