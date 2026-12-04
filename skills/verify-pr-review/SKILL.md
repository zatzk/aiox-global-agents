---
name: verify-pr-review
description: Verify received PR/MR reviews or filter candidate QA findings against the real codebase to eliminate false positives and classify workflow-blocking issues.
---

# Verify PR Review & Adversarial False-Positive Gate

Eliminate diff-hunk hallucinations, unreachable bug claims, and severity inflation across two modes:

- **Mode A (Inbound PR Review Triage):** Audit reviews you *received* (`gh`/`glab` review URLs or pasted review findings) to separate true workflow blockers from non-blocking hardening and false positives.
- **Mode B (Outbound QA FP Gate):** Filter candidate findings from specialist subagents (`qa-pipeline`, `code-review`, `github-pr-review`, `gitlab-mr-review`) *before* emitting `🔴 Críticos` or computing `QA_SCORE`.

Load [references/fp-gates.md](references/fp-gates.md) before evaluating any claim.

---

## Mode A: Inbound PR Review Triage

Use when given one or more PR/MR review URLs (e.g., `https://github.com/org/repo/pull/50#pullrequestreview-123`) or pasted review text.

### 1. Fetch Full Review & PR Context (Parallel)
For GitHub PR reviews:
```bash
gh api repos/<owner>/<repo>/pulls/<pr>/reviews/<review_id>
gh api repos/<owner>/<repo>/pulls/<pr>/reviews/<review_id>/comments
gh pr view <pr> --repo <owner>/<repo> --json title,headRefName,baseRefName,files
```
For GitLab MR notes/discussions, fetch via `glab mr view` / `glab api`. Verify local git `HEAD` matches the review's `commit_id` (or inspect `gh pr diff` / checkout the PR branch).

### 2. Extract Atomic Claims
Break the review into atomic claims, each with:
`{ id, source_section, file, symbol, alleged_bug, alleged_trigger, alleged_severity }`.

### 3. Verify Claims in Parallel (Full-File + Caller Trace)
- **3+ claims:** Run [scripts/verify_pr_review_workflow.py](scripts/verify_pr_review_workflow.py) via `run_workflow` (passing `Args={"review_urls": [...], "repo_paths": [...]}` or `claims`) to fan out one isolated read-only verifier per claim.
- **1–2 claims:** Verify directly in this session without spawning extra workers.

Every verifier **must**:
1. Read the **full target file** around the cited symbol (never judge from a diff hunk alone).
2. Search actual callers, metadata, DTOs, and middlewares (`rg`) to test reachability.
3. Apply the Level-1 Rejection Criteria and 6 Adversarial Gates in [references/fp-gates.md](references/fp-gates.md).

### 4. Output Triage Matrix & Pushback Evidence
Report results grouped by the 4 taxonomy buckets from [references/fp-gates.md](references/fp-gates.md):
1. **TL;DR:** Whether any issue blocks the normal user workflow.
2. **Blocking / Conditional Issues** (`BLOCKING_TRUE_POSITIVE`, `CONDITIONAL_OR_DEPLOY_GATE`) with `file:line` proof and exact triggering condition.
3. **Non-Blocking Hardening & Improvements** (`NON_BLOCKING_HARDENING`) explaining why normal workflows still succeed.
4. **False Positives Detected** (`FALSE_POSITIVE`) with exact `file:line` counter-evidence ready to reply on the PR.

---

## Mode B: Outbound Adversarial FP Gate (`Step 4.5`)

Use inside `@qa`, `qa-pipeline`, `code-review`, `github-pr-review`, and `gitlab-mr-review` **after** specialist reviewers return candidate findings and **before** writing the final report or `QA_SCORE`:

1. Collect every candidate finding marked `Critical`, `P0`, or `High`.
2. Run each candidate through [references/fp-gates.md](references/fp-gates.md) using a skeptic pass (with full-file reads and caller search, never diff-hunk-only context).
3. Enforce strict promotion rules:
   - Fails factual check or unreachable → **DROP** (`FALSE_POSITIVE`).
   - Reachable only as defense-in-depth, small-array complexity, or style/harness → **DOWNGRADE** from `🔴 Críticos` to `🟡 Melhorias / Follow-up` (`NON_BLOCKING_HARDENING`).
   - Plausible critical path not executed in sandbox → Keep only if Gates 1–3 & 5 pass and tag `[UNVERIFIED-STATIC]`.
   - Passes all 6 Gates with verified user-workflow/data/security breakage → **PROMOTE** to `🔴 Novos Problemas Críticos (Bloqueantes)`.
4. Compute `QA_SCORE` only from the surviving, verified findings.
