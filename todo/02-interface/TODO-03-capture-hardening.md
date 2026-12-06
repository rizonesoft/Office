---
schema_version: 1
id: capture-hardening
domain: 02-interface
status: active
title: "TODO-03 -- Inventory Capture Hardening"
---

# TODO-03 -- Inventory Capture Hardening

> **Goal:** Follow-up hardening for the parity inventory capture scripts (`scripts/capture-ui.py` and `scripts/lib/word_*.py`) filed after `TODO-01-parity-inventory.md` reached its 55-section file cap.

> **Current state:** Measured 2026-12-06. `todo/02-interface/TODO-01-parity-inventory.md` holds 55 sections (the file cap in `todo/README.md`). The completion review of `D02 T01 §41` (`docs/reviews/02-interface/D02-T01-s41.md`) returned one non-blocking `P3` gap (ambiguous same-name category panes in Word Options button resolution), which opens this file.

## Inputs

- `scripts/capture-ui.py` (`_options_part`, `_resolve_options_button`, `capture_word_options_dialogs`).
- `scripts/tests/test_capture_ui.py` (`WordDialogs`, `FakeWordOptionsDialogs`).
- -> XREF: T01 §41 -- Word Options capture hardening filed from §41's completion review; T01's Inputs point back here
- -> XREF: T01 §46 -- status-bar document-state capture support required by §2
- -> XREF: T01 §47 -- signed Word fixture required by §2; T01's Inputs point back here

## Outcome

- Word Options button resolution refuses whenever two panes in the automation tree match the requested category name, regardless of pane enumeration order, invoking zero buttons and leaving any prior `dialogs.json` byte-for-byte intact.

**Adjacency:** all=not-applicable (developer inventory capture tooling with no user records, settings or product surfaces of its own)

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Refuse Ambiguous Same-Name Category Panes | T01 §41 | [x] |
| 2 | §2 | Word Signed Status Bar Indicator | T01 §46, T01 §47 | [ ] |
| 3 | §3 | Standalone Selection Mini Toolbar | T01 §43 | [ ] |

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

## 2. Word Signed Status Bar Indicator

Filed 2026-12-06 from the plan review of `D02 T01 §47` (`docs/reviews/02-interface/D02-T01-s47.md`, gap 1, P2). `D02 T01 §47` creates the digitally signed Word fixture and captures Backstage (`GroupSignatures`) into `design/inventory/word/backstage-states.json`, while `scripts/capture-ui.py` does not support `--statusbar --state <name>` until `D02 T01 §46` ships. This section owns capturing the `Signatures` status-bar indicator over the signed fixture once both `§46` and `§47` are stamped.

**Phase:** 2
**Needs:** office
**Surface:** no

**Build order:**

1. Capture the `Signatures` status-bar indicator over the signed fixture with `--statusbar --state signed --merge`. Done when: `design/inventory/word/statusbar.json` holds the `Signatures` `statusItem` with `captureState: "signed"`.
2. Update `STATE_ONLY` in `scripts/lib/word_statusbar.py` and `design/inventory/REFERENCE.md`, and add validation regressions. Done when: removing or mistagging the `Signatures` `statusItem` fails validation.

- [ ] Capture the `Signatures` status-bar indicator over the signed fixture (`python scripts/capture-ui.py --app word --statusbar --state signed --merge`) into `design/inventory/word/statusbar.json` and regenerate `design/inventory/COVERAGE.md`. Done when: `design/inventory/word/statusbar.json` holds a live `Signatures` `statusItem` with `captureState: "signed"` and `python scripts/check-inventory.py design/inventory/word` exits 0. Cheaper substitute: keeping `Signatures` in `STATE_ONLY` without a live capture.
- [ ] Update `STATE_ONLY` in `scripts/lib/word_statusbar.py`, `design/inventory/REFERENCE.md`, and `scripts/tests/test_word_statusbar.py` so `Signatures` is required with `captureState: "signed"` and removing or mistagging it fails validation. Done when: `python -m unittest scripts.tests.test_word_statusbar` passes with both negative regressions.
- [ ] Commit: `inventory: capture Word status bar Signatures indicator for signed document`

**Test checkpoint:** `python -m unittest scripts.tests.test_word_statusbar` passes and `python scripts/check-inventory.py design/inventory/word` exits 0 with `Signatures` captured under `captureState: "signed"`.

## 3. Standalone Selection Mini Toolbar

Filed 2026-12-06 from the live fact-check of `D02 T01 §43`. Word's standalone fade-in Mini Toolbar on text selection appears only on real OS pointer input where `GetCursorPos()` is over the selection: synthetic `PostMessageW(WM_LBUTTONDBLCLK/WM_LBUTTONUP)` selects text (`'Plain '`) without showing the standalone toolbar, while both `SetCursorPos` and `SendInput` return `ERROR_ACCESS_DENIED (5)` in the unattended campaign session (and `REFERENCE.md` forbids moving the operator's pointer unattended). This section owns measuring the standalone selection Mini Toolbar in an operator-attended session where pointer selection is permitted, comparing control order, type, and state against the text context's toolbar while no context menu is open, and either recording it under a `contextMenu`-free parent with defined bounds origin or recording verified equality in `design/inventory/REFERENCE.md`.

**Phase:** 2
**Needs:** office, operator
**Owner action:** In an interactive desktop session with Word open over a blank document holding `"Plain words here."`, drag the pointer across `"Plain"` without right-clicking so the standalone fade-in Mini Toolbar appears, run the UIA capture/comparison while no context menu is open, and record the measured controls in `design/inventory/word/menus.json` (or equality in `design/inventory/REFERENCE.md`), then remove `operator` from `Needs` here.
**Surface:** no

**Build order:**

1. Measure the standalone Mini Toolbar via a real pointer drag over body text while no context menu is open. Done when: control order, type, and state are compared against `word.menus.text-selected`'s mini toolbar with zero context menu open.
2. Record the measured result in `design/inventory/word/menus.json` (if distinct) or `design/inventory/REFERENCE.md` (if control-for-control identical) with a regression test. Done when: `python scripts/check-inventory.py design/inventory/word` and `python -m unittest scripts.tests.test_word_menus` exit 0.

- [ ] Measure the standalone Mini Toolbar that appears on a real pointer drag over body text in Word while no context menu is open, comparing control order, type, and state against `word.menus.text-selected`'s mini toolbar, and either record it as a `miniToolbar` under a `contextMenu`-free parent with a defined bounds origin or document verified control-for-control equality in `design/inventory/REFERENCE.md` with a regression test in `scripts/tests/test_word_menus.py` failing if a context menu was opened during measurement. Done when: the measured result and regression test pass `python -m unittest scripts.tests.test_word_menus` and `python scripts/check-inventory.py design/inventory/word`. Cheaper substitute: substituting a right-click context menu's mini toolbar.
- [ ] Commit: `inventory: record Word standalone selection mini toolbar measurement`

**Test checkpoint:** `python -m unittest scripts.tests.test_word_menus` passes and `python scripts/check-inventory.py design/inventory/word` exits 0 with the standalone Mini Toolbar measurement recorded.

## Verification

- `python -m unittest scripts.tests.test_capture_ui.WordDialogs` passes.
- `python scripts/todo-graph.py validate` exits 0.
