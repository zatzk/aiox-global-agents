#!/usr/bin/env python3
"""Unit tests for scripts/docs_integrity.py (spec-docs-check)."""

import importlib.util
from pathlib import Path
import py_compile
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = REPO_ROOT / "scripts" / "docs_integrity.py"

SPEC = importlib.util.spec_from_file_location("docs_integrity", MODULE_PATH)
docs_integrity = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(docs_integrity)


class TestDocsIntegrity(unittest.TestCase):

    def test_script_compiles_cleanly(self):
        py_compile.compile(str(MODULE_PATH), doraise=True)

    def test_check_passes_valid_links_pointers_and_fenced_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# Root\n", encoding="utf-8")
            (root / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
            sub = root / "docs"
            sub.mkdir()
            (sub / "guide.md").write_text(
                "# Guide\n"
                "See [root](../AGENTS.md#top) and [ext](https://example.com).\n"
                "```markdown\n"
                "Ignored [broken](does-not-exist.md) inside fence.\n"
                "```\n",
                encoding="utf-8",
            )
            issues = docs_integrity.check_workspace(root)
            self.assertEqual(issues, [])

    def test_check_reports_broken_links_and_at_pointers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CLAUDE.md").write_text("@MISSING.md\n", encoding="utf-8")
            (root / "README.md").write_text(
                "# Readme\nBroken [link](docs/nope.md)\n", encoding="utf-8"
            )
            issues = docs_integrity.check_workspace(root)
            self.assertEqual(len(issues), 2)
            self.assertTrue(any("CLAUDE.md:1: broken @pointer" in i for i in issues))
            self.assertTrue(any("README.md:2: broken link" in i for i in issues))

    def test_check_validates_inputs_reference_vs_working(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_shared").mkdir()
            (root / "_shared" / "voice.md").write_text("# Voice\n", encoding="utf-8")
            (root / "output").mkdir()
            (root / "CONTEXT.md").write_text(
                "# Stage\n"
                "## Inputs\n"
                "- Reference (every run): `_shared/voice.md`\n"
                "- Reference (every run): `_shared/missing.md`\n"
                "- Working (this run): `output/draft.md`\n"
                "- Working (this run): `no_such_dir/draft.md`\n",
                encoding="utf-8",
            )
            issues = docs_integrity.check_workspace(root)
            self.assertEqual(len(issues), 2)
            self.assertTrue(
                any("missing reference input -> _shared/missing.md" in i for i in issues)
            )
            self.assertTrue(
                any("missing working input path/folder -> no_such_dir/draft.md" in i for i in issues)
            )

    def test_index_generates_deterministic_table_and_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")
            (root / "_TEMPLATE.md").write_text("# Template\n", encoding="utf-8")
            (root / "zeta.md").write_text(
                "---\n"
                "type: object\n"
                "status: verified\n"
                "universe: live\n"
                "summary: Zeta service\n"
                "---\n"
                "# Zeta\n",
                encoding="utf-8",
            )
            (root / "alpha.md").write_text("# Alpha Heading\n", encoding="utf-8")

            # --check fails when _index.md is missing
            self.assertEqual(
                docs_integrity.main(["index", str(root), "--check"]), 1
            )

            # Generate _index.md
            self.assertEqual(docs_integrity.main(["index", str(root)]), 0)
            index_path = root / "_index.md"
            self.assertTrue(index_path.exists())
            content = index_path.read_text(encoding="utf-8")
            self.assertNotIn("CONTEXT.md", content)
            self.assertNotIn("_TEMPLATE.md", content)
            self.assertLess(content.index("alpha.md"), content.index("zeta.md"))
            self.assertIn("| [alpha.md](alpha.md) | Alpha Heading | - | - | - | - |", content)
            self.assertIn("| [zeta.md](zeta.md) | Zeta | object | verified | live | Zeta service |", content)

            # --check passes when up to date
            self.assertEqual(
                docs_integrity.main(["index", str(root), "--check"]), 0
            )

            # --check fails on manual drift
            index_path.write_text(content + "\n<!-- drift -->\n", encoding="utf-8")
            self.assertEqual(
                docs_integrity.main(["index", str(root), "--check"]), 1
            )


if __name__ == "__main__":
    unittest.main()
