---
name: implement-spec
description: "Implement the result of /to-spec and /to-tickets in code."
disable-model-invocation: true
---

You have been provided a spec. This spec should have tickets associated with it, describing how to implement the spec.

The issue tracker should have been provided to you. If not, tell the user to run `/setup-matt-pocock-skills`.

The goal is the entire spec implemented on a single **integration branch**, with every ticket resolved the way the issue tracker closes work.

The tickets are not a list of steps. They are a **task graph** with blocking relationships between them. This means there is always a **frontier** of tickets which are ready to be grabbed.

Communication to and from subagents should be sparse. Communicate primarily through **context pointers**: to the spec, tickets, research notes, and previous commits. Don't duplicate information already available via pointers.

**Orchestrator Integrity Rules:**
- **Orchestrator Writes No Code:** The orchestrator coordinates, dispatches, merges, and verifies; it never writes application code directly during `/implement-spec`.
- **Disk-Truth Verification:** Never accept a subagent's completion claim on trust. After each implementer returns, verify actual disk state (`git status`, `git diff --stat`) and run the ticket's `Verify command` before merging.
- **Never Mark Your Own Homework:** Final acceptance grading runs in a fresh isolated grader context with no builder history.

**Implementer subagents** should be run in the background where possible for maximum concurrency.

## Steps

1. Read the spec and tickets to understand the task graph.

2. (optional) Use an **exploration subagent** (`Model: "flash_lite"` or `"flash"`) to conduct any exploration required by the tickets - relevant codebase files or external documentation. Ensure the exploration subagent can save files - it should save its markdown notes in a directory outside the repo, accessible by all future subagents. This lets **implementer subagents** focus on implementation rather than exploration.

3. Create the integration branch. If the issue tracker closes work through PRs, or the user asks for one, open a draft PR after the first merge in step 5 (a branch with no commits ahead of main can't open one), marked as closing the spec and tickets.

3b. **Spec-Only Acceptance & Invariant Tests (Dual-Agent Isolation):** Before dispatching `@dev` implementers, dispatch `@spec-test-author` (`Model: "flash"` or `"pro"`, `SPEC_AGENT_ROLE=spec-test-author`, `SPEC_TEST_ISOLATION=1`) with **only** the spec, domain invariants, OpenAPI/Zod/DTO schemas, `GLOSSARY.md`, and 1–2 golden reference test paths (never implementation source or builder chat history). It writes failing (`RED`) suites under `tests/acceptance/`, `tests/contracts/`, and `tests/properties/`, confirms they fail on the current branch, and commits/merges them onto the integration branch.

4. Use **implementer subagents** (`Model: "inherit"` or `"flash"`, or `spec-worker-dispatch standard write` with `SPEC_AGENT_ROLE=dev SPEC_TEST_ISOLATION=1` to forbid editing `tests/acceptance/`, `tests/contracts/`, or `tests/properties/`) to implement each ticket, each in its own worktree on its own branch (`Workspace: "branch"` for `invoke_subagent`). Each implementer subagent:
   - confirms its worktree is based on the integration branch before starting, and resets onto it if not;
   - calls the Skill tool with `tdd` to build the ticket (driving both unit slices and the read-only spec-only tests to `GREEN`);
   - merges the integration branch tip into its own branch before reporting done

5. Once an **implementer subagent** completes, merge its work to the integration branch with a **merger subagent**.

6. If this changes the **frontier** of available tickets, kick off more **implementer subagents** to work on the new tickets. This allows for maximum concurrency.

7. Once all tickets are complete, call the Skill tool with `code-review` on the integration branch. Fix all issues raised by the code review in a single **implementer subagent**.

8. Run `/verify` via a **fresh grader subagent** (`Model: "pro"` with only the spec, acceptance criteria, and integration branch—no builder conversation history) to verify runtime behavior end-to-end.

9. If a draft PR exists, mark it ready for review. Otherwise, resolve each ticket the way the issue tracker closes work, and report the integration branch.

10. Clean up all **implementer subagent** worktrees.
