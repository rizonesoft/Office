---
name: process-phase
description: Attended runner that takes one phase of todo/implementation-plan.md to 100 percent. Repair the phase, gap-check it, then ship section after section via process-todo-section plus review-todo-section, parking only when every leftover row is blocked here. Use when the user says process, run, or finish a phase.
---

# Process Phase

One phase, start to 100%, or parked when the rest of it cannot run here. You do not stop in between.

Exactly three endings: zero open rows and a written closeout; every leftover row blocked or waiting in this context, so the phase is parked and `process-plan` moves to the next ready phase; or the operator's own pause. A parked phase is neither complete nor a stall.

The whole plan is `process-plan`, not this skill. When the session entered through `process-plan`, return to it after closeout or park; a session pinned to one phase ends here.

Attended means interruptible, not stoppable: answer a mid-run message briefly and continue the loop in the same turn. The one exception outranks everything: if the user tells you to stop or pause, obey immediately, record it in the run file, end the run guard (`python scripts/campaign_guard.py end --session $ANTIGRAVITY_CONVERSATION_ID --reason operator-stop`, with `$env:ANTIGRAVITY_CONVERSATION_ID` in PowerShell as everywhere this skill names the session id, then `manage_task (Action: kill)` the heartbeat it names), and wait.

Completion never buys completion with a bypass: no `--no-verify`, no amend of a candidate under review, no force-push. A red gate is work, not a skip.

## Step 0: open the run

Read `todo/README.md` (the format every TODO edit keeps) before the run's first write, then check that no other writer holds the tree (`git status`; ask about unfamiliar uncommitted work, or, inside a campaign, park with an escalation as `process-plan`'s Unattended rules say: a campaign never asks). Writes are serial: this run is the only writer. Open the run file `docs/phase-runs/<YYYY-MM-DD>-phase-<N>.md` (create `docs/phase-runs/` if absent) and append every finding the moment it is made: the file survives session death where chat scrollback does not. A phase started on its own (not from `process-plan`) starts the run guard first, as `process-plan` describes, with `--scope phase`, so its heartbeat resumes this phase and never the rest of the plan; one started from `process-plan` already has it.

Then run the host readiness check, `python scripts/check-campaign-host.py --notify` (D00 T03 §12), at every phase start, chained or on its own. Exit 0 carries on. Exit 1 or 2 parks the whole campaign, not this phase: record each non-`ok` line and its fix in Critical events, write a column-0 `PARKED <UTC> run=<run id> host-not-ready: <failing checks>` line with the fixes as the park record, commit the run file, end the guard (`end --reason park`), delete and confirm the heartbeat as `process-plan`'s Host readiness step says, and do not return to `process-plan` to chain: a host-not-ready park ends the run. No row is claimed on a host that is not ready.

```markdown
# Phase run: <heading>

## Phase repairs              (Step 1: what was wrong with the plan, what was corrected, where)
## Shipped-row verification   (Step 1b: each spine [x] row, stamp and re-run checkpoint result)
## Gap audit                  (Step 2: gaps found, where each was filed; the park record lands here)
## Sections                   (Step 3: one entry per section: ref, outcome, review verdict)
## Critical events            (every stop, pause, resume, session death)
## Lessons                    (what was learned this run, worth keeping)
```

Read the most recent prior run file for this phase, if one exists: anything unresolved there is this run's first input.

Delegation follows `process-todo-section`'s Delegation section throughout this skill: the readers in `.claude/agents/` read and run, and the main loop decides, writes each section's build and fix rounds itself, commits and quotes. In Step 1.4 one `code-explorer` per TODO file checks the open sections' named paths, counts and versions against the tree, all started in one message; in Step 1b `test-runner` re-runs the spine's Test checkpoints and returns each log; in Step 2 `code-explorer` lists which SPEC and inventory records no open section names; in the CI watch `debug-evidence` reads a red run's log and attempts the safe local reproduction. Every plan correction and filed gap is the main loop's, made after it has opened what the agent cited; a code repair is the main loop's too.

## Step 1: repair the phase before running it

1. `python scripts/todo-graph.py validate`: fix every refusal now.
2. `python scripts/todo-graph.py plan --check`: if stale, `plan --sync`.
3. For every open row in the phase: `python scripts/todo-graph.py resolve '<ref>'`. Record the exit code. Exit 4 with unmet dependencies outside this phase, or a waiting Need this session cannot satisfy (`owner-decision`, `third-party`, `operator`, or a host that is not reachable), is a leftover, not a stall: leave the row, ship every exit-0 row, and park when only leftovers remain. Exit 1 or 2 means the plan cites a section that does not exist: repair the reference against the TODO files; a broken reference blocks a park.
4. Read each open section's TODO file top to bottom for phase-level staleness only (per-section validation happens again inside `process-todo-section`): work already shipped elsewhere, sections made moot by a later decision, Current state blocks contradicted by the tree. Correct with dated `**Corrected YYYY-MM-DD:**` notes.

### Step 1b: shipped rows are verified, not trusted

`[x]` rows are claims. Re-check the shipped rows an open row in this phase depends on (the spine): `resolve` exits 3, the receipt matches its stamp, and the section's Test checkpoint still passes when re-run. A checkpoint that no longer passes means the section regressed: treat it as this phase's work through `review-todo-section` in audit stance before building on it.

## Step 2: gap-audit the phase for 100% completeness

Read the phase as a user would use it, end to end, against its governing documents (the milestone "Done when" in the foundation plan, the SPEC sections the phase implements). Ask what is missing for a 100% complete phase: screens, dialogs, controls, settings consumers, refusal/error paths, undo/reverse paths, persistence read-backs, or handoffs between domains nobody specified. Split any coarse umbrella sections into small, single-responsibility sections and expand any summary checkboxes into concrete five-part micro-steps. File each gap with `add-todo` (evidence, owner, dependency) and sync the plan. Never cap planning or silently drop scope. A gap found is a gap filed the same turn.

## Step 3: ship the phase, one row at a time

In the generated plan's table order, for each open row: `process-todo-section`, then `review-todo-section`. After each stamp push, and before claiming the next row, run `process-plan`'s CI watch (one procedure for both skills, so they never diverge), also for a phase started on its own. At this phase's start and on every manual or heartbeat resume, the one CI step is `process-plan`'s reconciliation, `python scripts/ci-status.py --pending <run file>` (it covers `origin/main` and every unchecked head before it, with supersession), preceded by aligning the clone (push any unpushed commit, then `git pull --ff-only origin main`); `--pending` exits 2 unless `HEAD` is exactly the `origin/main` it fetched, and if it does, align and reconcile once more, then park with `ci-unknown: cannot align with origin/main`; once it establishes `origin/main`'s head as green, run `python scripts/ci-recovery.py settle <origin/main sha>` before any row, as `process-plan` says; an exit 4 (progress saved) is run again at once, before any row, and `--ack` drops the checkpoint after the records are written, as `process-plan` says; there is no separate check of a local `HEAD` that may be stale (D00 T03 §17). Green CI is a hard gate in three places, all `python scripts/ci-status.py HEAD --wait --timeout 3600` exiting 0: this phase's closeout (Step 4), a draft release, and the campaign's end. Record each outcome in the run file. Commit the section work, then its stamp commit. A row whose plan review returned no review twice (`process-todo-section` step 3a) is a leftover for this pass: record `plan-parked <ref> <reason>` in the run file, take the next row, and retry it once at the start of the next phase (or of this phase when it is resumed); a second failure parks it for the owner, and the campaign carries on. Skip rows whose `resolve` is not exit 0 here, and rows whose Needs name a host this session cannot reach (`resolve` and `query ready` do not know which hosts are reachable, so a host-bound row can exit 0 and still be a leftover; step 1.3 records which), and re-check them after each stamp: the graph moves as rows flip. When every remaining open row is a leftover, the phase parks: write a column-0 `PARKED <UTC stamp> run=<run id> <one-line reason>` line in the run file (the run id `acquire` printed, so the Stop hook lets the turn end) followed by the park record (each leftover, what blocks it, where the blocker lives), commit the run file, and return to `process-plan`. A phase started on its own ends its guard here: `python scripts/campaign_guard.py end --session $ANTIGRAVITY_CONVERSATION_ID --reason park`, `manage_task (Action: kill)` the job it names, confirm with `manage_task (Action: list)`, then `cancel-confirmed`.

## Step 4: closeout

**Lesson upkeep comes first.** At a phase's closeout, before the closeout is written, run `python scripts/lessons.py report --check` (D00 T05 §8). For each group it names over the ceiling, and for each lesson it lists as mergeable or as still failing, apply one of the four remedies until the check exits 0: merge lessons about one thing into one (`python scripts/lessons.py reassign <id> --to lesson:<other> --delete` moves the triage lines; an `apart` key records two that teach different things), retire a lesson with `retired_by` once a check or test enforces it, rewrite one that did not stop its fault and give it a `revised` date, or delete one that taught nothing (`reassign <id> --to one-off <reason> --delete`). A listed lesson is never left as it is. Commit the upkeep in a commit of its own, before the closeout commit, so it rides the closeout's push and its CI.

When every row of the phase table is `[x]`: `process-todo-file` on any file the phase exhausted, push, and require green CI for the pushed `HEAD`, whose run is the phase's full test suite (owner, 2026-11-12, decision 45: CI does the heavy lifting, so the suite is not run again on this PC) (`python scripts/ci-status.py HEAD --wait --timeout 3600` exits 0; anything else is handled by `process-plan`'s CI watch, which may park), confirm `query stats` and the regenerated plan show the phase complete, write the closeout under a `## Closeout run=<run id>` heading in the run file (what shipped, what was repaired, what was learned), commit, push, and require green CI for that pushed closeout commit (`python scripts/ci-status.py HEAD --wait --timeout 3600` exits 0; anything else goes to `process-plan`'s CI watch, which repairs or parks) before the guard ends, then report. A phase started on its own ends its guard before the report: `python scripts/campaign_guard.py end --session $ANTIGRAVITY_CONVERSATION_ID --reason closeout`, `manage_task (Action: kill)` the job it names, confirm with `manage_task (Action: list)`, then `cancel-confirmed`. A phase is complete when its table says so and the closeout is written: not before.

## Guardrails

- Do not invent a side loop that ships rows outside `process-todo-section` plus `review-todo-section`.
- Do not tick `implementation-plan.md` by hand. It is generated; sync it.
- Do not claim a phase complete while its table has `[ ]` rows, and do not call a parked phase complete or a stall.
- Do not end the turn on the audit. Ship, park, or close out.
