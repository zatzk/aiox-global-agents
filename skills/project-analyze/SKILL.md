---
name: project-analyze
description: Scans codebases to generate architecture documentation (ARCHITECTURE.md). Use when joining an existing project, understanding codebase structure, exploring project architecture, or preparing for agent-foreman init. Triggers on 'analyze project', 'understand codebase', 'explore architecture', 'scan project structure', 'survey project'.
allowed-tools: [Bash, Read, Glob, Grep]
user-invocable: true
---

# 🔍 Project Analyze

**One command**: `agent-foreman init --analyze`

## Quick Start

```bash
agent-foreman init --analyze
```

Output: `docs/ARCHITECTURE.md`

## Feature Map (`docs/FEATURE_MAP.md`)

When analyzing a user-facing app, also generate or refresh `docs/FEATURE_MAP.md` so agents share a canonical vocabulary instead of guessing UI names:

```markdown
| Feature / Route | Entry Points | Universe | Hits / Does Not Hit | Related PRD / RFC |
| :--- | :--- | :--- | :--- | :--- |
| `/checkout` (Checkout Flow) | `src/app/checkout/page.tsx`, `src/features/checkout/` | `live` | Hits: `orders`, `payments` / Does not hit: `billing-legacy` | `PRD-012`, `RFC-014` |
```

**Universe tags:**
- `live`: active path; safe to implement and cite against.
- `leftover`: legacy path still present; touch only if explicitly in scope.
- `ghost`: documented, stubbed, or named but unwired; never implement against it.

Link `docs/FEATURE_MAP.md` from `AGENTS.md` / `CLAUDE.md` as a single-line navigation pointer.

## System Map (`docs/map/`) — For Complex / Legacy Codebases

Skip `docs/map/` if `docs/ARCHITECTURE.md` + `docs/FEATURE_MAP.md` already answer "what is X" and "what else moves". Use it only when a codebase is too large or tangled for agents to hold in context:

```text
docs/map/
├─ CONTEXT.md             how to walk; universe rules; product-vs-code name collisions
├─ objects/               one card per durable noun (type: object, universe, status: verified|stale|stub, verified_commit, verified_date, path:line citations)
│  └─ _index.md           generated via spec-docs-check index docs/map/objects
├─ processes/             created only after nouns exist; only real movements
└─ effects/CONTEXT.md     which object/process cards to open before a change
```

Each object card ends with `## If You Change This` listing first-order **`Hits`** and **`Does not hit`** (to stop agents from scanning unrelated modules). Maintain links and indexes mechanically:

```bash
spec-docs-check index docs/map/objects
spec-docs-check check docs/map
```

## Options

| Flag | Effect |
|------|--------|
| `--analyze-output ./path/FILE.md` | Custom output path |
| `--verbose` | Show detailed progress |

## Use When

- Joining existing project → understand before changing
- Before `agent-foreman init` → faster initialization

## Skip When

- New/empty project → use `agent-foreman init` directly

## Read-Only

No code changes. No commits. Safe to run anytime.
