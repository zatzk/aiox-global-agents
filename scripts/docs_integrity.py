#!/usr/bin/env python3
"""Deterministic documentation integrity checker and index generator.

Stdlib-only CLI (`spec-docs-check`) providing:
  - `check [ROOT] [--skip DIR ...]`: validates relative Markdown links,
    standalone `@path` pointers, and `## Inputs` list paths.
  - `index <DIR> [--output _index.md] [--recursive] [--check]`: generates or
    verifies a deterministic `_index.md` table from frontmatter & H1 headings.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

DEFAULT_SKIP_DIRS = {"node_modules", "_archive", "_templates", "raw"}
CATALOG_FILENAMES = {
    "_index.md",
    "index.md",
    "context.md",
    "agents.md",
    "claude.md",
    "gemini.md",
    "readme.md",
}

FENCE_RE = re.compile(r"^\s*(```|~~~)")
MD_LINK_RE = re.compile(r"\[[^\]]*\]\((<[^>]+>|[^)\s]+)\)")
AT_POINTER_RE = re.compile(r"^\s*@([^\s]+)\s*$")
HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.+?)\s*$")
LIST_ITEM_RE = re.compile(r"^\s*[-*]\s+(.+)$")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
PLACEHOLDER_RE = re.compile(r"(\{[^}]+\}|<[^>]+>)")
FM_LINE_RE = re.compile(r"^([A-Za-z0-9_-]+)\s*:\s*(.+?)\s*$")


def _is_skipped_dir(name: str, skip_dirs: set[str]) -> bool:
    return name.startswith(".") or name in skip_dirs


def _iter_markdown_files(root: Path, skip_dirs: set[str]) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if not _is_skipped_dir(d, skip_dirs)
        )
        for fname in sorted(filenames):
            if fname.lower().endswith(".md"):
                yield Path(dirpath) / fname


def _clean_link_target(raw: str) -> str:
    target = raw.strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1].strip()
    return target


def _should_ignore_target(target: str) -> bool:
    if not target:
        return True
    lower = target.lower()
    if lower.startswith(("http://", "https://", "mailto:", "file://", "tel:")):
        return True
    if target.startswith("#"):
        return True
    if target.startswith("[[") and target.endswith("]]"):
        return True
    if PLACEHOLDER_RE.search(target):
        return True
    return False


def _resolve_target_path(raw_target: str, base_dir: Path) -> Optional[Path]:
    stripped = raw_target.split("#", 1)[0].split("?", 1)[0].strip()
    if not stripped:
        return None
    unquoted = urllib.parse.unquote(stripped)
    return (base_dir / unquoted).resolve()


def _is_reference_input(line: str) -> bool:
    lower = line.lower()
    return "reference" in lower or "(every run)" in lower


def check_workspace(
    root: Path, skip_dirs: Optional[Sequence[str]] = None
) -> List[str]:
    """Validate relative links, @pointers, and Inputs paths under `root`."""
    root = root.resolve()
    effective_skip = set(DEFAULT_SKIP_DIRS)
    if skip_dirs:
        effective_skip.update(skip_dirs)

    issues: List[str] = []

    for md_file in _iter_markdown_files(root, effective_skip):
        rel_file = md_file.relative_to(root).as_posix()
        try:
            lines = md_file.read_text(encoding="utf-8-sig").splitlines()
        except OSError as exc:
            issues.append(f"{rel_file}:1: unreadable file -> {exc}")
            continue

        in_fence = False
        fence_marker = ""
        in_inputs_section = False

        for line_no, line in enumerate(lines, start=1):
            fence_match = FENCE_RE.match(line)
            if fence_match:
                marker = fence_match.group(1)
                if not in_fence:
                    in_fence = True
                    fence_marker = marker
                elif marker == fence_marker:
                    in_fence = False
                    fence_marker = ""
                continue

            if in_fence:
                continue

            heading_match = HEADING_RE.match(line)
            if heading_match:
                heading_text = heading_match.group(2).strip().lower()
                in_inputs_section = heading_text == "inputs"
                continue

            at_match = AT_POINTER_RE.match(line)
            if at_match:
                raw_ptr = at_match.group(1).strip()
                if not _should_ignore_target(raw_ptr):
                    resolved = _resolve_target_path(raw_ptr, md_file.parent)
                    if resolved is not None and not resolved.exists():
                        issues.append(
                            f"{rel_file}:{line_no}: broken @pointer -> {raw_ptr}"
                        )
                continue

            for link_match in MD_LINK_RE.finditer(line):
                raw_target = _clean_link_target(link_match.group(1))
                if _should_ignore_target(raw_target):
                    continue
                resolved = _resolve_target_path(raw_target, md_file.parent)
                if resolved is not None and not resolved.exists():
                    issues.append(
                        f"{rel_file}:{line_no}: broken link -> {raw_target}"
                    )

            if in_inputs_section:
                list_match = LIST_ITEM_RE.match(line)
                if list_match:
                    is_ref = _is_reference_input(line)
                    for bt_match in BACKTICK_RE.finditer(list_match.group(1)):
                        raw_input = bt_match.group(1).strip()
                        if _should_ignore_target(raw_input):
                            continue
                        if "/" not in raw_input and "." not in raw_input:
                            continue
                        cand_rel = (md_file.parent / raw_input).resolve()
                        cand_root = (root / raw_input).resolve()
                        if is_ref:
                            if not (cand_rel.exists() or cand_root.exists()):
                                issues.append(
                                    f"{rel_file}:{line_no}: missing reference input -> {raw_input}"
                                )
                        else:
                            rel_ok = cand_rel.exists() or cand_rel.parent.exists()
                            root_ok = cand_root.exists() or cand_root.parent.exists()
                            if not (rel_ok or root_ok):
                                issues.append(
                                    f"{rel_file}:{line_no}: missing working input path/folder -> {raw_input}"
                                )

    return issues


def extract_frontmatter(text: str) -> Tuple[Dict[str, str], str]:
    """Extract simple key:value YAML frontmatter and the first H1 heading."""
    meta: Dict[str, str] = {}
    body = text

    if text.startswith("---"):
        lines = text.splitlines()
        end_idx = None
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                end_idx = idx
                break
        if end_idx is not None:
            for fm_line in lines[1:end_idx]:
                m = FM_LINE_RE.match(fm_line)
                if m:
                    key = m.group(1).strip().lower()
                    val = m.group(2).strip().strip("'\"")
                    meta[key] = val
            body = "\n".join(lines[end_idx + 1 :])

    h1_title = ""
    for line in body.splitlines():
        if line.startswith("# "):
            h1_title = line[2:].strip()
            break

    return meta, h1_title


def _escape_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def generate_index(
    directory: Path,
    output_name: str = "_index.md",
    recursive: bool = False,
) -> str:
    """Build deterministic Markdown index content for `directory`."""
    directory = directory.resolve()
    candidates: List[Path] = []

    if recursive:
        for md_file in _iter_markdown_files(directory, DEFAULT_SKIP_DIRS):
            candidates.append(md_file)
    else:
        for entry in sorted(directory.iterdir()):
            if entry.is_file() and entry.name.lower().endswith(".md"):
                candidates.append(entry)

    rows: List[Tuple[str, str, str, str, str, str]] = []
    for path in sorted(candidates, key=lambda p: p.relative_to(directory).as_posix()):
        name_lower = path.name.lower()
        if name_lower in CATALOG_FILENAMES or path.name.startswith("_"):
            continue
        if path.name == output_name:
            continue

        text = path.read_text(encoding="utf-8-sig")
        meta, h1_title = extract_frontmatter(text)
        rel_path = path.relative_to(directory).as_posix()
        title = meta.get("title") or h1_title or path.stem
        doc_type = meta.get("type", "-")
        status = meta.get("status", "-")
        universe = meta.get("universe", "-")
        summary = meta.get("summary") or meta.get("description") or "-"
        rows.append((rel_path, title, doc_type, status, universe, summary))

    lines = [
        "<!-- GENERATED by spec-docs-check index — DO NOT HAND-EDIT -->",
        f"# Index — {directory.name}",
        "",
        "| File | Title | Type | Status | Universe | Summary |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for rel_path, title, doc_type, status, universe, summary in rows:
        lines.append(
            f"| [{_escape_cell(rel_path)}]({rel_path}) | {_escape_cell(title)} "
            f"| {_escape_cell(doc_type)} | {_escape_cell(status)} "
            f"| {_escape_cell(universe)} | {_escape_cell(summary)} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="spec-docs-check",
        description="Validate Markdown links/inputs and generate deterministic _index.md files.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser(
        "check", help="Check relative links, @pointers, and Inputs paths."
    )
    check_parser.add_argument(
        "root", nargs="?", default=".", help="Workspace root directory (default: .)"
    )
    check_parser.add_argument(
        "--skip",
        nargs="*",
        default=[],
        help="Additional directory names to skip",
    )

    index_parser = subparsers.add_parser(
        "index", help="Generate or verify a deterministic _index.md."
    )
    index_parser.add_argument("dir", help="Target directory to index")
    index_parser.add_argument(
        "--output", default="_index.md", help="Output filename (default: _index.md)"
    )
    index_parser.add_argument(
        "--recursive",
        action="store_true",
        help="Include Markdown files in subdirectories",
    )
    index_parser.add_argument(
        "--check",
        action="store_true",
        help="Verify existing index matches generated output without writing",
    )

    args = parser.parse_args(argv)

    if args.command == "check":
        root = Path(args.root)
        if not root.exists():
            print(f"ERROR: root path does not exist: {root}", file=sys.stderr)
            return 1
        issues = check_workspace(root, skip_dirs=args.skip)
        if issues:
            for issue in issues:
                print(issue, file=sys.stderr)
            return 1
        return 0

    if args.command == "index":
        target_dir = Path(args.dir)
        if not target_dir.is_dir():
            print(f"ERROR: directory does not exist: {target_dir}", file=sys.stderr)
            return 1
        generated = generate_index(
            target_dir, output_name=args.output, recursive=args.recursive
        )
        out_path = target_dir / args.output
        if args.check:
            if not out_path.exists():
                print(
                    f"DRIFT: missing index file {out_path}", file=sys.stderr
                )
                return 1
            existing = out_path.read_text(encoding="utf-8-sig")
            if existing != generated:
                print(
                    f"DRIFT: {out_path} is out of date; run 'spec-docs-check index {target_dir}'",
                    file=sys.stderr,
                )
                return 1
            return 0
        out_path.write_text(generated, encoding="utf-8")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
