---
schema_version: 1
open_count: 2
waived_count: 0
fixed_count: 0
total_count: 2
last_updated: 2026-12-17T17:28:01.621Z
---

# Broken Windows Ledger

> Cross-phase defect register. With `workflow.windows_enforce` enabled, `/gsd-ship` blocks while `open_count > 0`.
> Waive with `gsd-tools windows waive <id> "<reason>"` (reason required).
> Mark fixed with `gsd-tools windows fixed <id>`.

| id | phase | kind | file | line | description | status | reason | recorded_at | resolved_at |
|----|-------|------|------|------|-------------|--------|--------|-------------|-------------|
| 1 | 01 | lint-warning | .planning/phases/01-baseline-live-contracts-repo-relocation/01-RESEARCH.md |  | Pre-existing ruff format failure in planning md embedded Python (also 01-PATTERNS.md); branch CI format gate red until formatted — deferred to 01-03 gate/pre-merge (see deferred-items.md) | open |  | 2026-12-17T17:20:24.063Z |  |
| 2 | 01 | unrun-verify | .github/workflows/run-optimizer.yml |  | monitor-live live issue legs unrun off-main (ref guard); first persistent failure on main post-merge is the live proof (see 01-02-SUMMARY) | open |  | 2026-12-17T17:28:01.621Z |  |

````json
[
  {
    "id": 1,
    "kind": "lint-warning",
    "phase": "01",
    "file": ".planning/phases/01-baseline-live-contracts-repo-relocation/01-RESEARCH.md",
    "line": null,
    "description": "Pre-existing ruff format failure in planning md embedded Python (also 01-PATTERNS.md); branch CI format gate red until formatted — deferred to 01-03 gate/pre-merge (see deferred-items.md)",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-17T17:20:24.063Z",
    "resolved_at": null,
    "milestone": "v0.2"
  },
  {
    "id": 2,
    "kind": "unrun-verify",
    "phase": "01",
    "file": ".github/workflows/run-optimizer.yml",
    "line": null,
    "description": "monitor-live live issue legs unrun off-main (ref guard); first persistent failure on main post-merge is the live proof (see 01-02-SUMMARY)",
    "status": "open",
    "reason": "",
    "recorded_at": "2026-12-17T17:28:01.621Z",
    "resolved_at": null,
    "milestone": "v0.2"
  }
]
````
