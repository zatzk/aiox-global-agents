"""Parallel PR review false-positive verification workflow for `run_workflow`.

Args (JSON object passed via run_workflow Args):
    review_urls (list[str], optional): GitHub PR review URLs
        (e.g. "https://github.com/org/repo/pull/50#pullrequestreview-123").
    review_text (str, optional): Raw review markdown/text if not fetching via gh.
    claims (list[dict], optional): Pre-extracted atomic claims to verify directly.
    workspace_hints (str, optional): Mapping of repo names to local paths.
"""

import json

CLAIM_LIST_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "repo": {"type": "string"},
            "pr_number": {"type": "string"},
            "file": {"type": "string"},
            "symbol": {"type": "string"},
            "alleged_bug": {"type": "string"},
            "alleged_trigger": {"type": "string"},
            "alleged_severity": {"type": "string"},
            "domain": {
                "type": "string",
                "enum": ["security", "concurrency", "database", "architecture", "logic", "tests", "style"],
            },
        },
        "required": ["id", "file", "alleged_bug", "alleged_severity", "domain"],
    },
}

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "file": {"type": "string"},
        "verdict": {
            "type": "string",
            "enum": [
                "BLOCKING_TRUE_POSITIVE",
                "CONDITIONAL_OR_DEPLOY_GATE",
                "NON_BLOCKING_HARDENING",
                "FALSE_POSITIVE",
            ],
        },
        "gate_failed_or_passed": {"type": "string"},
        "evidence": {"type": "string"},
        "user_workflow_impact": {"type": "string"},
        "pushback_or_action": {"type": "string"},
    },
    "required": [
        "id",
        "file",
        "verdict",
        "gate_failed_or_passed",
        "evidence",
        "user_workflow_impact",
        "pushback_or_action",
    ],
}

GATES_INSTRUCTIONS = """Apply the Adversarial False-Positive Verification Protocol:
1. NEVER rely on diff hunks alone. Read the FULL relevant sections of the target file(s) in the workspace (or via gh api if remote) and verify git HEAD matches the review commit_id.
2. Check Level-1 Rejection Criteria:
   - Factually contradicted by the full file (diff-hunk myopia)? -> FALSE_POSITIVE
   - Pre-existing unchanged code? -> FALSE_POSITIVE
   - No real caller/form/route reaches the alleged path? -> FALSE_POSITIVE
   - Already prevented by middleware, Zod/DTO, schema, or framework invariant? -> FALSE_POSITIVE
   - Linter/compiler-catchable or vague nitpick? -> FALSE_POSITIVE
3. For surviving claims, check the 6 Gates: Fact Check, Caller Reachability, User-Workflow Impact, PoC/Test Proof, Bounds/Schema Invariants, Environment/Deploy Context.
4. Classify strictly into one of:
   - BLOCKING_TRUE_POSITIVE: Breaks core user workflow or corrupts data under normal usage.
   - CONDITIONAL_OR_DEPLOY_GATE: Real risk requiring specific preconditions (e.g. unrun migration, mixed-tenant DB, downstream ETL).
   - NON_BLOCKING_HARDENING: Valid defense-in-depth, small-N complexity, harness/style, or test gap; normal workflow works.
   - FALSE_POSITIVE: Contradicted by code, unreachable, or already handled.
Cite exact file paths and line numbers observed in files you read."""


async def verify_claim(claim: dict) -> dict:
    """Verify a single extracted review claim in an isolated skeptic context."""
    domain = claim.get("domain", "logic")
    model = "pro" if domain in {"security", "concurrency", "architecture"} else "flash"
    workspace_hint = args.get("workspace_hints", "")
    claim_json = json.dumps(claim, ensure_ascii=False, indent=2)

    prompt = (
        f"Verify review claim {claim['id']} ({claim['file']})\n\n"
        f"Workspace paths: {WORKSPACES}\n"
        f"Workspace hints: {workspace_hint}\n\n"
        f"Claim:\n{claim_json}\n\n"
        f"{GATES_INSTRUCTIONS}\n"
        "Return your structured verdict via finish."
    )
    return await agent(
        prompt,
        schema=VERDICT_SCHEMA,
        role=f"FP Verify {claim['id']}",
        model=model,
    )


phase("Extract Claims")
pre_claims = args.get("claims")
if isinstance(pre_claims, list) and pre_claims:
    claims = pre_claims
    log(f"Loaded {len(claims)} pre-extracted claim(s).")
else:
    review_urls = args.get("review_urls") or []
    review_text = args.get("review_text") or ""
    if not review_urls and not review_text:
        raise ValueError("Provide 'review_urls', 'review_text', or 'claims' in Args.")

    extract_prompt = (
        "Extract every distinct bug, security, performance, architecture, or test claim "
        "from the PR review(s) into an atomic list.\n\n"
        f"Review URLs (fetch body + inline comments with `gh api` if provided): {json.dumps(review_urls)}\n"
        f"Raw review text (if provided):\n{review_text}\n\n"
        "Give each claim a sequential id like C1, C2, ... and classify domain accurately."
    )
    claims = await agent(
        extract_prompt,
        schema=CLAIM_LIST_SCHEMA,
        role="Extract review claims",
        model="flash_lite",
    )
    log(f"Extracted {len(claims)} claim(s).")

phase("Adversarial Verification")
verdicts = await parallel(claims, verify_claim)

phase("Aggregate Triage Summary")
summary = {
    "total": len(verdicts),
    "blocking_true_positives": [v for v in verdicts if v["verdict"] == "BLOCKING_TRUE_POSITIVE"],
    "conditional_or_deploy_gates": [v for v in verdicts if v["verdict"] == "CONDITIONAL_OR_DEPLOY_GATE"],
    "non_blocking_hardening": [v for v in verdicts if v["verdict"] == "NON_BLOCKING_HARDENING"],
    "false_positives": [v for v in verdicts if v["verdict"] == "FALSE_POSITIVE"],
}

log(
    "Counts -> "
    f"Blocking: {len(summary['blocking_true_positives'])}, "
    f"Conditional/Gate: {len(summary['conditional_or_deploy_gates'])}, "
    f"Non-blocking: {len(summary['non_blocking_hardening'])}, "
    f"False Positives: {len(summary['false_positives'])}"
)
print(json.dumps(summary, ensure_ascii=False, indent=2))
