---
schema_version: 1
id: capture-hardening
domain: 02-interface
status: done
title: "TODO-03 -- Inventory Capture Hardening"
---

# TODO-03 -- Inventory Capture Hardening

> **Goal:** Follow-up hardening for the parity inventory capture scripts (`scripts/capture-ui.py` and `scripts/lib/word_*.py`) filed after `TODO-01-parity-inventory.md` reached its 55-section file cap.

> **Current state:** Measured 2026-12-06. `todo/02-interface/TODO-01-parity-inventory.md` holds 55 sections (the file cap in `todo/README.md`). The completion review of `D02 T01 §41` (`docs/reviews/02-interface/D02-T01-s41.md`) returned one non-blocking `P3` gap (ambiguous same-name category panes in Word Options button resolution), which opens this file.

## Inputs

- `scripts/capture-ui.py` (`_options_part`, `_resolve_options_button`, `capture_word_options_dialogs`).
- `scripts/tests/test_capture_ui.py` (`WordDialogs`, `FakeWordOptionsDialogs`).
- -> XREF: T01 §41 -- Word Options dialogs capture whose completion review filed §1; T01's Inputs point back here

## Outcome

- Word Options button resolution refuses whenever two panes in the automation tree match the requested category name, regardless of pane enumeration order, invoking zero buttons and leaving any prior `dialogs.json` byte-for-byte intact.

**Adjacency:** all=not-applicable (developer inventory capture tooling with no user records, settings or product surfaces of its own)

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Refuse Ambiguous Same-Name Category Panes | T01 §41 | [x] |

## 1. Refuse Ambiguous Same-Name Category Panes

> **Started:** 2026-12-06T12:19:00Z

Filed 2026-12-06 from the completion review of `D02 T01 §41` (`docs/reviews/02-interface/D02-T01-s41.md`, gap 1, P3). `_resolve_options_button` in `scripts/capture-ui.py` calls `_options_part(uia, dialog, "Pane", name=spec["category"])`, which returns the first matching pane by enumeration order. When two panes share the requested category name, the second pane is never inspected, so an ambiguous opener can bypass full-identity refusal and press a button from whichever pane enumerates first.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Collect all matching category panes in `_resolve_options_button` and refuse when more than one matches. Done when: two same-name panes in either order refuse before invoking any button.
2. Add fake-tree regressions for both pane orders in `scripts/tests/test_capture_ui.py`. Done when: both orders refuse with zero invocations and leave prior `dialogs.json` intact.

- [x] Update `_resolve_options_button` (and add a multi-match helper `_options_parts` beside `_options_part`) in `scripts/capture-ui.py` to find every `Pane` child matching `spec["category"]` instead of stopping at the first match, refusing with `Refused` naming the ambiguous category panes before invoking any opener when more than one pane matches the category name (including when the target button appears in one pane or in both panes). Done when: two panes sharing `spec["category"]` raise `Refused` naming ambiguous category panes with zero opener invocations in either enumeration order and when both panes contain the target. Cheaper substitute: returning the first matching pane in `_options_part`. **Corrected 2026-12-06 (plan review, gaps 1 and 2):** required explicit ambiguous-category-pane refusal wording, zero opener invocations (distinguished from parent Cancel), and duplicate-target-in-both-panes coverage.
- [x] Add fake-tree tests in `scripts/tests/test_capture_ui.py` (`WordDialogs`) with two stable, nonempty same-name category panes in all three configurations (target first, target second, and identical enabled group-and-button target in both panes), proving all three refuse through `cu.main()` with stderr naming ambiguous category panes, zero opener invocations, one parent Word Options Cancel invocation, and a prior `dialogs.json` preserved byte for byte. Done when: `python -m unittest scripts.tests.test_capture_ui.WordDialogs` passes with all three same-name pane assertions. **Corrected 2026-12-06 (plan review, gaps 1 and 2):** required stable nonempty panes, stderr assertion naming ambiguous category panes, zero opener invocations + one parent Cancel, and the both-panes-contain-target case.
- [x] Commit: `inventory: refuse ambiguous same-name category panes in Options capture`

**Test checkpoint:** `python -m unittest scripts.tests.test_capture_ui.WordDialogs` passes with all three same-name pane refusal tests exercising ambiguous-category-pane stderr, zero opener invocations, one parent Cancel, and byte-identical prior `dialogs.json`. **Corrected 2026-12-06 (plan review, gaps 1 and 2):** aligned checkpoint wording with all three pane configurations and stderr/invocation assertions.

> **Verified:** 2026-12-06 | §1 | b53dbab2720e22b91b22844c14f753d102ddc76d
> **Review:** `docs/reviews/d02-t03-s1.json`

## Verification

- `python -m unittest scripts.tests.test_capture_ui.WordDialogs` passes.
- `python scripts/todo-graph.py validate` exits 0.
