# Adversarial False-Positive Verification Gates

Apply this reference during **Inbound PR Review Triage** (`verify-pr-review`) and **Outbound QA Review Validation** (`Step 4.5` / `Validator` stage).

## 1. Rationalizations to Reject

| Rationalization | Required Counter-Action |
|---|---|
| "The diff hunk omits field X, so it is missing" | Read the **full file** (`read_file`) before concluding any field, guard, or method is missing. |
| "This pattern looks unsafe or incomplete" | Trace the full data path from real callers/routes/DTOs to the sink. |
| "A hypothetical caller could pass bad input" | Search actual callers (`rg`); drop speculative defensive checks unless untrusted input reaches the sink. |
| "This is clearly Critical / P0" | Prove real reachability and user-workflow impact; downgrade hardening/style/theoretical items. |
| "Skipping verification for speed" | Every `Critical` / `P0` claim goes through every rejection criterion and gate below. |

---

## 2. Level-1 Fast Rejection Criteria (Drop Immediately)

Mark a finding `FALSE_POSITIVE` and drop (or refute) it if **any** criterion holds:

1. **Factually Contradicted by Full File:** The cited symbol, field, guard, or test assertion already exists in the full file (`diff-hunk myopia`).
2. **Pre-Existing Unchanged Code:** The flagged logic was not introduced or modified by the PR/MR (unless explicitly scoped as an audit).
3. **Unreachable / No Real Caller:** No route, form, job, or caller passes the alleged payload shape or triggers the alleged branch.
4. **Handled Upstream or by Invariant:** Middleware, Zod/DTO validation, schema constraints, auth guards, or framework guarantees already block the invalid state.
5. **Linter / Compiler-Catchable:** TypeScript strictness, ESLint, or existing CI checks already enforce it deterministically.
6. **Generic / Untraceable:** Vague assertions ("add bounds check", "lacks tests") without a concrete failure path or missing critical behavior.

---

## 3. Six Adversarial Verification Gates (for Surviving Claims)

Before classifying a surviving claim as `TRUE_POSITIVE`, verify all six gates:

1. **Gate 1 — Claim Restatement & Full-File Fact Check:** Restate `{file, symbol, alleged_bug, trigger, impact}` in one sentence and verify the exact lines in the full file (never rely on diff hunks alone).
2. **Gate 2 — Reachability & Caller Trace:** Trace from entry point (HTTP route, UI form, query param, cron, migration) through middlewares/validators to the sink. Confirm untrusted or real application data reaches it.
3. **Gate 3 — User-Workflow Impact:** Distinguish real user-workflow breakage from defense-in-depth hardening, downstream pipeline notes, or style/harness nitpicks.
4. **Gate 4 — PoC / Test / Repro Verification:** Confirm via existing tests, a targeted reproduction test/command, or explicit execution trace. If unexecuted in sandbox, tag `[UNVERIFIED-STATIC]` and never treat speculation as proven.
5. **Gate 5 — Bounds, Types & Schema Invariants:** Verify whether type narrowing, regexes, schema `.strict()`, or math bounds already prevent the alleged failure.
6. **Gate 6 — Environment & Deploy Context:** Account for single-tenant vs. multi-tenant topology, pre-deploy migrations, and stacked/cross-repo PRs (`gh pr list --base <branch>`).

---

## 4. Verdict & Workflow-Impact Taxonomy

Classify every audited claim into exactly one bucket:

| Verdict / Bucket | Definition | Action |
|---|---|---|
| `BLOCKING_TRUE_POSITIVE` | Verified bug/breakage on a reachable path that breaks core user workflows or corrupts data under normal usage. | **Fix before merge.** |
| `CONDITIONAL_OR_DEPLOY_GATE` | Verified bug/risk requiring specific preconditions (e.g., mixed-tenant DB, unrun pre-deploy migration, downstream CDC/DW consumers). | **Coordinate gate / fix if precondition applies.** |
| `NON_BLOCKING_HARDENING` | Valid defense-in-depth, edge-case race, $O(N^2)$ on small collections, harness/style rule, or test coverage gap; normal workflow works. | **Track as follow-up / non-blocking.** |
| `FALSE_POSITIVE` | Contradicted by full file, unreachable, or already prevented upstream. | **Drop (outbound) or push back with `file:line` proof (inbound).** |
