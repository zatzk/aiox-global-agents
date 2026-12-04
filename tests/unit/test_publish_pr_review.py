#!/usr/bin/env python3
"""Unit tests for skills/github-pr-review/scripts/publish_pr_review.py."""

import importlib.util
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = REPO_ROOT / "skills" / "github-pr-review" / "scripts" / "publish_pr_review.py"

SPEC = importlib.util.spec_from_file_location("publish_pr_review", MODULE_PATH)
publish_pr_review = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(publish_pr_review)

SAMPLE_DIFF = """diff --git a/src/app.ts b/src/app.ts
index 1111111..2222222 100644
--- a/src/app.ts
+++ b/src/app.ts
@@ -10,4 +10,5 @@ export function run() {
   const a = 1;
-  const b = 2;
+  const b = 3;
+  const c = 4;
   return a + b;
 }
"""


class TestPublishPrReview(unittest.TestCase):

    def test_parse_diff_hunk_lines_tracks_left_and_right(self):
        parsed = publish_pr_review.parse_diff_hunk_lines(SAMPLE_DIFF)
        self.assertIn("src/app.ts", parsed)
        self.assertEqual(parsed["src/app.ts"]["LEFT"], {10, 11, 12, 13})
        self.assertEqual(parsed["src/app.ts"]["RIGHT"], {10, 11, 12, 13, 14})

    def test_prepare_review_payload_keeps_in_diff_and_moves_out_of_diff(self):
        raw = {
            "event": "COMMENT",
            "body": "## Summary\nQA Score: 88/100",
            "comments": [
                {
                    "path": "src/app.ts",
                    "line": 12,
                    "side": "RIGHT",
                    "body": "Use const c carefully.",
                },
                {
                    "path": "src/app.ts",
                    "line": 99,
                    "side": "RIGHT",
                    "body": "Line outside hunk should fall back to body.",
                },
                {
                    "path": "src/other.ts",
                    "line": 5,
                    "body": "Unmodified file finding should fall back to body.",
                },
            ],
        }
        payload, stats = publish_pr_review.prepare_review_payload(
            raw, SAMPLE_DIFF, head_sha="deadbeef"
        )
        self.assertEqual(payload["commit_id"], "deadbeef")
        self.assertEqual(stats, {"inline_count": 1, "fallback_count": 2})
        self.assertEqual(len(payload["comments"]), 1)
        self.assertEqual(payload["comments"][0]["line"], 12)
        self.assertIn("Out-of-Diff & Cross-File Findings", payload["body"])
        self.assertIn("`src/app.ts:99`", payload["body"])
        self.assertIn("`src/other.ts:5`", payload["body"])


if __name__ == "__main__":
    unittest.main()
