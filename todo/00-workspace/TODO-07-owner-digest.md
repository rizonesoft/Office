---
schema_version: 1
id: owner-digest-follow-ups
domain: 00-workspace
status: done
title: "TODO-07 -- Owner Digest Follow-ups"
---

# TODO-07 -- Owner Digest Follow-ups

> **Goal:** The weekly owner digest of D00 T03 §35 stays truthful and complete when a session dies, a week is busy or a send fails: it never calls an abandoned run running, never drops a progress line, and never loses a week.

> **Current state:** Measured 2026-11-11. D00 T03 §35 (in progress) builds `scripts/owner-digest.py` and the `office-owner-digest` task; its completion review round 2 found three gaps this file owns. TODO-03 holds the 55 sections a file may hold, so they open this file.

## Inputs

- `docs/specs/2026-10-23-campaign-scope-design.md`, decision 32: one weekly email, no other interruption.
- `scripts/campaign_guard.py` (the run guard and its state file), `.conclave/automations/alert.py` (the transport), `.conclave/automations/run.py` and `tasks.json` (the scheduled tasks).
- -> XREF: T03 §35 -- the digest these sections extend; T03's Inputs point back here

## Outcome

- The digest reports a run as running only when its session shows life, keeps every progress line however long the week, and is sent again after a failed send, covering the whole period missed.

**Adjacency:** all=not-applicable (developer tooling for one recipient: the owner's weekly email, with no records, settings or surfaces of its own)

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Digest tells a live run from an abandoned guard | T03 §35 | [x] |
| 2 | §2 | Digest keeps a long progress list | T03 §35 | [x] |
| 3 | §3 | Digest delivery survives a failed send | T03 §35 | [x] |
| 4 | §4 | Scheduled tasks start on a Monday morning | -- | [x] |
| 5 | §5 | Weekly digest's first scheduled send is read back | §4 | [x] |
| 6 | §6 | Digest scheduled-period guard across midnight | §4 | [x] |
| 7 | §7 | Monday digest log inventory labels match provenance limit | §5 | [x] |
| 8 | §8 | Independent sending and open period-guard regressions | §6 | [x] |

## 1. Digest Tells a Live Run From an Abandoned Guard

> **Started:** 2026-11-12T09:30:39Z

Filed 2026-11-11 from the completion review of T03 §35 (`docs/reviews/00-workspace/D00-T03-s35-completion.md`, round 2, finding 1, P2). T03 §35 reports `Running` while `build/claude-campaign-guard.json` exists, but a session that crashed leaves its guard in place for the launcher's handover (`scripts/campaign_guard.py`), and an `end` interrupted after its marker leaves one too. This section reports a run as running only when the guard's session shows life.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Read the guard as `campaign_guard.py` reads it. Done when: an ended, an abandoned and a live guard each report their own state.

- [x] Ask `python scripts/campaign_guard.py whoami` (or the function behind it) from `scripts/owner-digest.py` instead of testing the guard file's existence, and report `Running` only for an open guard whose state file shows a heartbeat or a hook call in the last hour, (**Corrected 2026-11-12:** the state file records no such time, and the heartbeat fires only while the session is idle and the Stop hook only when a turn ends, so a session busy for an hour would read stalled. `campaign_guard.py` gains `liveness(root, now)`: `health` and the Stop hook write `seen_at` into the state file, and a run's last sign of life is the newer of `seen_at` and the newest commit on `HEAD` since the guard's `job_created_at`; the digest asks that function, and a test shows a busy session whose commits keep it `Running`) `Stalled since <time>` for an open guard without one, and the run file's own state for an ended guard. Done when: tests in `scripts/tests/test_owner_digest.py` cover a live, a stalled and an ended guard.
- [x] Take a run's sign of life from what its own session writes, never from commits (which another session may make): the newer of `seen_at` in the state file and the modification time of the session's transcript, `<config>/projects/*/<session_id>.jsonl` (the config folder is `CLAUDE_CONFIG_DIR` or `~/.claude`), which Claude Code appends on every message and tool call, and no tool call outlasts ten minutes. Done when: tests show a session with an hour-old `seen_at` and a fresh transcript reading `Running`, a recent commit by someone else leaving an abandoned guard `Stalled`, and a missing transcript falling back to `seen_at`. **Corrected 2026-11-12:** replaces the newest-commit signal of the first correction after the plan review (gap 1, P1).
- [x] Write `seen_at` where the heartbeat really arrives and where the hook runs: `whoami` (the heartbeat prompt's call, after its session and generation check passes) and the Stop hook (for the guard's own session only), each keeping the stall breaker's fields as they were. Done when: tests call `whoami` and the hook, read the state back through the digest's run line, show `fingerprint`, `blocks`, `trips` and `stalled` unchanged, and show a call from another session after a handover writing nothing. **Corrected 2026-11-12:** the first correction named `health`, which runs only at section boundaries (plan review gaps 2 and 3, P2).
- [x] Tell a missing state file from a broken one: a missing file (a fresh run, or one `acquire` just reset) means no `seen_at` yet and the transcript decides, while a state file that cannot be read or parsed, like an unreadable guard, gives `Unknown: <reason>`. Done when: tests cover a missing, a corrupt and an unreadable state file and a malformed guard, each with its line. **Corrected 2026-11-12:** added after the plan review (gap 4, P2).
- [x] Report `Unknown` with the reason when the guard or its state cannot be read. Done when: a test with a malformed guard shows it.
- [x] Commit: `automations: the digest tells a live run from an abandoned guard`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_owner_digest.py"` passes with the guard tests among them.

> **Verified:** 2026-11-12 | §1 | 8b5510f80645fd1fb559d5878f4a06dfadd1fe1d
> **Review:** `docs/reviews/d00-t07-s1.json`

## 2. Digest Keeps a Long Progress List

> **Started:** 2026-11-12T10:05:09Z

Filed 2026-11-11 from the completion review of T03 §35 (round 2, finding 2, P2). T03 §35 moves an overflowing waiting list into an attachment, but not the list of sections verified in the week, so a productive week could push the run state, CI and the waiting items out of the 120-line body, or cut the progress list. This section puts the whole progress list in the attachment too and keeps the body's summary first.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Order the body and overflow both lists. Done when: a week of 130 stamps keeps the summary, CI and run state in the body and every stamp in the attachment.

- [x] Order the body of `scripts/owner-digest.py` as run state, CI, totals, waiting items, then progress, each cut list ending with a line that counts what the attachment adds. Done when: a test with 130 fixture stamps in the week shows the body's first lines unchanged and the cut line.
- [x] Put the complete progress list in the attachment beside the waiting list. Done when: tests cover progress-only overflow and progress-and-waiting overflow, with every item in the attachment. **Corrected 2026-11-12:** today the body already starts with the run state, CI and totals, but an overflow attaches the waiting list whether or not it was cut and cuts the progress list with no attachment at all. The progress list goes in its own attachment, `verified-this-week.txt`, and each list is attached only when the body cuts it, so a progress-only overflow leaves the waiting list whole in the body; the waiting list keeps its place before the progress list, since it is what asks for the owner's action.
- [x] Cut each list at whole items and count items, not lines: a wrapped entry is shown whole or not at all, and the count line says exactly how many items the attachment adds. Done when: a test whose cut falls on a wrapped title shows that item either whole or left out, the count equal to the items not shown, and every body line within 100 characters and the body within 120 lines in each overflow test. **Corrected 2026-11-12:** added after the plan review (gap 1, P2).
- [x] Keep the notices part of D00 T03 §53 in its place between the waiting and the progress lists, and give it its room before either list takes any: its summary, an unreadable-queue line and the unconfirmed-delivery warning. Done when: a test with notices, an overflowing waiting list and an overflowing progress list shows every attachment's pointer in the body and all three attachments complete. **Corrected 2026-11-12:** added after the plan review (gap 2, P2).
- [x] Commit: `automations: the digest keeps a long progress list`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_owner_digest.py"` passes with both overflow tests among them.

> **Verified:** 2026-11-12 | §2 | 905da4d3812789278a7435ca1a86ac02026f97db
> **Review:** `docs/reviews/d00-t07-s2.json`

## 3. Digest Delivery Survives a Failed Send

> **Started:** 2026-11-12T10:38:16Z

Filed 2026-11-11 from the completion review of T03 §35 (round 2, finding 3, P2). T03 §35 sends once a week; when the send fails (no network on Monday morning), the runner records the failure and the next digest comes a week later, its seven-day window past what was missed. This section remembers the last digest delivered and retries a failed one.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Report from the last delivered digest and retry a failure. Done when: a failed send is retried and its period is reported whole.

- [x] Record each delivered digest in `build/automations/owner-digest.json` (the period it covered and the provider's message id), written temp-then-replace, and report from the end of the last delivered period rather than a fixed seven days. Done when: a test with a failed week shows the next digest covering both weeks.
- [x] Retry a definite failure (a refused send, a network error before a response) at most four times a day until it is delivered, through a daily task `office-owner-digest-retry` that does nothing when the last digest was delivered. **Corrected 2026-11-12:** a daily trigger runs once a day, so four tries need the scheduler's other form: `office-owner-digest-retry` runs `python scripts/owner-digest.py --retry` at logon (after 5 minutes, so a PC that was off on Monday tries as soon as it is back) and every 360 minutes, and `--retry` itself refuses a fifth attempt in one day (the attempts are counted in `build/automations/owner-digest.json`) and exits 0 doing nothing when no failed digest is pending. Done when: tests show a retry after a refusal and none after a delivery, and `tasks.json` and the README agree.
- [x] Treat an ambiguous outcome (a timeout after the request was sent) as possibly delivered: record it, do not resend that period, and say so in the next digest. **Corrected 2026-11-12:** each digest's subject already carries its own token, and D00 T03 §53 asks SMTP2GO's activity log whether a subject went out (`alert.delivery`), so an ambiguous digest is first settled by that log: sent, it is recorded delivered; not sent, it becomes a definite failure and is retried; only when the log cannot tell (unreadable, or past its history) is it treated as possibly delivered, as this item says. Done when: a test shows no second send after a timeout and the note in the following digest.
- [x] Count only two outcomes as a definite failure: SMTP2GO's own answer refusing the send (an HTTP error status or `succeeded: 0`), and a failure before anything was sent (the name did not resolve, the connection was refused). Every other transport error (a timeout, a reset or a cut connection after the request went out) is unsure, settled by the log as below. Done when: a test whose fake accepts the request and then drops the connection records the attempt unsure and sends nothing more for that period. **Corrected 2026-11-12:** replaces the first wording's network error before a response (plan review gap 1, P1).
- [x] Record every attempt before it is sent: the token, the subject, the period and the time go into `build/automations/owner-digest.json` (temp file, then replace) as an attempt in stage `sending`; a run that cannot write it does not send and exits 1. After the send, a delivery moves the period to `delivered` and clears the attempt; a run that ends between the two (killed, or the write failing) leaves the attempt in `sending`, which the next run settles by the log, never by sending again. Done when: tests show a refused pre-send write sending nothing, and a kill after the send (the post-send write failing) followed by a run that asks the log and records delivered with no second send, for a digest with notices and one without. **Corrected 2026-11-12:** added after the plan review (gap 2, P1).
- [x] Settle an attempt in `sending` or unsure at the start of every run, by `alert.delivery` on its subject from its start time, with the rules of D00 T03 §53's claims: `sent` records it delivered; `not-sent`, or `absent` once older than `alert.YOUNG_MINUTES`, makes it a definite failure to retry; `pending`, `absent` while younger, and an unreadable log keep it to ask again at the next run (weekly or retry); still undecided after `alert.SETTLE_DAYS`, it counts as delivered but unconfirmed, and the next digest says so. Done when: one test per outcome (sent, not-sent, young absent, old absent, pending, unreadable, expired) shows the recorded stage and whether a send follows. **Corrected 2026-11-12:** added after the plan review (gap 3, P1).
- [x] Let one digest run at a time: the weekly run and `--retry` take one lock, `build/automations/owner-digest.lock`, before reading the state, and a run that finds it held exits 0 sending nothing; the state is read again under the lock before any send. Done when: a test starting a weekly run and a retry together shows exactly one send. **Corrected 2026-11-12:** added after the plan review (gap 4, P1).
- [x] Fix the period exactly: with no delivery recorded it starts seven days before the first attempt, and that start is kept through every failed or unsure attempt until one is delivered; after a delivery the next period starts on the delivered period's last day (inclusive, since a receipt holds only its date: a section can show twice, never not at all); an unsure attempt still being settled keeps its period, so the next digest starts after it only once it is settled delivered. **Corrected again 2026-11-12:** holding every new digest back until an unsure one settles would cost the owner the weekly email whenever SMTP2GO's log cannot be read (D00 T03 §53's tests expect the next digest to go out), so the weekly run sends while an attempt is unsettled: the unsettled attempt joins `open` and is settled on its own, the new digest starts on its period's last day (so that period is not sent again), and an open attempt the log later shows not sent sets `missed_from` to its start, which the next digest reaches back to. A missing state file is a first run; a corrupt or unreadable one is refused with exit 2 and sends nothing. Done when: tests across separate runs reading the stored state cover the first run, two failed first attempts, a delivery then the next week, a same-day stamp, an unsure period, and a missing, corrupt and unreadable state file. **Corrected 2026-11-12:** added after the plan review (gap 5, P2).
- [x] Prove the retry limit by behaviour: a fifth attempt on one local day (the PC's date; the weekly run's attempt counts) sends nothing, the count survives a restart (it is in the state file), the next day starts at zero, `--retry` with nothing failed changes nothing and sends nothing, and the `tasks.json` entry is the logon trigger after 5 minutes repeating every 360 minutes. Done when: those tests pass and `run.py`'s task loader accepts the entry. **Corrected 2026-11-12:** added after the plan review (gap 6, P2).
- [x] Commit: `automations: a failed digest is sent again`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_owner_digest.py"` and `-p "test_automations.py"` pass with the delivery tests among them.

> **Verified:** 2026-11-12 | §3 | e1e58c0b50bb2bead7353f82b7d796431f94c007
> **Review:** `docs/reviews/d00-t07-s3.json`

## 4. Scheduled Tasks Start on a Monday Morning

> **Started:** 2026-11-12T14:37:35Z

Filed 2026-11-11 from `todo/findings.md` (the entry of 2026-11-11). The 2026-11-09 runs of `office-visual-studio` and `office-python-pin` ended with Task Scheduler result 0x8007010B (the directory name is invalid) before `run.py` started, while `office-pr-merge`, registered the same way, ran on 2026-11-11. `office-owner-digest` runs in the same Monday hour, so a digest could fail the same way and say nothing. This section finds the cause from the machine's own records and fixes it where it lives.

**Phase:** 0
**Needs:** windows-host
**Surface:** no

**Build order:**

1. Establish the cause. Done when: the Task Scheduler and system event records of 2026-11-09 07:25 to 07:35 name why the working directory was refused.
2. Fix it at its owner. Done when: a run of each task started by Task Scheduler itself succeeds and writes its log.

- [x] Read the Task Scheduler operational log (enable it with `wevtutil sl Microsoft-Windows-TaskScheduler/Operational /e:true` when it is off) and the System log for the failed launches, and record the cause in `todo/findings.md` beside the entry. Done when: the entry names the cause and its evidence. **Corrected 2026-11-12:** read on 2026-11-12. The Task Scheduler operational log was disabled (`wevtutil gl` reports `enabled: false`), so it holds nothing for 2026-11-09. The System log does: event 26 (Application Popup) at 07:26:05 that morning, `Windows - Out of Virtual Memory: Your system is low on virtual memory`, two minutes before the failed launches at 07:28 and 07:31; the PC had been up since 2026-11-08 11:38 (no boot, wake or volume event in between), and `office-pr-merge` left no log under `build/automations/` on 2026-11-08 or 2026-11-09 either, running again on 2026-11-10. So the launches failed while the machine was out of commit memory, a transient state of the host, not a wrong working directory in the task.
- [x] Fix the cause in the layer that owns it (`.conclave/automations/install.ps1` when it is the task definition, the task's start conditions when it is the machine's state at that hour), (**Corrected 2026-11-12:** it is the machine's state at that hour, which a task cannot prevent but can outlast: the installer gives every task Task Scheduler's own restart on failure, three more attempts ten minutes apart, so a launch that fails in a bad minute is tried again, and it enables the Task Scheduler operational log so the next failed launch leaves its own record; **corrected again 2026-11-12:** `wevtutil sl` on that log is refused without elevation (`Access is denied` in this session), so the installer turns it on when it can and otherwise prints the one command for the operator to run in an elevated window, and a notice for the weekly digest says so) with a test in `scripts/tests/test_automations.py` where the installer changes. Done when: the test fails before the change, and `Start-ScheduledTask -TaskPath '\Office\' -TaskName office-python-pin` leaves `LastTaskResult` 0 and a new log under `build/automations/office-python-pin/`.
- [x] Make `run.py` or the installer report a launch that never reached `run.py`, so a task that cannot start is not silent: the digest (D00 T03 §35) names any task whose last result is not 0. Done when: a test shows the digest line for a failing task result.
- [x] Strike the finding in `todo/findings.md` as shipped by this section. Done when: the entry ends with this section's reference and the word shipped.
- [x] Record the cause as suspected, not proved: the low-memory event is two minutes before the failures, but no record of the launches themselves exists (the Scheduler log was off), so `todo/findings.md` says what is known, what is inferred, and that the restart setting makes the tasks outlast such a minute without curing what exhausted the memory (the 2026-11-08 flood and unqueued heavy jobs, since bounded and queued through `bosun`). Done when: the entry separates the evidence from the inference. **Corrected 2026-11-12:** added after the plan review (gap 2, P2).
- [x] Prove the recovery on a real failed launch, with a scratch task and never one of the four real ones: `pwsh .conclave/automations/check-task-retry.ps1` (**corrected 2026-11-12:** a PowerShell script beside the installer, since it calls the installer's own settings function directly; the first wording named a Python wrapper) registers `\Office\office-retry-selftest` through the same settings function the installer uses, with a working directory that does not exist (the 0x8007010B of 2026-11-09), starts it once, watches Task Scheduler start it again by itself, creates the directory, and sees the next retry write its marker file; a second pass leaves the directory missing and counts the launches to show they stop at the limit; the task and its folder are removed however the script ends, and its settings are read back from the Scheduler. Done when: its output, with the launch times and results, is in the section's findings file. **Corrected 2026-11-12:** added after the plan review (gap 1, P1); a manual start that succeeds proves nothing about retries.
- [x] Tell a failed task from one that is running, ready or has never run: Task Scheduler's own success statuses (0x41300 ready, 0x41301 running, 0x41302 disabled, 0x41303 not yet run, 0x41325 queued) and 0 are not failures, anything else is. Done when: tests show the digest's own task, running while it composes, not reported, a never-run task not reported, and 0x8007010B reported with its hexadecimal code and the day. **Corrected 2026-11-12:** added after the plan review (gap 3, P2).
- [x] Have the digest ask Task Scheduler itself, never the task logs: one bounded PowerShell query for the tasks of the folder `tasks.json` names (`Get-ScheduledTask` and `Get-ScheduledTaskInfo` as JSON), since a task that never starts writes no log; a task `tasks.json` lists and the Scheduler does not hold is reported as not installed; when the query fails or its answer cannot be read, the digest says `Scheduled tasks: unknown (<reason>)` and is still sent. Done when: tests with a fake query show a failed launch with no runner log in the composed digest, the not-installed line, the unknown line with the digest delivered, and a healthy set printing nothing. **Corrected 2026-11-12:** added after the plan review (gap 4, P2).
- [x] Commit: `automations: scheduled tasks start on a Monday morning`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_automations.py"` passes, and `Get-ScheduledTask -TaskPath '\Office\' | Get-ScheduledTaskInfo` shows `LastTaskResult` 0 for every task after a run started by Task Scheduler.

> **Verified:** 2026-12-01 | §4 | 948966dfecd40425484ff1f33c4e45f403b6906f
> **Review:** `docs/reviews/d00-t07-s4.json`

## 5. Weekly Digest's First Scheduled Send Is Read Back

> **Started:** 2026-12-01T14:05:45Z

Filed from D00 T07 §4's reconciliation, 2026-11-12. §4 proved that Task Scheduler starts every task: four of the five ended 0 on a normal run, and `office-owner-digest` ended 0 on a run that found its lock held and sent nothing, because a normal run emails the owner and decision 32 allows one such email a week, on Monday. What is not yet proved is that task's normal run: the Scheduler starting it on its own trigger, the digest composed and sent, and the delivery recorded. That can first be read on Monday 2026-11-16 after 07:05 local time, and this section cannot be done before then.

**Phase:** 0
**Needs:** windows-host
**Surface:** no

**Build order:**

1. Read the Monday run back from Task Scheduler and the digest's own records. Done when: the record quotes the result, the log and the delivered week.
2. Fix whatever the run shows. Done when: the cause and fix are recorded, or the record states nothing needed fixing.

- [x] On or after Monday 2026-11-16 07:05 local time, read `office-owner-digest` back from Task Scheduler and from its own records. Done when: `docs/reviews/00-workspace/D00-T07-s5.md` quotes `Get-ScheduledTask -TaskPath '\Office\' -TaskName office-owner-digest | Get-ScheduledTaskInfo` with a `LastRunTime` on the trigger's day and `LastTaskResult` 0, checks Task Scheduler Operational history (`Microsoft-Windows-TaskScheduler/Operational`) for trigger provenance (recording the limit honestly if the log is disabled awaiting owner elevation), verifies the retained Monday logs under `build/automations/office-owner-digest/` (including the first scheduled send on 2026-11-16 through the latest Monday 2026-11-30) with `exit: 0` in `last.json`, privately matches the latest log's provider message ID against `build/automations/owner-digest.json` recording only boolean match, `confirmed: true`, the delivered period and `at` within the run's UTC start and finish, with no address, token, message ID or body printed. Cheaper substitute: starting the task by hand, which proves the launch §4 already proved and sends a second email. **Corrected 2026-12-01 (plan review, gaps 1, 2 and 4):** added Operational log trigger-provenance check (or explicit limit when disabled), private log-to-receipt provider message ID match within the UTC run interval, and retained first-send through latest-Monday log verification alongside §4's record.
- [x] If the run failed, did not start or sent nothing, find the cause from the Scheduler's result, the task log and the digest's state, and fix it in the layer that owns it with a test that fails before the fix and passes after repair, then repeat the read-back on a subsequent natural trigger. Done when: the record names the cause, the owning layer's passing regression and the follow-up natural read-back, or states that the scheduled runs succeeded and nothing needed fixing. **Corrected 2026-12-01 (plan review, gap 3):** required the owning layer's regression to pass after repair and a subsequent natural-trigger read-back when a failure is repaired.
- [x] Commit: `automations: the weekly digest's first scheduled send is read back`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_owner_digest.py"` passes, and the record holds the Scheduler's own answer for the Monday run.

> **Verified:** 2026-12-01 | §5 | 8b851d6ac1a83e07fb386e66afd18000f2e1fff4
> **Review:** `docs/reviews/d00-t07-s5.json`

## 6. Digest Scheduled-Period Guard Across Midnight

> **Started:** 2026-12-01T14:20:45Z

Filed 2026-12-01 from D00 T07 §4's reconciliation 3 (`docs/reviews/00-workspace/D00-T07-s4.md`, finding 4, P3). `scripts/lib/digest_state.py` compares the delivered period's `end` date against `today` so a retry on the same day does not send a second email, but if a late-started weekly trigger (`StartWhenAvailable`) succeeds in sending just before midnight, fails while marking notices delivered (`scripts/owner-digest.py`), and Task Scheduler retries ten minutes later across midnight, `deliver()` treats the retry as a new day and sends a second weekly digest.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Guard weekly sends by scheduled week/period identity rather than calendar date equality in `scripts/lib/digest_state.py` and `scripts/owner-digest.py`. Done when: a retry crossing midnight after a delivery for the same weekly period sends nothing.

- [x] Update `scripts/lib/digest_state.py` and `scripts/owner-digest.py` so the weekly digest duplicate-send guard uses the Monday 07:00 local-time scheduled occurrence (`scheduled_period`) across `delivered`, `open`, and `sending`/`unsure` `attempt` records (preserving settlement before the guard and keeping definite `failed` attempts retryable), so an automatic Task Scheduler relaunch without `--retry` that crosses midnight (including Monday 23:55 to Tuesday 00:05 and delayed Sunday 23:55 to Monday 00:05) does not send a second weekly email or advance the stored delivery receipt, while the genuine Monday 07:00 trigger sends normally. Done when: regression tests in `scripts/tests/test_owner_digest.py` invoke `owner-digest.py` without `--retry` against persisted state across (a) Monday 23:55 delivery with notice-mark failure (exit 1, 1 send), Tuesday 00:05 relaunch (exit 0, 0 sends, receipt token and coverage dates unchanged), and next Monday 07:00 (exit 0, 1 send including a progress receipt dated on the original delivery date), (b) delayed Sunday 23:55 delivery, Monday 00:05 relaunch (0 sends), and Monday 07:00 genuine send (1 send with read-back of delivered period), and (c) an unresolved `sending`/`unsure` same-period attempt suppressed on relaunch while a definite `failed` attempt still sends; the new regression fails against the pinned commit. Cheaper substitute: comparing only `delivered["end"] == today` or ISO calendar week boundaries at Monday 00:00. **Corrected 2026-12-01 (plan review, gaps 1, 2, 3 and 4):** specified no-argument weekly invocations against persisted state, Monday 07:00 local scheduled-occurrence identity covering Sunday 23:55 / Monday 00:05 / Monday 07:00, coverage of `open` and `sending`/`unsure` attempts with settlement preserved, and read-back asserting unchanged receipt token/dates plus next-Monday inclusion of original-end-date progress.
- [x] Commit: `automations: guard weekly digest retries across midnight by scheduled period`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_owner_digest.py"` passes with the midnight-crossing retry regression, and `python scripts/todo-graph.py validate` prints `valid:`.

> **Verified:** 2026-12-01 | §6 | c36c8fe4e88bb01d5cfb379df242f5c355644d07
> **Review:** `docs/reviews/d00-t07-s6.json`

## 7. Monday Digest Log Inventory Labels Match Provenance Limit

> **Started:** 2026-12-01T15:00:20Z

Filed 2026-12-01 from D00 T07 §5's completion review (`docs/reviews/00-workspace/D00-T07-s5.md`, gap 1, P3). The log inventory lines in `docs/reviews/00-workspace/D00-T07-s5.md` label the 2026-11-16, 2026-11-23, and 2026-11-30 logs as "first/second/third scheduled send", implying verified trigger provenance when section 2 and section 4 of that same record document that Task Scheduler Operational history is disabled and trigger provenance is unverified.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Relabel the three Monday log entries in `docs/reviews/00-workspace/D00-T07-s5.md` by their Monday date and observed send marker without claiming verified trigger provenance. Done when: none of the three inventory bullets calls the run a "scheduled send".

- [x] Update the three Monday log bullets under `### 3. Retained Monday logs and private log-to-receipt match` in `docs/reviews/00-workspace/D00-T07-s5.md` (without touching any review section) to label each entry by its Monday date and observed send marker inside the Monday 07:00+5m window rather than "first/second/third scheduled send", matching the documented Operational-log trigger-provenance limit. Done when: a read-back of `docs/reviews/00-workspace/D00-T07-s5.md` section 3 finds exactly one entry for each Monday (2026-11-16, 2026-11-23, and 2026-11-30) matching its original log path and `has_sent_marker: True`, describes the observation without attributing the launch to a trigger (no "scheduled send" label), `python scripts/lessons.py check` exits 0, and `python scripts/todo-graph.py validate` exits 0. Cheaper substitute: leaving the over-claimed labels beside the qualified diagnosis. **Corrected 2026-12-01 (plan review, gap 1):** added read-back check verifying all three Monday entries, their original log paths, `has_sent_marker: True`, and non-trigger-attributing labels.
- [x] Commit: `docs(review): align Monday digest log inventory labels with provenance limit`

**Test checkpoint:** Read-back of section 3 of `docs/reviews/00-workspace/D00-T07-s5.md` confirms all three Monday entries (2026-11-16, 2026-11-23, 2026-11-30) with their original log paths, `has_sent_marker: True`, and zero trigger-attribution claims, and `python scripts/lessons.py check`, `python scripts/todo-graph.py validate`, and `python -m unittest discover -s scripts/tests -p "test_review_records.py"` exit 0.

> **Verified:** 2026-12-01 | §7 | bc1d20502d188c7cb65a8ced0989427373170d04
> **Review:** `docs/reviews/d00-t07-s7.json`

## 8. Independent Sending and Open Period-Guard Regressions

> **Started:** 2026-12-01T15:22:05Z

Filed 2026-12-01 from D00 T07 §6's completion review (`docs/reviews/00-workspace/D00-T07-s6.md`, gaps 1 and 3, P3). D00 T07 §6's midnight-crossing regression exercises an `unsure` attempt after a timeout, leaving the `sending` attempt and `open` record suppression branches of `digest_state.sent_in_period` without independent persisted-fixture tests that fail when their branch is removed.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Add independent midnight-crossing relaunch regressions for a persisted `sending` attempt and a persisted unresolved `open` record. Done when: each test asserts zero provider sends on same-period relaunch and fails when its corresponding guard branch in `digest_state.sent_in_period` is removed.

- [x] Add two tests in `scripts/tests/test_owner_digest.py` invoking `owner-digest.py` without `--retry` across midnight against persisted state: one whose sole same-period record is a `sending` `attempt` (with pending log settlement), and one whose sole same-period record is an unresolved `open` entry, asserting that settlement lookup is invoked with the persisted record's subject, exit 0 and zero provider sends for each, and reloading `owner-digest.json` to assert the original token, scheduled period, and coverage dates remain intact with `delivered` unchanged, and verify by mutation that removing each corresponding branch in `scripts/lib/digest_state.py::sent_in_period` causes its test to fail. Done when: `python -m unittest discover -s scripts/tests -p "test_owner_digest.py"` passes with both new tests and both mutations fail as expected. Cheaper substitute: testing only `unsure` attempts and assuming `sending` and `open` stay wired. **Corrected 2026-12-01 (plan review, gaps 1 and 2):** required asserting the settlement lookup was invoked for each persisted record's subject and reloading `owner-digest.json` after each pending result to confirm unchanged token, period, coverage dates, and delivery receipt.
- [x] Commit: `automations: test sending and open period-guard branches independently`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_owner_digest.py"` passes with the independent `sending` and `open` midnight-relaunch regressions, and `python scripts/todo-graph.py validate` prints `valid:`.

> **Verified:** 2026-12-01 | §8 | 6b2568a960217acc2e85b3e1c656598c5075d499
> **Review:** `docs/reviews/d00-t07-s8.json`

## Verification
- `python -m unittest discover -s scripts/tests -p "test_owner_digest.py"` passes.
- `python scripts/owner-digest.py --dry-run` prints a digest for this repository and exits 0.
- `python scripts/todo-graph.py validate` and `python scripts/todo-graph.py plan --check` pass.
