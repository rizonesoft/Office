---
id: reopened-gap-replaces-the-mechanism
applies: .claude/skills/review-todo-section/SKILL.md, .agents/skills/review-todo-section/SKILL.md
topics: process, review
roles: main
source: docs/reviews/00-workspace/D00-T03-s65.md#completion/finding-1
fix: de9f01c
added: 2026-11-30
status: active
---
When a reconciliation reopens the same gap class twice (such as static analysis chasing another Python syntax form across reconciliations 4 to 18 of D00 T03 §65), stop at the second reopening instead of patching the latest case. Write down the threat model in the plan text, replace the mechanism so the whole class closes within that boundary, record a Redesign entry in the review record, and triage out-of-model evasion findings as non-blocking.
